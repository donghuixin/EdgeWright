"""Headless smoke test for the architecture preview and explicit project staffing."""

import argparse
import os
import sys
import tempfile
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edgewright.company import Company
from edgewright.web import make_server


def verify(browser, server, snapshot=None):
    page = browser.new_page(
        viewport={"width": 1440, "height": 920}, reduced_motion="reduce"
    )
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(6500)
    company = server.bench.main
    page.goto(f"http://127.0.0.1:{server.server_port}/#{server.bench.token}")
    modal = page.locator("#modal")
    apply = page.locator("#archApply")
    preview = page.locator("#archPreview")
    merged = modal.locator('[data-member="pcb-design"]')
    routing = modal.locator('[data-member="routing"]')
    busy = page.locator("body:not(.busy)")

    def click(q):
        page.locator(q).first.click()

    def choose(q):
        with page.expect_response(
            lambda r: (
                r.url.endswith("/api")
                and r.request.post_data_json["action"] == "architect"
            )
        ):
            click(q)
        expect(preview).to_be_enabled()

    click('#topline [data-op="architect"]')
    expect(apply).to_be_disabled()
    choose('[data-example="0"]')
    expect(merged).to_contain_text("PCB 布局布线")
    expect(page.locator("[data-duty=architect], [data-duty=review]")).to_have_count(0)
    if snapshot:
        page.mouse.move(0, 0)
        modal.screenshot(path=str(snapshot))
    expect(modal.locator(".arch-group .ew-person svg")).to_have_count(11)
    expect(modal.locator('.arch-group[data-member="mechanical"]')).to_have_attribute(
        "draggable", "true"
    )
    expect(modal.locator('.arch-group[data-member="review"]')).to_have_attribute(
        "draggable", "false"
    )
    source = modal.locator('[data-member="rf"]')
    target = modal.locator('[data-member="schematic"]')
    source.drag_to(target)
    expect(modal.locator(".arch-group")).to_have_count(10)
    click('[data-act="undo"]')
    expect(modal.locator(".arch-group")).to_have_count(11)
    click('[data-act="redo"]')
    expect(modal.locator(".arch-group")).to_have_count(10)
    click('[data-act="undo"]')
    expect(source).to_be_visible()
    merged.click()
    expect(modal.locator("#archDetail")).to_contain_text("PCB 布局布线")
    click('[data-solo="routing"]')
    expect(routing).to_be_visible()
    click('[data-act="undo"]')
    expect(merged).to_be_visible()
    click('[data-pane="jobs"]')
    click('.ap-deps [data-job="0"]')
    expect(modal.locator("#ap-job-0")).to_be_focused()
    click("#ap-job-0 [data-worker]")
    expect(modal.locator("#archDetail")).to_contain_text("总架构师")
    page.keyboard.press("Escape")
    expect(modal).to_be_visible()
    expect(modal.locator("#archDetail")).to_be_hidden()
    choose('[data-pcb="split"]')
    expect(routing).to_be_visible()
    choose('[data-example="1"]')
    choose('[data-pcb="auto"]')
    expect(routing).to_be_visible()
    expect(page.locator("#archRationale")).to_contain_text("复杂")
    choose('[data-pcb="merge"]')
    expect(merged).to_be_visible()
    choose('[data-example="0"]')
    choose('[data-pcb="auto"]')
    # Test an arbitrary additional manual split and recombination, not only the PCB pair.
    click('[data-member]:has-text("元器件选型")')
    modal.locator('[data-duty="library"]').select_option("solo")
    expect(modal.locator('[data-member="library"]')).to_have_count(1)
    click('[data-member="library"]')
    select = modal.locator('[data-duty="library"]')
    target = (
        select.locator("option").filter(has_text="物料").first.get_attribute("value")
    )
    select.select_option(target)
    expect(modal.locator('[data-member="library"]')).to_have_count(0)
    assert not company.status()["tasks"] and not company.status()["agents"]
    click('[data-pane="gaps"]')
    expect(modal.locator(".arch-list")).to_contain_text("selection")
    click('[data-pane="jobs"]')
    expect(modal.locator(".arch-job").first).to_contain_text("总架构师")
    page.locator("#archText").press("End")
    page.locator("#archText").press("Space")
    expect(apply).to_be_disabled()
    choose("#archPreview")
    apply.click()
    expect(modal).to_be_hidden()
    busy.wait_for()
    expect(page.locator("#flow .node").first).to_be_visible()
    state = company.status()
    assert {"place", "route"} <= set(state["roles"]["pcb-design"]["tools"])
    assert all(t["state"] == "queued" for t in state["tasks"])
    click('nav [data-op="mode"][data-v="team"]')
    expect(page.locator(".member .arch-duties").first).to_be_visible()
    choose('#other [data-op="architect"]')
    expect(apply).to_be_disabled()
    choose('[data-pcb="split"]')
    apply.click()
    expect(modal).to_be_hidden()
    busy.wait_for()
    updated = company.status()
    assert sum(t["state"] == "superseded" for t in updated["tasks"]) == len(
        state["tasks"]
    )
    assert page.locator("#flow .node").count() == len(updated["rd_plan"]["tasks"])
    click('#tableWrap [data-op="task"][data-v="1"]')
    expect(modal).to_contain_text("已换版")
    expect(modal.locator('[data-op="return"]')).to_have_count(0)
    click('#modal [data-op="close"]')
    click('#tree [data-op="inputs"]')
    click('#modal [data-v="selection"]')
    expect(modal.locator('[name="source"]')).to_have_value("selection")
    page.locator("#jsonFile").set_input_files(str(ROOT / "example/selection.json"))
    expect(page.locator("#jsonText")).not_to_have_value("{}")
    click('#modal [type="submit"]')
    expect(modal).to_be_hidden()
    click("#colorMode")
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    click('#topline [data-op="architect"]')
    choose('[data-example="1"]')
    for width, height in [(1100, 780), (850, 520), (740, 360), (375, 812)]:
        page.set_viewport_size({"width": width, "height": height})
        for q in [
            "#modal",
            ".dialogbody",
            "#archResult",
            ".arch-list",
            ".arch-setup",
            ".ap-lanes",
        ]:
            assert page.locator(q).evaluate("e=>e.scrollWidth<=e.clientWidth+1"), (
                q,
                width,
            )
        routing.click()
        expect(page.locator("#archDetail")).to_contain_text("PCB 布线")
        expect(page.locator('[data-act="back"]')).to_be_in_viewport()
        page.locator('[data-act="back"]').click()
        expect(routing).to_be_in_viewport()
    click('#modal [data-op="close"]')
    click("#colorMode")
    page.set_viewport_size({"width": 375, "height": 812})
    click('#topline [data-op="architect"]')
    choose('[data-example="0"]')
    merged.click()
    click('[data-solo="routing"]')
    expect(routing).to_be_in_viewport()
    click('[data-act="undo"]')
    expect(merged).to_be_visible()
    choose('[data-example="2"]')
    expect(modal.locator(".arch-group")).to_have_count(3)
    expect(modal.locator(".arch-result")).to_contain_text("元器件")
    for q in ["#modal", ".dialogbody", "#archResult"]:
        assert page.locator(q).evaluate("x=>x.scrollWidth <= x.clientWidth + 1"), q
    apply.click()
    expect(modal).to_be_hidden()
    ids = company.status()["rd_plan"]["tasks"]
    tasks = [t for t in company.status()["tasks"] if t["id"] in ids]
    assert [t["action"] for t in tasks] == ["charter", "select_parts", "audit"]
    assert not errors, errors
    page.close()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--browser")
    p.add_argument("--snapshot", type=Path)
    args = p.parse_args()
    with (
        tempfile.TemporaryDirectory() as tmp,
        patch.dict(
            os.environ, EDGEWRIGHT_MODELS_FILE=str(Path(tmp).resolve() / "models.json")
        ),
        sync_playwright() as pw,
        make_server(Company(Path(tmp) / "Sensor-01")) as server,
    ):
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            browser = pw.chromium.launch(executable_path=args.browser, headless=True)
            verify(browser, server, args.snapshot)
            browser.close()
        finally:
            server.shutdown()
    print("Architect workbench, reassignment, exclusions and selection verified")


if __name__ == "__main__":
    main()
