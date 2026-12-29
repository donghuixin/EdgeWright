"""Headless integration checks for collaboration on isolated, offline sample projects."""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edgewright.company import Company
from edgewright.planning import demo
from edgewright.runner import watch
from edgewright.web import make_server


def verify(browser, server, snapshot=None):
    company = server.bench.main
    page = browser.new_page(
        viewport={"width": 1440, "height": 720},
        reduced_motion="reduce",
        locale="zh-CN",
        device_scale_factor=1.25,
    )
    page.set_default_timeout(7000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("dialog", lambda alert: alert.accept())
    page.on(
        "response", lambda r: errors.append(str(r.status)) if r.status >= 400 else None
    )
    page.goto(f"http://127.0.0.1:{server.server_port}/#{server.bench.token}")
    hub = page.locator("#ew-hub")

    def open_hub():
        page.locator('#topline [data-op="collab"]').click()
        expect(hub).to_be_visible()
        expect(hub.locator(".ch-tabs button")).to_have_count(5)

    def field(name):
        return hub.locator("#ch-" + name)

    def click(action, index=None):
        old = field("error").element_handle()
        selector = f'[data-ch="{action}"]'
        if index is not None:
            selector += f'[data-id="{index}"]'
        hub.locator(selector).click()
        try:
            old.wait_for_element_state("hidden")
        except PlaywrightTimeoutError as exc:
            raise AssertionError((action, field("error").text_content())) from exc

    def select(name, key):
        old = field("error").element_handle()
        field(name).select_option(str(key))
        old.wait_for_element_state("hidden")
        expect(field(name)).to_have_value(str(key))

    def tab(number):
        click("tab", number)
        expect(hub.locator(".ch-tabs .primary")).to_have_attribute(
            "data-id", str(number)
        )

    def narrow():
        for box in ["#ew-hub", "#ew-hub .ch-grid", "#ew-hub .ch-box"]:
            assert page.locator(box).evaluate_all(
                "els=>els.length>0 && els.every(el=>el.scrollWidth<=el.clientWidth+1)"
            ), box

    open_hub()
    intro = "传感器主板 R2 · 保持 42 × 28 mm 板框，先复核 J1 的开孔和右边界。"
    for body in [intro, "布局交接时附上连接器的坐标与角度，确认后再走线。"]:
        field("body").fill(body)
        click("post")
        expect(field("log")).to_contain_text(body)
    private = "请根据 J1 的最新位置检查插接行程。"
    select("room", "mechanical")
    field("body").fill(private)
    click("send")
    expect(field("log")).to_contain_text(private)
    task = company.status()["tasks"][-1]
    assert task["action"] == "consult" and task["agent"] == "mechanical"
    select("room", "team")
    expect(field("log")).not_to_contain_text(private)
    tab(1)
    select("job", task["id"])
    question = "连接器以板边还是安装孔为基准？需要保留多少插拔空间？"
    field("body").fill(question)
    click("ask")
    tab(0)
    expect(hub).to_contain_text(question)
    expect(hub).to_contain_text("等待协商 · 1")
    if snapshot:
        page.mouse.move(0, 0)
        hub.screenshot(path=str(snapshot))
    hub.locator('[id^="ch-reply"]').fill("以两个安装孔中心为基准，插拔空间预留 8 mm。")
    click("reply")
    expect(hub).to_contain_text("没有等待答复的问题")
    select("room", "mechanical")
    expect(field("log")).to_contain_text("预留 8 mm")
    tab(1)
    click("takeover")
    field("body").fill("已收到安装孔基准，待比对三维配合件。")
    click("human")
    assert company.show(task["id"])["task"]["state"] == "done"
    select("job", 2)
    for reviewer in ("review", "architect"):
        hub.locator(f'[name=vote][value="{reviewer}"]').check()
    click("panel")
    expect(hub.locator(".ch-item").filter(has_text="待提交明确意见")).to_have_count(2)
    panel = company.status()["tasks"][-2:]
    assert {t["agent"] for t in panel} == {"review", "architect"}
    for t in panel:
        select("job", t["id"])
        click("takeover")
        field("body").fill(
            json.dumps(
                {"advice": "同意本次示例布局交接，保留试装要求。", "vote": "approve"},
                ensure_ascii=False,
            )
        )
        click("human")
    select("job", 2)
    expect(hub.locator(".ch-item").filter(has_text="赞同")).to_have_count(2)
    assert company.show(2)["task"]["decision"] != "accepted"

    tab(2)
    field("source").select_option("board")
    field("baseline").select_option("1")
    field("body").fill("以安装孔中心定义 PCB 基准，改版后重新核实孔距。")
    click("remember")
    field("kind").select_option("lesson")
    field("body").fill("定位销公差需要另附图纸。")
    click("remember")
    expect(hub.locator(".ch-item")).to_have_count(2)
    field("search").fill("孔距")
    click("search")
    expect(hub.locator(".ch-item")).to_have_count(1)
    expect(hub).to_contain_text("PCB 基准")

    tab(3)
    field("body").fill("复查试装结果")
    field("period").fill("300")
    click("alarm")
    expect(hub).to_contain_text("每 300 秒")
    click("cancel_alarm")
    expect(hub).to_contain_text("暂无定时任务")
    field("alarmagent").select_option("architect")
    field("body").fill("核实首板交接资料")
    field("delay").fill("0")
    click("alarm")
    before = len(company.status()["tasks"])
    for _ in range(2):
        watch(company, once=True)
    click("refresh")
    expect(hub).to_contain_text("上次心跳")
    expect(hub).to_contain_text("暂无定时任务")
    tasks = company.status()["tasks"]
    assert len(tasks) == before + 1 and tasks[-1]["agent"] == "architect"
    assert tasks[-1]["title"] == "核实首板交接资料" and tasks[-1]["state"] == "queued"

    tab(4)
    field("scope").select_option("agent")
    field("target").select_option("architect")
    field("calls").fill("3")
    field("tokens").fill("12000")
    click("limit")
    expect(hub).to_contain_text("次数 3 · Token 12000")
    click("clear")
    expect(hub).to_contain_text("未设置项目额度")
    hub.locator('[data-ch="close"]').click()
    expect(hub).to_be_hidden()
    page.set_viewport_size({"width": 375, "height": 812})
    open_hub()
    expect(field("log")).to_contain_text(intro)
    narrow()
    hub.locator("summary").filter(has_text="邀请工程师讨论").click()
    field("body").fill("U3 应放在哪里，才能降低主控发热对测温的干扰？")
    for member in ("mechanical", "layout"):
        hub.locator(f'[name=vote][value="{member}"]').check()
    narrow()
    click("discuss")
    expect(field("log")).to_contain_text("U3 应放在哪里")
    first, following = company.status()["tasks"][-2:]
    assert {first["agent"], following["agent"]} == {"layout", "mechanical"}
    assert following["deps"] == [first["id"]]
    for n in range(1, 5):
        tab(n)
        narrow()
    field("calls").fill("2")
    click("limit")
    expect(hub).to_contain_text("次数 2")
    narrow()
    click("clear")
    hub.locator('[data-ch="close"]').click()
    expect(hub).to_be_hidden()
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
        make_server(Company(Path(tmp) / "Sensor-R2")) as server,
    ):
        company = server.bench.main
        demo(company, "pair")
        company.new("architect")
        company.new("review")
        company.run()
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            browser = pw.chromium.launch(executable_path=args.browser, headless=True)
            verify(browser, server, args.snapshot)
            browser.close()
        finally:
            server.shutdown()
    print(
        "Verified 5 collaboration tabs, chats, reviews, memory, alarms and limits at 1440 and 375 px"
    )


if __name__ == "__main__":
    main()
