"""Named model profiles, stored per OS user. Projects may reference IDs, never supply endpoints."""

import json
import os
import re
import shutil
import threading
from pathlib import Path
from urllib.parse import urlsplit

from edgewright_mcp.config import atomic_write_json

from .catalog import clean, key

DEFAULTS = {
    "responses": ("https://api.openai.com/v1", "OPENAI_API_KEY"),
    "chat": ("https://api.openai.com/v1", "OPENAI_API_KEY"),
    "anthropic": ("https://api.anthropic.com/v1", "ANTHROPIC_API_KEY"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta", "GEMINI_API_KEY"),
}
RESERVED = {"host", "codex", "bound", "local", "human"}
_OFFICIAL = {
    "responses": ("responses", *DEFAULTS["responses"], "openai"),
    "chat": ("chat", *DEFAULTS["chat"], "openai"),
    "deepseek": ("chat", "https://api.deepseek.com", "DEEPSEEK_API_KEY", "deepseek"),
}
_FAMILIES = {(p, root): family for p, root, _, family in _OFFICIAL.values()}
_WRITE_LOCK = threading.Lock()
_CREDENTIAL = re.compile(
    r"(?:^|[._-])(?:sk[-_]|rk[-_]|gh[pousr]_|github_pat_|glpat-|xox[a-z]-|"
    r"akia|asia[0-9A-Z]{16}|aiza|eyJ|bearer|(?:api[-_]?)?key|token|secret|password)"
    r"|[a-z0-9]{24,}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",
    re.ASCII | re.IGNORECASE,
)


def path():
    override = os.environ.get("EDGEWRIGHT_MODELS_FILE")
    config = (
        Path(override).expanduser()
        if override
        else Path.home() / ".edgewright" / "models.json"
    )
    if not config.is_absolute():
        raise ValueError("EDGEWRIGHT_MODELS_FILE 需要绝对路径")
    return config


def validate(
    profile,
    provider,
    model,
    base_url=None,
    key_env=None,
    timeout=120,
    input_per_million=None,
    output_per_million=None,
    currency="USD",
):
    from .transport import validate_base_url
    from .usage import pricing

    if key(profile) in RESERVED:
        raise ValueError("host、codex、local、bound、human 为保留名称")
    if provider not in DEFAULTS:
        raise ValueError("未知 API 协议")
    default, env = DEFAULTS[provider]
    endpoint = validate_base_url(base_url or default).rstrip("/")
    if key_env is None:
        if endpoint != default:
            raise ValueError(
                "自定义地址需显式指定 --key-env，免密回环服务使用 --no-key"
            )
        key_env = env
    if key_env:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}", key_env):
            raise ValueError("--key-env 填写环境变量名，请勿传入密钥")
    elif urlsplit(endpoint).hostname not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("--no-key 仅用于本机回环服务")
    if type(timeout) is not int or not 1 <= timeout <= 600:
        raise ValueError("超时须为 1 至 600 秒")
    model = clean(model)
    if any(ord(c) < 32 for c in model):
        raise ValueError("模型名称含控制字符")
    return {
        "provider": provider,
        "model": model,
        "base_url": endpoint,
        "key_env": key_env,
        "timeout": timeout,
        **pricing(input_per_million, output_per_million, currency),
    }


def profiles():
    config = path()
    if not config.exists():
        return {}
    try:
        data = json.loads(config.read_text("utf-8-sig"))
        if not isinstance(data, dict):
            raise TypeError
        return {name: validate(name, **item) for name, item in data.items()}
    except (ValueError, TypeError, AttributeError, KeyError) as exc:
        raise ValueError("模型配置格式无效，请检查 " + str(config)) from exc


