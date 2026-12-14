"""
Context-window budgeting for the chat assistants.

Each game system sends a large system prompt (persona guide, rules reference, rulebook
excerpts, campaign notes) plus chat history. Local models served by Ollama / LM Studio
often run with a small context window (Ollama defaults to 4,096 tokens), and when a prompt
doesn't fit they silently drop the start of it -- which is the system prompt and the rules.

This module:
  * estimates the minimum / recommended context each system needs,
  * reads the context window the local model is actually running with,
  * rates each system against the user's compute mode (local / hybrid / cloud),
  * keeps a per-request notice so a chat reply can carry a warning.
"""
import json
import math
import threading
import time
import urllib.request
from typing import Any, Dict, List, Optional

import dcc_engine
import dnd5e_engine
import rules_rag
import sw5e_engine

# ~3.3 characters per token (measured on the DCC rules with Qwen: 3.34; D&D guide: 3.78),
# so we lean towards warning a little early rather than too late.
CHARS_PER_TOKEN = 3.3
REPLY_RESERVE = 1200          # max_tokens the app asks for on a chat reply
HISTORY_MIN = 800             # one short back-and-forth
HISTORY_FULL = 3500           # the 10 messages of history the chat sends
CAMPAIGN_CTX_ALLOWANCE = 1200 # campaign notes added to DM Companion prompts
EXCERPT_CHARS = 1400          # rules_rag returns up to 1,400 characters per rulebook page
GM_EXCERPTS = 6               # DM Companion top_k
CHAR_EXCERPTS = 4             # Session 0 character helper top_k
STANDARD_SIZES = [4096, 8192, 16384, 32768, 65536, 131072, 262144]

SYSTEM_LABELS = {"dcc": "Dungeon Crawler Carl", "dnd5e": "D&D 5e", "sw5e": "Star Wars 5e"}


def estimate_tokens(text: str) -> int:
    return int(math.ceil(len(text or "") / CHARS_PER_TOKEN))


def estimate_messages_tokens(messages: List[Dict[str, Any]]) -> int:
    # ~4 tokens of chat-template overhead per message
    return sum(estimate_tokens(str(m.get("content", ""))) + 4 for m in messages or [])


def _round_up(n: int, step: int = 1024) -> int:
    return int(math.ceil(n / step) * step)


def _standard_size(n: int) -> int:
    for s in STANDARD_SIZES:
        if s >= n:
            return s
    return STANDARD_SIZES[-1]


def _character_prompt(sys_key: str) -> str:
    if sys_key == "dcc":
        return dcc_engine.build_dcc_agent_system_prompt(None)
    if sys_key == "sw5e":
        return sw5e_engine.build_sw5e_agent_system_prompt(None, None)
    return dnd5e_engine.build_dnd5e_agent_system_prompt(None)


def system_requirements() -> Dict[str, Dict[str, Any]]:
    """Worst-case prompt size per system (largest of its Session 0 and DM Companion chats)."""
    out: Dict[str, Dict[str, Any]] = {}
    for sys_key in ("dcc", "dnd5e", "sw5e"):
        try:
            char_tokens = estimate_tokens(_character_prompt(sys_key)) + estimate_tokens("x" * EXCERPT_CHARS * CHAR_EXCERPTS) + 60
        except Exception:
            char_tokens = 0
        try:
            gm_prompt, _ = rules_rag.build_dm_system_prompt(sys_key, "", top_k=0)
            gm_tokens = estimate_tokens(gm_prompt) + estimate_tokens("x" * EXCERPT_CHARS * GM_EXCERPTS) + CAMPAIGN_CTX_ALLOWANCE
        except Exception:
            gm_tokens = 0
        prompt = max(char_tokens, gm_tokens)
        minimum = _round_up(prompt + HISTORY_MIN + REPLY_RESERVE)
        recommended = _standard_size(prompt + HISTORY_FULL + REPLY_RESERVE)
        out[sys_key] = {
            "system": sys_key,
            "label": SYSTEM_LABELS[sys_key],
            "prompt_tokens": prompt,
            "character_chat_tokens": char_tokens,
            "dm_chat_tokens": gm_tokens,
            "minimum": minimum,
            "recommended": max(recommended, minimum),
        }
    return out


