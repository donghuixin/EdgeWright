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
        viewport={"width": 1440, "height": 846},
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
        old = field("view").element_handle()
        selector = f'[data-ch="{action}"]'
        if index is not None:
            selector += f'[data-id="{index}"]'
        hub.locator(selector + ":visible").click()
        try:
            old.wait_for_element_state("hidden")
        except PlaywrightTimeoutError as exc:
            raise AssertionError((action, field("error").text_content())) from exc

    def select(name, key):
        if name == "room" and field(name).is_hidden():
            click("room", key)
            expect(field(name)).to_have_value(str(key))
            return
        old = field("view").element_handle()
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
    narrow()
    expect(hub).to_have_accessible_name("协作中心")
    active_tab = hub.locator('[role="tab"][aria-selected=true]')
    active_tab.press("ArrowRight")
    expect(active_tab).to_have_attribute("data-id", "1")
    active_tab.press("Home")
    expect(active_tab).to_have_attribute("data-id", "0")
    expect(active_tab).to_be_focused()
    field("find").fill("layout")
    expect(hub.locator(".ch-list button:visible")).to_have_count(1)
    field("find").clear()
    expect(hub.locator(".ch-list .ch-avatar svg")).to_have_count(4)
    field("body").fill(intro)
    click("post")
    expect(field("log")).to_contain_text(intro)
    hub.locator('[data-ch="invite"]').click()
    field("body").fill("首轮试装之前，结构和布局各要确认哪些尺寸？")
    for member in ("mechanical", "layout"):
        hub.locator(f'[name=vote][value="{member}"]').check()
    click("discuss")
    discussion = company.status()["tasks"][-2:]
    answers = {
        "mechanical": "我先核对 J1 插座的出板长度和外壳开窗，再复核两个安装孔的间距。",
        "layout": "我会先锁定安装孔和 J1，再检查 U3 与板边的距离。确认禁布区后再走线。",
    }
    for t in discussion:
        ticket = company.claim("host", t["id"])
        company.complete(ticket["run"], ticket["token"], answers[t["agent"]])
    click("refresh")
    expect(field("log")).to_contain_text(answers["layout"])
    body = "好，布局交接时附上连接器的坐标和角度。"
    field("body").fill(body)
    field("body").press("Control+Enter")
    expect(field("log")).to_contain_text(body)
    private = "请根据 J1 的最新位置检查插接行程。"
    field("body").fill("未发送的群组草稿")
    select("room", "mechanical")
    expect(field("body")).to_have_value("")
    hub.locator('[data-ch="space"]').click()
    expect(field("error")).to_contain_text("导出目录")
    assert (company.root / "people" / "mechanical" / "session.json").is_file()
    field("body").fill(private)
    click("send")
    expect(field("log")).to_contain_text(private)
    task = company.status()["tasks"][-1]
    assert task["action"] == "consult" and task["agent"] == "mechanical"
    select("room", "team")
    expect(field("log")).not_to_contain_text(private)
    expect(field("body")).to_have_value("未发送的群组草稿")
    field("body").clear()
    tab(1)
    select("job", task["id"])
    question = "连接器以板边还是安装孔为基准？需要保留多少插拔空间？"
    field("body").fill(question)
    click("ask")
    tab(0)
    expect(hub).to_contain_text(question)
    expect(hub.locator(".ch-question")).to_have_count(1)
    expect(hub.locator(".ch-inbox .ch-badge")).to_have_text("1")
    if snapshot:
        page.mouse.move(0, 0)
        hub.screenshot(path=str(snapshot))
    page.set_viewport_size({"width": 760, "height": 640})
    narrow()
    hub.locator('[data-ch="inbox"]').click()
    expect(hub.locator(".ch-question")).to_be_visible()
    page.keyboard.press("Escape")
    expect(hub.locator(".ch-question")).to_be_hidden()
    expect(hub).to_be_visible()
    page.set_viewport_size({"width": 1440, "height": 720})
    hub.locator('[id^="ch-reply"]').fill("以两个安装孔中心为基准，插拔空间预留 8 mm。")
    click("reply")
    expect(hub).to_contain_text("没有等待答复的问题")
    select("room", "mechanical")
    expect(field("log")).to_contain_text("预留 8 mm")
    tab(1)
    narrow()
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
    narrow()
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
    narrow()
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
    narrow()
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
    select("room", "mechanical")
    expect(field("log")).to_contain_text(private)
    select("room", "team")
    hub.locator('[data-ch="invite"]').click()
    field("body").fill("U3 应放在哪里，才能降低主控发热对测温的干扰？")
    for member in ("mechanical", "layout"):
        hub.locator(f'[name=vote][value="{member}"]').check()
    narrow()
    click("discuss")
    expect(field("log")).to_contain_text("U3 应放在哪里")
    first, following = company.status()["tasks"][-2:]
    assert {first["agent"], following["agent"]} == {"layout", "mechanical"}
    assert following["deps"] == [first["id"]]
    click("task", first["id"])
    expect(field("job")).to_have_value(str(first["id"]))
    field("body").fill("试装样板的温度上限以哪版需求为准？")
    click("ask")
    tab(0)
    hub.locator('[data-ch="inbox"]').click()
    narrow()
    expect(hub.locator(".ch-question")).to_be_visible()
    hub.locator('[id^="ch-reply"]').fill("以 R2 的温度范围为准。")
    click("reply")
    expect(hub.locator(".ch-inbox-btn")).to_contain_text("待答 0")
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
