"""Optional Playwright smoke test using an isolated project and a loopback chat server."""

import argparse
import json
import os
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from edgewright import models
from edgewright.company import Company
from edgewright.planning import samples
from edgewright.web import make_server


class FakeChat(BaseHTTPRequestHandler):
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.calls.append(
            (self.path, self.headers.get("Authorization"), request)
        )
        message = {"role": "assistant", "content": "建议先核对板框与安装孔位置。"}
        reply = json.dumps(
            {"choices": [{"message": message, "finish_reason": "stop"}]}
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(reply)))
        self.end_headers()
        self.wfile.write(reply)


def verify(browser, server, chat, output):
    page = browser.new_page(
        viewport={"width": 1366, "height": 820}, reduced_motion="reduce"
    )
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(6500)
    url = f"http://127.0.0.1:{server.server_port}/#{server.bench.token}"
    modal = page.locator("#modal")
    submit = modal.locator("[type=submit]")
    profile = modal.locator("#modelProfile")
    invoke = modal.locator('[data-op="model"]')
    binding = page.locator('.model-binding[data-v="layout"]')

    def click(selector):
        page.locator(selector).first.click()

    def capture(name):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if output:
            page.screenshot(path=str(output / (name + ".png")))

    server.bench.main.put("board", samples()["board"])
    server.bench.enable_codex = True
    page.goto(url + "/models")
    expect(modal).to_be_visible()
    expect(modal.locator("[data-access]")).to_have_count(4)
    expect(modal.locator("#cliSetup")).to_be_visible()
    click('[data-access="host"]')
    expect(modal.locator("#mcpSetup")).to_contain_text("尚未接入 Antigravity CLI")
    click('#modal [data-op="close"]')
    for width in (320, 375, 768, 1366):
        page.set_viewport_size({"width": width, "height": 820})
        entry = page.locator('#nav [data-op="models"]')
        expect(entry).to_be_in_viewport(ratio=1)
        entry.click()
        click('[data-access="deepseek"]')
        expect(modal.locator("#apiKind")).to_have_value("deepseek")
        assert modal.locator(".dialogbody").evaluate(
            "e => e.scrollWidth <= e.clientWidth"
        )
        click('#modal [data-op="close"]')
    click('nav [data-op="mode"][data-v="team"]')
    click('#other [data-op="models"]')
    click('[data-access="openai"]')
    expect(modal).to_contain_text("edgewright.desktop codex")
    expect(modal).to_contain_text("edgewright.desktop antigravity")
    expect(modal).to_contain_text("edgewright models add")
    expect(modal.locator(".model-row").filter(has_text="my-model")).to_contain_text(
        "未授权"
    )
    capture("guide")
    kind = modal.locator("#apiKind")
    mid = modal.locator("#apiId")
    output_cmd = modal.locator("#apiCommand")
    copy = modal.locator("#copyCommand")
    expect(copy).to_be_disabled()
    create = modal.locator("#saveOfficial")
    mid.fill("sk-demo-123456")
    expect(create).to_be_disabled()
    expect(copy).to_be_disabled()
    mid.fill("demo-openai")
    create.click()
    expect(modal.locator("#accessResult")).to_contain_text("已保存 my-openai")
    assert models.profiles()["my-openai"]["provider"] == "responses"
    click('[data-access="deepseek"]')
    expect(output_cmd).to_contain_text(
        '--base-url "https://api.deepseek.com" --key-env DEEPSEEK_API_KEY'
    )
    expect(create).to_be_enabled()
    create.click()
    expect(modal.locator("#accessResult")).to_contain_text("已保存 deepseek")
    assert models.profiles()["deepseek"]["model"] == "deepseek-flash"
    assert not chat.calls
    kind.select_option("gemini")
    expect(create).to_be_hidden()
    mid.fill("gemini-demo")
    expect(output_cmd).to_contain_text(
        "--provider gemini --model gemini-demo --key-env GEMINI_API_KEY"
    )
    expect(copy).to_be_enabled()
    mid.fill("demo & echo bad")
    expect(copy).to_be_disabled()
    kind.select_option("gateway")
    mid.fill("qwen/model")
    modal.locator("#apiBase").fill("https://example.org/v1")
    expect(output_cmd).to_contain_text("EW_GATEWAY_KEY")
    expect(copy).to_be_enabled()
    kind.select_option("loopback")
    mid.fill("local-model:7b")
    expect(output_cmd).to_contain_text("--no-key")
    expect(copy).to_be_enabled()
    capture("local-setup")
    modal.locator("#apiBase").fill("https://example.org/v1")
    expect(copy).to_be_disabled()
    click('#modal [data-op="close"]')
    click('.pool [data-op="new"][data-v="layout"]')
    for role, spec in server.bench.main.status()["roles"].items():
        modal.locator("#role").select_option(role)
        shown = modal.locator("#spec [data-solver]").evaluate_all(
            "els => els.map(e => e.dataset.solver)"
        )
        assert shown == [tool for tool in spec["tools"] if tool != "consult"], role
    modal.locator("#role").select_option("layout")
    expect(profile).to_have_value("host")
    profile.select_option("lab")
    modal.locator('[name="name"]').fill("布局工程师")
    capture("new-engineer")
    submit.click()
    expect(modal).to_be_hidden()
    expect(binding).to_contain_text("my-model")
    capture("team")
    click('#nav [data-op="models"]')
    click('[data-access="deepseek"]')
    expect(modal.locator("#accessProfile")).to_have_value("deepseek")
    click("#accessBind")
    expect(binding).to_contain_text("deepseek")
    expect(modal.locator("#accessBind")).to_be_disabled()
    modal.locator("#accessProfile").select_option("lab")
    click("#accessBind")
    expect(binding).to_contain_text("my-model")
    click('#modal [data-op="close"]')
    assert not chat.calls
    click('.memberbar [data-op="profile"]')
    click('#modal [data-solver="place"] summary')
    expect(modal.locator('[data-solver="place"] dd')).to_have_count(3)
    capture("role")
    click('#modal [data-op="close"]')
    click('.memberbar [data-op="assign"]')
    modal.locator("#action").select_option("fit")
    expect(modal.locator("#directAfter")).to_contain_text("请先派发")
    expect(submit).to_be_disabled()
    modal.locator("#action").select_option("corridor")
    expect(modal.locator('[data-solver="corridor"]')).to_be_visible()
    expect(submit).to_be_enabled()
    modal.locator("#action").select_option("consult")
    expect(modal.locator("[data-solver]")).to_have_count(0)
    expect(modal.locator("#assignmentProfile")).to_contain_text("未授权")
    modal.locator("#taskTitle").fill("请复核电路板布局")
    submit.click()
    expect(modal).to_be_hidden()
    click('#tableWrap [data-op="task"]')
    expect(modal).to_contain_text("--enable-models")
    expect(invoke).to_have_count(0)
    assert not chat.calls
    click('#modal [data-op="close"]')
    click('nav [data-op="mode"][data-v="team"]')
    binding.click()
    profile.select_option("host")
    submit.click()
    expect(modal).to_be_hidden()
    expect(binding).to_contain_text("MCP")

    server.bench.enable_models = True
    page.reload()
    click('nav [data-op="mode"][data-v="work"]')
    click('[data-op="tab"][data-v="tasks"]')
    click('#tableWrap [data-op="task"]')
    expect(modal).to_contain_text("MCP")
    expect(invoke).to_have_count(0)
    click('#modal [data-op="taskBinding"]')
    profile.select_option("lab")
    submit.click()
    expect(invoke).to_be_visible()
    capture("ready")
    invoke.click()
    expect(modal).to_contain_text("my-model")
    expect(submit).to_have_text("调用一次")
    page.set_viewport_size({"width": 390, "height": 844})
    capture("confirm-mobile")
    assert not chat.calls
    submit.click()
    expect(modal.locator("pre")).to_contain_text("安装孔")
    expect(invoke).to_have_count(0)
    capture("review-mobile")
    assert server.bench.main.status()["tasks"][0]["verdict"] == "review"
    click('#modal [data-op="close"]')
    page.set_viewport_size({"width": 1366, "height": 820})
    click('#topline [data-op="assign"]')
    modal.locator("#action").select_option("place")
    expect(modal.locator('[data-solver="place"]')).to_be_visible()
    capture("local")
    submit.click()
    expect(modal).to_be_hidden()
    click('[data-op="run"]')
    page.locator("body:not(.busy)").wait_for()
    click('#tableWrap [data-op="task"][data-v="2"]')
    expect(modal.locator('[data-solver="place"]')).to_be_visible()
    expect(modal.locator(".ew-report svg").first).to_be_visible()
    expect(modal.locator(".ew-report table").first).to_contain_text("位号")
    expect(modal.locator("pre").first).to_be_visible()
    expect(invoke).to_have_count(0)
    capture("handoff")
    click('#modal [data-op="close"]')
    click('#topline [data-op="assign"]')
    modal.locator("#action").select_option("fit")
    expect(modal.locator("#directAfter")).to_have_value("2")
    expect(modal.locator('[name="after"][value="2"]')).to_have_count(0)
    capture("required")
    submit.click()
    expect(modal).to_be_hidden()
    assert server.bench.main.show(3)["task"]["deps"] == [2]
    assert len(chat.calls) == 1
    path, auth, request = chat.calls[0]
    assert path == "/v1/chat/completions" and not auth
    assert request["model"] == "my-model"
    assert "请复核电路板布局" in request["messages"][-1]["content"]
    Path(os.environ["EDGEWRIGHT_MODELS_FILE"]).write_text("{", encoding="utf8")
    page.reload()
    click('nav [data-op="mode"][data-v="team"]')
    click('[data-op="models"]')
    expect(modal.locator(".amber")).to_contain_text("edgewright models list")
    expect(modal).to_contain_text("MCP")
    assert not errors, errors
    page.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    with (
        tempfile.TemporaryDirectory() as tmp,
        patch.dict(
            os.environ, EDGEWRIGHT_MODELS_FILE=str(Path(tmp).resolve() / "models.json")
        ),
        sync_playwright() as pw,
        ThreadingHTTPServer(("127.0.0.1", 0), FakeChat) as chat,
        make_server(Company(Path(tmp) / "Model-test")) as server,
    ):
        chat.calls = []
        endpoint = f"http://127.0.0.1:{chat.server_port}/v1"
        models.add("lab", "chat", "my-model", base_url=endpoint, key_env="")
        for service in (server, chat):
            Thread(target=service.serve_forever, daemon=True).start()
        try:
            browser = pw.chromium.launch(executable_path=args.browser, headless=True)
            verify(browser, server, chat, args.output)
            browser.close()
        finally:
            server.shutdown()
            chat.shutdown()
    print("Workbench model UI verified")


if __name__ == "__main__":
    main()