def add(
    profile,
    provider,
    model,
    *,
    base_url=None,
    key_env=None,
    timeout=120,
    replace=False,
    input_per_million=None,
    output_per_million=None,
    currency="USD",
):
    row = validate(
        profile,
        provider,
        model,
        base_url,
        key_env,
        timeout,
        input_per_million,
        output_per_million,
        currency,
    )
    with _WRITE_LOCK:
        items = profiles()
        if profile in items and not replace:
            raise ValueError("配置名已存在，修改请显式使用 --replace")
        items[profile] = row
        atomic_write_json(path(), items)
    return {"id": profile, **row, "file": str(path())}


def add_official(kind, profile, model):
    """Create a profile from a fixed local preset. No credentials or connection test."""
    if not isinstance(kind, str) or kind not in _OFFICIAL:
        raise ValueError("请选择支持的官方 API 配置")
    for value in (profile, model):
        if (
            not isinstance(value, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", value)
            or ".." in value
            or _CREDENTIAL.search(value)
        ):
            raise ValueError(
                "仅填写配置别名和公开模型 ID，请勿粘贴密钥、地址或环境变量"
            )
    provider, root, env, _ = _OFFICIAL[kind]
    add(profile, provider, model, base_url=root, key_env=env)
    return {"id": profile}


def remove(profile):
    with _WRITE_LOCK:
        items = profiles()
        if profile not in items:
            raise ValueError("找不到可移除的 API 配置")
        del items[profile]
        atomic_write_json(path(), items)
    return {"removed": profile}


def ensure(profile):
    if profile not in ("host", "codex") and profile not in profiles():
        raise ValueError("未知模型配置。请先用 models add 添加，或使用 host、codex")
    return profile


def available(
    *, enable_models=False, enable_codex=False, details=False, builtin_only=False
):
    exe = shutil.which("codex")
    codex = bool(exe and Path(exe).suffix.lower() not in (".cmd", ".bat"))
    result = [
        {
            "id": "host",
            "provider": "host",
            "model": "MCP",
            "ready": True,
            "enabled": True,
            "reason": "",
        },
        {
            "id": "codex",
            "provider": "codex",
            "model": "Codex CLI",
            "ready": codex,
            "enabled": enable_models or enable_codex,
            "reason": "" if codex else "未检测到原生 Codex CLI",
        },
    ]
    if builtin_only:
        return result
    for name, cfg in profiles().items():
        env = cfg["key_env"]
        ready = not env or bool(os.environ.get(env, "").strip())
        row = {
            "id": name,
            "provider": cfg["provider"],
            "family": _FAMILIES.get((cfg["provider"], cfg["base_url"]), "other"),
            "model": cfg["model"],
            "ready": ready,
            "enabled": enable_models,
            "reason": "" if ready else "缺少环境变量 " + env,
        }
        if details:
            row.update(cfg)
        result.append(row)
    return result


def resolve(profile):
    if profile == "codex":
        return {"id": "codex", "provider": "codex", "model": "Codex CLI"}
    cfg = profiles().get(profile)
    if not cfg:
        raise ValueError("模型配置不存在，请重新绑定工程师")
    return dict(id=profile, **cfg)


def infer(cfg, prompt):
    """Resolve the credential at the last possible moment. Never pass it through a work packet."""
    from .transport import generate

    env = cfg["key_env"]
    secret = os.environ.get(env, "").strip() if env else ""
    if env and not secret:
        raise ValueError(f"未设置 {env}，未发送请求")
    answer = generate(
        cfg["provider"],
        cfg["base_url"],
        cfg["model"],
        prompt,
        api_key=secret,
        timeout=cfg["timeout"],
    )
    if secret and secret in answer:
        raise RuntimeError("回复中含有凭据，已丢弃本次回复")
    return answer


def test_connection(profile):
    if profile in ("host", "codex"):
        raise ValueError(
            "models test 用于 API 配置。桌面连接请用 python -m edgewright.desktop --help"
        )
    cfg = resolve(profile)
    answer = infer(cfg, "Connectivity check. Reply with only OK.")
    if not answer.strip():
        raise ValueError("服务未返回文本")
    return {"id": profile, "model": cfg["model"], "received_text": True}
