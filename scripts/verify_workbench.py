"""Optional end-to-end workbench test. Use a local Chromium binary and Python Playwright."""

import argparse
import sys
import tempfile
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from edgewright.company import Company
from edgewright.planning import demo
from edgewright.web import make_server


def verify_flow_zoom(page):
    viewport = page.locator("#flow")
    canvas = viewport.locator(".flowCanvas")
    zoom = page.locator("#flow-scale")

    def camera():
        return canvas.evaluate(
            "el => { const t = new DOMMatrix(getComputedStyle(el).transform); return [t.a, t.e, t.f]; }"
        )

    def fits():
        return viewport.evaluate("""el => {
            const frame = el.getBoundingClientRect();
            const graph = el.querySelector('.flowCanvas');
            if (!graph) return false;
            const b = graph.getBoundingClientRect();
            return b.left >= frame.left - 1 && b.top >= frame.top - 1
              && b.right <= frame.right + 1 && b.bottom <= frame.bottom + 1;
        }""")

    page.get_by_role("button", name="查看全图 · 0").click()
    assert fits()
    page.get_by_role("button", name="恢复 100%").click()
    assert zoom.inner_text() == "100%"
    page.get_by_role("button", name="放大工序图").click()
    assert zoom.inner_text() == "125%"
    frame = viewport.bounding_box()
    x, y = frame["width"] * .56, frame["height"] * .55
    page.mouse.move(frame["x"] + x, frame["y"] + y)
    old = camera()
    page.mouse.wheel(0, -100)
    page.wait_for_function("document.querySelector('#flow-scale').textContent !== '125%'")
    new = camera()
    assert new[0] > old[0]
    for point, previous, updated in zip((x, y), old[1:], new[1:]):
        assert abs((point - previous) / old[0] - (point - updated) / new[0]) < .1

    page.mouse.down()
    page.mouse.move(frame["x"] + x - 70, frame["y"] + y - 44, steps=5)
    page.mouse.up()
    assert camera()[1:] != new[1:]
    assert not viewport.evaluate("el => el.classList.contains('dragging')")
    assert not page.locator("#modal").evaluate("el => el.open")
    manual = camera()
    page.locator('#tabs [data-op="flow"]').click()
    assert camera() == manual

    page.get_by_role("button", name="查看全图 · 0").click()
    first = viewport.locator(".node").first
    first.hover()
    assert viewport.locator("path.connected:visible").count()
    first.click()
    page.locator("#modal").wait_for(state="visible")
    page.locator('#modal [data-op="close"]').first.click()
    width, height = page.viewport_size.values()
    page.set_viewport_size({"width": 1000, "height": height - 80})
    viewport.focus()
    viewport.press("0")
    assert fits()
    page.set_viewport_size({"width": width, "height": height})


