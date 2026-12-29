"""One non-streaming, text-only API turn. No credential storage, redirects or retries."""

import http.client
import ipaddress
import json
import math
import re
import ssl
import time
from email.utils import parsedate_to_datetime
from urllib.parse import quote, urlsplit

_MAX_RESPONSE = 4 * 1024 * 1024


class TemporaryError(RuntimeError):
    """One failed turn. Only the project scheduler can decide whether to try again."""

    def __init__(self, message, retry_after=60):
        super().__init__(message)
        self.retry_after = retry_after


def _retry_seconds(header):
    if not header:
        return 60
    try:
        seconds = (
            int(header)
            if header.isdecimal()
            else math.ceil(parsedate_to_datetime(header).timestamp() - time.time())
        )
        return max(1, seconds)
    except (ValueError, OverflowError, TypeError, OSError):
        return 60


def validate_base_url(base_url: str) -> str:
    """Accept HTTPS roots and loopback HTTP roots such as http://127.0.0.1:11434/v1."""
    if (
        not isinstance(base_url, str)
        or not base_url
        or re.search(r"[\x00-\x20\x7f\\?#]", base_url)
    ):
        raise ValueError("API 根地址不可包含空格、控制字符、反斜杠、查询参数或片段")
    try:
        url = urlsplit(base_url)
        host = url.hostname
        port = url.port
    except ValueError:
        raise ValueError("API 根地址格式错误") from None
    if (
        not host
        or url.scheme not in {"https", "http"}
        or port == 0
        or url.netloc.endswith(":")
    ):
        raise ValueError("请提供完整的 API 根地址和有效端口")
    if url.username is not None or "%" in url.netloc or not url.path.isascii():
        raise ValueError("主机不可包含凭据或转义字符，请对非 ASCII 路径进行 URL 编码")
    if url.scheme == "http" and host != "localhost":
        try:
            local = ipaddress.ip_address(host).is_loopback
        except ValueError:
            local = False
        if not local:
            raise ValueError("仅本机回环地址允许 HTTP，远程 API 必须使用 HTTPS")
    return base_url.rstrip("/")


def _request(provider, model, prompt, key):
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    messages = [{"role": "user", "content": prompt}]
    if provider in ("responses", "chat"):
        if key:
            headers["Authorization"] = "Bearer " + key
        if provider == "responses":
            return (
                "/responses",
                headers,
                {"model": model, "input": prompt, "store": False},
            )
        return "/chat/completions", headers, {"model": model, "messages": messages}
    if provider == "anthropic":
        headers["anthropic-version"] = "2023-06-01"
        if key:
            headers["x-api-key"] = key
        return (
            "/messages",
            headers,
            {"model": model, "messages": messages, "max_tokens": 4096},
        )
    if provider == "gemini":
        name = model.removeprefix("models/")
        if not name or "/" in name or name in (".", ".."):
            raise ValueError("请提供 Gemini 模型 ID，可带 models/ 前缀")
        if key:
            headers["x-goog-api-key"] = key
        path = "/models/" + quote(name, safe="") + ":generateContent"
        return (
            path,
            headers,
            {"contents": [{"role": "user", "parts": [{"text": prompt}]}]},
        )
    raise ValueError("模型协议仅支持 responses、chat、anthropic 或 gemini")