# ----------------------------------------------------------------------------
# Local model detection
# ----------------------------------------------------------------------------
def _get_json(url: str, timeout: float = 2.5) -> Dict[str, Any]:
    with urllib.request.urlopen(urllib.request.Request(url), timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _post_json(url: str, payload: Dict[str, Any], timeout: float = 10) -> Dict[str, Any]:
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read().decode("utf-8")
    try:
        return json.loads(body)
    except Exception:
        return {}


def _root(base_url: str) -> str:
    b = (base_url or "").rstrip("/")
    return b[:-3] if b.endswith("/v1") else b


def _ollama_loaded_ctx(root: str, model: str) -> Optional[int]:
    ps = _get_json(f"{root}/api/ps")
    for m in ps.get("models", []) or []:
        if m.get("name") == model or m.get("model") == model:
            ctx = m.get("context_length")
            return int(ctx) if ctx else None
    return None


def _ollama_max_ctx(root: str, model: str) -> Optional[int]:
    try:
        info = _post_json(f"{root}/api/show", {"model": model}, timeout=5).get("model_info") or {}
        for k, v in info.items():
            if k.endswith(".context_length") and v:
                return int(v)
    except Exception:
        pass
    return None


_cache_lock = threading.Lock()
_cache: Dict[str, Any] = {"at": 0.0, "key": None, "data": None}


def detect_local_context(cfg: Dict[str, Any], probe: bool = False, max_age: float = 20.0) -> Dict[str, Any]:
    """
    Which local model the chat would use (same order as hub_server.call_local_llm) and
    the context window it is running with.
    probe=True loads the Ollama model if it isn't loaded yet, so its real context is known.
    """
    key = (cfg.get("ollama_url"), cfg.get("llm_url"), cfg.get("ollama_model"))
    with _cache_lock:
        c = _cache["data"]
        if c and _cache["key"] == key and time.time() - _cache["at"] < max_age and (c.get("context_length") or not probe):
            return dict(c)

    result: Dict[str, Any] = {"online": False, "provider": None, "model": None,
                              "context_length": None, "max_context_length": None, "source": "offline"}
    candidates = [
        ("Ollama", cfg.get("ollama_url", "http://127.0.0.1:11434/v1")),
        ("LM Studio", cfg.get("llm_url", "http://127.0.0.1:1235/v1")),
        ("LM Studio", "http://127.0.0.1:1234/v1"),
    ]
    seen = set()
    for label, base_url in candidates:
        if not base_url or base_url in seen:
            continue
        seen.add(base_url)
        try:
            models = _get_json(f"{base_url.rstrip('/')}/models")
            ids = [m.get("id") for m in models.get("data", []) if m.get("id") and "embed" not in m.get("id", "").lower()]
            if not ids:
                continue
            pref = cfg.get("ollama_model", "qwen2.5:7b")
            model = pref if (label == "Ollama" and pref in ids) else ids[0]
            root = _root(base_url)
            result.update({"online": True, "provider": label, "model": model})
            if label == "Ollama":
                result["max_context_length"] = _ollama_max_ctx(root, model)
                ctx = _ollama_loaded_ctx(root, model)
                if ctx is None and probe:
                    try:
                        _post_json(f"{root}/api/generate", {"model": model, "prompt": "", "keep_alive": "5m"}, timeout=180)
                        ctx = _ollama_loaded_ctx(root, model)
                    except Exception:
                        ctx = None
                result["context_length"] = ctx
                result["source"] = "loaded" if ctx else "not_loaded"
            else:
                try:
                    lm = _get_json(f"{root}/api/v0/models")
                    for m in lm.get("data", []) or []:
                        if m.get("id") == model:
                            result["context_length"] = m.get("loaded_context_length") or None
                            result["max_context_length"] = m.get("max_context_length") or None
                    result["source"] = "loaded" if result["context_length"] else "not_loaded"
                except Exception:
                    result["source"] = "unknown"
            break
        except Exception:
            continue

    with _cache_lock:
        _cache.update({"at": time.time(), "key": key, "data": dict(result)})
    return result


def forget_local_context() -> None:
    with _cache_lock:
        _cache.update({"at": 0.0, "data": None})


# ----------------------------------------------------------------------------
# Assessment
# ----------------------------------------------------------------------------
def resolve_mode(cfg: Dict[str, Any]) -> Dict[str, Any]:
    legacy = cfg.get("llm_provider_mode", "gemini_first")
    mode = cfg.get("setup_mode", "") or ("local" if legacy == "local_only" else "hybrid")
    return {"mode": mode, "cloud_first": mode == "hybrid" and legacy == "gemini_first"}


def _fmt(n: Optional[int]) -> str:
    return f"{n:,}" if n else "?"


def assess(cfg: Dict[str, Any], cloud_ok: bool, local: Dict[str, Any],
           reqs: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Rate every system: ok / tight / too_small / cloud / unknown / no_ai."""
    reqs = reqs or system_requirements()
    m = resolve_mode(cfg)
    mode, cloud_first = m["mode"], m["cloud_first"]
    ctx = local.get("context_length")
    systems = []
    for sys_key, r in reqs.items():
        need, rec = r["minimum"], r["recommended"]
        local_rating = None
        if local.get("online"):
            if not ctx:
                local_rating = "unknown"
            elif ctx < need:
                local_rating = "too_small"
            elif ctx < rec:
                local_rating = "tight"
            else:
                local_rating = "ok"

        if mode == "cloud":
            status = "cloud" if cloud_ok else "no_ai"
            msg = ("Runs on cloud AI, which has plenty of room." if cloud_ok
                   else "Cloud mode is on but no API key is set. Add one in AI Compute & API Settings.")
        elif mode == "hybrid" and cloud_ok and (cloud_first or local_rating in (None, "too_small", "unknown")):
            status = "cloud"
            if cloud_first:
                msg = "Cloud AI answers first. If it falls back to the local model, oversized prompts still go to cloud."
            elif local_rating == "too_small":
                msg = (f"Too big for the local model ({_fmt(ctx)} tokens), so these chats will be sent to cloud AI.")
            elif local_rating == "unknown":
                msg = "Local context not checked yet. Chats that don't fit locally will be sent to cloud AI."
            else:
                msg = "Local AI is offline, so cloud AI will answer."
        elif local_rating is None:
            status = "no_ai"
            msg = ("No local AI is running and no cloud API key is set." if mode == "hybrid"
                   else "Local AI (Ollama / LM Studio) isn't running.")
        else:
            status = local_rating
            msg = {
                "ok": f"Fits the local model's {_fmt(ctx)}-token context.",
                "tight": (f"Fits, but only just ({_fmt(ctx)} tokens). Long chats will push out the start of the "
                          f"prompt. {_fmt(rec)} recommended."),
                "too_small": (f"The local model is set to {_fmt(ctx)} tokens but this system needs at least "
                              f"{_fmt(need)}. It will drop the instructions and rules from the start of the prompt, "
                              f"so answers will be unreliable."),
                "unknown": "The local model isn't loaded yet, so its context size is unknown. Click Check Local Model.",
            }[local_rating]
            if mode == "hybrid" and not cloud_ok and local_rating in ("too_small", "tight"):
                msg += " Add a cloud API key so Hybrid mode can take the big chats."
        systems.append({**r, "status": status, "message": msg})

    worst_order = ["no_ai", "too_small", "unknown", "tight", "cloud", "ok"]
    worst = min((s["status"] for s in systems), key=worst_order.index) if systems else "ok"
    can_raise = bool(local.get("max_context_length") and ctx and local["max_context_length"] > ctx)
    return {"mode": mode, "cloud_first": cloud_first, "cloud_ok": cloud_ok, "local": local,
            "systems": systems, "worst": worst, "can_raise_local": can_raise}


# ----------------------------------------------------------------------------
# Per-request notice (a chat reply can carry a context warning)
# ----------------------------------------------------------------------------
_notice = threading.local()


def clear_notice() -> None:
    _notice.text = ""
    _notice.level = ""


def set_notice(text: str, level: str = "warn") -> None:
    _notice.text = text
    _notice.level = level


def pop_notice() -> Dict[str, str]:
    out = {"text": getattr(_notice, "text", "") or "", "level": getattr(_notice, "level", "") or ""}
    clear_notice()
    return out
