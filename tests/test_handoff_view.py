"""Local web smoke test on disposable boards, including the journal and cross-board links."""
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path

from edgewright.company import Company
from edgewright.director import Director
from edgewright.web import make_server


@unittest.skipUnless(os.environ.get("EDGEWRIGHT_CHROME"), "Set EDGEWRIGHT_CHROME for browser tests")
class HandoffView(unittest.TestCase):
    def test_cross_board(self):
        from playwright.sync_api import expect, sync_playwright

        with tempfile.TemporaryDirectory() as tmp:
            main = Company(Path(tmp))
            group = dict(home="alpha",boards=[dict(id="alpha",name="主板"),dict(id="beta",name="转接板")],
                         progress=dict(priorQueue={"alpha":{"1":"早期草案"}},
                                       independentReview={"B":dict(uid="rev-b",pages=2,formal_index="R2")}))
            for x in [main,Company(main.root/"projects"/"alpha"),Company(main.root/"projects"/"beta")]:
                with x.db() as db:
                    db.execute("INSERT INTO meta VALUES('studio_collection',?)",(json.dumps(group),))
                if x!=main:
                    x.new("mechanical")
                    x.new("layout")
                    if x.workspace.name=="alpha":
                        x.assign("layout",title="早期草案")
                    else:
                        x.put("dev-history",{"records":[dict(uid="rev-b",title="R3",tasks=[])]})
                        x.put("interface",{"version":"R3"})
                        a=x.assign("mechanical", title="接口位置", source="opening")
                        x.assign("layout", title="电路布局", after=[a])
            with make_server(main) as server, sync_playwright() as pw:
                worker=threading.Thread(target=server.serve_forever,daemon=True)
                worker.start()
                try:
                    browser=pw.chromium.launch(executable_path=os.environ["EDGEWRIGHT_CHROME"],headless=True,
                               args=["--disable-background-networking","--no-first-run"])
                    page=browser.new_page(viewport={"width":1280,"height":820})
                    errors=[]
                    page.on("pageerror",lambda err:errors.append(err.message))
                    page.set_default_timeout(6000)
                    page.goto(f"http://127.0.0.1:{server.server_port}/#{server.bench.token}/journal")
                    page.locator('[data-op="journal-tab"][data-v="handoffs"]').click()
                    rows=page.locator("#jrRows")
                    expect(rows).to_contain_text("历史已隔离 · 1 张")
                    page.goto("about:blank")
                    page.goto(f"http://127.0.0.1:{server.server_port}/#{server.bench.token}/handoffs")
                    expect(rows).to_contain_text("历史已隔离 · 1 张")
                    expect(rows).to_contain_text("独立评审 · 2 页")
                    expect(rows).to_contain_text("影响下游 1 张")
                    page.locator("#jrSearch").fill("#2")
                    expect(rows.locator("article")).to_have_count(1)
                    rows.locator("button.strip").first.click()
                    expect(page.locator("#modal")).to_contain_text("接口位置")
                    page.locator("#modal .deps button").first.click()
                    expect(page.locator("#modal")).to_contain_text("电路布局")
                    page.keyboard.press("Escape")
                    page.locator('[data-op="collab"]').first.click()
                    page.locator('.ch-list [data-id="layout"]').first.click()
                    expect(page.locator('[data-ch="send"]')).to_be_visible()
                    page.locator("#ch-inputRef").select_option("interface")
                    expect(page.locator("#ch-inputRef")).to_have_value("interface")
                    page.locator("#ch-body").fill("检查 R3")
                    page.locator('[data-ch="send"]').click()
                    expect(page.locator("#ch-body")).to_have_value("")
                    self.assertEqual(x.status()["tasks"][-1]["source"],"interface")
                    director=Director(main)
                    spec=dict(name="跨板只读", scope="覆盖甲乙两板", topics={}, jobs=[
                        dict(id="a",role="architect",project="alpha",title="评审范围",after=[],input={}),
                        dict(id="b",role="flex",project="beta",title="转接复核",after=["a"],input={})])
                    director.install(spec, 60, 3)
                    page.goto("about:blank")
                    page.goto(f"http://127.0.0.1:{server.server_port}/#{server.bench.token}/director")
                    expect(page.locator(".dir-row")).to_have_count(2)
                    page.locator('[data-op="director-action"][data-v="pause"]').click()
                    expect(page.locator(".dir-head")).to_contain_text("已暂停")
                    page.locator('[data-op="director-action"][data-v="resume"]').click()
                    expect(page.locator(".dir-head")).to_contain_text("等待启动")
                    self.assertEqual(director.status()["spent"],0)
                    self.assertTrue(page.locator("#other").evaluate("el=>el.scrollWidth<=el.clientWidth"))
                    self.assertFalse(errors)
                    browser.close()
                finally:
                    server.shutdown()
                    worker.join()