def _post(url, path, headers, payload, timeout):
    # http.client never follows redirects. HTTP status/reason and JSON messages can
    # echo request credentials. Only report numeric codes and our own diagnostics.
    cls = (
        http.client.HTTPSConnection
        if url.scheme == "https"
        else http.client.HTTPConnection
    )
    try:
        conn = cls(url.hostname, url.port, timeout=timeout)
        conn.set_debuglevel(0)
        try:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            conn.request("POST", url.path + path, body=body, headers=headers)
            with conn.getresponse() as response:
                code = response.status
                if not 200 <= code < 300:
                    hint = {
                        400: "请核对协议与模型参数",
                        401: "请检查密钥和鉴权方式",
                        403: "请核对模型权限",
                        404: "请核对 API 根地址、版本和模型 ID",
                        429: "请检查额度和速率限制",
                    }.get(
                        code,
                        "已拒绝重定向" if 300 <= code < 400 else "请检查模型服务状态",
                    )
                    failure = f"模型请求失败 HTTP {code}，{hint}"
                    if code in (408, 429, 500, 502, 503, 504, 529):
                        raise TemporaryError(
                            failure, _retry_seconds(response.getheader("Retry-After"))
                        )
                    raise RuntimeError(failure)
                raw = response.read(_MAX_RESPONSE + 1)
        finally:
            conn.close()
    except TimeoutError:
        raise TemporaryError("模型服务连接或读取超时，本次未自动重试") from None
    except ssl.SSLError:
        error = "模型服务 TLS 校验或连接失败，请检查证书和域名"
    except (OSError, http.client.HTTPException, ValueError, OverflowError):
        error = "无法连接模型服务或读取完整响应，请检查 API 地址和网络"
    else:
        if len(raw) > _MAX_RESPONSE:
            raise RuntimeError("模型响应超过 4 MiB，请缩小本次任务范围")
        try:
            return json.loads(raw.decode("utf-8-sig"))
        except (ValueError, RecursionError):
            error = "模型服务未返回可解析的 JSON，请核对 API 地址和协议"
    raise RuntimeError(error)


def _blocks(parts, kind):
    if not isinstance(parts, list):
        return ""
    return "".join(
        p["text"]
        for p in parts
        if isinstance(p, dict)
        and (not kind or p.get("type") == kind)
        and not p.get("thought")
        and isinstance(p.get("text"), str)
    )


def _extract(provider, result):
    if (
        not isinstance(result, dict)
        or result.get("error")
        or result.get("type") == "error"
    ):
        raise RuntimeError("模型服务返回业务错误，请检查协议、模型和权限")
    if provider == "responses":
        if result.get("status", "completed") != "completed":
            raise RuntimeError("Responses 未完成，不能作为完整交付")
        items = result.get("output", [])
        return "\n".join(
            _blocks(m.get("content"), "output_text")
            for m in items
            if m.get("type") == "message" and m.get("role", "assistant") == "assistant"
        ) or result.get("output_text")
    if provider == "chat":
        choice = result["choices"][0]
        message = choice["message"]
        if (
            choice.get("finish_reason") not in (None, "stop")
            or message.get("refusal")
            or message.get("tool_calls")
        ):
            raise RuntimeError(
                "Chat Completions 未返回完整文本，请检查输出限制或拒答状态"
            )
        content = message["content"]
        return content if isinstance(content, str) else _blocks(content, "text")
    if provider == "anthropic":
        if result.get("stop_reason") not in (None, "end_turn", "stop_sequence"):
            raise RuntimeError("Claude 未返回完整文本，请检查输出限制或拒答状态")
        return _blocks(result["content"], "text")
    candidate = result["candidates"][0]
    if candidate.get("finishReason") not in (None, "STOP"):
        raise RuntimeError("Gemini 未返回完整文本，请检查输出限制或拒答状态")
    return _blocks(candidate["content"]["parts"], None)


def generate(
    provider: str,
    base_url: str,
    model: str,
    prompt: str,
    *,
    api_key: str = "",
    timeout: int = 120,
) -> str:
    """Call one explicitly selected endpoint. The caller supplies a secret only in memory."""
    url = urlsplit(validate_base_url(base_url))
    if (
        not isinstance(model, str)
        or not model.strip()
        or not isinstance(prompt, str)
        or not prompt.strip()
    ):
        raise ValueError("模型 ID 和输入文本均不能为空")
    if not isinstance(api_key, str) or re.search(r"[^\x21-\x7e]", api_key):
        raise ValueError("API 密钥包含空白或无效字符，请检查环境变量")
    if type(timeout) not in (int, float) or timeout <= 0 or not math.isfinite(timeout):
        raise ValueError("模型超时秒数必须是正数")
    path, headers, payload = _request(provider, model.strip(), prompt, api_key)
    result = _post(url, path, headers, payload, timeout)
    from .usage import observe

    observe(provider, result)
    try:
        answer = _extract(provider, result)
    except (KeyError, AttributeError, TypeError, IndexError):
        answer = None
    if not isinstance(answer, str) or not answer.strip():
        raise RuntimeError("模型响应没有可用的文本，请检查模型协议或拒答状态")
    if api_key and api_key in answer:
        raise RuntimeError("模型回复包含凭据，已阻止写入工单")
    return answer.strip()
