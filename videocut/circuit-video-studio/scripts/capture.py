"""Use the archived hardware recorders and save changes to the visible results alongside each clip."""

import hashlib, shutil

PROBE = '''
            if self.name.startswith('verifier'):
                state=await self.pg.evaluate("""() => {
                    const right=document.querySelector('#right')
                    const selected=[...document.querySelectorAll('#left select')].map(el=>el.selectedOptions[0]?.innerText)
                    return {panel:right?.innerText || '',selected,busy:!!window.LP?.App?.busy}
                }""")
                if state!=getattr(self,'_last',None):
                    import json
                    log=Path(__file__).resolve().parents[3]/'05_check'/(self.name+'.events.jsonl')
                    with log.open('w' if self.n==0 else 'a',encoding='utf8') as stream:
                        stream.write(json.dumps(dict(frame=self.n,**state),ensure_ascii=False)+'\\n')
                    self._last=state
'''


def instrument(f):
    path = f.rec / "vt.py"
    code = path.read_text("utf8")
    if "events.jsonl" not in code:
        key = "            self.n += 1"
        if code.count(key) != 1:
            raise ValueError("Unexpected version of vt.py")
        path.write_text(code.replace(key, PROBE + key), "utf8")


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def record(f, keys):
    if not keys:
        return
    instrument(f)
    todo = []
    for key in dict.fromkeys(keys):
        if key not in f.jobs:
            raise ValueError(f"Unknown capture {key}")
        script = f.jobs[key][0]
        inputs = [f.rec / (script + ".py"), f.rec / "vt.py"]
        if script == "record_schematic":
            inputs.append(f.rec / "schematic-demo.html")
        elif script.startswith("planner"):
            inputs.extend(
                [
                    f.mat / "assets/layout-planner.html",
                    f.mat / "tests/fixtures/planner-good-layout.json",
                ]
            )
        else:
            inputs.extend(
                [
                    f.mat / "assets/layout-verifier.html",
                    f.mat / "assets/layout-verify-example.json",
                    f.mat / "tests/fixtures/copper-demo-trace.json",
                ]
            )
        stamp = {p.relative_to(f.mat).as_posix(): checksum(p) for p in inputs}
        receipt = f.qc / (key + ".inputs.json")
        clip = f.rush / (key + ".mp4")
        if clip.exists():
            if not receipt.exists():
                raise ValueError(
                    f"{key} has no capture log. Use file mode to import it or a new episode ID."
                )
            old = f.read(receipt)
            if old.get("inputs") == stamp and old.get("video") == checksum(clip):
                print("Reusing", key)
                continue
            restore = f.rush / "previous" / checksum(clip)[:16]
            restore.mkdir(exist_ok=True, parents=True)
            for p in [clip, receipt, f.qc / (key + ".events.jsonl"), f.qc / (key + ".log")]:
                if p.is_file():
                    shutil.copy2(p, restore / p.name)
            clip.unlink()
        todo.append((key, stamp, receipt, clip))
    if todo:
        try:
            f.record([x[0] for x in todo])
        finally:
            for key, stamp, receipt, clip in todo:
                if clip.is_file():
                    f.save(receipt, dict(inputs=stamp, video=checksum(clip)))