def verify(browser, workspace, output, inspect_only=False):
    company = Company(workspace)
    if not inspect_only:
        demo(company, "full")
        company.run()
    with make_server(company) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            page = browser.new_page(
                viewport={"width": 1440, "height": 920}, reduced_motion="reduce"
            )
            page.set_default_timeout(6500)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.on(
                "console",
                lambda m: (
                    print("browser", m.text[:200])
                    if m.type in ("error", "warning")
                    else None
                ),
            )
            page.goto(f"http://127.0.0.1:{server.server_port}/#{server.bench.token}")

            def capture(file):
                page.wait_for_timeout(300)
                if errors:
                    raise RuntimeError(errors)
                if output:
                    page.screenshot(path=str(output / (file + ".png")))

            def click(action, value=None, prefix=""):
                selector = f'[data-op="{action}"]' + (
                    f'[data-v="{value}"]' if value is not None else ""
                )
                page.locator(prefix + selector).first.click()

            def submit():
                page.locator('#modal [type="submit"]').click()
                page.locator("#modal").wait_for(state="hidden")

            page.wait_for_timeout(400)
            capture("board")
            page.locator("#legend span").wait_for()
            click("flow")
            page.locator(".node").first.wait_for()
            if not inspect_only:
                verify_flow_zoom(page)
            capture("flow")
            click("source", prefix="#tabs ")
            click("plan", prefix="#topline ")
            page.locator(".proposed").wait_for()
            click("close")
            click("zoom", "1.25")
            page.get_by_text("125%", exact=True).wait_for()
            click("fit")
            click("find", prefix="#tools ")
            page.locator("#query").fill("U1")
            click("locate", prefix="#found ")
            page.locator("#modal").wait_for(state="hidden")
            click("fit")
            click("layers", prefix="#tools ")
            click("layer", prefix="#layerRows ")
            click("layer", prefix="#layerRows ")
            click("close")
            if page.locator('#tabs [data-op="archive"]').count():
                click("archive", prefix="#tabs ")
                page.locator('[data-op="cached"]').nth(1).click()
                page.get_by_text("SCH", exact=True).wait_for()
                capture("schematic")
            elif page.locator('#tabs [data-v="page"]').count():
                click("source", "page", "#tabs ")
                page.get_by_text("SCH", exact=True).wait_for()
                capture("schematic")
            click("mode", "team", "nav ")
            capture("team")
            if not inspect_only:
                # The full example contains deliberately failing mechanical and electrical checks.
                assert page.locator(".member .ew-person svg").count() == 22
                page.locator('[data-people="bad"]').click()
                assert page.locator(".member:visible").count() > 0
                assert page.locator('.member[data-bad="false"]:visible').count() == 0
                page.locator("#peopleSearch").fill("柔性")
                assert page.locator(".member:visible").count() == 1
                page.locator(".member:visible .ew-issue-btn").click()
                page.locator(".ew-issue-detail").get_by_text(
                    "应接 SCL，实际接到 SDA", exact=False
                ).first.wait_for()
                capture("wiring-issue")
                click("close", prefix="#modal ")
                page.locator("#peopleSearch").fill("")
                page.locator('[data-people="all"]').click()
                page.set_viewport_size({"width": 375, "height": 812})
                capture("team-phone")
                assert page.locator("#other").evaluate(
                    "x=>x.scrollWidth<=x.clientWidth+1"
                )
                page.set_viewport_size({"width": 1440, "height": 920})
                click("new", "mechanical", ".pool ")
                page.locator('[name="name"]').fill("结构二组")
                submit()
                assert page.get_by_text("结构二组", exact=True).count()
                click("pause", "mechanical-2")
                page.locator('[data-v="mechanical-2"][title="恢复"]').wait_for()
                click("pause", "mechanical-2")
            click("mode", "eda", "nav ")
            capture("eda")
            click("mode", "work", "nav ")
            click("tab", "issues")
            capture("issues")
            click("task", prefix="#tableWrap ")
            page.locator("#modal pre").first.wait_for()
            capture("report")
            click("close")
            click("tab", "tasks")
            for name, w, h in [("small", 1080, 720), ("phone", 390, 844)]:
                page.set_viewport_size({"width": w, "height": h})
                capture(name)
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                )
            if not inspect_only:
                click("projects")
                page.locator('[name="id"]').fill("lab-test")
                submit()
                capture("new")
                click("demo", "pair")
                page.locator("#legend span").wait_for()
                click("task", "3", "#tableWrap ")
                click("accept", "3")
                page.get_by_text("已接收", exact=True).wait_for()
                click("task", "2", "#tableWrap ")
                click("return", "2")
                page.locator('[name="reason"]').fill("复核板框")
                submit()
                click("run")
                page.locator("#legend span").wait_for()
                click("wish")
                page.locator("#wishText").fill("蓝牙传感器 PCB 布局，42×28 mm")
                click("suggest")
                page.locator('[name="rolelist"][value="rf"]:checked').wait_for()
                submit()
                page.set_viewport_size({"width": 1366, "height": 768})
                click("assign", prefix="#topline ")
                page.locator("#assignee").select_option("layout")
                page.locator("#action").select_option("place")
                submit()
                click("run")
                page.locator("body:not(.busy)").wait_for()
                assert len(server.bench.resolve("lab-test").status()["tasks"]) >= 7
            assert not errors, errors
            page.close()
        finally:
            server.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser")
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--inspect", type=Path, help="read an existing demo without changing its tasks"
    )
    args = parser.parse_args()
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.browser, headless=True)
        verify(
            browser,
            args.inspect or Path(tmp) / "Sensor-01",
            args.output,
            bool(args.inspect),
        )
        browser.close()
    print("Workbench UI verified")
