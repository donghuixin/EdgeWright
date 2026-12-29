"""Check all demo work-order visual reports in a local, isolated Chromium page."""

import argparse
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
STUDIO = ROOT / "edgewright" / "studio"
sys.path.insert(0, str(ROOT))

from edgewright.company import Company
from edgewright.planning import demo


def reports():
    with tempfile.TemporaryDirectory() as tmp:
        company = Company(tmp)
        demo(company, "full")
        tasks = company.run()["tasks"]
        result = {task["action"]: company.show(task["id"])["evidence"]["result"]["data"] for task in tasks}
        assert len(result) == 24
        return result


def verify(page, items):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda req: errors.append(req.url))
    page.set_content('<dialog open class="wide"><div class="dialogbody"></div></dialog>')
    for name in ("studio.css", "report.css"):
        page.add_style_tag(path=STUDIO / name)
    page.add_script_tag(path=STUDIO / "report.js")
    panel = page.locator(".dialogbody")
    draw = "(el, [action, data]) => { el.innerHTML = window.ewReport(action, data); }"
    for width in (1280, 375):
        page.set_viewport_size({"width": width, "height": 800})
        for action, data in items.items():
            panel.evaluate(draw, [action, data])
            report = page.locator(".ew-report")
            assert report.count() == 1 and report.inner_text().strip(), action
            assert panel.evaluate("el => el.scrollWidth <= el.clientWidth + 1"), (action, width)
            if action in {"envelope", "place", "footprint", "filter", "transient", "route"}:
                assert report.locator("svg").is_visible(), action
            if action == "place":
                assert report.locator("rect.er-part").count() == len(data["placement_details"])
            if action == "budget":
                assert report.locator("tr.er-bad").count() == len(data["failed"])
    untrusted = '"><img src="evil" onerror="alert(1)"><script>throw 1</script>'
    panel.evaluate(draw, ["requirements", {"wish": untrusted, "questions": [untrusted] * 120}])
    assert untrusted in panel.inner_text()
    assert not panel.locator("img,script").count()
    panel.evaluate(
        draw,
        [
            "place",
            {
                "envelope": items["envelope"],
                "placement_details": [
                    {**items["place"]["placement_details"][0], "reference": untrusted, "rotation": untrusted}
                ]
                * 2000,
            },
        ],
    )
    assert not panel.locator("img,script,[onerror]").count()
    assert panel.locator("rect.er-part").count() == 160
    assert panel.locator("tbody tr").count() == 24
    panel.evaluate(draw, ["unknown", {}])
    assert panel.inner_html() == ""
    assert not errors, errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser")
    args = parser.parse_args()
    items = reports()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.browser, headless=True)
        verify(browser.new_page(), items)
        browser.close()
    print("Verified 24 engineering reports at 1280 and 375 px, markup escaping and display limits")


if __name__ == "__main__":
    main()
