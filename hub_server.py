#!/usr/bin/env python3
"""
TTRPG AI Hub - DM Assistant, Character Sheets & Campaign Organizer
---------------------------------------------
1. DM Assistant chat: rulebook-cited rules answers + Session 0 character building
2. Character sheet builders with fillable PDF export:
   Dungeon Crawler Carl (DCC), Star Wars 5e (SW5e), D&D 5e
3. Campaign Organizer (hubs / nodes / beats / entities)
"""

import os
import re
import json
import base64
import urllib.request
import urllib.parse
import urllib.error
import mimetypes
import secrets
import hmac
from pathlib import Path
from datetime import datetime
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import app_paths
import llm_router
import dcc_engine
import sw5e_engine
import dnd5e_engine
import rules_rag
import campaign_dcc
import campaign_rulesets
import campaign_engine
import floor_generator
import party_tracker
import tracker_ui
import updater
import context_budget
import campaign_import

# ============================================================================
# PATHS & CONFIGURATION
# ============================================================================
BASE_DIR = app_paths.DATA_DIR
# Uploaded character portraits (kept at outputs/images so existing characters keep their portraits)
PORTRAITS_DIR = BASE_DIR / "outputs" / "images"
PORTRAIT_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
MAX_PORTRAIT_BYTES = 15 * 1024 * 1024
CONFIG_PATH = BASE_DIR / "config.json"

# ----------------------------------------------------------------------------
# LOCAL API PROTECTION
# A fresh random token is generated each launch and embedded in the page we
# serve. Every /api/ request must echo it back in the X-Hub-Token header.
# Other websites can't read our page (same-origin policy) and can't send a
# custom header cross-origin without a CORS preflight (which we never approve),
# so this blocks drive-by requests (CSRF). The Host check blocks DNS rebinding.
# ----------------------------------------------------------------------------
SESSION_TOKEN = secrets.token_urlsafe(32)
TOKEN_HEADER = "X-Hub-Token"
ALLOWED_HOSTNAMES = {"127.0.0.1", "localhost"}

for d in [BASE_DIR, PORTRAITS_DIR]:
    d.mkdir(parents=True, exist_ok=True)

DEFAULT_CONFIG = {
    "setup_completed": False,
    "setup_mode": "hybrid",
    "cloud_provider": "gemini",
    "llm_url": "http://127.0.0.1:1235/v1",
    "ollama_url": "http://127.0.0.1:11434/v1",
    "ollama_model": "qwen2.5:7b",
    "llm_provider_mode": "gemini_first",
    "gemini_api_key": "",
    "gemini_model": "gemini-2.5-flash",
    "openai_api_key": "",
    "openai_model": "gpt-4o-mini",
    "anthropic_api_key": "",
    "anthropic_model": "claude-sonnet-4-5",
    "github_token": "",
    "llm_system_prompt": (
        "You are a capable assistant for tabletop RPG game masters and players. "
        "You specialize in rules questions, Session 0 character creation, and encounter "
        "and campaign prep for Dungeon Crawler Carl, Star Wars 5e (SW5e), and D&D 5e."
    ),
}

def load_config():
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                merged = DEFAULT_CONFIG.copy()
                merged.update(data)
                return merged
        except Exception:
            pass
    save_config(DEFAULT_CONFIG)
    return DEFAULT_CONFIG.copy()

def save_config(cfg):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)

# ============================================================================
# LOGGING, HTTP HELPERS & LLM STATUS
# ============================================================================
SERVICE_PROCS = {
    "agent_logs": []
}

def log_agent(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    SERVICE_PROCS["agent_logs"].append(line)
    if len(SERVICE_PROCS["agent_logs"]) > 300:
        SERVICE_PROCS["agent_logs"] = SERVICE_PROCS["agent_logs"][-300:]

def http_get_json(url, timeout=2.5):
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))

def http_post_json(url, payload, timeout=120):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))

def get_effective_gemini_key(cfg=None):
    if cfg is None:
        cfg = load_config()
    key = (cfg.get("gemini_api_key") or "").strip()
    if key:
        return key
    for env_var in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        if os.environ.get(env_var):
            return os.environ[env_var].strip()
    for env_file in (BASE_DIR / ".env", Path(os.path.expanduser("~/.env"))):
        if env_file.exists():
            try:
                for line in env_file.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if line.startswith("GEMINI_API_KEY=") or line.startswith("GOOGLE_API_KEY="):
                        return line.split("=", 1)[1].strip().strip('"').strip("'")
            except Exception:
                pass
    return ""

def check_local_llm_only_status():
    cfg = load_config()
    candidates = [
        ("LM Studio", cfg.get("llm_url", "http://127.0.0.1:1235/v1")),
        ("LM Studio", "http://127.0.0.1:1235/v1"),
        ("LM Studio", "http://127.0.0.1:1234/v1"),
        ("Ollama", cfg.get("ollama_url", "http://127.0.0.1:11434/v1")),
    ]
    seen = set()
    for label, base_url in candidates:
        if base_url in seen:
            continue
        seen.add(base_url)
        try:
            models = http_get_json(f"{base_url}/models", timeout=1.5)
            all_ids = [m.get("id") for m in models.get("data", []) if m.get("id")]
            chat_models = [m for m in all_ids if "embed" not in m.lower()]
            if chat_models:
                return {"online": True, "provider": label, "base_url": base_url, "models": chat_models}
        except Exception:
            continue
    return {"online": False, "provider": None, "base_url": None, "models": []}

def check_llm_status():
    cfg = load_config()
    gem_key = get_effective_gemini_key(cfg)
    mode = cfg.get("llm_provider_mode", "gemini_first")
    local_st = check_local_llm_only_status()
    if gem_key and mode == "gemini_first":
        fallback_note = f" + Local ({local_st['models'][0]})" if local_st["online"] else " + Auto Local Fallback"
        return {
            "online": True,
            "provider": f"Gemini API{fallback_note}",
            "base_url": "https://generativelanguage.googleapis.com",
            "models": [cfg.get("gemini_model", "gemini-2.5-flash")],
            "gemini_configured": True,
            "local_online": local_st["online"]
        }
    if local_st["online"]:
        local_st["gemini_configured"] = bool(gem_key)
        return local_st
    return {"online": False, "provider": None, "models": [], "gemini_configured": bool(gem_key)}

# ============================================================================
# CLOUD (GEMINI / OPENAI / ANTHROPIC) + LOCAL LLM CALLS
# ============================================================================
def call_gemini_api(messages, api_key, model_name="gemini-2.5-flash", temperature=0.7, max_tokens=1200):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={urllib.parse.quote(api_key)}"
    sys_parts = []
    contents = []

    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if role == "system":
            if isinstance(content, str):
                sys_parts.append({"text": content})
            continue

        gem_role = "model" if role == "assistant" else "user"
        parts = []
        if isinstance(content, str):
            parts.append({"text": content})
        elif isinstance(content, list):
            for item in content:
                if item.get("type") == "text":
                    parts.append({"text": item.get("text", "")})
                elif item.get("type") == "image_url":
                    data_url = item.get("image_url", {}).get("url", "")
                    if data_url.startswith("data:") and ";base64," in data_url:
                        header, b64_data = data_url.split(";base64,", 1)
                        mime_type = header.replace("data:", "")
                        parts.append({
                            "inline_data": {
                                "mime_type": mime_type,
                                "data": b64_data
                            }
                        })
        if parts:
            contents.append({"role": gem_role, "parts": parts})

    payload = {
        "contents": contents,
        "generationConfig": {
            "temperature": float(temperature),
            "maxOutputTokens": max(int(max_tokens), 4096)
        }
    }
    if sys_parts:
        payload["systemInstruction"] = {"parts": sys_parts}

    resp = http_post_json(url, payload, timeout=90)
    candidates = resp.get("candidates", [])
    if not candidates:
        block_reason = resp.get("promptFeedback", {}).get("blockReason", "UNKNOWN")
        raise RuntimeError(f"Gemini returned no candidates (blockReason={block_reason})")

    cand = candidates[0]
    parts = cand.get("content", {}).get("parts", [])
    text_out = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
    if not text_out:
        text_out = "".join(p.get("text", "") for p in parts).strip()
    if not text_out:
        finish_reason = cand.get("finishReason", "UNKNOWN")
        raise RuntimeError(f"Gemini returned empty text (finishReason={finish_reason})")
    return text_out

def _call_cloud_provider(messages, cfg, temperature=0.7, max_tokens=1600):
    prov = cfg.get("cloud_provider", "gemini")
    gem_key = get_effective_gemini_key(cfg)
    oai_key = (cfg.get("openai_api_key") or os.environ.get("OPENAI_API_KEY", "")).strip()
    ant_key = (cfg.get("anthropic_api_key") or os.environ.get("ANTHROPIC_API_KEY", "")).strip()

    order = [prov] + [p for p in ("gemini", "openai", "anthropic") if p != prov]
    last_err = None
    for p in order:
        try:
            if p == "openai" and oai_key:
                return llm_router.call_openai_api(messages, oai_key, model=cfg.get("openai_model", "gpt-4o-mini"), temperature=temperature, max_tokens=max_tokens)
            if p == "anthropic" and ant_key:
                return llm_router.call_anthropic_api(messages, ant_key, model=cfg.get("anthropic_model", "claude-sonnet-4-5"), temperature=temperature, max_tokens=max_tokens)
            if p == "gemini" and gem_key:
                gem_out = call_gemini_api(messages, gem_key, model_name=cfg.get("gemini_model", "gemini-2.5-flash"), temperature=temperature, max_tokens=max_tokens)
                low_out = (gem_out or "").lower().strip()
                if any(low_out.startswith(r) or r in low_out[:120] for r in ("i cannot fulfill", "i cannot generate", "i'm sorry, but i can't", "i am unable to", "against my safety")):
                    raise RuntimeError("Gemini returned a content policy refusal")
                return gem_out
        except Exception as e:
            last_err = e
            continue
    raise RuntimeError(f"No Cloud LLM provider succeeded ({last_err or 'missing API key'}).")


def cloud_ai_configured(cfg=None):
    """True when at least one cloud provider has an API key (config or environment)."""
    cfg = cfg or load_config()
    return bool(
        get_effective_gemini_key(cfg)
        or (cfg.get("openai_api_key") or os.environ.get("OPENAI_API_KEY", "")).strip()
        or (cfg.get("anthropic_api_key") or os.environ.get("ANTHROPIC_API_KEY", "")).strip()
    )


def context_check(probe=False, mode=None, cloud_first=None, cloud_ok=None):
    """Rate each game system's context needs against the AI setup (saved, or previewed by the Setup Wizard)."""
    cfg = load_config()
    local = context_budget.detect_local_context(cfg, probe=probe)
    view = dict(cfg)
    if mode in ("local", "cloud", "hybrid"):
        view["setup_mode"] = mode
        if cloud_first is not None:
            view["llm_provider_mode"] = "gemini_first" if cloud_first else "local_only"
    has_cloud = cloud_ai_configured(cfg) if cloud_ok is None else bool(cloud_ok)
    return context_budget.assess(view, has_cloud, local)


def _local_context_guard(messages, cfg, setup_mode, cloud_tried, temperature, max_tokens):
    """
    Before a local call: if the prompt won't fit the local model's context window, send it to
    cloud AI in Hybrid mode, otherwise flag a warning for the chat reply.
    Returns the cloud reply when it rerouted, else None.
    """
    try:
        local = context_budget.detect_local_context(cfg, probe=True)
    except Exception:
        return None
    ctx = local.get("context_length")
    if not ctx:
        return None
    need = context_budget.estimate_messages_tokens(messages) + int(max_tokens or 0)
    if need <= ctx:
        return None
    model = local.get("model") or "local model"
    if setup_mode == "hybrid" and not cloud_tried and cloud_ai_configured(cfg):
        try:
            reply = _call_cloud_provider(messages, cfg, temperature=temperature, max_tokens=max_tokens)
            log_agent(f"[Context] ~{need:,} tokens > {model} context {ctx:,} -> sent to Cloud AI.")
            context_budget.set_notice(
                f"This chat needed about {need:,} tokens, more than your local model ({model}) has room for "
                f"({ctx:,}), so Hybrid mode sent it to cloud AI.", "info")
            return reply
        except Exception as cloud_err:
            log_agent(f"[Context] Cloud reroute failed ({cloud_err}); using local model anyway.")
    context_budget.set_notice(
        f"This chat needed about {need:,} tokens, but your local model ({model}) is set to {ctx:,}. "
        f"It dropped the start of the prompt (its instructions and rules), so this answer may be wrong. "
        f"Raise the model's context length or set up Hybrid mode with a cloud API key "
        f"(Models & Settings → Context Size Check).", "warn")
    log_agent(f"[Context] ~{need:,} tokens > {model} context {ctx:,}; prompt will be truncated.")
    return None


def call_local_llm(messages, temperature=0.7, max_tokens=1200):
    cfg = load_config()
    setup_mode = cfg.get("setup_mode", "")
    legacy_mode = cfg.get("llm_provider_mode", "gemini_first")
    if not setup_mode:
        setup_mode = "local" if legacy_mode == "local_only" else "hybrid"

    if setup_mode == "cloud":
        return _call_cloud_provider(messages, cfg, temperature=temperature, max_tokens=max_tokens)

    cloud_tried = False
    if setup_mode == "hybrid" and legacy_mode == "gemini_first":
        try:
            return _call_cloud_provider(messages, cfg, temperature=temperature, max_tokens=max_tokens)
        except Exception as cloud_err:
            cloud_tried = True
            log_agent(f"[Hybrid] Cloud unavailable ({cloud_err}) -> falling back to Local LLM...")

    rerouted = _local_context_guard(messages, cfg, setup_mode, cloud_tried, temperature, max_tokens)
    if rerouted is not None:
        return rerouted

    # Local execution: Ollama / LM Studio
    for label, base_url in [
        ("Ollama", cfg.get("ollama_url", "http://127.0.0.1:11434/v1")),
        ("LM Studio", cfg.get("llm_url", "http://127.0.0.1:1235/v1")),
        ("LM Studio", "http://127.0.0.1:1234/v1"),
    ]:
        try:
            models = http_get_json(f"{base_url}/models", timeout=2.5)
            all_ids = [m.get("id") for m in models.get("data", []) if m.get("id")]
            chat_models = [m for m in all_ids if "embed" not in m.lower()]
            if not chat_models:
                continue
            pref_ollama = cfg.get("ollama_model", "qwen2.5:7b")
            model_id = pref_ollama if (label == "Ollama" and pref_ollama in chat_models) else chat_models[0]
            payload = {
                "model": model_id,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens
            }
            resp = http_post_json(f"{base_url}/chat/completions", payload, timeout=180)
            return resp["choices"][0]["message"]["content"]
        except Exception:
            continue

    if setup_mode == "hybrid":
        log_agent("[Hybrid] Local LLM offline -> falling back to Cloud AI...")
        return _call_cloud_provider(messages, cfg, temperature=temperature, max_tokens=max_tokens)

    raise RuntimeError(
        "Local LLM (Ollama / LM Studio) is offline. Start Ollama or open the Setup Wizard to configure Cloud/Hybrid mode."
    )

def rulebook_context(sys_key, query, top_k=4):
    """Relevant pages from the user's indexed rulebooks, to back up the markdown rules reference."""
    try:
        hits = rules_rag.search_rules(sys_key, query, top_k=top_k)
    except Exception:
        hits = []
    if not hits:
        return ""
    nl = chr(10)
    parts = [f"[{h['book']} - PDF page {h['page']}]{nl}{h.get('excerpt') or h.get('snippet') or ''}" for h in hits]
    return (
        nl + nl + "RULEBOOK EXCERPTS (from the user's own indexed rulebooks; use these when the rules "
        "reference above doesn't cover something, and cite the page):" + nl + (nl + nl).join(parts)
    )


def _looks_like_dcc_stat_block(text: str) -> bool:
    """True if a reply contains a character stat block: at least 4 of the 5 DCC stats labelled with a number."""
    if not text:
        return False
    found = {
        m.group(1).upper()
        for m in re.finditer(r"\b(STR|INT|CON|DEX|CHA)\b\W{0,4}\d{1,2}\b", text, re.IGNORECASE)
    }
    return len(found) >= 4


def _detect_character_intent(msg_lower: str, default_system: str = "dnd5e") -> str:
    """Return 'dcc', 'sw5e', or 'dnd5e' if natural-language chat asks to create/populate a character/ship."""
    if not msg_lower or any(q in msg_lower for q in ("how do ", "how does ", "what are the rules", "explain ")):
        return ""
    has_action = bool(re.search(r"\b(create|make|build|generate|roll|draft|stat\s*up|populate|fill|design)\b", msg_lower))
    # Ordinary GM prep that merely mentions the party ("create an encounter for the party",
    # "roll initiative for the party") must stay in normal DM chat.
    if re.search(
        r"\b(encounters?|initiative|monsters?|npcs?|enem(?:y|ies)|bosse?s?|villains?|loot|treasure|maps?|floors?|"
        r"dungeons?|quests?|plots?|sessions?|traps?|combat|fights?|rooms?|scenes?|hooks?|tables?)\b",
        msg_lower.replace("dungeon crawler", "").replace("session 0", "").replace("session zero", ""),
    ):
        return ""
    has_target = bool(re.search(
        r"\b(characters?|crawlers?|heroes?|pcs?|sheets?|(?:new|starting|whole|full)\s+party|party\s+of|barbarians?|fighters?|wizards?|rogues?|clerics?|paladins?|rangers?|bards?|druids?|monks?|sorcerers?|warlocks?|jedi|sith|consulars?|guardians?|sentinels?|operatives?|berserkers?|engineers?|scholars?|scouts?|starships?|ships?)\b",
        msg_lower,
    ))
    if not (has_action and has_target):
        return ""
    if any(k in msg_lower for k in ("sw5e", "star wars", "jedi", "sith", "consular", "guardian", "sentinel", "twi'lek", "wookiee", "droid", "blaster", "starship", "hyperdrive")):
        return "sw5e"
    if any(k in msg_lower for k in ("dcc", "dungeon crawler", "crawler", "bopca", "earth franchise", "health bar", "ai favor")):
        return "dcc"
    if any(k in msg_lower for k in ("dnd5e", "d&d", "dnd", "5e")):
        return "dnd5e"
    return default_system if default_system in ("dcc", "sw5e", "dnd5e") else "dnd5e"


def handle_agent_chat(
    user_message,
    chat_history,
    dcc_mode=False,
    dcc_character=None,
    sw5e_mode=False,
    sw5e_character=None,
    sw5e_ship=None,
    dm_mode=False,
    dm_system="dnd5e",
    dnd5e_mode=False,
    dnd5e_character=None
):
    cfg = load_config()
    msg_lower = user_message.lower().strip()
    inferred_char_sys = ""
    if not (dcc_mode or sw5e_mode or dnd5e_mode or msg_lower.startswith(("/dcc", "/sw5e", "/dnd5e", "/dm"))):
        inferred_char_sys = _detect_character_intent(msg_lower, dm_system)

    # DCC Session 0 Character Sheet Assistant
    if dcc_mode or msg_lower.startswith("/dcc") or inferred_char_sys == "dcc":
        clean_msg = user_message[4:].strip() if msg_lower.startswith("/dcc") else user_message
        if not clean_msg:
            clean_msg = "Help me create a new Dungeon Crawler Carl (DCC) character for Session 0."
        sys_prompt = dcc_engine.build_dcc_agent_system_prompt(dcc_character) + rulebook_context("dcc", clean_msg)
        messages = [{"role": "system", "content": sys_prompt}]
        for h in chat_history[-10:]:
            messages.append({"role": h.get("role", "user"), "content": h.get("content", "")})
        messages.append({"role": "user", "content": clean_msg})
        reply = call_local_llm(messages)
        parsed_list = dcc_engine.parse_dcc_characters_from_llm(reply)
        if not parsed_list and _looks_like_dcc_stat_block(reply):
            # Fallback: the model wrote a prose stat block without JSON; convert it so the Sheet & Journal populate.
            # Only for replies that actually contain a stat block, so questions/rules answers never save junk characters.
            extract_msgs = [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": f"Convert the character(s) below into valid ```dcc_json``` (a single JSON object or a JSON array of objects if multiple characters). Output ONLY the ```dcc_json``` block:\n\n{reply}"},
            ]
            extract_reply = call_local_llm(extract_msgs)
            parsed_list = dcc_engine.parse_dcc_characters_from_llm(extract_reply)
        saved_chars = []
        for parsed in parsed_list:
            if len(parsed_list) == 1 and isinstance(dcc_character, dict):
                if dcc_character.get("id") and not parsed.get("id"):
                    parsed["id"] = dcc_character["id"]
                if dcc_character.get("portrait_path") and not parsed.get("portrait_path"):
                    parsed["portrait_path"] = dcc_character["portrait_path"]
            saved_chars.append(dcc_engine.save_character(parsed))
        saved_char = saved_chars[-1] if saved_chars else None
        return {"reply": reply, "images": [], "dcc_character": saved_char, "dcc_characters": saved_chars}

    # SW5e Session 0 Character & Starship Assistant
    if sw5e_mode or msg_lower.startswith("/sw5e") or inferred_char_sys == "sw5e":
        clean_msg = user_message[5:].strip() if msg_lower.startswith("/sw5e") else user_message
        if not clean_msg:
            clean_msg = "Help me create a Star Wars 5e (SW5e) character and their starship for Session 0."
        sys_prompt = sw5e_engine.build_sw5e_agent_system_prompt(sw5e_character, sw5e_ship) + rulebook_context("sw5e", clean_msg)
        messages = [{"role": "system", "content": sys_prompt}]
        for h in chat_history[-10:]:
            messages.append({"role": h.get("role", "user"), "content": h.get("content", "")})
        messages.append({"role": "user", "content": clean_msg})
        reply = call_local_llm(messages)
        parsed = sw5e_engine.parse_sw5e_json_from_llm(reply)
        saved_char = None
        saved_ship = None
        if parsed:
            c_obj = parsed.get("character") if isinstance(parsed.get("character"), dict) else (parsed if "species" in parsed or "class_name" in parsed else None)
            s_obj = parsed.get("ship") if isinstance(parsed.get("ship"), dict) else (parsed if "model" in parsed or "hyperdrive" in parsed else None)
            if c_obj:
                if isinstance(sw5e_character, dict) and sw5e_character.get("id") and not c_obj.get("id"):
                    c_obj["id"] = sw5e_character["id"]
                saved_char = sw5e_engine.save_character(c_obj)
            if s_obj:
                if isinstance(sw5e_ship, dict) and sw5e_ship.get("id") and not s_obj.get("id"):
                    s_obj["id"] = sw5e_ship["id"]
                saved_ship = sw5e_engine.save_ship(s_obj)
        return {"reply": reply, "images": [], "sw5e_character": saved_char, "sw5e_ship": saved_ship}

    # D&D 5e Session 0 Character Sheet Assistant
    if dnd5e_mode or msg_lower.startswith("/dnd5e") or inferred_char_sys == "dnd5e":
        clean_msg = user_message[6:].strip() if msg_lower.startswith("/dnd5e") else user_message
        if not clean_msg:
            clean_msg = "Help me create a Level 1 D&D 5e character for Session 0."
        sys_prompt = dnd5e_engine.build_dnd5e_agent_system_prompt(dnd5e_character) + rulebook_context("dnd5e", clean_msg)
        messages = [{"role": "system", "content": sys_prompt}]
        for h in chat_history[-10:]:
            messages.append({"role": h.get("role", "user"), "content": h.get("content", "")})
        messages.append({"role": "user", "content": clean_msg})
        reply = call_local_llm(messages)
        parsed = dnd5e_engine.parse_dnd5e_json_from_llm(reply)
        saved_char = None
        if parsed:
            if isinstance(dnd5e_character, dict):
                if dnd5e_character.get("id") and not parsed.get("id"):
                    parsed["id"] = dnd5e_character["id"]
                if dnd5e_character.get("portrait_path") and not parsed.get("portrait_path"):
                    parsed["portrait_path"] = dnd5e_character["portrait_path"]
            saved_char = dnd5e_engine.save_character(parsed)
        return {"reply": reply, "images": [], "dnd5e_character": saved_char}

    # DM Companion Mode (RAG over C:\AI_Workspace\Rules)
    if dm_mode or msg_lower.startswith("/dm"):
        clean_msg = user_message[3:].strip() if msg_lower.startswith("/dm") else user_message
        active_sys = dm_system if dm_system in rules_rag.SYSTEM_FOLDERS else "dnd5e"
        for prefix, skey in [("dcc ", "dcc"), ("sw5e ", "sw5e"), ("dnd5e ", "dnd5e"), ("5e ", "dnd5e")]:
            if clean_msg.lower().startswith(prefix):
                active_sys = skey
                clean_msg = clean_msg[len(prefix):].strip()
                break
        if not clean_msg:
            clean_msg = "Summarize the key combat and turn structure rules for this system."
        rag_st = rules_rag.get_index_status()
        if (rag_st.get("indexed_pages") or {}).get(active_sys, 0) <= 0:
            folder_hint = str(rules_rag.SYSTEM_FOLDERS.get(active_sys, "Rules/"))
            return {
                "reply": (
                    f"🔒 **DM Companion Locked for `{active_sys.upper()}`**\n\n"
                    f"No rulebook PDFs are indexed yet in `{folder_hint}`.\n"
                    f"Drop your owned **{rules_rag.SYSTEM_LABELS.get(active_sys, active_sys)}** rulebook PDF(s) into that folder (or open the **🧙 Setup Wizard** at the top) to unlock rulebook-cited DM answers!"
                ),
                "images": [],
                "rulebook_locked": True,
                "dm_system": active_sys,
            }
        dm_prompt, hits = rules_rag.build_dm_system_prompt(active_sys, clean_msg, top_k=6)
        camp_ctx = campaign_engine.build_campaign_context_for_chat(clean_msg, system=active_sys)
        if camp_ctx:
            dm_prompt = f"{dm_prompt}\n\n{camp_ctx}\n"
        messages = [{"role": "system", "content": dm_prompt}]
        for h in chat_history[-10:]:
            messages.append({"role": h.get("role", "user"), "content": h.get("content", "")})
        messages.append({"role": "user", "content": clean_msg})
        reply = call_local_llm(messages)
        citations = [{"book": h["book"], "page": h["page"]} for h in hits]
        return {"reply": reply, "images": [], "dm_citations": citations, "dm_system": active_sys}

    messages = [{"role": "system", "content": cfg["llm_system_prompt"]}]
    for h in chat_history[-10:]:
        messages.append({"role": h.get("role", "user"), "content": h.get("content", "")})
    messages.append({"role": "user", "content": user_message})

    reply = call_local_llm(messages)
    return {"reply": reply, "images": []}

# ============================================================================
# CHARACTER PORTRAIT UPLOADS
# ============================================================================
_IMAGE_SIGNATURES = (
    (b"\x89PNG\r\n\x1a\n", (".png",)),
    (b"\xff\xd8\xff", (".jpg", ".jpeg")),
)


def _looks_like_image(data, ext):
    if ext == ".webp":
        return data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return any(data.startswith(sig) and ext in exts for sig, exts in _IMAGE_SIGNATURES)


def portrait_url_for(path):
    """URL for a portrait we serve, or '' if it isn't one of ours."""
    try:
        pth = Path(path or "")
        if path and pth.exists() and pth.resolve().parent == PORTRAITS_DIR.resolve():
            return f"/outputs/images/{urllib.parse.quote(pth.name)}"
    except Exception:
        pass
    return ""


party_tracker.portrait_url_fn = portrait_url_for

# ----------------------------------------------------------------------------
# COMBAT TRACKER POPOUT WINDOW (a second native window when running as the desktop app)
# ----------------------------------------------------------------------------
SERVER_PORT = int(os.environ.get("AI_HUB_PORT", "7860"))
_TRACKER_WINDOW = {"win": None}


def tracker_window(action="open", on_top=True):
    try:
        import webview
    except Exception:
        return {"ok": False, "fallback": True}
    if not getattr(webview, "windows", None):
        return {"ok": False, "fallback": True}  # running in a normal browser (dev mode)
    win = _TRACKER_WINDOW["win"]
    alive = win is not None and win in webview.windows
    if action == "on_top":
        if alive:
            win.on_top = bool(on_top)
            return {"ok": True}
        return {"ok": False, "error": "Tracker window isn't open."}
    if alive:
        try:
            win.restore()
            win.show()
        except Exception:
            pass
        return {"ok": True, "reused": True}
    win = webview.create_window(
        "Combat Tracker", f"http://127.0.0.1:{SERVER_PORT}/tracker",
        width=460, height=760, min_size=(360, 420), on_top=bool(on_top),
    )

    def _closed():
        _TRACKER_WINDOW["win"] = None

    try:
        win.events.closed += _closed
    except Exception:
        pass
    _TRACKER_WINDOW["win"] = win
    return {"ok": True}


def save_uploaded_portrait(filename, data_b64):
    name = os.path.basename(filename or "")
    stem, ext = os.path.splitext(name)
    ext = ext.lower()
    if ext not in PORTRAIT_EXTS:
        return {"ok": False, "error": "Portrait must be a PNG, JPG, or WEBP image."}
    try:
        data = base64.b64decode(data_b64 or "", validate=True)
    except Exception:
        return {"ok": False, "error": "Could not read the uploaded image."}
    if not data or len(data) > MAX_PORTRAIT_BYTES:
        return {"ok": False, "error": "Portrait must be smaller than 15 MB."}
    if not _looks_like_image(data, ext):
        return {"ok": False, "error": "That file doesn't look like a valid PNG, JPG, or WEBP image."}
    safe_stem = "".join(c if (c.isalnum() or c in "-_") else "_" for c in stem)[:60] or "portrait"
    fname = f"portrait_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{safe_stem}{ext}"
    dest = PORTRAITS_DIR / fname
    dest.write_bytes(data)
    log_agent(f"Saved character portrait: {fname}")
    return {"ok": True, "url": f"/outputs/images/{fname}", "disk_path": str(dest), "filename": fname}


# ============================================================================
# WEB UI HTML (SINGLE-PAGE DASHBOARD)
# ============================================================================
INDEX_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>TTRPG AI Hub</title>
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<style>
  :root {
    --bg: #0b0f19;
    --panel: #111827;
    --panel-alt: #1f2937;
    --border: #374151;
    --text: #f3f4f6;
    --muted: #9ca3af;
    --accent: #8b5cf6;
    --accent-hover: #7c3aed;
    --green: #10b981;
    --amber: #f59e0b;
    --red: #ef4444;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
    background: var(--bg);
    color: var(--text);
  }
  header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 14px 24px;
    background: #0f172a;
    border-bottom: 1px solid var(--border);
    flex-wrap: wrap;
    gap: 12px;
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 12px;
    font-size: 18px;
    font-weight: 700;
  }
  .badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 5px 11px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 600;
    background: var(--panel-alt);
    border: 1px solid var(--border);
  }
  .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--red); }
  .dot.on { background: var(--green); box-shadow: 0 0 8px var(--green); }
  nav {
    display: flex;
    gap: 8px;
    padding: 12px 24px;
    background: var(--panel);
    border-bottom: 1px solid var(--border);
    overflow-x: auto;
  }
  nav button {
    background: transparent;
    color: var(--muted);
    border: 1px solid transparent;
    padding: 9px 16px;
    border-radius: 8px;
    cursor: pointer;
    font-weight: 600;
    font-size: 14px;
  }
  nav button.active {
    background: var(--accent);
    color: white;
  }
  main {
    max-width: 1520px;
    margin: 0 auto;
    padding: 18px 24px;
  }
  .tab { display: none; }
  .tab.active { display: block; }
  .studio-layout { display: grid; grid-template-columns: minmax(380px, 460px) minmax(0, 1fr); gap: 20px; align-items: start; }
  .crawl-ops-layout { display: grid; grid-template-columns: 280px minmax(0, 1fr) 390px; gap: 14px; align-items: start; }
  .hb-bar { display: flex; gap: 3px; flex-wrap: wrap; margin: 6px 0; }
  .hb-slot { width: 18px; height: 14px; border-radius: 3px; border: 1px solid #334155; cursor: pointer; background: #10b981; transition: 0.15s; }
  .hb-slot.damaged { background: #ef4444; border-color: #7f1d1d; }
  .grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; align-items: start; }
  .grid-3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; align-items: start; }
  .grid-equal { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 20px; align-items: start; }
  @media (max-width: 1180px) {
    .crawl-ops-layout { grid-template-columns: 1fr; }
  }
  @media (max-width: 1024px) {
    .studio-layout, .grid-2, .grid-equal { grid-template-columns: 1fr; }
    .grid-3 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  }
  @media (max-width: 640px) {
    .grid-3 { grid-template-columns: 1fr; }
  }
  .card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 18px;
    margin-bottom: 18px;
  }
  .card h3 { margin-top: 0; margin-bottom: 12px; font-size: 16px; }
  label {
    display: block;
    font-size: 12px;
    font-weight: 600;
    color: var(--muted);
    margin-bottom: 5px;
    margin-top: 12px;
  }
  input, textarea, select {
    width: 100%;
    background: #0b0f19;
    border: 1px solid var(--border);
    color: var(--text);
    padding: 9px 11px;
    border-radius: 8px;
    font-size: 13px;
    font-family: inherit;
  }
  textarea { resize: vertical; min-height: 80px; }
  .row { display: flex; gap: 10px; align-items: center; }
  .row > * { flex: 1; }
  .btn {
    background: var(--accent);
    color: white;
    border: none;
    padding: 10px 16px;
    border-radius: 8px;
    font-weight: 600;
    cursor: pointer;
    font-size: 13px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
  }
  .btn:hover { background: var(--accent-hover); }
  .btn.secondary { background: var(--panel-alt); border: 1px solid var(--border); color: var(--text); }
  .btn.green { background: var(--green); color: #052e16; }
  .btn.amber { background: var(--amber); color: #111827; }
  .gallery {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
    gap: 14px;
  }
  .img-card {
    background: #0b0f19;
    border: 1px solid var(--border);
    border-radius: 10px;
    overflow: hidden;
  }
  .img-card img {
    width: 100%;
    height: 280px;
    object-fit: cover;
    display: block;
    cursor: pointer;
  }
  .img-card .actions {
    padding: 8px;
    display: flex;
    gap: 6px;
  }
  .log-box {
    background: #050811;
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 12px;
    font-family: Consolas, monospace;
    font-size: 12px;
    color: #10b981;
    height: 220px;
    overflow-y: auto;
    white-space: pre-wrap;
  }
  .chat-box {
    height: 460px;
    overflow-y: auto;
    background: #070a12;
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 16px;
    margin-bottom: 12px;
  }
  .msg { margin-bottom: 14px; line-height: 1.5; font-size: 14px; }
  .msg.user { color: #c4b5fd; font-weight: 600; }
  .msg.assistant { color: #e5e7eb; background: var(--panel-alt); padding: 10px 14px; border-radius: 8px; }
  .step-item {
    background: #0b0f19;
    border: 1px solid var(--border);
    padding: 8px 12px;
    border-radius: 8px;
    margin-bottom: 6px;
    font-size: 12px;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
</style>
</head>
<body>

<header>
  <div class="brand">
    <span>🎲 TTRPG AI Hub</span>
    <span class="badge" id="header-mode-badge">⚡ Hybrid AI</span>
  </div>
  <div style="display:flex; gap:10px; align-items:center; flex-wrap:wrap;">
    <div class="badge" id="llm-badge"><span class="dot" id="llm-dot"></span> AI Compute: <span id="llm-text">Checking...</span></div>
    <button class="btn" onclick="openCombatTracker()" style="padding:6px 10px; font-size:12px; background:#7c3aed;" title="Open the combat tracker in its own window">⚔️ Combat Tracker</button>
    <button class="btn amber" onclick="openSetupWizard()" style="padding:6px 10px; font-size:12px;">🧙 Setup Wizard</button>
  </div>
</header>

<!-- RULEBOOK INDEXING PROGRESS (shown only while indexing runs) -->
<div id="rules-index-banner" style="display:none; padding:8px 20px; background:#0b1220; border-bottom:1px solid #1e3a5f; font-size:12px; color:#bae6fd;">
  <div style="display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap;">
    <span id="rules-index-label">📚 Indexing rulebooks…</span>
    <span id="rules-index-pct" style="font-weight:700;">0%</span>
  </div>
  <div style="height:6px; background:#1e293b; border-radius:4px; margin-top:5px; overflow:hidden;">
    <div id="rules-index-bar" style="height:100%; width:0%; background:linear-gradient(90deg,#38bdf8,#10b981); transition:width .4s;"></div>
  </div>
  <div id="rules-index-detail" style="margin-top:4px; color:var(--muted); font-size:11px;"></div>
</div>

<!-- FIRST-RUN SETUP WIZARD MODAL -->
<div id="setup-wizard-modal" style="display:none; position:fixed; inset:0; background:rgba(3,7,18,0.88); z-index:9999; overflow-y:auto; padding:24px;">
  <div class="card" style="max-width:860px; margin:20px auto; border-color:var(--accent); box-shadow:0 20px 50px rgba(0,0,0,0.6);">
    <div style="display:flex; justify-content:space-between; align-items:center;">
      <h2 style="margin:0; color:#c4b5fd;">🧙 TTRPG AI Hub — First-Run Setup Wizard</h2>
      <button class="btn secondary" style="padding:4px 10px;" onclick="closeSetupWizard()">✖ Close</button>
    </div>
    <p style="font-size:13px; color:var(--muted); margin:6px 0 14px 0;">
      Configure how your AI Hub runs and drop your owned rulebook PDFs to unlock rulebook-cited DM Companion answers. Data Folder: <code id="wiz-data-dir"></code>
    </p>

    <div class="grid-3" style="gap:10px; margin-bottom:14px;">
      <div class="card" style="margin:0; padding:12px; border-color:#10b981; cursor:pointer;" onclick="selectWizardMode('local')">
        <label style="margin:0; display:flex; align-items:center; gap:6px; color:#6ee7b7; font-size:13px; cursor:pointer;">
          <input type="radio" name="wiz-mode" value="local" style="width:auto;"> 🏠 1. Fully Local AI
        </label>
        <div style="font-size:11px; color:var(--muted); margin-top:4px;">100% offline using Ollama (<code>qwen2.5:7b</code>).</div>
      </div>
      <div class="card" style="margin:0; padding:12px; border-color:#38bdf8; cursor:pointer;" onclick="selectWizardMode('cloud')">
        <label style="margin:0; display:flex; align-items:center; gap:6px; color:#7dd3fc; font-size:13px; cursor:pointer;">
          <input type="radio" name="wiz-mode" value="cloud" style="width:auto;"> ☁️ 2. Fully Cloud AI
        </label>
        <div style="font-size:11px; color:var(--muted); margin-top:4px;">No GPU needed. Uses ChatGPT, Claude, or Gemini.</div>
      </div>
      <div class="card" style="margin:0; padding:12px; border-color:#f59e0b; cursor:pointer;" onclick="selectWizardMode('hybrid')">
        <label style="margin:0; display:flex; align-items:center; gap:6px; color:#fde68a; font-size:13px; cursor:pointer;">
          <input type="radio" name="wiz-mode" value="hybrid" checked style="width:auto;"> ⚡ 3. Hybrid Mode
        </label>
        <div style="font-size:11px; color:var(--muted); margin-top:4px;">Local primary with Cloud fallback (or Cloud primary + Local fallback).</div>
      </div>
    </div>

    <div id="wiz-local-box" class="card" style="padding:12px; background:#0b0f19; margin-bottom:12px;">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
        <div>
          <b>🦙 Local Runtime (Ollama)</b> — <span id="wiz-ollama-status" style="color:var(--muted);">Checking...</span>
        </div>
        <div style="display:flex; gap:6px; align-items:center;">
          <input id="wiz-ollama-model" value="qwen2.5:7b" style="width:140px; padding:5px 8px; font-size:12px;">
          <button class="btn secondary" style="padding:5px 10px; font-size:12px;" onclick="pullOllamaFromWizard()">⬇️ Pull Qwen Model</button>
        </div>
      </div>
      <div id="wiz-ollama-pull" style="font-size:11px; color:#fde68a; margin-top:6px;"></div>
    </div>

    <div id="wiz-cloud-box" class="card" style="padding:12px; background:#0b0f19; margin-bottom:12px;">
      <b style="display:block; margin-bottom:8px;">☁️ Cloud AI Providers (ChatGPT • Claude • Gemini)</b>
      <div class="grid-2" style="gap:8px;">
        <div>
          <label style="margin-top:0;">Primary Cloud Provider</label>
          <select id="wiz-cloud-provider">
            <option value="gemini">Google Gemini (gemini-2.5-flash)</option>
            <option value="openai">OpenAI ChatGPT (gpt-4o-mini / gpt-image-1)</option>
            <option value="anthropic">Anthropic Claude (claude-sonnet-4-5)</option>
          </select>
        </div>
        <div>
          <label style="margin-top:0;">Gemini API Key</label>
          <input type="password" id="wiz-gemini-key" placeholder="AIzaSy..." oninput="refreshWizardContextSoon()">
        </div>
        <div>
          <label style="margin-top:0;">OpenAI API Key (ChatGPT)</label>
          <input type="password" id="wiz-openai-key" placeholder="sk-..." oninput="refreshWizardContextSoon()">
        </div>
        <div>
          <label style="margin-top:0;">Anthropic API Key (Claude)</label>
          <input type="password" id="wiz-anthropic-key" placeholder="sk-ant-..." oninput="refreshWizardContextSoon()">
        </div>
      </div>
    </div>

    <div id="wiz-context-box" class="card" style="padding:12px; background:#0b0f19; margin-bottom:12px; border-color:#f59e0b;">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
        <b>🧠 Context Size Check</b>
        <button class="btn secondary" style="padding:4px 10px; font-size:11px;" onclick="refreshWizardContext(true)">🔄 Check Local Model</button>
      </div>
      <div id="wiz-context-body" style="font-size:12px; margin-top:6px; color:var(--muted);">Checking...</div>
    </div>

    <div class="card" style="padding:12px; background:#0b0f19; margin-bottom:14px;">
      <b style="display:block; margin-bottom:6px;">📚 Owned Rulebooks Check (Unlocks DM Companion Per System)</b>
      <div class="grid-3" style="gap:8px;">
        <div style="padding:8px; border:1px solid var(--border); border-radius:6px;">
          <div style="font-size:12px; font-weight:700;">💣 DCC TTRPG</div>
          <div id="wiz-rb-dcc" style="font-size:11px; margin:4px 0;">Checking...</div>
          <input type="file" accept=".pdf" onchange="uploadRulebookPdf('dcc', this)" style="font-size:10px; padding:3px;">
        </div>
        <div style="padding:8px; border:1px solid var(--border); border-radius:6px;">
          <div style="font-size:12px; font-weight:700;">🐉 D&amp;D 5e</div>
          <div id="wiz-rb-dnd5e" style="font-size:11px; margin:4px 0;">Checking...</div>
          <input type="file" accept=".pdf" onchange="uploadRulebookPdf('dnd5e', this)" style="font-size:10px; padding:3px;">
        </div>
        <div style="padding:8px; border:1px solid var(--border); border-radius:6px;">
          <div style="font-size:12px; font-weight:700;">🚀 SW5e</div>
          <div id="wiz-rb-sw5e" style="font-size:11px; margin:4px 0;">Checking...</div>
          <input type="file" accept=".pdf" onchange="uploadRulebookPdf('sw5e', this)" style="font-size:10px; padding:3px;">
        </div>
      </div>
    </div>

    <div style="display:flex; justify-content:flex-end; gap:10px;">
      <button class="btn" style="background:#10b981; color:#042f2e; font-weight:700;" onclick="saveAndFinishWizard()">✅ Save &amp; Launch Hub</button>
    </div>
  </div>
</div>

<nav>
  <button class="active" onclick="switchTab('chat', this)">💬 DM Assistant</button>
  <button id="nav-btn-dcc" onclick="switchTab('dcc', this)" title="Dungeon Crawler Carl">💣 DCC Sheet &amp; Journal</button>
  <button id="nav-btn-sw5e" onclick="switchTab('sw5e', this)">🚀 SW5e Sheet &amp; Ship</button>
  <button id="nav-btn-dnd5e" onclick="switchTab('dnd5e', this)">🐉 D&amp;D 5e Sheet</button>
  <button id="nav-btn-campaign" onclick="switchTab('campaign', this)">🗺️ Campaign Organizer</button>
  <button onclick="switchTab('models', this)">📦 Models & Settings</button>
</nav>

<main>
  <!-- TAB: DM ASSISTANT CHAT -->
  <section id="tab-chat" class="tab active">
    <div class="card">
      <h3 style="margin:0 0 6px 0;">💬 DM Assistant</h3>
      <p style="font-size:13px; color:var(--muted); margin-top:0;">
        Ask rules questions with <b>🧙 DM Companion Mode</b> (answers cite your rulebook PDFs), or build characters for Session 0 with <code>/dcc</code>, <code>/sw5e</code>, or <code>/dnd5e</code>.
      </p>
      <div class="chat-box" id="chat-box">
        <div class="msg assistant">Ready!<br>• <b>Rules questions:</b> turn on <b>🧙 DM Companion Mode</b>, pick the system, and ask (e.g. <i>"How do loot boxes work?"</i>).<br>• <b>Session 0:</b> tick <b>🎲 DCC Session 0</b> (or 🚀 SW5e / 🐉 5e) and describe the character you want. I'll fill in the sheet as we go.<br>• <b>Portraits:</b> upload one on the character sheet tab and it's placed in the exported PDF.</div>
      </div>

      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin-bottom:8px; padding:8px 12px; background:#0b0f19; border:1px solid #10b981; border-radius:8px;">
        <div style="display:flex; gap:14px; flex-wrap:wrap; align-items:center;">
          <label style="display:flex; align-items:center; gap:6px; margin:0; color:#fde68a; font-size:12px; font-weight:700; cursor:pointer;">
            <input type="checkbox" id="chat-dm-mode" style="width:auto;" onchange="onChatModeToggle('dm')">
            🧙 DM Companion Mode
          </label>
          <select id="chat-dm-system" style="width:auto; padding:4px 8px; font-size:12px; border-color:#f59e0b;" onchange="updateChatContextBanner()">
            <option value="dnd5e">🐉 D&amp;D 5e Rules</option>
            <option value="sw5e">🚀 SW5e Rules</option>
            <option value="dcc">💣 Dungeon Crawler Carl Rules</option>
          </select>
          <label style="display:flex; align-items:center; gap:6px; margin:0; color:#6ee7b7; font-size:12px; font-weight:600; cursor:pointer;">
            <input type="checkbox" id="chat-dcc-mode" style="width:auto;" onchange="onChatModeToggle('dcc')">
            🎲 DCC Session 0
          </label>
          <label style="display:flex; align-items:center; gap:6px; margin:0; color:#38bdf8; font-size:12px; font-weight:600; cursor:pointer;">
            <input type="checkbox" id="chat-sw5e-mode" style="width:auto;" onchange="onChatModeToggle('sw5e')">
            🚀 SW5e Session 0
          </label>
          <label style="display:flex; align-items:center; gap:6px; margin:0; color:#fca5a5; font-size:12px; font-weight:600; cursor:pointer;">
            <input type="checkbox" id="chat-dnd5e-mode" style="width:auto;" onchange="onChatModeToggle('dnd5e')">
            🐉 5e Session 0
          </label>
        </div>
        <div style="display:flex; gap:6px; flex-wrap:wrap; align-items:center;">
          <span id="rules-rag-status" style="font-size:11px; color:var(--muted);">📚 Rules: checking...</span>
          <button type="button" class="btn secondary" style="padding:4px 8px; font-size:11px;" onclick="reindexRulesNow()" title="Scan Rules folder for new or updated PDFs">🔄 Re-Index</button>
          <button type="button" class="btn secondary" style="padding:4px 9px; font-size:11px; border-color:#10b981; color:#a7f3d0;" onclick="prefillDccPrompt()">✨ /dcc</button>
          <button type="button" class="btn secondary" style="padding:4px 9px; font-size:11px; border-color:#38bdf8; color:#bae6fd;" onclick="prefillSw5ePrompt()">✨ /sw5e</button>
          <button type="button" class="btn secondary" style="padding:4px 9px; font-size:11px; border-color:#ef4444; color:#fecaca;" onclick="prefillDnd5ePrompt()">✨ /dnd5e</button>
        </div>
      </div>

      <div id="chat-context-warning" style="display:none; margin-bottom:8px; padding:8px 12px; border-radius:8px; font-size:12px;"></div>

      <div class="row">
        <input type="text" id="chat-input" placeholder="Ask a rules or encounter question, or type '/dm ...', '/dcc ...', '/sw5e ...', '/dnd5e ...'" onkeydown="if(event.key==='Enter') sendChat()">
        <button class="btn" id="btn-chat-send" onclick="sendChat()" style="max-width:140px;">Send</button>
      </div>
    </div>
  </section>

  <!-- TAB: DCC SHEET & JOURNAL -->
  <section id="tab-dcc" class="tab">
    <div class="card" style="margin-bottom:14px; border-color:#10b981;">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
        <div>
          <h3 style="margin:0; color:#6ee7b7;">💣 Dungeon Crawler Carl — Session 0 Sheet &amp; Journal Builder</h3>
          <div style="font-size:12px; color:var(--muted); margin-top:4px;">
            Chat in <b>💬 DM Assistant</b> with <code>/dcc</code> (or toggle DCC Session 0) to auto-fill, tweak stats/attacks/skills here, upload a portrait, and export print-ready PDFs.
          </div>
        </div>
        <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
          <select id="dcc-saved-select" onchange="loadSelectedDccCharacter()" style="width:auto; min-width:180px;">
            <option value="">-- New Crawler --</option>
          </select>
          <button class="btn secondary" onclick="newDccCharacter()">🆕 New</button>
          <button class="btn" onclick="saveDccCharacter()">💾 Save</button>
          <button class="btn secondary" style="color:#fca5a5;" onclick="deleteDccCharacter()">🗑️ Delete</button>
        </div>
      </div>
    </div>

    <div class="grid-2">
      <!-- LEFT COLUMN: IDENTITY, STATS, VITALS, PORTRAIT -->
      <div>
        <div class="card" style="margin-bottom:14px;">
          <h3>1. Identity &amp; Meta</h3>
          <div class="grid-2" style="gap:8px;">
            <div><label>Crawler Name</label><input id="dcc-name" placeholder="Carl"></div>
            <div><label>Race</label><input id="dcc-race" value="Human"></div>
            <div><label>Gender / Pronouns</label><input id="dcc-gender" placeholder="He/Him"></div>
            <div><label>Class</label><input id="dcc-class" value="None"></div>
            <div><label>Level</label><input id="dcc-level" value="0"></div>
            <div><label>Crawler Number</label><input id="dcc-number" placeholder="4122"></div>
            <div><label>Floor</label><input id="dcc-floor" value="1"></div>
            <div><label>Size</label><input id="dcc-size" value="Medium"></div>
            <div><label>Move</label><input id="dcc-move" value="20 ft"></div>
            <div><label>Step</label><input id="dcc-step" value="10 ft"></div>
            <div><label>AI Favor</label><input id="dcc-aifavor" value="1"></div>
            <div><label>Popularity</label><input type="number" id="dcc-popularity" value="0" title="Starts at none; gained through play (rulebook p112, p279)"></div>
          </div>
        </div>

        <div class="card" style="margin-bottom:14px;">
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <h3 style="margin:0;">2. Core Stats &amp; Vitals</h3>
            <button class="btn secondary" style="padding:4px 10px; font-size:11px;" onclick="recalcDccCharacter()">🧮 Recalculate</button>
          </div>
          <table style="width:100%; border-collapse:collapse; margin-top:10px; font-size:12px;">
            <thead>
              <tr style="color:var(--muted); text-align:left; border-bottom:1px solid var(--border);">
                <th style="padding:4px;">Stat</th><th style="padding:4px;">Unenhanced</th><th style="padding:4px;">Enhanced</th><th style="padding:4px;">Mod</th>
              </tr>
            </thead>
            <tbody>
              <tr><td><b>STR</b></td><td><input type="number" id="dcc-str-un" value="4" onchange="recalcDccCharacter()"></td><td><input type="number" id="dcc-str-en" value="4" onchange="recalcDccCharacter()"></td><td><input id="dcc-str-mod" value="+2" readonly style="width:55px; text-align:center; background:#0b0f19; color:#6ee7b7;"></td></tr>
              <tr><td><b>INT</b></td><td><input type="number" id="dcc-int-un" value="4" onchange="recalcDccCharacter()"></td><td><input type="number" id="dcc-int-en" value="4" onchange="recalcDccCharacter()"></td><td><input id="dcc-int-mod" value="+2" readonly style="width:55px; text-align:center; background:#0b0f19; color:#6ee7b7;"></td></tr>
              <tr><td><b>CON</b></td><td><input type="number" id="dcc-con-un" value="4" onchange="recalcDccCharacter()"></td><td><input type="number" id="dcc-con-en" value="4" onchange="recalcDccCharacter()"></td><td><input id="dcc-con-mod" value="+2" readonly style="width:55px; text-align:center; background:#0b0f19; color:#6ee7b7;"></td></tr>
              <tr><td><b>DEX</b></td><td><input type="number" id="dcc-dex-un" value="4" onchange="recalcDccCharacter()"></td><td><input type="number" id="dcc-dex-en" value="4" onchange="recalcDccCharacter()"></td><td><input id="dcc-dex-mod" value="+2" readonly style="width:55px; text-align:center; background:#0b0f19; color:#6ee7b7;"></td></tr>
              <tr><td><b>CHA</b></td><td><input type="number" id="dcc-cha-un" value="4" onchange="recalcDccCharacter()"></td><td><input type="number" id="dcc-cha-en" value="4" onchange="recalcDccCharacter()"></td><td><input id="dcc-cha-mod" value="+2" readonly style="width:55px; text-align:center; background:#0b0f19; color:#6ee7b7;"></td></tr>
            </tbody>
          </table>

          <div style="margin-top:10px;">
            <label style="display:flex; justify-content:space-between;">
              <span>Health Bar <span style="color:var(--muted); font-weight:400;">(10 slots × CON mod; click a slot to mark damage)</span></span>
              <span id="dcc-hb-summary" style="color:#6ee7b7;"></span>
            </label>
            <input type="hidden" id="dcc-hb-lost" value="0">
            <div id="dcc-hb-bar" style="display:grid; grid-template-columns:repeat(10, 1fr); gap:3px; margin-top:4px;"></div>
          </div>
          <div class="grid-3" style="gap:8px; margin-top:10px;">
            <div><label>Evade (d20 + DEX + Buffs)</label><input id="dcc-evade-tot" value="+2" readonly style="background:#0b0f19; color:#6ee7b7;"></div>
            <div><label>Mana Current</label><input type="number" id="dcc-mana-cur" value="4"></div>
            <div><label>Mana Max (= INT score)</label><input type="number" id="dcc-mana-max" value="4" readonly style="background:#0b0f19; color:#6ee7b7;"></div>
            <div><label>Evade Buffs</label><input type="number" id="dcc-evade-buff" value="0" onchange="recalcDccCharacter()"></div>
            <div><label>DR Armor</label><input type="number" id="dcc-dr-armor" value="0" onchange="recalcDccCharacter()"></div>
            <div><label>DR Buffs</label><input type="number" id="dcc-dr-buff" value="0" onchange="recalcDccCharacter()"></div>
            <div><label>DR Total</label><input type="number" id="dcc-dr-tot" value="0" readonly style="background:#0b0f19; color:#6ee7b7;"></div>
          </div>

          <div style="margin-top:10px;">
            <label>External Buffs (Max 3)</label>
            <div class="grid-3" style="gap:6px;">
              <input id="dcc-buff-1" placeholder="Buff 1">
              <input id="dcc-buff-2" placeholder="Buff 2">
              <input id="dcc-buff-3" placeholder="Buff 3">
            </div>
          </div>
        </div>

        <div class="card">
          <h3>3. Character Portrait (Journal Page 3 Green Border &amp; Sheet Page 1)</h3>
          <div style="display:flex; gap:12px; align-items:flex-start; flex-wrap:wrap;">
            <div style="width:120px; height:170px; border:2px solid #41ad49; border-radius:6px; background:#0b0f19; display:flex; align-items:center; justify-content:center; overflow:hidden;">
              <img id="dcc-portrait-preview" src="" style="max-width:100%; max-height:100%; object-fit:contain; display:none;">
              <span id="dcc-portrait-empty" style="font-size:11px; color:var(--muted); text-align:center; padding:6px;">No portrait selected</span>
            </div>
            <div style="flex:1; min-width:200px;">
              <label>Portrait Disk Path</label>
              <input id="dcc-portrait-path" placeholder="Upload a portrait or pick a previous upload...">
              <div style="display:flex; gap:8px; margin-top:8px; flex-wrap:wrap;">
                <label class="btn secondary" style="margin:0; cursor:pointer;">📤 Upload Portrait<input type="file" accept="image/png,image/jpeg,image/webp" style="display:none;" onchange="uploadPortraitFile(this, setDccPortraitPath)"></label>
                <button class="btn secondary" onclick="refreshDccPortraitGallery()">🖼️ Previous Uploads</button>
                <button class="btn secondary" style="color:#fca5a5;" onclick="clearDccPortrait()">✖ Clear</button>
              </div>
              <div id="dcc-portrait-gallery" style="display:flex; gap:6px; flex-wrap:wrap; margin-top:8px; max-height:140px; overflow-y:auto;"></div>
            </div>
          </div>
        </div>
      </div>

      <!-- RIGHT COLUMN: ATTACKS, SKILLS, GEAR, EXPORT -->
      <div>
        <div class="card" style="margin-bottom:14px;">
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <h3 style="margin:0;">4. Attacks (Sheet Page 1 &amp; Journal Page 5)</h3>
            <button class="btn secondary" style="padding:4px 10px; font-size:11px;" onclick="addDccAttackRow()">+ Add Attack</button>
          </div>
          <div id="dcc-attacks-list" style="margin-top:8px; display:flex; flex-direction:column; gap:6px;"></div>
        </div>

        <div class="card" style="margin-bottom:14px;">
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <h3 style="margin:0;">5. Trained Skills (Rank 1+ Only)</h3>
            <button class="btn secondary" style="padding:4px 10px; font-size:11px;" onclick="addDccSkillRow()">+ Add Skill</button>
          </div>
          <div id="dcc-skills-list" style="margin-top:8px; display:flex; flex-direction:column; gap:6px;"></div>
        </div>

        <div class="card" style="margin-bottom:14px;">
          <h3>6. Gear &amp; Backstory</h3>
          <div class="grid-3" style="gap:6px;">
            <div><label>Head</label><input id="dcc-gear-head"></div>
            <div><label>Torso</label><input id="dcc-gear-torso"></div>
            <div><label>Arms</label><input id="dcc-gear-arms"></div>
            <div><label>Hands</label><input id="dcc-gear-hands"></div>
            <div><label>Legs</label><input id="dcc-gear-legs"></div>
            <div><label>Feet</label><input id="dcc-gear-feet"></div>
          </div>
          <label style="margin-top:6px;">Accessories (Max 10)</label>
          <input id="dcc-gear-acc">
          <div class="grid-3" style="gap:6px; margin-top:6px;">
            <div><label>Past Trauma</label><input id="dcc-trauma"></div>
            <div><label>Loose Ends</label><input id="dcc-loose"></div>
            <div><label>Regrets</label><input id="dcc-regrets"></div>
          </div>
          <label style="margin-top:6px;">Notes</label>
          <textarea id="dcc-notes" rows="2"></textarea>
        </div>

        <div class="card" style="margin-bottom:14px; border-color:#8b5cf6;">
          <h3>7. Export Printable PDFs (Session 0)</h3>
          <div style="display:flex; gap:10px; flex-wrap:wrap; align-items:center;">
            <button class="btn" style="background:#10b981; color:#042f2e; font-weight:700;" onclick="exportDccPdfs(true, true)">📄 Export Both (Sheet + Journal PDF)</button>
            <button class="btn secondary" onclick="exportDccPdfs(true, false)">📄 Sheet Only</button>
            <button class="btn secondary" onclick="exportDccPdfs(false, true)">📘 Journal Only</button>
          </div>
          <div id="dcc-export-status" style="margin-top:10px; font-size:12px;"></div>
        </div>

        <details class="card">
          <summary style="cursor:pointer; font-weight:600; color:#c4b5fd;">⚙️ Rulebook Table 2 Mod Brackets &amp; Vital Formulas</summary>
          <div style="font-size:11px; color:var(--muted); margin:8px 0;">
            Verified from rules: <code>4-5 → +2</code>. Adjust remaining brackets/formulas against Rulebook p. 57 if needed:
          </div>
          <textarea id="dcc-rules-json" rows="8" style="font-family:monospace; font-size:11px;"></textarea>
          <button class="btn secondary" style="margin-top:8px;" onclick="saveDccRulesConfig()">💾 Save Rulebook Config</button>
        </details>
      </div>
    </div>
  </section>

  <!-- TAB: SW5E CHARACTER & STARSHIP -->
  <section id="tab-sw5e" class="tab">
    <div class="card" style="margin-bottom:14px; border-color:#38bdf8;">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
        <div>
          <h3 style="margin:0; color:#7dd3fc;">🚀 Star Wars 5e (SW5e) — Character &amp; Separate Starship Builder</h3>
          <div style="font-size:12px; color:var(--muted); margin-top:4px;">
            Chat in <b>💬 Agent Chat</b> with <code>/sw5e</code> (or toggle SW5e Mode) to generate a Character &amp; Starship, refine stats below, and export both separate fillable PDFs.
          </div>
        </div>
        <div style="display:flex; gap:8px; flex-wrap:wrap;">
          <button class="btn" style="background:#38bdf8; color:#082f49; font-weight:700;" onclick="exportSw5ePdfs(true, true)">📄 Export Both (Character + Ship PDFs)</button>
        </div>
      </div>
      <div id="sw5e-export-status" style="margin-top:8px; font-size:12px;"></div>
    </div>

    <div class="grid-2">
      <!-- LEFT: SW5E CHARACTER SHEET -->
      <div>
        <div class="card" style="margin-bottom:14px;">
          <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:10px;">
            <h3 style="margin:0; color:#7dd3fc;">🧑 SW5e Character Sheet</h3>
            <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap;">
              <select id="sw5e-char-select" onchange="loadSelectedSw5eChar()" style="width:auto; min-width:150px;">
                <option value="">-- New Character --</option>
              </select>
              <button class="btn secondary" style="padding:6px 10px;" onclick="newSw5eChar()">🆕</button>
              <button class="btn" style="padding:6px 10px;" onclick="saveSw5eChar()">💾 Save</button>
              <button class="btn secondary" style="padding:6px 10px; color:#fca5a5;" onclick="deleteSw5eChar()">🗑️</button>
            </div>
          </div>

          <div class="grid-3" style="gap:8px;">
            <div><label>Character Name</label><input id="sw5e-c-name" placeholder="Kaelen Voss"></div>
            <div><label>Species</label><input id="sw5e-c-species" value="Human"></div>
            <div><label>Class</label><input id="sw5e-c-class" value="Operative"></div>
            <div><label>Level</label><input type="number" id="sw5e-c-level" value="1" min="1" max="20" onchange="recalcSw5eChar()"></div>
            <div><label>Background</label><input id="sw5e-c-bg" value="Scoundrel"></div>
            <div><label>Alignment</label><input id="sw5e-c-align" value="Balanced/Gray"></div>
            <div><label>Size</label><input id="sw5e-c-size" value="Medium"></div>
            <div><label>Speed</label><input id="sw5e-c-speed" value="30 ft."></div>
            <div><label>Deployment Role</label><input id="sw5e-c-role" value="Pilot (Rank 0)"></div>
            <div><label>Starting Feat</label><input id="sw5e-c-feat" placeholder="Charmer"></div>
            <div><label>Credits (cr)</label><input id="sw5e-c-credits" value="1000"></div>
            <div><label>Player Name</label><input id="sw5e-c-player"></div>
          </div>

          <div style="display:flex; justify-content:space-between; align-items:center; margin-top:12px;">
            <b style="font-size:12px; color:#c4b5fd;">Ability Scores (Mod = ⌊(Score−10)/2⌋)</b>
            <button class="btn secondary" style="padding:3px 9px; font-size:11px;" onclick="recalcSw5eChar()">🧮 Recalculate</button>
          </div>
          <div class="grid-3" style="gap:6px; margin-top:6px;">
            <div><label>STR (<span id="sw5e-c-str-m">+0</span>)</label><input type="number" id="sw5e-c-str" value="10" onchange="recalcSw5eChar()"></div>
            <div><label>DEX (<span id="sw5e-c-dex-m">+2</span>)</label><input type="number" id="sw5e-c-dex" value="15" onchange="recalcSw5eChar()"></div>
            <div><label>CON (<span id="sw5e-c-con-m">+2</span>)</label><input type="number" id="sw5e-c-con" value="14" onchange="recalcSw5eChar()"></div>
            <div><label>INT (<span id="sw5e-c-int-m">+1</span>)</label><input type="number" id="sw5e-c-int" value="12" onchange="recalcSw5eChar()"></div>
            <div><label>WIS (<span id="sw5e-c-wis-m">+0</span>)</label><input type="number" id="sw5e-c-wis" value="10" onchange="recalcSw5eChar()"></div>
            <div><label>CHA (<span id="sw5e-c-cha-m">+1</span>)</label><input type="number" id="sw5e-c-cha" value="13" onchange="recalcSw5eChar()"></div>
          </div>

          <div class="grid-3" style="gap:8px; margin-top:8px;">
            <div><label>AC</label><input type="number" id="sw5e-c-ac" value="13"></div>
            <div><label>HP Current / Max</label><div class="row" style="gap:4px;"><input type="number" id="sw5e-c-hpcur" value="10"><input type="number" id="sw5e-c-hpmax" value="10"></div></div>
            <div><label>Hit Dice</label><input id="sw5e-c-hd" value="1d8"></div>
            <div><label>Force Points</label><input type="number" id="sw5e-c-fp" value="0"></div>
            <div><label>Tech Points</label><input type="number" id="sw5e-c-tp" value="0"></div>
            <div><label>Armor Notes</label><input id="sw5e-c-armor" value="Combat Suit"></div>
          </div>

          <div style="display:flex; justify-content:space-between; align-items:center; margin-top:12px;">
            <b style="font-size:12px; color:#c4b5fd;">Weapons (Blasters / Vibroweapons / Lightweapons)</b>
            <button class="btn secondary" style="padding:3px 9px; font-size:11px;" onclick="addSw5eCharWeapon()">+ Weapon</button>
          </div>
          <div id="sw5e-c-weapons" style="display:flex; flex-direction:column; gap:5px; margin-top:6px;"></div>

          <div class="grid-2" style="gap:8px; margin-top:8px;">
            <div><label>Skill Proficiencies (comma-separated)</label><input id="sw5e-c-skills" value="Piloting, Stealth, Perception, Deception"></div>
            <div><label>Save Proficiencies (comma-separated)</label><input id="sw5e-c-saves" value="DEX, INT"></div>
          </div>
          <label>Languages</label><input id="sw5e-c-langs" value="Galactic Basic">
          <div class="grid-2" style="gap:8px; margin-top:6px;">
            <div><label>Features &amp; Traits (1 per line)</label><textarea id="sw5e-c-features" rows="3"></textarea></div>
            <div><label>Equipment &amp; Powers (1 per line)</label><textarea id="sw5e-c-equip" rows="3"></textarea></div>
          </div>
          <button class="btn secondary" style="width:100%; margin-top:10px; border-color:#38bdf8; color:#bae6fd;" onclick="exportSw5ePdfs(true, false)">📄 Export Character PDF Only</button>
        </div>
      </div>

      <!-- RIGHT: SW5E STARSHIP SHEET -->
      <div>
        <div class="card" style="margin-bottom:14px;">
          <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:10px;">
            <h3 style="margin:0; color:#fde68a;">🛸 SW5e Starship Sheet</h3>
            <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap;">
              <select id="sw5e-ship-select" onchange="loadSelectedSw5eShip()" style="width:auto; min-width:150px;">
                <option value="">-- New Starship --</option>
              </select>
              <button class="btn secondary" style="padding:6px 10px;" onclick="newSw5eShip()">🆕</button>
              <button class="btn" style="padding:6px 10px;" onclick="saveSw5eShip()">💾 Save</button>
              <button class="btn secondary" style="padding:6px 10px; color:#fca5a5;" onclick="deleteSw5eShip()">🗑️</button>
            </div>
          </div>

          <div class="grid-3" style="gap:8px;">
            <div><label>Ship Name</label><input id="sw5e-s-name" placeholder="The Kessel Runner"></div>
            <div>
              <label>Size Category</label>
              <select id="sw5e-s-size" onchange="recalcSw5eShip()">
                <option value="Tiny">Tiny (10 mods)</option>
                <option value="Small">Small (20 mods)</option>
                <option value="Medium" selected>Medium (30 mods)</option>
                <option value="Large">Large (50 mods)</option>
                <option value="Huge">Huge (60 mods)</option>
                <option value="Gargantuan">Gargantuan (70 mods)</option>
              </select>
            </div>
            <div><label>Tier (0–5)</label><input type="number" id="sw5e-s-tier" value="0" min="0" max="5" onchange="recalcSw5eShip()"></div>
            <div><label>Model / Chassis</label><input id="sw5e-s-model" value="YT-1300f Light Freighter"></div>
            <div><label>Manufacturer</label><input id="sw5e-s-mfg" value="Corellian Engineering Corp."></div>
            <div><label>Role Specialization (Tier 2+)</label><input id="sw5e-s-role" value="None (Tier 0)"></div>
            <div><label>Flying Speed</label><input id="sw5e-s-fly" value="300 ft."></div>
            <div><label>Turning Speed</label><input id="sw5e-s-turn" value="200 ft."></div>
            <div><label>Hyperdrive Class</label><input id="sw5e-s-hyper" value="Class 2.0 (Backup 12)"></div>
          </div>

          <div style="display:flex; justify-content:space-between; align-items:center; margin-top:12px;">
            <b style="font-size:12px; color:#fde68a;">Starship Ability Scores</b>
            <button class="btn secondary" style="padding:3px 9px; font-size:11px;" onclick="recalcSw5eShip()">🧮 Recalculate</button>
          </div>
          <div class="grid-3" style="gap:6px; margin-top:6px;">
            <div><label>STR (<span id="sw5e-s-str-m">+2</span>)</label><input type="number" id="sw5e-s-str" value="14" onchange="recalcSw5eShip()"></div>
            <div><label>DEX (<span id="sw5e-s-dex-m">+1</span>)</label><input type="number" id="sw5e-s-dex" value="12" onchange="recalcSw5eShip()"></div>
            <div><label>CON (<span id="sw5e-s-con-m">+2</span>)</label><input type="number" id="sw5e-s-con" value="14" onchange="recalcSw5eShip()"></div>
            <div><label>INT (<span id="sw5e-s-int-m">+1</span>)</label><input type="number" id="sw5e-s-int" value="12" onchange="recalcSw5eShip()"></div>
            <div><label>WIS (<span id="sw5e-s-wis-m">+0</span>)</label><input type="number" id="sw5e-s-wis" value="10" onchange="recalcSw5eShip()"></div>
            <div><label>CHA (<span id="sw5e-s-cha-m">+0</span>)</label><input type="number" id="sw5e-s-cha" value="10" onchange="recalcSw5eShip()"></div>
          </div>

          <div class="grid-3" style="gap:8px; margin-top:8px;">
            <div><label>AC / DR</label><div class="row" style="gap:4px;"><input type="number" id="sw5e-s-ac" value="14"><input id="sw5e-s-dr" value="4"></div></div>
            <div><label>Hull (HP Cur / Max)</label><div class="row" style="gap:4px;"><input type="number" id="sw5e-s-hpcur" value="36"><input type="number" id="sw5e-s-hpmax" value="36"></div></div>
            <div><label>Shields (SP Cur / Max)</label><div class="row" style="gap:4px;"><input type="number" id="sw5e-s-spcur" value="36"><input type="number" id="sw5e-s-spmax" value="36"></div></div>
            <div><label>Hull Dice</label><input id="sw5e-s-hd" value="3d8"></div>
            <div><label>Shield Dice</label><input id="sw5e-s-sd" value="3d8"></div>
            <div><label>Mod Cap / Max Suites</label><input id="sw5e-s-caps" value="30 / 7" readonly style="background:#0b0f19; color:#fde68a;"></div>
          </div>

          <div style="display:flex; justify-content:space-between; align-items:center; margin-top:12px;">
            <b style="font-size:12px; color:#fde68a;">Ship Armaments (Up to 4)</b>
            <button class="btn secondary" style="padding:3px 9px; font-size:11px;" onclick="addSw5eShipWeapon()">+ Hardpoint</button>
          </div>
          <div id="sw5e-s-weapons" style="display:flex; flex-direction:column; gap:5px; margin-top:6px;"></div>

          <div style="display:flex; justify-content:space-between; align-items:center; margin-top:12px;">
            <b style="font-size:12px; color:#fde68a;">Crew Assignments (Page 4)</b>
            <button class="btn secondary" style="padding:3px 9px; font-size:11px;" onclick="addSw5eCrewRow()">+ Crew</button>
          </div>
          <div id="sw5e-s-crew" style="display:flex; flex-direction:column; gap:5px; margin-top:6px;"></div>

          <label>Installed Modifications &amp; Suites (1 per line: Name | Type | Price | Notes)</label>
          <textarea id="sw5e-s-mods" rows="3" placeholder="Smuggler's Compartment | Suite | 5,000 cr | Hidden cargo"></textarea>

          <button class="btn secondary" style="width:100%; margin-top:10px; border-color:#f59e0b; color:#fde68a;" onclick="exportSw5ePdfs(false, true)">🛸 Export Starship PDF Only</button>
        </div>
      </div>
    </div>
  </section>

  <!-- TAB: CAMPAIGN ORGANIZER (DCC CRAWLOPS) -->
  <section id="tab-campaign" class="tab">
    <div class="card" style="margin-bottom:14px; border-color:#f59e0b;">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
        <div>
          <h3 style="margin:0; color:#fde68a;">🗺️ Multi-System Campaign Organizer (DCC • D&amp;D 5e • SW5e)</h3>
          <div style="font-size:12px; color:var(--muted); margin-top:4px;">
            Saved in <code>campaign_ops.db</code>, with Markdown notes written to <code id="camp-vault-path-label">campaign_vault/</code>. Switch rulesets to manage Hubs, Nodes, Beats, Entities, and Loot.
          </div>
        </div>
        <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
          <select id="camp-system" onchange="switchCampaignSystem()" style="width:auto; font-weight:700; border-color:#f59e0b; color:#fde68a;">
            <option value="dcc">💣 DCC CrawlOps</option>
            <option value="dnd5e">🐉 D&amp;D 5e CampaignOps</option>
            <option value="sw5e">🚀 SW5e CampaignOps</option>
          </select>
          <button class="btn" style="background:#f59e0b; color:#1c1917; font-weight:700;" onclick="toggleCampImport()">📥 Import Campaign</button>
          <button class="btn secondary" onclick="scanVaultSourceDocs()" title="Ingest all .md files in campaign_vault/source_docs">📂 Scan Vault</button>
          <button class="btn amber" onclick="exportSessionRunbookNow()">📘 Export Runbook</button>
          <button class="btn secondary" style="border-color:var(--red); color:#fca5a5;" onclick="clearCampaignNow()" title="Clear hubs, nodes, beats, entities, and floor layouts to start fresh">🧹 Clear Campaign</button>
        </div>
      </div>
      <div id="camp-status" style="font-size:12px; color:#6ee7b7; margin-top:6px;"></div>
    </div>

    <!-- CAMPAIGN IMPORT (fixed format, read without AI) -->
    <div class="card" id="camp-import-card" style="display:none; margin-bottom:14px; border-color:#f59e0b;">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
        <h3 style="margin:0; color:#fde68a;">📥 Import Campaign — <span id="camp-import-system">DCC</span></h3>
        <button class="btn secondary" style="padding:3px 9px; font-size:11px;" onclick="toggleCampImport()">✖ Close</button>
      </div>
      <ol style="font-size:12px; color:var(--muted); margin:8px 0 10px 18px; padding:0; line-height:1.6;">
        <li><b>Copy the LLM prompt</b> and paste it into ChatGPT, Claude or Gemini, followed by your campaign notes.</li>
        <li>It converts your notes, lists what's <b>missing</b>, and asks if you'd like help filling the gaps. Answer, or skip.</li>
        <li><b>Paste the file it gives back</b> below (or choose the saved <code>.md</code>), then <b>Preview</b> and <b>Import</b>. The app reads this format directly: no AI, no context limits.</li>
      </ol>
      <div style="display:flex; gap:8px; flex-wrap:wrap; margin-bottom:10px;">
        <button class="btn" style="padding:6px 12px; font-size:12px;" onclick="copyCampImportPrompt()">📋 Copy LLM Prompt</button>
        <button class="btn secondary" style="padding:6px 12px; font-size:12px;" onclick="downloadCampImportPrompt()">⬇️ Download Prompt (.md)</button>
        <span id="camp-import-prompt-status" style="font-size:11px; color:#6ee7b7; align-self:center;"></span>
      </div>
      <textarea id="camp-import-text" rows="9" placeholder="Paste the LLM's reply (or just the file) here. It starts with &lt;!-- TTRPG-HUB-IMPORT v1 --&gt;" style="width:100%; font-family:Consolas, monospace; font-size:12px;"></textarea>
      <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center; margin-top:8px;">
        <input type="file" id="camp-md-file" accept=".md,.txt" onchange="loadCampImportFile()" style="width:auto; padding:5px 8px; font-size:11px;">
        <button class="btn amber" style="padding:6px 12px; font-size:12px;" onclick="previewCampImport()">🔍 Preview</button>
      </div>
      <div id="camp-import-preview" style="margin-top:10px; font-size:12px;"></div>
    </div>

    <!-- PARTY ROSTER (always visible on the Campaign Organizer) -->
    <div class="card" id="camp-party-card" style="margin-bottom:14px; border-color:#10b981; padding:12px 14px;">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
        <h3 style="margin:0; font-size:14px; color:#6ee7b7;">🧑‍🤝‍🧑 Party — <span id="camp-party-system">DCC</span></h3>
        <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap;">
          <select id="camp-party-add" style="width:auto; font-size:12px;"></select>
          <button class="btn secondary" style="padding:4px 10px; font-size:12px;" onclick="addPartyMember()">＋ Add to Party</button>
          <button class="btn" style="padding:4px 10px; font-size:12px; background:#7c3aed;" onclick="openCombatTracker()">⚔️ Combat Tracker</button>
        </div>
      </div>
      <div id="camp-party-list" style="display:flex; gap:10px; flex-wrap:wrap; margin-top:10px;"></div>
    </div>

    <div class="crawl-ops-layout">
      <!-- LEFT PANE: FLOOR -> NODE TREE -->
      <div class="card" style="padding:14px;">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
          <h3 style="margin:0; font-size:14px;">🏢 Floors &amp; Nodes</h3>
          <button class="btn secondary" style="padding:3px 8px; font-size:11px;" onclick="toggleCampForm('hub')">+ Floor</button>
        </div>
        <div id="camp-add-hub-form" style="display:none; margin-bottom:10px; padding:8px; background:#0b0f19; border:1px solid var(--border); border-radius:8px;">
          <input id="camp-hub-name" placeholder="Floor 3: Over City — Heavensworth" style="margin-bottom:5px;">
          <div class="row" style="gap:5px;">
            <input type="number" id="camp-hub-floor" value="3" placeholder="Floor F">
            <input type="number" id="camp-hub-timer" value="240" placeholder="Timer (hrs)">
          </div>
          <input id="camp-hub-faction" placeholder="Controlling Faction / Boss" style="margin-top:5px;">
          <button class="btn" style="width:100%; margin-top:6px; padding:6px;" onclick="saveCampHub()">Save Floor / Hub</button>
        </div>
        <div id="camp-tree-list" style="display:flex; flex-direction:column; gap:8px; max-height:680px; overflow-y:auto;"></div>
      </div>

      <!-- CENTER PANE: NODE WORKSPACE, BEATS & LOOT -->
      <div>
        <div class="card" style="margin-bottom:14px;">
          <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
            <h3 id="camp-node-title" style="margin:0; color:#c4b5fd;">Select a Floor or Micro Node</h3>
            <div style="display:flex; gap:6px;">
              <button class="btn secondary" style="padding:4px 9px; font-size:11px;" onclick="toggleCampForm('node')">+ Node</button>
              <button class="btn secondary" style="padding:4px 9px; font-size:11px;" onclick="toggleCampForm('beat')">+ Beat</button>
            </div>
          </div>
          <div id="camp-node-meta" style="font-size:12px; color:var(--muted); margin-top:4px;"></div>

          <div id="camp-add-node-form" style="display:none; margin-top:10px; padding:10px; background:#0b0f19; border:1px solid var(--border); border-radius:8px;">
            <div class="grid-3" style="gap:6px;">
              <input id="camp-node-name" placeholder="Node Name (e.g. The One-Eyed Narwhal)">
              <select id="camp-node-type">
                <option>Saferoom</option><option>Desperado Venue</option><option>Club Vanquisher</option>
                <option>Guild Hall</option><option>Shop</option><option>Tavern</option><option>Train Station</option><option>Encounter Zone</option>
              </select>
              <select id="camp-node-marker">
                <option>White Dot</option><option>Red Dot</option><option>Blue Dot</option><option>Purple Dot</option><option>Cross</option><option>Star</option>
              </select>
            </div>
            <textarea id="camp-node-desc" rows="2" placeholder="Node description..." style="margin-top:6px;"></textarea>
            <input id="camp-node-map" placeholder="Projector Battlemap Prompt (optional)" style="margin-top:6px;">
            <button class="btn" style="margin-top:6px;" onclick="saveCampNode()">Save Micro Node</button>
          </div>

          <div id="camp-add-beat-form" style="display:none; margin-top:10px; padding:10px; background:#0b0f19; border:1px solid var(--border); border-radius:8px;">
            <div class="grid-3" style="gap:6px;">
              <input id="camp-beat-title" placeholder="Beat Title">
              <select id="camp-beat-type"><option>Exploration</option><option>Social</option><option>Combat</option><option>Quest</option><option>Boss</option><option>Interview Show</option></select>
              <select id="camp-beat-loot"><option>Bronze</option><option>Silver</option><option>Gold</option><option>Platinum</option><option>Legendary</option><option>Celestial</option></select>
            </div>
            <textarea id="camp-beat-ai" rows="2" placeholder="[SYSTEM AI ANNOUNCEMENT] Read-aloud box..." style="margin-top:6px;"></textarea>
            <textarea id="camp-beat-gm" rows="2" placeholder="GM Notes..." style="margin-top:6px;"></textarea>
            <button class="btn" style="margin-top:6px;" onclick="saveCampBeat()">Save Session Beat</button>
          </div>

          <div id="camp-node-body" style="margin-top:10px; font-size:13px;"></div>
          <div id="camp-node-actions" style="display:none; gap:8px; flex-wrap:wrap; margin-top:10px;">
            <button class="btn secondary" style="padding:5px 10px; font-size:11px;" onclick="copyProjectorPrompt()">📋 Copy Projector Map Prompt</button>
          </div>
        </div>

        <div class="card" style="margin-bottom:14px;">
          <h3 style="margin-bottom:8px;">🎬 Session Beats</h3>
          <div id="camp-beats-list" style="display:flex; flex-direction:column; gap:8px;"></div>
        </div>

        <div class="card">
          <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
            <h3 style="margin:0;">🎁 Floor-Scaled Loot Box &amp; Achievement Roller</h3>
            <div style="display:flex; gap:6px; align-items:center;">
              <select id="camp-loot-tier" style="width:auto; padding:4px 8px; font-size:12px;">
                <option>Bronze</option><option>Silver</option><option>Gold</option><option>Platinum</option><option>Legendary</option><option>Celestial</option>
              </select>
              <button class="btn amber" style="padding:5px 10px; font-size:12px;" onclick="rollCampLootBox()">🎲 Roll Box</button>
            </div>
          </div>
          <input id="camp-loot-reason" placeholder="Reason / Achievement trigger (e.g. 'Barefoot goblin curb-stomp')" style="margin-top:8px;">
          <pre id="camp-loot-output" style="display:none; margin-top:8px; background:#0b0f19; border:1px solid #f59e0b; padding:10px; border-radius:8px; white-space:pre-wrap; font-size:12px; color:#fde68a;"></pre>
        </div>
      </div>

      <!-- RIGHT PANE: POPULATE NODE & PERSISTENT ENTITIES -->
      <div>
        <div class="card" style="margin-bottom:14px; border-color:#10b981;">
          <h3 style="margin-bottom:8px; color:#6ee7b7;">✨ Populate Active Node</h3>
          <div class="row" style="gap:6px;">
            <input type="number" id="camp-pop-count" value="2" min="1" max="4" style="max-width:65px;" title="Count (1-4)">
            <input id="camp-pop-mix" value="1 Bopca Merchant + 1 Rival GMC" placeholder="Category mix">
          </div>
          <select id="camp-pop-beat" style="margin-top:6px; font-size:12px;">
            <option value="">📍 Persistent in Node (Shopkeeper / Resident)</option>
          </select>
          <input id="camp-pop-hint" placeholder="Optional GM hint (e.g. 'Shady potions dealer')" style="margin-top:6px;">
          <button class="btn" style="width:100%; margin-top:8px; background:#10b981; color:#042f2e; font-weight:700;" onclick="populateActiveNodeNow()">⚡ Generate &amp; Bind Entities to Node</button>
        </div>

        <div class="card">
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px; gap:6px;">
            <h3 style="margin:0;">👾 Entities (<span id="camp-ent-count">0</span>)</h3>
            <select id="camp-ent-filter" style="width:auto; padding:3px 6px; font-size:11px;" onchange="renderCampaignWorkspace()">
              <option value="beat">🎬 Selected Beat (or Node)</option>
              <option value="node">📍 All in Node</option>
              <option value="all">🗺️ All in Campaign</option>
            </select>
          </div>
          <div id="camp-entities-list" style="display:flex; flex-direction:column; gap:10px; max-height:640px; overflow-y:auto;"></div>
        </div>
      </div>
    </div>

    <!-- MODULAR FLAT TILESET & FLOOR GENERATOR -->
    <div class="card" style="margin-top:14px; border-color:#38bdf8;">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
        <div>
          <h3 style="margin:0; color:#7dd3fc;">🧱 Modular Floor Tile Generator (1"×1" OpenLOCK)</h3>
          <div style="font-size:11px; color:var(--muted); margin-top:2px;">
            1 sq = 1" (25.40 mm) = 5 ft • Snaps to 2" OpenLOCK grid • Enforces Standard Bundle caps (35 tiles, 12 strips, 75 clips)
          </div>
        </div>
        <div style="display:flex; gap:6px; flex-wrap:wrap; align-items:center;">
          <select id="floor-saved-select" onchange="loadSavedFloorLayout()" style="width:auto; font-size:12px;">
            <option value="">-- New / Unsaved Floor --</option>
          </select>
          <input id="floor-name" value="Floor 1 Layout" style="width:150px; font-size:12px;" placeholder="Floor Name">
          <button class="btn" style="background:#38bdf8; color:#082f49; font-weight:700; padding:6px 10px; font-size:12px;" onclick="generateProceduralFloor()">🎲 Generate</button>
          <button class="btn secondary" style="padding:6px 10px; font-size:12px;" onclick="generateHubFloor()" title="Map active Campaign Hub & Micro Nodes onto physical tiles">🗺️ From Active Hub</button>
          <button class="btn amber" style="padding:6px 10px; font-size:12px;" onclick="saveCurrentFloor()">💾 Save &amp; Build Sheet</button>
          <button class="btn secondary" style="padding:6px 10px; font-size:12px;" onclick="clearFloorCanvas()" title="Empty the map to build one by hand (doesn't touch saved floors)">🧹 Clear Map</button>
          <button class="btn secondary" style="padding:6px 10px; font-size:12px; color:#fca5a5;" onclick="deleteCurrentFloor()" title="Delete the selected saved floor">🗑️ Delete Saved</button>
        </div>
      </div>

      <div style="display:flex; gap:8px; flex-wrap:wrap; margin-top:10px; align-items:center; background:#0b0f19; padding:8px 10px; border-radius:8px; border:1px solid var(--border);">
        <label style="margin:0; font-size:11px;">Theme:
          <select id="floor-theme" style="width:auto; padding:3px 6px; font-size:11px;" onchange="onFloorThemeChange()">
            <option value="auto" selected>Auto (Match Ruleset)</option>
            <option value="dcc_base">💣 DCC Base (35 tiles)</option>
            <option value="cave_system">🕳️ D&amp;D Cave System</option>
            <option value="mixed_dungeon">🏰 D&amp;D Mixed Dungeon + Caves</option>
            <option value="starship_or_facility">🚀 SW5e Starship / Facility</option>
          </select>
        </label>
        <label style="margin:0; font-size:11px;">Seed: <input type="number" id="floor-seed" value="1042" style="width:72px; padding:3px 6px; font-size:11px;"></label>
        <label style="margin:0; font-size:11px;">Party Pods:
          <select id="floor-party-size" style="width:auto; padding:3px 6px; font-size:11px;">
            <option value="4" selected>4 Pods</option><option value="3">3 Pods</option><option value="2">2 Pods</option><option value="1">1 Pod</option><option value="0">0</option>
          </select>
        </label>
        <label style="margin:0; font-size:11px;">Boss Arena:
          <select id="floor-arena-type" style="width:auto; padding:3px 6px; font-size:11px;">
            <option value="std" selected>16×16 Standard</option><option value="mega">24×16 Mega</option><option value="none">None</option>
          </select>
        </label>
        <label style="margin:0; font-size:11px;">Bundle:
          <select id="floor-bundle-mult" onchange="validateCurrentFloor()" style="width:auto; padding:3px 6px; font-size:11px;">
            <option value="1" selected>1× Standard</option>
            <option value="2">2× Double</option>
            <option value="3">3× Mega</option>
          </select>
        </label>
        <label style="margin:0; font-size:11px; display:flex; align-items:center; gap:4px; cursor:pointer;" title="Add D&D 5e & SW5e Expansion (+27 Cave/Diagonal tiles, +35 clips)">
          <input type="checkbox" id="floor-expansion-chk" onchange="validateCurrentFloor()" style="width:auto;"> +D&amp;D/SW5e Expansion
        </label>
        <label style="margin:0; font-size:11px; display:flex; align-items:center; gap:4px; cursor:pointer;">
          <input type="checkbox" id="floor-franchise-chk" checked style="width:auto;"> 6×12 Hall
        </label>
        <label style="margin:0; font-size:11px; display:flex; align-items:center; gap:4px; cursor:pointer;" title="DCC: place the drop-on props (assigned in the Campaign Organizer, or guessed from node text) and count them for printing">
          <input type="checkbox" id="floor-props-chk" checked style="width:auto;"> 🧱 Props
        </label>
        <label style="margin:0; font-size:11px; display:flex; align-items:center; gap:4px; cursor:pointer;" title="Automatically expand tile/clip budget when loaded Campaign Nodes & Beats exceed 1 Standard Bundle">
          <input type="checkbox" id="floor-autoscale-chk" checked style="width:auto;"> Auto-Fit Nodes/Beats
        </label>
        <span style="flex:1;"></span>
        <select id="floor-add-sku" style="width:auto; padding:3px 6px; font-size:11px;"></select>
        <button class="btn secondary" style="padding:4px 8px; font-size:11px;" onclick="addFloorTile()">＋ Add Piece</button>
        <button class="btn secondary" style="padding:4px 8px; font-size:11px;" onclick="rotateSelectedFloorTile()">↻ Rotate 90°</button>
        <button class="btn secondary" style="padding:4px 8px; font-size:11px; color:#fca5a5;" onclick="deleteSelectedFloorTile()">✖ Remove Piece</button>
      </div>

      <div style="display:grid; grid-template-columns: 1fr 290px; gap:12px; margin-top:10px; align-items:start;">
        <div style="background:#050811; border:1px solid var(--border); border-radius:8px; overflow:auto; position:relative;">
          <canvas id="floor-canvas" width="900" height="540" style="display:block; cursor:grab;"></canvas>
        </div>
        <div style="background:#0b0f19; border:1px solid var(--border); border-radius:8px; padding:10px; font-size:12px;">
          <div id="floor-stats-box" style="margin-bottom:8px; line-height:1.5;">Click <b>Generate</b> to build a floor layout.</div>
          <div id="floor-validation-box" style="margin-bottom:8px; font-size:11px;"></div>
          <div id="floor-selected-box" style="margin-bottom:8px; font-size:11px; display:none; padding:6px 8px; background:#111827; border:1px solid #334155; border-radius:6px;"></div>
          <div style="font-weight:700; color:#fbbf24; margin-bottom:4px; border-top:1px solid var(--border); padding-top:6px;">🧱 Props to Print (Needed / Pool)</div>
          <div id="floor-props-list" style="max-height:220px; overflow-y:auto; font-size:11px; display:flex; flex-direction:column; gap:3px; margin-bottom:8px;"></div>
          <div style="font-weight:700; color:#7dd3fc; margin-bottom:4px; border-top:1px solid var(--border); padding-top:6px;">Inventory (Used / Cap)</div>
          <div id="floor-inventory-list" style="max-height:310px; overflow-y:auto; font-size:11px; display:flex; flex-direction:column; gap:3px;"></div>
        </div>
      </div>
    </div>
  </section>

  <!-- TAB: D&D 5E CHARACTER SHEET -->
  <section id="tab-dnd5e" class="tab">
    <div class="card" style="margin-bottom:14px; border-color:#ef4444;">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
        <div>
          <h3 style="margin:0; color:#fca5a5;">🐉 D&amp;D 5th Edition — Session 0 Character Sheet Builder</h3>
          <div style="font-size:12px; color:var(--muted); margin-top:4px;">
            Chat in <b>💬 Agent Chat</b> with <code>/dnd5e</code> (or toggle 🐉 5e Session 0) to generate a character, tweak stats/spells below, pick a portrait, and export the printable 3-page 5e PDF.
          </div>
        </div>
        <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
          <select id="dnd5e-saved-select" onchange="loadSelectedDnd5eChar()" style="width:auto; min-width:170px;">
            <option value="">-- New 5e Character --</option>
          </select>
          <button class="btn secondary" onclick="newDnd5eChar()">🆕 New</button>
          <button class="btn" onclick="saveDnd5eChar()">💾 Save</button>
          <button class="btn secondary" style="color:#fca5a5;" onclick="deleteDnd5eChar()">🗑️</button>
          <button class="btn" style="background:#ef4444; color:#fff; font-weight:700;" onclick="exportDnd5ePdf()">📄 Export Printable 5e PDF</button>
        </div>
      </div>
      <div id="dnd5e-export-status" style="margin-top:8px; font-size:12px;"></div>
    </div>

    <div class="grid-2">
      <div>
        <div class="card" style="margin-bottom:14px;">
          <h3>1. Identity &amp; Combat Vitals</h3>
          <div class="grid-3" style="gap:8px;">
            <div><label>Character Name</label><input id="dnd5e-name" placeholder="Lyra Nightbreeze"></div>
            <div><label>Race</label><input id="dnd5e-race" value="Human"></div>
            <div><label>Class</label><input id="dnd5e-class" value="Fighter"></div>
            <div><label>Level</label><input type="number" id="dnd5e-level" value="1" min="1" max="20" onchange="recalcDnd5eChar()"></div>
            <div><label>Background</label><input id="dnd5e-bg" value="Soldier"></div>
            <div><label>Alignment</label><input id="dnd5e-align" value="Neutral Good"></div>
            <div><label>Player Name</label><input id="dnd5e-player"></div>
            <div><label>XP</label><input id="dnd5e-xp" value="0"></div>
            <div><label>Speed</label><input id="dnd5e-speed" value="30 ft."></div>
            <div><label>Armor Class</label><input type="number" id="dnd5e-ac" value="16"></div>
            <div><label>HP Cur / Max</label><div class="row" style="gap:4px;"><input type="number" id="dnd5e-hpcur" value="12"><input type="number" id="dnd5e-hpmax" value="12"></div></div>
            <div><label>Hit Dice</label><input id="dnd5e-hd" value="1d10"></div>
          </div>

          <div style="display:flex; justify-content:space-between; align-items:center; margin-top:12px;">
            <b style="font-size:12px; color:#fca5a5;">Ability Scores (Mod = ⌊(Score−10)/2⌋)</b>
            <button class="btn secondary" style="padding:3px 9px; font-size:11px;" onclick="recalcDnd5eChar()">🧮 Recalculate</button>
          </div>
          <div class="grid-3" style="gap:6px; margin-top:6px;">
            <div><label>STR (<span id="dnd5e-str-m">+2</span>)</label><input type="number" id="dnd5e-str" value="15" onchange="recalcDnd5eChar()"></div>
            <div><label>DEX (<span id="dnd5e-dex-m">+2</span>)</label><input type="number" id="dnd5e-dex" value="14" onchange="recalcDnd5eChar()"></div>
            <div><label>CON (<span id="dnd5e-con-m">+2</span>)</label><input type="number" id="dnd5e-con" value="14" onchange="recalcDnd5eChar()"></div>
            <div><label>INT (<span id="dnd5e-int-m">+0</span>)</label><input type="number" id="dnd5e-int" value="10" onchange="recalcDnd5eChar()"></div>
            <div><label>WIS (<span id="dnd5e-wis-m">+1</span>)</label><input type="number" id="dnd5e-wis" value="12" onchange="recalcDnd5eChar()"></div>
            <div><label>CHA (<span id="dnd5e-cha-m">-1</span>)</label><input type="number" id="dnd5e-cha" value="8" onchange="recalcDnd5eChar()"></div>
          </div>

          <div class="grid-2" style="gap:8px; margin-top:8px;">
            <div><label>Skill Proficiencies (comma-separated)</label><input id="dnd5e-skills" value="Athletics, Intimidation, Perception"></div>
            <div><label>Save Proficiencies (comma-separated)</label><input id="dnd5e-saves" value="STR, CON"></div>
          </div>
        </div>

        <div class="card">
          <h3>2. Character Portrait (Page 2 Appearance Box)</h3>
          <div style="display:flex; gap:12px; align-items:flex-start; flex-wrap:wrap;">
            <div style="width:110px; height:150px; border:2px solid #ef4444; border-radius:6px; background:#0b0f19; display:flex; align-items:center; justify-content:center; overflow:hidden;">
              <img id="dnd5e-portrait-preview" src="" style="max-width:100%; max-height:100%; object-fit:contain; display:none;">
              <span id="dnd5e-portrait-empty" style="font-size:11px; color:var(--muted); text-align:center; padding:6px;">No portrait</span>
            </div>
            <div style="flex:1; min-width:190px;">
              <label>Portrait Disk Path</label>
              <input id="dnd5e-portrait-path" placeholder="Upload a portrait or pick a previous upload...">
              <div style="display:flex; gap:6px; margin-top:6px;">
                <label class="btn secondary" style="margin:0; padding:4px 9px; font-size:11px; cursor:pointer;">📤 Upload<input type="file" accept="image/png,image/jpeg,image/webp" style="display:none;" onchange="uploadPortraitFile(this, setDnd5ePortraitPath)"></label>
                <button class="btn secondary" style="padding:4px 9px; font-size:11px;" onclick="refreshDnd5ePortraitGallery()">🖼️ Previous Uploads</button>
                <button class="btn secondary" style="padding:4px 9px; font-size:11px; color:#fca5a5;" onclick="setDnd5ePortraitPath('')">✖ Clear</button>
              </div>
              <div id="dnd5e-portrait-gallery" style="display:flex; gap:6px; flex-wrap:wrap; margin-top:8px; max-height:120px; overflow-y:auto;"></div>
            </div>
          </div>
        </div>
      </div>

      <div>
        <div class="card" style="margin-bottom:14px;">
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <h3 style="margin:0;">3. Attacks, Gear &amp; Features</h3>
            <button class="btn secondary" style="padding:3px 9px; font-size:11px;" onclick="addDnd5eWeapon()">+ Weapon (max 3)</button>
          </div>
          <div id="dnd5e-weapons" style="display:flex; flex-direction:column; gap:5px; margin-top:8px;"></div>

          <div class="grid-2" style="gap:8px; margin-top:8px;">
            <div><label>Proficiencies &amp; Languages</label><textarea id="dnd5e-profs" rows="3"></textarea></div>
            <div><label>Equipment &amp; Gold (GP)</label><div style="display:flex; gap:6px; margin-bottom:4px;"><input id="dnd5e-gp" value="10" style="max-width:70px;" title="GP"><span style="font-size:11px; color:var(--muted); align-self:center;">GP</span></div><textarea id="dnd5e-equip" rows="2"></textarea></div>
          </div>
          <label>Features &amp; Traits</label><textarea id="dnd5e-features" rows="3"></textarea>
          <div class="grid-2" style="gap:8px; margin-top:6px;">
            <div><label>Personality Traits</label><input id="dnd5e-traits"></div>
            <div><label>Ideals / Bonds / Flaws</label><input id="dnd5e-ideals" placeholder="Ideals"></div>
          </div>
        </div>

        <div class="card">
          <h3>4. Spellcasting (Page 3)</h3>
          <div class="grid-3" style="gap:8px;">
            <div><label>Spellcasting Class</label><input id="dnd5e-sp-class" placeholder="Wizard"></div>
            <div>
              <label>Casting Ability</label>
              <select id="dnd5e-sp-ab">
                <option value="">None</option><option value="INT">INT</option><option value="WIS">WIS</option><option value="CHA">CHA</option>
              </select>
            </div>
            <div><label>1st / 2nd Slots</label><div class="row" style="gap:4px;"><input id="dnd5e-sp-s1" placeholder="2"><input id="dnd5e-sp-s2" placeholder="0"></div></div>
          </div>
          <label>Cantrips (comma-separated)</label><input id="dnd5e-sp-cantrips" placeholder="Fire Bolt, Mage Hand">
          <label>1st Level Spells (comma-separated)</label><input id="dnd5e-sp-lvl1" placeholder="Magic Missile, Shield">
          <label>2nd Level Spells (comma-separated)</label><input id="dnd5e-sp-lvl2" placeholder="">
        </div>
      </div>
    </div>
  </section>

  <!-- TAB 5: MODELS & SETTINGS -->
  <section id="tab-models" class="tab">
    <div class="card" style="border-color:var(--accent);">
      <h3>⚡ AI Compute &amp; API Settings</h3>
      <p style="font-size:13px; color:var(--muted); margin-top:0;">
        Choose <b>Fully Local</b> (Ollama / LM Studio), <b>Fully Cloud</b> (ChatGPT / Claude / Gemini), or <b>Hybrid</b> (Local + Cloud fallback).
      </p>
      <div class="grid-equal">
        <div>
          <label>Setup / Compute Mode</label>
          <select id="cfg-setup-mode" onchange="applySetupModeUI(this.value)">
            <option value="hybrid">⚡ Hybrid: Local + Cloud Fallback (Recommended)</option>
            <option value="local">🏠 Fully Local AI (Ollama / LM Studio)</option>
            <option value="cloud">☁️ Fully Cloud AI (ChatGPT / Claude / Gemini)</option>
          </select>

          <div id="cfg-cloud-models-wrap">
            <div id="cfg-hybrid-priority-wrap">
              <label>Hybrid Priority</label>
              <select id="cfg-llm-mode">
                <option value="gemini_first">Cloud First → Local Fallback</option>
                <option value="local_only">Local First → Cloud Fallback</option>
              </select>
            </div>

            <label>Cloud Provider</label>
            <select id="cfg-cloud-provider">
              <option value="gemini">Google Gemini</option>
              <option value="openai">OpenAI (ChatGPT)</option>
              <option value="anthropic">Anthropic (Claude)</option>
            </select>

            <label>Gemini / OpenAI / Anthropic Models</label>
            <div class="grid-3" style="gap:6px;">
              <select id="cfg-gemini-model">
                <option value="gemini-2.5-flash">gemini-2.5-flash</option>
                <option value="gemini-2.5-pro">gemini-2.5-pro</option>
                <option value="gemini-2.0-flash">gemini-2.0-flash</option>
              </select>
              <input id="cfg-openai-model" value="gpt-4o-mini" placeholder="gpt-4o-mini">
              <input id="cfg-anthropic-model" value="claude-sonnet-4-5" placeholder="claude-sonnet-4-5">
            </div>
          </div>
        </div>
        <div>
          <div id="cfg-cloud-keys-wrap">
            <label>Gemini API Key</label>
            <div class="row">
              <input type="password" id="cfg-gemini-key" placeholder="AIzaSy...">
              <button class="btn secondary" style="max-width:75px;" onclick="const el=document.getElementById('cfg-gemini-key'); el.type = el.type==='password'?'text':'password';">👁️</button>
            </div>
            <label>OpenAI API Key (ChatGPT)</label>
            <input type="password" id="cfg-openai-key" placeholder="sk-...">
            <label>Anthropic API Key (Claude)</label>
            <input type="password" id="cfg-anthropic-key" placeholder="sk-ant-...">
          </div>
          <div style="display:flex; gap:10px; margin-top:14px;">
            <button class="btn" onclick="saveSettings()" style="flex:1;">💾 Save Compute &amp; API Settings</button>
            <button class="btn amber" id="btn-test-gemini" onclick="testGeminiConnection()" style="flex:1;">🧪 Test Gemini</button>
          </div>
          <div id="gemini-test-status" style="margin-top:8px; font-size:12px; color:var(--green);"></div>
        </div>
      </div>
    </div>

    <div class="card" style="margin-top:14px; border-color:#f59e0b;" id="ctx-check-card">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
        <h3 style="margin:0; color:#fde68a;">🧠 Context Size Check</h3>
        <button class="btn secondary" style="padding:5px 12px; font-size:12px;" onclick="refreshContextCheck(true)" title="Loads your local model if needed and reads the context size it runs with">🔄 Check Local Model</button>
      </div>
      <p style="font-size:12px; color:var(--muted); margin:6px 0 10px 0;">
        Every message sends that system's guide, rules and rulebook excerpts to the AI. If the AI's context window is smaller than that, it quietly drops the start of the prompt (its instructions and rules) and answers get unreliable. Each system needs at least the <b>minimum</b> below. Local models need the room, or use <b>⚡ Hybrid</b> with a cloud API key so the big chats go to the cloud.
      </p>
      <div id="ctx-check-local" style="font-size:12px; margin-bottom:8px; color:var(--muted);">Checking...</div>
      <div id="ctx-check-table"></div>
      <div id="ctx-check-help" style="font-size:12px; margin-top:8px;"></div>
    </div>

    <div class="card" style="margin-top:14px; border-color:#38bdf8;">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
        <h3 style="margin:0; color:#7dd3fc;">🔄 App Updates (GitHub)</h3>
        <span class="badge" id="app-version-badge">v1.3.0</span>
      </div>
      <p style="font-size:12px; color:var(--muted); margin:6px 0 10px 0;">
        Check <code>joeripari-lab/ttrpg-ai-hub</code> for new releases and install updates in-place without manually re-downloading or losing your saved characters, rules, or settings.
      </p>
      <div class="row" style="gap:8px; align-items:flex-end;">
        <div style="flex:2;">
          <label style="margin-top:0;">Optional GitHub Token (only needed while repo is Private)</label>
          <input type="password" id="cfg-github-token" placeholder="github_pat_... (leave blank for public releases)">
        </div>
        <div style="flex:1;">
          <button class="btn" onclick="checkForAppUpdates()" style="width:100%;">🔍 Check for Updates</button>
        </div>
      </div>
      <div id="update-status-box" style="margin-top:10px; font-size:12px; color:var(--muted);"></div>
    </div>
  </section>
</main>

<script>
let chatHistory = [];

function switchTab(name, btn) {
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  document.querySelectorAll('nav button').forEach(b => b.classList.remove('active'));
  document.getElementById('tab-' + name).classList.add('active');
  btn.classList.add('active');
}

const HUB_TOKEN = '__HUB_SESSION_TOKEN__';

function escapeHtml(v) {
  return String(v ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

// For values placed inside inline onclick="fn(...)" handlers: a JSON string literal, HTML-escaped.
function jsArg(v) {
  return escapeHtml(JSON.stringify(String(v ?? '')));
}

async function api(path, method='GET', body=null) {
  const opts = { method, headers: {'Content-Type': 'application/json', 'X-Hub-Token': HUB_TOKEN} };
  if (body) opts.body = JSON.stringify(body);
  const res = await fetch(path, opts);
  return await res.json();
}

let appDataDir = '';
let currentSetupMode = 'hybrid';

function applySetupModeUI(mode) {
  currentSetupMode = mode || 'hybrid';
  const isCloud = currentSetupMode === 'cloud';
  const isLocal = currentSetupMode === 'local';
  const isHybrid = !isCloud && !isLocal;

  document.querySelectorAll('.local-only-ui').forEach(el => {
    el.style.display = isCloud ? 'none' : '';
  });

  const badge = document.getElementById('header-mode-badge');
  if (badge) {
    badge.textContent = isCloud ? '☁️ Cloud AI' : (isLocal ? '🏠 Local AI' : '⚡ Hybrid AI');
  }
  const hpWrap = document.getElementById('cfg-hybrid-priority-wrap');
  if (hpWrap) hpWrap.style.display = isHybrid ? '' : 'none';

  const cmWrap = document.getElementById('cfg-cloud-models-wrap');
  const ckWrap = document.getElementById('cfg-cloud-keys-wrap');
  const tgBtn = document.getElementById('btn-test-gemini');
  if (cmWrap) cmWrap.style.display = isLocal ? 'none' : '';
  if (ckWrap) ckWrap.style.display = isLocal ? 'none' : '';
  if (tgBtn) tgBtn.style.display = isLocal ? 'none' : '';
}

async function refreshStatus() {
  try {
    const st = await api('/api/status');
    if (st.data_dir) {
      appDataDir = st.data_dir;
      const vLbl = document.getElementById('camp-vault-path-label');
      if (vLbl) vLbl.textContent = `${appDataDir}\\campaign_vault\\`;
    }
    if (st.setup_mode && st.setup_mode !== currentSetupMode) {
      applySetupModeUI(st.setup_mode);
    }
    if (st.app_version) {
      const vb = document.getElementById('app-version-badge');
      if (vb) vb.textContent = 'v' + st.app_version;
    }

    const lDot = document.getElementById('llm-dot');
    const lTxt = document.getElementById('llm-text');
    if (st.llm.online) {
      lDot.className = 'dot on';
      lTxt.textContent = st.llm.provider + ' (' + (st.llm.models[0] || 'Ready') + ')';
    } else {
      lDot.className = 'dot';
      lTxt.textContent = 'Offline';
    }
  } catch (e) {}
}

async function initDashboard() {
  await refreshStatus();
  setInterval(refreshStatus, 3000);

  const cfg = await api('/api/config');
  document.getElementById('cfg-setup-mode').value = cfg.setup_mode || 'hybrid';
  applySetupModeUI(cfg.setup_mode || 'hybrid');
  document.getElementById('cfg-llm-mode').value = cfg.llm_provider_mode || 'gemini_first';
  document.getElementById('cfg-cloud-provider').value = cfg.cloud_provider || 'gemini';
  document.getElementById('cfg-gemini-model').value = cfg.gemini_model || 'gemini-2.5-flash';
  document.getElementById('cfg-openai-model').value = cfg.openai_model || 'gpt-4o-mini';
  document.getElementById('cfg-anthropic-model').value = cfg.anthropic_model || 'claude-sonnet-4-5';
  document.getElementById('cfg-gemini-key').value = cfg.gemini_api_key || '';
  document.getElementById('cfg-openai-key').value = cfg.openai_api_key || '';
  document.getElementById('cfg-anthropic-key').value = cfg.anthropic_api_key || '';
  const ghEl = document.getElementById('cfg-github-token');
  if (ghEl) ghEl.value = cfg.github_token || '';
  if (cfg.setup_completed === false) {
    openSetupWizard();
  }

  initDccTab();
  initSw5eTab();
  initDnd5eTab();
  initCampaignTab();
  refreshRulesIndexStatus();
  refreshContextCheck(false);
}

async function sendChat() {
  const inp = document.getElementById('chat-input');
  const text = inp.value.trim();
  if (!text) return;
  inp.value = '';
  const box = document.getElementById('chat-box');
  const btn = document.getElementById('btn-chat-send');
  btn.disabled = true;

  box.innerHTML += `<div class="msg user">You: ${escapeHtml(text)}</div>`;
  const waitingId = 'wait-' + Date.now();
  box.innerHTML += `<div class="msg assistant" id="${waitingId}">⏳ Working on your request...</div>`;
  box.scrollTop = box.scrollHeight;

  try {
    const dccOn = document.getElementById('chat-dcc-mode').checked;
    const sw5eOn = document.getElementById('chat-sw5e-mode').checked;
    const dnd5eOn = document.getElementById('chat-dnd5e-mode').checked;
    const res = await api('/api/chat', 'POST', {
      message: text,
      history: chatHistory,
      dcc_mode: dccOn,
      dcc_character: dccOn ? getDccFormState() : null,
      sw5e_mode: sw5eOn,
      sw5e_character: sw5eOn ? getSw5eCharState() : null,
      sw5e_ship: sw5eOn ? getSw5eShipState() : null,
      dm_mode: document.getElementById('chat-dm-mode').checked,
      dm_system: document.getElementById('chat-dm-system').value,
      dnd5e_mode: dnd5eOn,
      dnd5e_character: dnd5eOn ? getDnd5eCharState() : null
    });
    chatHistory.push({ role: 'user', content: text });
    chatHistory.push({ role: 'assistant', content: res.reply || '' });

    let extraHtml = '';
    if (res.dcc_character || (res.dcc_characters && res.dcc_characters.length)) {
      const list = (res.dcc_characters && res.dcc_characters.length) ? res.dcc_characters : [res.dcc_character];
      const activeChar = res.dcc_character || list[list.length - 1];
      applyDccCharacterToForm(activeChar);
      await refreshDccList(activeChar.id);
      const btns = list.map(ch =>
        `<button class="btn" style="padding:7px 14px; font-size:12px; background:#10b981; color:#042f2e; font-weight:700;" onclick="document.getElementById('dcc-saved-select').value='${escapeHtml(ch.id)}'; loadSelectedDccCharacter(); switchTab('dcc', document.getElementById('nav-btn-dcc'))">🎲 Open "${escapeHtml(ch.name || 'Crawler')}" in DCC Sheet &amp; Journal</button>`
      ).join('');
      extraHtml += `<div style="margin-top:10px; display:flex; gap:8px; flex-wrap:wrap;">${btns}</div>`;
    }
    if (res.sw5e_character || res.sw5e_ship) {
      if (res.sw5e_character) applySw5eCharToForm(res.sw5e_character);
      if (res.sw5e_ship) applySw5eShipToForm(res.sw5e_ship);
      await refreshSw5eLists(res.sw5e_character?.id || '', res.sw5e_ship?.id || '');
      extraHtml += `
        <div style="margin-top:10px; display:flex; gap:8px; flex-wrap:wrap;">
          <button class="btn" style="padding:7px 14px; font-size:12px; background:#38bdf8; color:#082f49; font-weight:700;" onclick="switchTab('sw5e', document.getElementById('nav-btn-sw5e'))">🚀 Open in SW5e Character &amp; Ship Builder</button>
        </div>`;
    }
    if (res.dm_citations && res.dm_citations.length) {
      const cites = res.dm_citations.map(c => `<span class="badge" style="font-size:10px; padding:2px 7px;">📖 ${escapeHtml(c.book)} (p. ${escapeHtml(c.page)})</span>`).join(' ');
      extraHtml += `<div style="margin-top:10px; display:flex; gap:6px; flex-wrap:wrap; align-items:center;">${cites}</div>`;
    }
    if (res.dnd5e_character) {
      applyDnd5eCharToForm(res.dnd5e_character);
      await refreshDnd5eList(res.dnd5e_character.id);
      extraHtml += `
        <div style="margin-top:10px; display:flex; gap:8px; flex-wrap:wrap;">
          <button class="btn" style="padding:7px 14px; font-size:12px; background:#ef4444; color:#fff; font-weight:700;" onclick="switchTab('dnd5e', document.getElementById('nav-btn-dnd5e'))">🐉 Open "${escapeHtml(res.dnd5e_character.name || 'Character')}" in D&amp;D 5e Sheet</button>
        </div>`;
    }
    if (res.context_notice && res.context_notice.text) {
      const warn = res.context_notice.level === 'warn';
      extraHtml += `<div style="margin-top:10px; padding:7px 10px; border-radius:6px; font-size:12px; border:1px solid ${warn ? '#ef4444' : '#38bdf8'}; background:${warn ? 'rgba(239,68,68,0.12)' : 'rgba(56,189,248,0.10)'}; color:${warn ? '#fca5a5' : '#bae6fd'};">${warn ? '⛔' : '☁️'} ${escapeHtml(res.context_notice.text)}</div>`;
    }
    const waitEl = document.getElementById(waitingId);
    if (waitEl) {
      waitEl.innerHTML = `${escapeHtml(res.reply || res.error || '').replace(/\n/g, '<br>')}${extraHtml}`;
    }
    box.scrollTop = box.scrollHeight;
    refreshContextCheck(false);
  } catch (e) {
    const waitEl = document.getElementById(waitingId);
    if (waitEl) waitEl.textContent = '❌ Error: ' + e.message;
  } finally {
    btn.disabled = false;
  }
}

async function saveSettings() {
  const mode = document.getElementById('cfg-setup-mode').value;
  await api('/api/config', 'POST', {
    setup_mode: mode,
    llm_provider_mode: document.getElementById('cfg-llm-mode').value,
    cloud_provider: document.getElementById('cfg-cloud-provider').value,
    gemini_model: document.getElementById('cfg-gemini-model').value,
    openai_model: document.getElementById('cfg-openai-model').value.trim(),
    anthropic_model: document.getElementById('cfg-anthropic-model').value.trim(),
    gemini_api_key: document.getElementById('cfg-gemini-key').value.trim(),
    openai_api_key: document.getElementById('cfg-openai-key').value.trim(),
    anthropic_api_key: document.getElementById('cfg-anthropic-key').value.trim(),
    github_token: (document.getElementById('cfg-github-token')?.value || '').trim()
  });
  applySetupModeUI(mode);
  await refreshStatus();
  refreshContextCheck(false);
  alert('Settings saved!');
}

async function openSetupWizard() {
  document.getElementById('setup-wizard-modal').style.display = 'block';
  await refreshSetupWizardStatus();
}

function closeSetupWizard() {
  document.getElementById('setup-wizard-modal').style.display = 'none';
}

function selectWizardMode(mode) {
  document.querySelectorAll('input[name="wiz-mode"]').forEach(r => { r.checked = (r.value === mode); });
  document.getElementById('wiz-local-box').style.display = (mode === 'cloud') ? 'none' : 'block';
  document.getElementById('wiz-cloud-box').style.display = (mode === 'local') ? 'none' : 'block';
  refreshWizardContextSoon();
}

async function refreshSetupWizardStatus() {
  try {
    const st = await api('/api/setup/status');
    document.getElementById('wiz-data-dir').textContent = st.data_dir || '';
    const cfg = st.config || {};
    selectWizardMode(cfg.setup_mode || 'hybrid');
    document.getElementById('wiz-cloud-provider').value = cfg.cloud_provider || 'gemini';
    document.getElementById('wiz-gemini-key').value = cfg.gemini_api_key || '';
    document.getElementById('wiz-openai-key').value = cfg.openai_api_key || '';
    document.getElementById('wiz-anthropic-key').value = cfg.anthropic_api_key || '';
    document.getElementById('wiz-ollama-model').value = cfg.ollama_model || 'qwen2.5:7b';

    const ol = st.ollama || {};
    const olEl = document.getElementById('wiz-ollama-status');
    olEl.innerHTML = ol.online
      ? `<span style="color:#6ee7b7;">Online</span> (${(ol.models || []).join(', ') || 'no models pulled yet'})`
      : `<span style="color:#fca5a5;">Not detected on 11434</span> (<a href="https://ollama.com/download" target="_blank" style="color:#7dd3fc;">Install Ollama</a>)`;

    const pEl = document.getElementById('wiz-ollama-pull');
    if (ol.pull && ol.pull.pulling) {
      pEl.textContent = `⏳ Pulling ${ol.pull.model}: ${ol.pull.status} (${ol.pull.percent}%)`;
      setTimeout(refreshSetupWizardStatus, 2000);
    } else if (ol.pull && ol.pull.status) {
      pEl.textContent = ol.pull.status;
    }

    const pages = (st.rules_status && st.rules_status.indexed_pages) || {};
    ['dcc', 'dnd5e', 'sw5e'].forEach(k => {
      const el = document.getElementById(`wiz-rb-${k}`);
      if (el) {
        const cnt = pages[k] || 0;
        const rs = st.rules_status || {};
        const busy = rs.indexing && (rs.queue || []).some(q => q.system === k && q.status !== 'done');
        if (busy) {
          const cur = rs.current_system === k;
          el.innerHTML = `<span style="color:#7dd3fc;">⏳ Indexing${cur ? ` ${escapeHtml(rs.current_book)}: ${rs.book_pages_done}/${rs.book_pages_total} pages` : ' (queued)'}</span>`;
          setTimeout(refreshSetupWizardStatus, 2000);
          return;
        }
        el.innerHTML = cnt > 0
          ? `<span style="color:#6ee7b7;">✅ Unlocked (${cnt} pages)</span>`
          : `<span style="color:#fde68a;">🔒 Locked (drop PDF below)</span>`;
      }
    });
  } catch (e) {}
}

async function pullOllamaFromWizard() {
  const model = document.getElementById('wiz-ollama-model').value.trim() || 'qwen2.5:7b';
  await api('/api/ollama/pull', 'POST', { model });
  setTimeout(refreshSetupWizardStatus, 600);
}

async function uploadRulebookPdf(sysKey, inp) {
  if (!inp.files || !inp.files.length) return;
  const f = inp.files[0];
  const b64 = await new Promise(res => {
    const r = new FileReader();
    r.onload = () => res(r.result.split(',')[1]);
    r.readAsDataURL(f);
  });
  await api('/api/rules/upload', 'POST', { system: sysKey, filename: f.name, data_b64: b64 });
  setTimeout(() => { refreshSetupWizardStatus(); refreshRulesIndexStatus(); }, 1500);
}

async function saveAndFinishWizard() {
  let mode = 'hybrid';
  document.querySelectorAll('input[name="wiz-mode"]').forEach(r => { if (r.checked) mode = r.value; });
  await api('/api/config', 'POST', {
    setup_completed: true,
    setup_mode: mode,
    cloud_provider: document.getElementById('wiz-cloud-provider').value,
    gemini_api_key: document.getElementById('wiz-gemini-key').value.trim(),
    openai_api_key: document.getElementById('wiz-openai-key').value.trim(),
    anthropic_api_key: document.getElementById('wiz-anthropic-key').value.trim(),
    ollama_model: document.getElementById('wiz-ollama-model').value.trim() || 'qwen2.5:7b'
  });
  closeSetupWizard();
  location.reload();
}

// ============================================================================
// DCC CHARACTER SHEET & JOURNAL BUILDER
// ============================================================================
let currentDccId = '';

function prefillDccPrompt() {
  document.getElementById('chat-dcc-mode').checked = true;
  const inp = document.getElementById('chat-input');
  inp.value = '/dcc Create a Level 1 Human Crawler named Carl (He/Him), Crawler #4122, STR 5 INT 4 CON 5 DEX 4 CHA 3. Background: Childhood (Biking, Scrap Collecting), Adolescence (Boxing, Lockpicking), Career (Coast Guard Tech, Marine Mechanics), Hobbies (Cat Care, Demolition). Equipment: Leather Jacket, Boxers.';
  inp.focus();
}

async function initDccTab() {
  await refreshDccList();
  await refreshDccPortraitGallery();
}

async function refreshDccList(selectId='') {
  try {
    const data = await api('/api/dcc/characters');
    const sel = document.getElementById('dcc-saved-select');
    if (!sel) return;
    sel.innerHTML = '<option value="">-- New Crawler --</option>';
    (data.characters || []).forEach(c => {
      const opt = document.createElement('option');
      opt.value = c.id;
      opt.textContent = `${c.name || c.id} (Lv.${c.level || 0} ${c.race || ''})`;
      sel.appendChild(opt);
    });
    if (selectId) {
      sel.value = selectId;
      currentDccId = selectId;
    } else if (!currentDccId && data.default_character) {
      applyDccCharacterToForm(data.default_character);
    }
    if (data.rules) {
      document.getElementById('dcc-rules-json').value = JSON.stringify(data.rules, null, 2);
    }
  } catch (e) { console.error('initDccTab error:', e); }
}

async function loadSelectedDccCharacter() {
  const id = document.getElementById('dcc-saved-select').value;
  if (!id) { newDccCharacter(); return; }
  const res = await api('/api/dcc/character?id=' + encodeURIComponent(id));
  if (res.ok && res.character) {
    currentDccId = res.character.id;
    applyDccCharacterToForm(res.character);
  }
}

async function newDccCharacter() {
  currentDccId = '';
  document.getElementById('dcc-saved-select').value = '';
  const data = await api('/api/dcc/characters');
  if (data.default_character) applyDccCharacterToForm(data.default_character);
}

function getDccFormState() {
  const attacks = [];
  document.querySelectorAll('#dcc-attacks-list .dcc-atk-row').forEach(row => {
    attacks.push({
      name: row.querySelector('.atk-name').value.trim(),
      rank: parseInt(row.querySelector('.atk-rank').value || '3', 10),
      stat: row.querySelector('.atk-stat').value,
      damage_dice: row.querySelector('.atk-dmg').value.trim() || '1d4',
      effects: row.querySelector('.atk-fx').value.trim()
    });
  });
  const skills = [];
  document.querySelectorAll('#dcc-skills-list .dcc-sk-row').forEach(row => {
    skills.push({
      name: row.querySelector('.sk-name').value.trim(),
      origin: row.querySelector('.sk-orig').value.trim(),
      rank: parseInt(row.querySelector('.sk-rank').value || '1', 10),
      stat: row.querySelector('.sk-stat').value,
      check_type: row.querySelector('.sk-type').value,
      notes: row.querySelector('.sk-notes').value.trim()
    });
  });
  return {
    id: currentDccId,
    name: document.getElementById('dcc-name').value.trim(),
    race: document.getElementById('dcc-race').value.trim(),
    gender: document.getElementById('dcc-gender').value.trim(),
    level: document.getElementById('dcc-level').value.trim(),
    crawler_number: document.getElementById('dcc-number').value.trim(),
    class_name: document.getElementById('dcc-class').value.trim(),
    floor: document.getElementById('dcc-floor').value.trim(),
    size: document.getElementById('dcc-size').value.trim(),
    move: document.getElementById('dcc-move').value.trim(),
    step: document.getElementById('dcc-step').value.trim(),
    ai_favor: document.getElementById('dcc-aifavor').value.trim(),
    portrait_path: document.getElementById('dcc-portrait-path').value.trim(),
    stats: {
      STR: { unenhanced: parseInt(document.getElementById('dcc-str-un').value || '4', 10), enhanced: parseInt(document.getElementById('dcc-str-en').value || '4', 10) },
      INT: { unenhanced: parseInt(document.getElementById('dcc-int-un').value || '4', 10), enhanced: parseInt(document.getElementById('dcc-int-en').value || '4', 10) },
      CON: { unenhanced: parseInt(document.getElementById('dcc-con-un').value || '4', 10), enhanced: parseInt(document.getElementById('dcc-con-en').value || '4', 10) },
      DEX: { unenhanced: parseInt(document.getElementById('dcc-dex-un').value || '4', 10), enhanced: parseInt(document.getElementById('dcc-dex-en').value || '4', 10) },
      CHA: { unenhanced: parseInt(document.getElementById('dcc-cha-un').value || '4', 10), enhanced: parseInt(document.getElementById('dcc-cha-en').value || '4', 10) }
    },
    vitals: {
      hb_lost: parseInt(document.getElementById('dcc-hb-lost').value || '0', 10),
      popularity: parseInt(document.getElementById('dcc-popularity').value || '0', 10),
      mana_current: parseInt(document.getElementById('dcc-mana-cur').value || '0', 10),
      mana_full: parseInt(document.getElementById('dcc-mana-cur').value || '0', 10) >= parseInt(document.getElementById('dcc-mana-max').value || '0', 10),
      evade_buffs: parseInt(document.getElementById('dcc-evade-buff').value || '0', 10),
      armor: parseInt(document.getElementById('dcc-dr-armor').value || '0', 10),
      dr_buffs: parseInt(document.getElementById('dcc-dr-buff').value || '0', 10)
    },
    external_buffs: [
      document.getElementById('dcc-buff-1').value.trim(),
      document.getElementById('dcc-buff-2').value.trim(),
      document.getElementById('dcc-buff-3').value.trim()
    ],
    attacks,
    skills,
    gear: {
      head: document.getElementById('dcc-gear-head').value.trim(),
      torso: document.getElementById('dcc-gear-torso').value.trim(),
      arms: document.getElementById('dcc-gear-arms').value.trim(),
      hands: document.getElementById('dcc-gear-hands').value.trim(),
      legs: document.getElementById('dcc-gear-legs').value.trim(),
      feet: document.getElementById('dcc-gear-feet').value.trim(),
      accessories: document.getElementById('dcc-gear-acc').value.trim()
    },
    past_trauma: document.getElementById('dcc-trauma').value.trim(),
    loose_ends: document.getElementById('dcc-loose').value.trim(),
    regrets: document.getElementById('dcc-regrets').value.trim(),
    notes: document.getElementById('dcc-notes').value.trim()
  };
}

function fmtDccMod(n) { return (n >= 0 ? '+' : '') + n; }

function applyDccCharacterToForm(c) {
  if (!c) return;
  currentDccId = c.id || '';
  document.getElementById('dcc-name').value = c.name || '';
  document.getElementById('dcc-race').value = c.race || 'Human';
  document.getElementById('dcc-gender').value = c.gender || '';
  document.getElementById('dcc-level').value = c.level ?? '0';
  document.getElementById('dcc-number').value = c.crawler_number || '';
  document.getElementById('dcc-class').value = c.class_name || 'None';
  document.getElementById('dcc-floor').value = c.floor || '1';
  document.getElementById('dcc-size').value = c.size || 'Medium';
  document.getElementById('dcc-move').value = c.move || '20 ft';
  document.getElementById('dcc-step').value = c.step || '10 ft';
  document.getElementById('dcc-aifavor').value = c.ai_favor ?? '1';

  const st = c.stats || {};
  ['str','int','con','dex','cha'].forEach(k => {
    const s = st[k.toUpperCase()] || { unenhanced: 4, enhanced: 4, mod: 2 };
    document.getElementById(`dcc-${k}-un`).value = s.unenhanced ?? 4;
    document.getElementById(`dcc-${k}-en`).value = s.enhanced ?? 4;
    document.getElementById(`dcc-${k}-mod`).value = fmtDccMod(s.mod ?? 0);
  });

  const vt = c.vitals || {};
  document.getElementById('dcc-hb-lost').value = vt.hb_lost ?? 0;
  renderDccHealthBar(vt.hb_value ?? 2, vt.hb_slots ?? 10);
  document.getElementById('dcc-mana-cur').value = vt.mana_current ?? 4;
  document.getElementById('dcc-mana-max').value = vt.mana_max ?? 4;
  document.getElementById('dcc-evade-buff').value = vt.evade_buffs ?? 0;
  document.getElementById('dcc-evade-tot').value = fmtDccMod(vt.evade_total ?? 0);
  document.getElementById('dcc-dr-armor').value = vt.armor ?? 0;
  document.getElementById('dcc-dr-buff').value = vt.dr_buffs ?? 0;
  document.getElementById('dcc-dr-tot').value = vt.dr_total ?? 0;
  document.getElementById('dcc-popularity').value = vt.popularity ?? 0;

  const ext = c.external_buffs || ['', '', ''];
  document.getElementById('dcc-buff-1').value = ext[0] || '';
  document.getElementById('dcc-buff-2').value = ext[1] || '';
  document.getElementById('dcc-buff-3').value = ext[2] || '';

  setDccPortraitPath(c.portrait_path || '');

  const atkList = document.getElementById('dcc-attacks-list');
  atkList.innerHTML = '';
  (c.attacks || []).forEach(a => addDccAttackRow(a));

  const skList = document.getElementById('dcc-skills-list');
  skList.innerHTML = '';
  (c.skills || []).forEach(s => addDccSkillRow(s));

  const gr = c.gear || {};
  document.getElementById('dcc-gear-head').value = gr.head || '';
  document.getElementById('dcc-gear-torso').value = gr.torso || '';
  document.getElementById('dcc-gear-arms').value = gr.arms || '';
  document.getElementById('dcc-gear-hands').value = gr.hands || '';
  document.getElementById('dcc-gear-legs').value = gr.legs || '';
  document.getElementById('dcc-gear-feet').value = gr.feet || '';
  document.getElementById('dcc-gear-acc').value = gr.accessories || '';

  document.getElementById('dcc-trauma').value = c.past_trauma || '';
  document.getElementById('dcc-loose').value = c.loose_ends || '';
  document.getElementById('dcc-regrets').value = c.regrets || '';
  document.getElementById('dcc-notes').value = c.notes || '';
}

function addDccAttackRow(a={}) {
  const list = document.getElementById('dcc-attacks-list');
  const div = document.createElement('div');
  div.className = 'dcc-atk-row';
  div.style.cssText = 'display:grid; grid-template-columns:2fr 60px 70px 80px 2fr 30px; gap:4px; align-items:center;';
  div.innerHTML = `
    <input class="atk-name" placeholder="Attack Name" value="${(a.name || '').replace(/"/g, '&quot;')}">
    <input class="atk-rank" type="number" title="Rank" value="${a.rank ?? 3}">
    <select class="atk-stat">
      <option value="STR" ${a.stat==='STR'?'selected':''}>STR</option>
      <option value="DEX" ${a.stat==='DEX'?'selected':''}>DEX</option>
      <option value="INT" ${a.stat==='INT'?'selected':''}>INT</option>
      <option value="CON" ${a.stat==='CON'?'selected':''}>CON</option>
      <option value="CHA" ${a.stat==='CHA'?'selected':''}>CHA</option>
    </select>
    <input class="atk-dmg" placeholder="1d4" value="${(a.damage_dice || '1d4').replace(/"/g, '&quot;')}">
    <input class="atk-fx" placeholder="Effects / Check / AI Favor" value="${(a.effects || '').replace(/"/g, '&quot;')}">
    <button type="button" class="btn secondary" style="padding:4px 6px; color:#fca5a5;" onclick="this.parentElement.remove()">✖</button>
  `;
  list.appendChild(div);
}

function addDccSkillRow(s={}) {
  const list = document.getElementById('dcc-skills-list');
  const div = document.createElement('div');
  div.className = 'dcc-sk-row';
  div.style.cssText = 'display:grid; grid-template-columns:2fr 1.2fr 55px 75px 1.2fr 1.5fr 30px; gap:4px; align-items:center;';
  div.innerHTML = `
    <input class="sk-name" placeholder="Skill Name" value="${(s.name || '').replace(/"/g, '&quot;')}">
    <input class="sk-orig" placeholder="Origin" value="${(s.origin || '').replace(/"/g, '&quot;')}">
    <input class="sk-rank" type="number" min="1" value="${s.rank ?? 1}">
    <select class="sk-stat">
      <option value="STR" ${s.stat==='STR'?'selected':''}>STR</option>
      <option value="INT" ${s.stat==='INT'?'selected':''}>INT</option>
      <option value="CON" ${s.stat==='CON'?'selected':''}>CON</option>
      <option value="DEX" ${s.stat==='DEX'?'selected':''}>DEX</option>
      <option value="CHA" ${s.stat==='CHA'?'selected':''}>CHA</option>
      <option value="None" ${(!s.stat || s.stat==='None')?'selected':''}>None</option>
    </select>
    <select class="sk-type">
      <option value="Unopposed" ${s.check_type==='Unopposed'?'selected':''}>Unopposed</option>
      <option value="Opposed" ${s.check_type==='Opposed'?'selected':''}>Opposed</option>
      <option value="Passive" ${s.check_type==='Passive'?'selected':''}>Passive</option>
      <option value="Evade" ${s.check_type==='Evade'?'selected':''}>Evade</option>
    </select>
    <input class="sk-notes" placeholder="Notes" value="${(s.notes || '').replace(/"/g, '&quot;')}">
    <button type="button" class="btn secondary" style="padding:4px 6px; color:#fca5a5;" onclick="this.parentElement.remove()">✖</button>
  `;
  list.appendChild(div);
}

let dccHbValue = 2, dccHbSlots = 10;

function renderDccHealthBar(value, slots) {
  dccHbValue = value; dccHbSlots = slots;
  const lost = Math.max(0, Math.min(slots, parseInt(document.getElementById('dcc-hb-lost').value || '0', 10)));
  const remaining = slots - lost;
  const bar = document.getElementById('dcc-hb-bar');
  bar.innerHTML = '';
  for (let i = 1; i <= slots; i++) {
    const cell = document.createElement('button');
    cell.type = 'button';
    const alive = i <= remaining;
    cell.textContent = value;
    cell.title = `${Math.round(i * 100 / slots)}% slot` + (alive ? '' : ' (lost)');
    cell.style.cssText = `padding:6px 0; font-size:12px; font-weight:700; border-radius:4px; cursor:pointer; border:1px solid ${alive ? '#10b981' : '#7f1d1d'}; background:${alive ? '#064e3b' : '#2a0b0b'}; color:${alive ? '#a7f3d0' : '#fca5a5'}; text-decoration:${alive ? 'none' : 'line-through'};`;
    // Click a slot to set Health to that point; click the top remaining slot again to lose it.
    cell.onclick = () => {
      const newRemaining = (i === remaining) ? i - 1 : i;
      document.getElementById('dcc-hb-lost').value = slots - newRemaining;
      renderDccHealthBar(dccHbValue, dccHbSlots);
    };
    bar.appendChild(cell);
  }
  document.getElementById('dcc-hb-summary').textContent =
    `${remaining}/${slots} slots (${remaining * 10}%) — ${remaining * value}/${slots * value} Health` + (remaining === 0 ? ' — DYING' : '');
}

async function recalcDccCharacter() {
  const st = getDccFormState();
  const res = await api('/api/dcc/calculate', 'POST', st);
  if (res.ok && res.character) applyDccCharacterToForm(res.character);
}

async function saveDccCharacter() {
  const res = await api('/api/dcc/save', 'POST', getDccFormState());
  if (res.ok && res.character) {
    applyDccCharacterToForm(res.character);
    await refreshDccList(res.character.id);
  }
}

async function deleteDccCharacter() {
  if (!currentDccId) return;
  if (!confirm('Delete this saved Crawler?')) return;
  await api('/api/dcc/delete', 'POST', { id: currentDccId });
  await newDccCharacter();
  await refreshDccList();
}

function setDccPortraitPath(diskPath, previewUrl='') {
  document.getElementById('dcc-portrait-path').value = diskPath || '';
  const img = document.getElementById('dcc-portrait-preview');
  const empty = document.getElementById('dcc-portrait-empty');
  if (diskPath) {
    const fname = diskPath.split(/[\\/]/).pop();
    img.src = previewUrl || ('/outputs/images/' + encodeURIComponent(fname));
    img.style.display = 'block';
    empty.style.display = 'none';
  } else {
    img.src = '';
    img.style.display = 'none';
    empty.style.display = 'block';
  }
}

function clearDccPortrait() { setDccPortraitPath(''); }

async function uploadPortraitFile(inp, setFn) {
  if (!inp.files || !inp.files.length) return;
  const f = inp.files[0];
  const b64 = await new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result).split(',')[1]);
    r.onerror = () => reject(r.error);
    r.readAsDataURL(f);
  });
  inp.value = '';
  const res = await api('/api/portraits/upload', 'POST', { filename: f.name, data_b64: b64 });
  if (!res.ok) { alert(res.error || 'Portrait upload failed.'); return; }
  setFn(res.disk_path, res.url);
}

async function renderPortraitPicker(boxId, setFn, limit, w, h) {
  try {
    const g = await api('/api/portraits');
    const box = document.getElementById(boxId);
    if (!box) return;
    box.innerHTML = '';
    if (!(g.images || []).length) {
      box.textContent = 'No portraits uploaded yet.';
      return;
    }
    g.images.slice(0, limit).forEach(im => {
      const thumb = document.createElement('img');
      thumb.src = im.url;
      thumb.title = im.filename;
      thumb.style.cssText = `width:${w}px; height:${h}px; object-fit:cover; border-radius:4px; border:1px solid var(--border); cursor:pointer;`;
      thumb.onclick = () => setFn(im.disk_path, im.url);
      box.appendChild(thumb);
    });
  } catch (e) {}
}

function refreshDccPortraitGallery() { return renderPortraitPicker('dcc-portrait-gallery', setDccPortraitPath, 18, 52, 72); }

async function exportDccPdfs(exportSheet, exportJournal) {
  const statusEl = document.getElementById('dcc-export-status');
  statusEl.innerHTML = '⏳ Generating printable PDFs...';
  const res = await api('/api/dcc/export-pdf', 'POST', {
    character: getDccFormState(),
    export_sheet: exportSheet,
    export_journal: exportJournal
  });
  if (!res.ok) {
    statusEl.innerHTML = `<span style="color:#fca5a5;">❌ Export failed: ${escapeHtml(res.error || 'Unknown error')}</span>`;
    return;
  }
  applyDccCharacterToForm(res.character);
  await refreshDccList(res.character.id);
  let links = [];
  if (res.files && res.files.sheet) {
    links.push(`<a href="${res.files.sheet.url}" target="_blank" class="btn secondary" style="display:inline-flex; padding:6px 12px; text-decoration:none; border-color:#8b5cf6; color:#ddd6fe;">📄 Open / Print Character Sheet (${res.files.sheet.filename})</a>`);
  }
  if (res.files && res.files.journal) {
    links.push(`<a href="${res.files.journal.url}" target="_blank" class="btn secondary" style="display:inline-flex; padding:6px 12px; text-decoration:none; border-color:#10b981; color:#a7f3d0;">📘 Open / Print Character Journal (${res.files.journal.filename})</a>`);
  }
  statusEl.innerHTML = `<div style="color:#6ee7b7; margin-bottom:6px;">✅ Exported Session 0 PDFs to <code>${appDataDir ? `${appDataDir}\\outputs\\dcc\\` : 'outputs\\dcc\\'}</code>!</div><div style="display:flex; gap:8px; flex-wrap:wrap;">${links.join('')}</div>`;
}

async function saveDccRulesConfig() {
  try {
    const parsed = JSON.parse(document.getElementById('dcc-rules-json').value);
    const res = await api('/api/dcc/rules', 'POST', parsed);
    if (res.ok) {
      await recalcDccCharacter();
      alert('DCC Rulebook Table 2 & formulas saved!');
    }
  } catch (e) {
    alert('Invalid JSON: ' + e.message);
  }
}

// ============================================================================
// SW5E CHARACTER & STARSHIP BUILDER
// ============================================================================
let currentSw5eCharId = '';
let currentSw5eShipId = '';

function prefillSw5ePrompt() {
  document.getElementById('chat-dcc-mode').checked = false;
  document.getElementById('chat-sw5e-mode').checked = true;
  const inp = document.getElementById('chat-input');
  inp.value = '/sw5e Create a Level 1 Twi\'lek Operative (Pilot, Scoundrel background, Charmer feat) named Kaelen Voss, plus a Tier 0 Medium YT-1300f Light Freighter named The Kessel Runner.';
  inp.focus();
}

async function initSw5eTab() {
  await refreshSw5eLists();
}

async function refreshSw5eLists(selCharId='', selShipId='') {
  try {
    const data = await api('/api/sw5e/state');
    const cSel = document.getElementById('sw5e-char-select');
    if (cSel) {
      cSel.innerHTML = '<option value="">-- New Character --</option>';
      (data.characters || []).forEach(c => {
        const opt = document.createElement('option');
        opt.value = c.id;
        opt.textContent = `${c.name || c.id} (Lv.${c.level || 1} ${c.species || ''} ${c.class_name || ''})`;
        cSel.appendChild(opt);
      });
      if (selCharId) { cSel.value = selCharId; currentSw5eCharId = selCharId; }
      else if (!currentSw5eCharId && data.default_character) applySw5eCharToForm(data.default_character);
    }
    const sSel = document.getElementById('sw5e-ship-select');
    if (sSel) {
      sSel.innerHTML = '<option value="">-- New Starship --</option>';
      (data.ships || []).forEach(s => {
        const opt = document.createElement('option');
        opt.value = s.id;
        opt.textContent = `${s.name || s.id} (${s.size || ''} Tier ${s.tier ?? 0})`;
        sSel.appendChild(opt);
      });
      if (selShipId) { sSel.value = selShipId; currentSw5eShipId = selShipId; }
      else if (!currentSw5eShipId && data.default_ship) applySw5eShipToForm(data.default_ship);
    }
  } catch (e) { console.error('initSw5eTab error:', e); }
}

async function loadSelectedSw5eChar() {
  const id = document.getElementById('sw5e-char-select').value;
  if (!id) { newSw5eChar(); return; }
  const res = await api('/api/sw5e/character?id=' + encodeURIComponent(id));
  if (res.ok && res.character) applySw5eCharToForm(res.character);
}

async function loadSelectedSw5eShip() {
  const id = document.getElementById('sw5e-ship-select').value;
  if (!id) { newSw5eShip(); return; }
  const res = await api('/api/sw5e/ship?id=' + encodeURIComponent(id));
  if (res.ok && res.ship) applySw5eShipToForm(res.ship);
}

async function newSw5eChar() {
  currentSw5eCharId = '';
  document.getElementById('sw5e-char-select').value = '';
  const data = await api('/api/sw5e/state');
  if (data.default_character) applySw5eCharToForm(data.default_character);
}

async function newSw5eShip() {
  currentSw5eShipId = '';
  document.getElementById('sw5e-ship-select').value = '';
  const data = await api('/api/sw5e/state');
  if (data.default_ship) applySw5eShipToForm(data.default_ship);
}

function addSw5eCharWeapon(w={}) {
  const box = document.getElementById('sw5e-c-weapons');
  const row = document.createElement('div');
  row.className = 'sw5e-cw-row';
  row.style.cssText = 'display:grid; grid-template-columns:2fr 60px 1.4fr 80px 1.4fr 28px; gap:4px; align-items:center;';
  row.innerHTML = `
    <input class="cw-name" placeholder="Blaster Pistol" value="${(w.name||'').replace(/"/g,'&quot;')}">
    <input class="cw-atk" placeholder="+4" value="${(w.attack||'').replace(/"/g,'&quot;')}">
    <input class="cw-dmg" placeholder="1d6+2 Energy" value="${(w.damage||'').replace(/"/g,'&quot;')}">
    <input class="cw-rng" placeholder="40/160" value="${(w.range||'').replace(/"/g,'&quot;')}">
    <input class="cw-misc" placeholder="Blaster, Reload" value="${(w.misc||'').replace(/"/g,'&quot;')}">
    <button type="button" class="btn secondary" style="padding:4px 6px; color:#fca5a5;" onclick="this.parentElement.remove()">✖</button>
  `;
  box.appendChild(row);
}

function addSw5eShipWeapon(w={}) {
  const box = document.getElementById('sw5e-s-weapons');
  const row = document.createElement('div');
  row.className = 'sw5e-sw-row';
  row.style.cssText = 'display:grid; grid-template-columns:2fr 55px 1.4fr 80px 90px 28px; gap:4px; align-items:center;';
  row.innerHTML = `
    <input class="sw-name" placeholder="Dual Laser Cannon" value="${(w.name||'').replace(/"/g,'&quot;')}">
    <input class="sw-atk" placeholder="+3" value="${(w.attack||'').replace(/"/g,'&quot;')}">
    <input class="sw-dmg" placeholder="2d8 Energy" value="${(w.damage||'').replace(/"/g,'&quot;')}">
    <input class="sw-rng" placeholder="300/1200" value="${(w.range||'').replace(/"/g,'&quot;')}">
    <input class="sw-arc" placeholder="Turret 360" value="${(w.arc||'').replace(/"/g,'&quot;')}">
    <button type="button" class="btn secondary" style="padding:4px 6px; color:#fca5a5;" onclick="this.parentElement.remove()">✖</button>
  `;
  box.appendChild(row);
}

function addSw5eCrewRow(c={}) {
  const box = document.getElementById('sw5e-s-crew');
  const row = document.createElement('div');
  row.className = 'sw5e-cr-row';
  row.style.cssText = 'display:grid; grid-template-columns:1.5fr 1fr 28px; gap:4px; align-items:center;';
  row.innerHTML = `
    <input class="cr-name" placeholder="Character Name" value="${(c.name||'').replace(/"/g,'&quot;')}">
    <input class="cr-role" placeholder="Pilot / Gunner / Mechanic" value="${(c.role||'').replace(/"/g,'&quot;')}">
    <button type="button" class="btn secondary" style="padding:4px 6px; color:#fca5a5;" onclick="this.parentElement.remove()">✖</button>
  `;
  box.appendChild(row);
}

function getSw5eCharState() {
  const weapons = [];
  document.querySelectorAll('#sw5e-c-weapons .sw5e-cw-row').forEach(r => {
    weapons.push({
      name: r.querySelector('.cw-name').value.trim(),
      attack: r.querySelector('.cw-atk').value.trim(),
      damage: r.querySelector('.cw-dmg').value.trim(),
      range: r.querySelector('.cw-rng').value.trim(),
      misc: r.querySelector('.cw-misc').value.trim(),
      weight: ''
    });
  });
  const skill_ranks = {};
  document.getElementById('sw5e-c-skills').value.split(',').map(s => s.trim()).filter(Boolean).forEach(s => { skill_ranks[s] = 1; });
  const save_profs = document.getElementById('sw5e-c-saves').value.split(',').map(s => s.trim().toUpperCase()).filter(Boolean);
  return {
    id: currentSw5eCharId,
    name: document.getElementById('sw5e-c-name').value.trim(),
    species: document.getElementById('sw5e-c-species').value.trim(),
    class_name: document.getElementById('sw5e-c-class').value.trim(),
    level: parseInt(document.getElementById('sw5e-c-level').value || '1', 10),
    background: document.getElementById('sw5e-c-bg').value.trim(),
    alignment: document.getElementById('sw5e-c-align').value.trim(),
    size: document.getElementById('sw5e-c-size').value.trim(),
    speed: document.getElementById('sw5e-c-speed').value.trim(),
    deployment_role: document.getElementById('sw5e-c-role').value.trim(),
    starting_feat: document.getElementById('sw5e-c-feat').value.trim(),
    credits: document.getElementById('sw5e-c-credits').value.trim(),
    player_name: document.getElementById('sw5e-c-player').value.trim(),
    stats: {
      STR: parseInt(document.getElementById('sw5e-c-str').value || '10', 10),
      DEX: parseInt(document.getElementById('sw5e-c-dex').value || '10', 10),
      CON: parseInt(document.getElementById('sw5e-c-con').value || '10', 10),
      INT: parseInt(document.getElementById('sw5e-c-int').value || '10', 10),
      WIS: parseInt(document.getElementById('sw5e-c-wis').value || '10', 10),
      CHA: parseInt(document.getElementById('sw5e-c-cha').value || '10', 10)
    },
    ac: parseInt(document.getElementById('sw5e-c-ac').value || '10', 10),
    hp_current: parseInt(document.getElementById('sw5e-c-hpcur').value || '10', 10),
    hp_max: parseInt(document.getElementById('sw5e-c-hpmax').value || '10', 10),
    hit_dice: document.getElementById('sw5e-c-hd').value.trim(),
    force_points: parseInt(document.getElementById('sw5e-c-fp').value || '0', 10),
    tech_points: parseInt(document.getElementById('sw5e-c-tp').value || '0', 10),
    armor_notes: document.getElementById('sw5e-c-armor').value.trim(),
    weapons,
    skill_ranks,
    save_profs,
    languages: document.getElementById('sw5e-c-langs').value.trim(),
    features: document.getElementById('sw5e-c-features').value.trim(),
    equipment: document.getElementById('sw5e-c-equip').value.trim()
  };
}

function applySw5eCharToForm(c) {
  if (!c) return;
  currentSw5eCharId = c.id || '';
  document.getElementById('sw5e-c-name').value = c.name || '';
  document.getElementById('sw5e-c-species').value = c.species || 'Human';
  document.getElementById('sw5e-c-class').value = c.class_name || 'Operative';
  document.getElementById('sw5e-c-level').value = c.level ?? 1;
  document.getElementById('sw5e-c-bg').value = c.background || '';
  document.getElementById('sw5e-c-align').value = c.alignment || '';
  document.getElementById('sw5e-c-size').value = c.size || 'Medium';
  document.getElementById('sw5e-c-speed').value = c.speed || '30 ft.';
  document.getElementById('sw5e-c-role').value = c.deployment_role || '';
  document.getElementById('sw5e-c-feat').value = c.starting_feat || '';
  document.getElementById('sw5e-c-credits').value = c.credits || '1000';
  document.getElementById('sw5e-c-player').value = c.player_name || '';

  const st = c.stats || {};
  const md = c.mods || {};
  ['str','dex','con','int','wis','cha'].forEach(k => {
    const K = k.toUpperCase();
    document.getElementById(`sw5e-c-${k}`).value = st[K] ?? 10;
    const m = md[K] ?? Math.floor(((st[K] ?? 10) - 10) / 2);
    document.getElementById(`sw5e-c-${k}-m`).textContent = (m >= 0 ? '+' : '') + m;
  });
  document.getElementById('sw5e-c-ac').value = c.ac ?? 10;
  document.getElementById('sw5e-c-hpcur').value = c.hp_current ?? 10;
  document.getElementById('sw5e-c-hpmax').value = c.hp_max ?? 10;
  document.getElementById('sw5e-c-hd').value = c.hit_dice || '1d8';
  document.getElementById('sw5e-c-fp').value = c.force_points ?? 0;
  document.getElementById('sw5e-c-tp').value = c.tech_points ?? 0;
  document.getElementById('sw5e-c-armor').value = c.armor_notes || '';

  const wBox = document.getElementById('sw5e-c-weapons');
  wBox.innerHTML = '';
  (c.weapons || []).forEach(w => addSw5eCharWeapon(w));

  const sks = Object.entries(c.skill_ranks || {}).filter(([,r]) => r > 0).map(([n]) => n);
  document.getElementById('sw5e-c-skills').value = sks.join(', ');
  document.getElementById('sw5e-c-saves').value = (c.save_profs || []).join(', ');
  document.getElementById('sw5e-c-langs').value = c.languages || 'Galactic Basic';
  document.getElementById('sw5e-c-features').value = c.features || '';
  document.getElementById('sw5e-c-equip').value = c.equipment || '';
}

function getSw5eShipState() {
  const weapons = [];
  document.querySelectorAll('#sw5e-s-weapons .sw5e-sw-row').forEach(r => {
    weapons.push({
      name: r.querySelector('.sw-name').value.trim(),
      attack: r.querySelector('.sw-atk').value.trim(),
      damage: r.querySelector('.sw-dmg').value.trim(),
      range: r.querySelector('.sw-rng').value.trim(),
      arc: r.querySelector('.sw-arc').value.trim(),
      notes: ''
    });
  });
  const crew = [];
  document.querySelectorAll('#sw5e-s-crew .sw5e-cr-row').forEach(r => {
    crew.push({
      name: r.querySelector('.cr-name').value.trim(),
      role: r.querySelector('.cr-role').value.trim()
    });
  });
  const modifications = document.getElementById('sw5e-s-mods').value.split('\n').map(ln => ln.trim()).filter(Boolean).map(ln => {
    const parts = ln.split('|').map(p => p.trim());
    return { name: parts[0] || '', type: parts[1] || 'Suite', price: parts[2] || '', description: parts[3] || '' };
  });
  return {
    id: currentSw5eShipId,
    name: document.getElementById('sw5e-s-name').value.trim(),
    size: document.getElementById('sw5e-s-size').value,
    tier: parseInt(document.getElementById('sw5e-s-tier').value || '0', 10),
    model: document.getElementById('sw5e-s-model').value.trim(),
    manufacturer: document.getElementById('sw5e-s-mfg').value.trim(),
    role_spec: document.getElementById('sw5e-s-role').value.trim(),
    flying_speed: document.getElementById('sw5e-s-fly').value.trim(),
    turning_speed: document.getElementById('sw5e-s-turn').value.trim(),
    hyperdrive: document.getElementById('sw5e-s-hyper').value.trim(),
    stats: {
      STR: parseInt(document.getElementById('sw5e-s-str').value || '10', 10),
      DEX: parseInt(document.getElementById('sw5e-s-dex').value || '10', 10),
      CON: parseInt(document.getElementById('sw5e-s-con').value || '10', 10),
      INT: parseInt(document.getElementById('sw5e-s-int').value || '10', 10),
      WIS: parseInt(document.getElementById('sw5e-s-wis').value || '10', 10),
      CHA: parseInt(document.getElementById('sw5e-s-cha').value || '10', 10)
    },
    ac: parseInt(document.getElementById('sw5e-s-ac').value || '12', 10),
    dr: document.getElementById('sw5e-s-dr').value.trim(),
    hp_current: parseInt(document.getElementById('sw5e-s-hpcur').value || '24', 10),
    hp_max: parseInt(document.getElementById('sw5e-s-hpmax').value || '24', 10),
    sp_current: parseInt(document.getElementById('sw5e-s-spcur').value || '24', 10),
    sp_max: parseInt(document.getElementById('sw5e-s-spmax').value || '24', 10),
    hull_dice: document.getElementById('sw5e-s-hd').value.trim(),
    shield_dice: document.getElementById('sw5e-s-sd').value.trim(),
    weapons,
    crew,
    modifications
  };
}

function applySw5eShipToForm(s) {
  if (!s) return;
  currentSw5eShipId = s.id || '';
  document.getElementById('sw5e-s-name').value = s.name || '';
  document.getElementById('sw5e-s-size').value = s.size || 'Medium';
  document.getElementById('sw5e-s-tier').value = s.tier ?? 0;
  document.getElementById('sw5e-s-model').value = s.model || '';
  document.getElementById('sw5e-s-mfg').value = s.manufacturer || '';
  document.getElementById('sw5e-s-role').value = s.role_spec || '';
  document.getElementById('sw5e-s-fly').value = s.flying_speed || '300 ft.';
  document.getElementById('sw5e-s-turn').value = s.turning_speed || '200 ft.';
  document.getElementById('sw5e-s-hyper').value = s.hyperdrive || '';

  const st = s.stats || {};
  const md = s.mods || {};
  ['str','dex','con','int','wis','cha'].forEach(k => {
    const K = k.toUpperCase();
    document.getElementById(`sw5e-s-${k}`).value = st[K] ?? 10;
    const m = md[K] ?? Math.floor(((st[K] ?? 10) - 10) / 2);
    document.getElementById(`sw5e-s-${k}-m`).textContent = (m >= 0 ? '+' : '') + m;
  });
  document.getElementById('sw5e-s-ac').value = s.ac ?? 12;
  document.getElementById('sw5e-s-dr').value = s.dr ?? '4';
  document.getElementById('sw5e-s-hpcur').value = s.hp_current ?? 36;
  document.getElementById('sw5e-s-hpmax').value = s.hp_max ?? 36;
  document.getElementById('sw5e-s-spcur').value = s.sp_current ?? 36;
  document.getElementById('sw5e-s-spmax').value = s.sp_max ?? 36;
  document.getElementById('sw5e-s-hd').value = s.hull_dice || '3d8';
  document.getElementById('sw5e-s-sd').value = s.shield_dice || '3d8';
  document.getElementById('sw5e-s-caps').value = `${s.mod_cap ?? 30} / ${s.max_suites ?? 7}`;

  const wBox = document.getElementById('sw5e-s-weapons');
  wBox.innerHTML = '';
  (s.weapons || []).forEach(w => addSw5eShipWeapon(w));

  const cBox = document.getElementById('sw5e-s-crew');
  cBox.innerHTML = '';
  (s.crew || []).forEach(c => addSw5eCrewRow(c));

  document.getElementById('sw5e-s-mods').value = (s.modifications || []).map(m => `${m.name} | ${m.type} | ${m.price} | ${m.description}`).join('\n');
}

async function recalcSw5eChar() {
  const res = await api('/api/sw5e/calculate-char', 'POST', getSw5eCharState());
  if (res.ok && res.character) applySw5eCharToForm(res.character);
}

async function recalcSw5eShip() {
  const res = await api('/api/sw5e/calculate-ship', 'POST', getSw5eShipState());
  if (res.ok && res.ship) applySw5eShipToForm(res.ship);
}

async function saveSw5eChar() {
  const res = await api('/api/sw5e/save-char', 'POST', getSw5eCharState());
  if (res.ok && res.character) {
    applySw5eCharToForm(res.character);
    await refreshSw5eLists(res.character.id, currentSw5eShipId);
  }
}

async function saveSw5eShip() {
  const res = await api('/api/sw5e/save-ship', 'POST', getSw5eShipState());
  if (res.ok && res.ship) {
    applySw5eShipToForm(res.ship);
    await refreshSw5eLists(currentSw5eCharId, res.ship.id);
  }
}

async function deleteSw5eChar() {
  if (!currentSw5eCharId || !confirm('Delete this SW5e Character?')) return;
  await api('/api/sw5e/delete-char', 'POST', { id: currentSw5eCharId });
  await newSw5eChar();
  await refreshSw5eLists('', currentSw5eShipId);
}

async function deleteSw5eShip() {
  if (!currentSw5eShipId || !confirm('Delete this SW5e Starship?')) return;
  await api('/api/sw5e/delete-ship', 'POST', { id: currentSw5eShipId });
  await newSw5eShip();
  await refreshSw5eLists(currentSw5eCharId, '');
}

async function exportSw5ePdfs(exportChar, exportShip) {
  const statusEl = document.getElementById('sw5e-export-status');
  statusEl.innerHTML = '⏳ Exporting SW5e PDF(s)...';
  const payload = {};
  if (exportChar) payload.character = getSw5eCharState();
  if (exportShip) payload.ship = getSw5eShipState();
  const res = await api('/api/sw5e/export-pdf', 'POST', payload);
  if (!res.ok) {
    statusEl.innerHTML = `<span style="color:#fca5a5;">❌ Export failed: ${escapeHtml(res.error || 'Unknown error')}</span>`;
    return;
  }
  if (res.character) applySw5eCharToForm(res.character);
  if (res.ship) applySw5eShipToForm(res.ship);
  await refreshSw5eLists(res.character?.id || currentSw5eCharId, res.ship?.id || currentSw5eShipId);
  const links = [];
  if (res.files?.character) {
    links.push(`<a href="${res.files.character.url}" target="_blank" class="btn secondary" style="display:inline-flex; padding:6px 12px; text-decoration:none; border-color:#38bdf8; color:#bae6fd;">🧑 Open / Print Character PDF (${res.files.character.filename})</a>`);
  }
  if (res.files?.ship) {
    links.push(`<a href="${res.files.ship.url}" target="_blank" class="btn secondary" style="display:inline-flex; padding:6px 12px; text-decoration:none; border-color:#f59e0b; color:#fde68a;">🛸 Open / Print Starship PDF (${res.files.ship.filename})</a>`);
  }
  statusEl.innerHTML = `<div style="color:#6ee7b7; margin-bottom:6px;">✅ Exported SW5e PDFs to <code>${appDataDir ? `${appDataDir}\\outputs\\sw5e\\` : 'outputs\\sw5e\\'}</code>!</div><div style="display:flex; gap:8px; flex-wrap:wrap;">${links.join('')}</div>`;
}

function onChatModeToggle(mode) {
  const dm = document.getElementById('chat-dm-mode');
  const dcc = document.getElementById('chat-dcc-mode');
  const sw = document.getElementById('chat-sw5e-mode');
  const d5 = document.getElementById('chat-dnd5e-mode');
  if (mode === 'dm' && dm.checked) { dcc.checked = false; sw.checked = false; d5.checked = false; }
  if (mode === 'dcc' && dcc.checked) { dm.checked = false; sw.checked = false; d5.checked = false; }
  if (mode === 'sw5e' && sw.checked) { dm.checked = false; dcc.checked = false; d5.checked = false; }
  if (mode === 'dnd5e' && d5.checked) { dm.checked = false; dcc.checked = false; sw.checked = false; }
  updateChatContextBanner();
}

// ============================================================================
// CONTEXT SIZE CHECK (does each system's prompt fit the AI's context window?)
// ============================================================================
let ctxCheck = null;
const CTX_STATUS = {
  ok:        { icon: '✅', label: 'Fits',            color: '#6ee7b7', bg: 'rgba(16,185,129,0.10)' },
  cloud:     { icon: '☁️', label: 'Cloud AI',        color: '#7dd3fc', bg: 'rgba(56,189,248,0.10)' },
  tight:     { icon: '⚠️', label: 'Tight',           color: '#fde68a', bg: 'rgba(245,158,11,0.12)' },
  unknown:   { icon: '❔', label: 'Not checked',     color: '#cbd5e1', bg: 'rgba(148,163,184,0.10)' },
  too_small: { icon: '⛔', label: 'Too small',       color: '#fca5a5', bg: 'rgba(239,68,68,0.12)' },
  no_ai:     { icon: '⛔', label: 'No AI available', color: '#fca5a5', bg: 'rgba(239,68,68,0.12)' },
};
const fmtTok = n => n ? Number(n).toLocaleString() : '?';

function ctxLocalLine(c) {
  const l = (c && c.local) || {};
  if (!l.online) return '🏠 Local AI: <span style="color:#fca5a5;">not running</span> (Ollama / LM Studio)';
  const ctx = l.context_length
    ? `<b style="color:#e2e8f0;">${fmtTok(l.context_length)}</b> tokens`
    : '<span style="color:#fde68a;">unknown until the model is loaded</span> (click 🔄 Check Local Model)';
  const max = l.max_context_length ? ` · model supports up to ${fmtTok(l.max_context_length)}` : '';
  const cloud = c.cloud_ok ? ' · ☁️ cloud API key set' : ' · no cloud API key';
  return `🏠 ${escapeHtml(l.provider)} · <code>${escapeHtml(l.model)}</code> · context ${ctx}${max}${cloud}`;
}

function ctxHelpHtml(c) {
  const bad = (c.systems || []).filter(s => ['too_small', 'tight', 'no_ai', 'unknown'].includes(s.status));
  if (!bad.length) return '';
  const l = c.local || {};
  const need = Math.max(...bad.map(s => s.minimum));
  const rec = Math.max(...bad.map(s => s.recommended));
  const tips = [];
  if (bad.some(s => s.status === 'no_ai')) {
    tips.push(c.mode === 'cloud' ? 'Add a cloud API key in <b>AI Compute &amp; API Settings</b> above.'
                                 : 'Start Ollama or LM Studio, or add a cloud API key and use <b>⚡ Hybrid</b>.');
  }
  if (l.online && bad.some(s => s.status !== 'no_ai')) {
    if (l.max_context_length && l.max_context_length < need) {
      tips.push(`<code>${escapeHtml(l.model)}</code> only supports ${fmtTok(l.max_context_length)} tokens. Pick a local model with a bigger context, or use Hybrid / Cloud.`);
    } else if (l.provider === 'Ollama') {
      tips.push(`<b>Ollama:</b> raise <b>Context length</b> in the Ollama app's Settings to at least <b>${fmtTok(need)}</b> (${fmtTok(rec)} recommended), or set the environment variable <code>OLLAMA_CONTEXT_LENGTH=${rec}</code> and restart Ollama. Bigger contexts use more GPU memory.`);
    } else {
      tips.push(`<b>LM Studio:</b> reload the model with <b>Context Length</b> set to at least <b>${fmtTok(need)}</b> (${fmtTok(rec)} recommended).`);
    }
    if (c.mode !== 'cloud' && !c.cloud_ok) {
      tips.push('<b>Or use ⚡ Hybrid:</b> add a cloud API key (Gemini, ChatGPT or Claude). Chats too big for the local model are then sent to the cloud automatically.');
    }
  }
  if (!tips.length) return '';
  return `<div style="padding:8px 10px; border:1px solid #f59e0b; border-radius:6px; background:rgba(245,158,11,0.08);"><b style="color:#fde68a;">How to fix</b><ul style="margin:4px 0 0 18px; padding:0;">${tips.map(t => `<li style="margin:3px 0;">${t}</li>`).join('')}</ul></div>`;
}

function ctxTableHtml(c, compact) {
  const rows = (c.systems || []).map(s => {
    const st = CTX_STATUS[s.status] || CTX_STATUS.unknown;
    return `<tr style="border-top:1px solid var(--border);">
      <td style="padding:5px 6px; font-weight:600;">${escapeHtml(s.label)}</td>
      <td style="padding:5px 6px; text-align:right;">${fmtTok(s.minimum)}</td>
      ${compact ? '' : `<td style="padding:5px 6px; text-align:right;">${fmtTok(s.recommended)}</td>`}
      <td style="padding:5px 6px; color:${st.color}; white-space:nowrap;">${st.icon} ${st.label}</td>
      ${compact ? '' : `<td style="padding:5px 6px; color:var(--muted);">${escapeHtml(s.message)}</td>`}
    </tr>`;
  }).join('');
  return `<table style="width:100%; border-collapse:collapse; font-size:12px;">
    <tr style="color:var(--muted); text-align:left;"><th style="padding:4px 6px;">System</th><th style="padding:4px 6px; text-align:right;">Minimum</th>${compact ? '' : '<th style="padding:4px 6px; text-align:right;">Recommended</th>'}<th style="padding:4px 6px;">Your setup</th>${compact ? '' : '<th style="padding:4px 6px;">Details</th>'}</tr>
    ${rows}</table>`;
}

async function refreshContextCheck(probe) {
  const tbl = document.getElementById('ctx-check-table');
  if (probe && tbl) document.getElementById('ctx-check-local').textContent = '⏳ Loading the local model to read its context size...';
  try {
    ctxCheck = await api('/api/context/check' + (probe ? '?probe=1' : ''));
  } catch (e) {
    return;
  }
  if (tbl) {
    document.getElementById('ctx-check-local').innerHTML = ctxLocalLine(ctxCheck);
    tbl.innerHTML = ctxTableHtml(ctxCheck, false);
    document.getElementById('ctx-check-help').innerHTML = ctxHelpHtml(ctxCheck);
  }
  updateChatContextBanner();
}

function currentChatSystem() {
  if (document.getElementById('chat-dm-mode')?.checked) return document.getElementById('chat-dm-system').value;
  if (document.getElementById('chat-dcc-mode')?.checked) return 'dcc';
  if (document.getElementById('chat-sw5e-mode')?.checked) return 'sw5e';
  if (document.getElementById('chat-dnd5e-mode')?.checked) return 'dnd5e';
  return '';
}

function updateChatContextBanner() {
  const el = document.getElementById('chat-context-warning');
  if (!el) return;
  const sys = currentChatSystem();
  const s = ctxCheck && sys ? (ctxCheck.systems || []).find(x => x.system === sys) : null;
  if (!s || !['too_small', 'tight', 'no_ai', 'unknown'].includes(s.status)) { el.style.display = 'none'; return; }
  const st = CTX_STATUS[s.status];
  el.style.display = '';
  el.style.background = st.bg;
  el.style.border = `1px solid ${st.color}`;
  el.style.color = st.color;
  el.innerHTML = `${st.icon} <b>${escapeHtml(s.label)} needs at least ${fmtTok(s.minimum)} tokens of context.</b> ${escapeHtml(s.message)}
    <a href="#" style="color:#7dd3fc; margin-left:6px;" onclick="switchTab('models', document.querySelector('nav button:last-child')); document.getElementById('ctx-check-card').scrollIntoView({block:'start'}); return false;">How to fix →</a>`;
}

function wizardSelectedMode() {
  let mode = 'hybrid';
  document.querySelectorAll('input[name="wiz-mode"]').forEach(r => { if (r.checked) mode = r.value; });
  return mode;
}

async function refreshWizardContext(probe) {
  const body = document.getElementById('wiz-context-body');
  if (!body) return;
  const mode = wizardSelectedMode();
  const hasKey = ['wiz-gemini-key', 'wiz-openai-key', 'wiz-anthropic-key'].some(id => (document.getElementById(id)?.value || '').trim());
  if (probe) body.textContent = '⏳ Loading the local model to read its context size...';
  let c;
  try {
    c = await api(`/api/context/check?mode=${mode}&cloud_ok=${hasKey ? 1 : 0}${probe ? '&probe=1' : ''}`);
  } catch (e) { return; }
  body.innerHTML = `<div style="margin-bottom:6px;">${ctxLocalLine(c)}</div>${ctxTableHtml(c, true)}<div style="margin-top:6px;">${ctxHelpHtml(c)}</div>`;
}

let _wizCtxTimer = null;
function refreshWizardContextSoon() {
  clearTimeout(_wizCtxTimer);
  _wizCtxTimer = setTimeout(() => refreshWizardContext(false), 400);
}

// ============================================================================
// D&D 5E CHARACTER SHEET BUILDER
// ============================================================================
let currentDnd5eId = '';

function prefillDnd5ePrompt() {
  onChatModeToggle('dnd5e');
  document.getElementById('chat-dnd5e-mode').checked = true;
  onChatModeToggle('dnd5e');
  const inp = document.getElementById('chat-input');
  inp.value = '/dnd5e Create a Level 1 High Elf Wizard (Sage background) named Lyra Nightbreeze with Fire Bolt, Mage Hand, Magic Missile, and Shield.';
  inp.focus();
}

async function initDnd5eTab() {
  await refreshDnd5eList();
  await refreshDnd5ePortraitGallery();
}

async function refreshDnd5eList(selectId='') {
  try {
    const data = await api('/api/dnd5e/characters');
    const sel = document.getElementById('dnd5e-saved-select');
    if (!sel) return;
    sel.innerHTML = '<option value="">-- New 5e Character --</option>';
    (data.characters || []).forEach(c => {
      const opt = document.createElement('option');
      opt.value = c.id;
      opt.textContent = `${c.name || c.id} (Lv.${c.level || 1} ${c.race || ''} ${c.class_name || ''})`;
      sel.appendChild(opt);
    });
    if (selectId) { sel.value = selectId; currentDnd5eId = selectId; }
    else if (!currentDnd5eId && data.default_character) applyDnd5eCharToForm(data.default_character);
  } catch (e) {}
}

async function loadSelectedDnd5eChar() {
  const id = document.getElementById('dnd5e-saved-select').value;
  if (!id) { newDnd5eChar(); return; }
  const res = await api('/api/dnd5e/character?id=' + encodeURIComponent(id));
  if (res.ok && res.character) applyDnd5eCharToForm(res.character);
}

async function newDnd5eChar() {
  currentDnd5eId = '';
  document.getElementById('dnd5e-saved-select').value = '';
  const data = await api('/api/dnd5e/characters');
  if (data.default_character) applyDnd5eCharToForm(data.default_character);
}

function addDnd5eWeapon(w={}) {
  const box = document.getElementById('dnd5e-weapons');
  const row = document.createElement('div');
  row.className = 'd5-wp-row';
  row.style.cssText = 'display:grid; grid-template-columns:2fr 65px 2fr 28px; gap:4px; align-items:center;';
  row.innerHTML = `
    <input class="d5w-name" placeholder="Longsword" value="${(w.name||'').replace(/"/g,'&quot;')}">
    <input class="d5w-atk" placeholder="+4" value="${(w.atk||'').replace(/"/g,'&quot;')}">
    <input class="d5w-dmg" placeholder="1d8+2 Slashing" value="${(w.damage||'').replace(/"/g,'&quot;')}">
    <button type="button" class="btn secondary" style="padding:4px 6px; color:#fca5a5;" onclick="this.parentElement.remove()">✖</button>
  `;
  box.appendChild(row);
}

function getDnd5eCharState() {
  const weapons = [];
  document.querySelectorAll('#dnd5e-weapons .d5-wp-row').forEach(r => {
    weapons.push({
      name: r.querySelector('.d5w-name').value.trim(),
      atk: r.querySelector('.d5w-atk').value.trim(),
      damage: r.querySelector('.d5w-dmg').value.trim()
    });
  });
  const skill_ranks = {};
  document.getElementById('dnd5e-skills').value.split(',').map(s => s.trim()).filter(Boolean).forEach(s => { skill_ranks[s] = 1; });
  const save_profs = document.getElementById('dnd5e-saves').value.split(',').map(s => s.trim().toUpperCase()).filter(Boolean);
  return {
    id: currentDnd5eId,
    name: document.getElementById('dnd5e-name').value.trim(),
    race: document.getElementById('dnd5e-race').value.trim(),
    class_name: document.getElementById('dnd5e-class').value.trim(),
    level: parseInt(document.getElementById('dnd5e-level').value || '1', 10),
    background: document.getElementById('dnd5e-bg').value.trim(),
    alignment: document.getElementById('dnd5e-align').value.trim(),
    player_name: document.getElementById('dnd5e-player').value.trim(),
    xp: document.getElementById('dnd5e-xp').value.trim(),
    speed: document.getElementById('dnd5e-speed').value.trim(),
    ac: parseInt(document.getElementById('dnd5e-ac').value || '10', 10),
    hp_current: parseInt(document.getElementById('dnd5e-hpcur').value || '10', 10),
    hp_max: parseInt(document.getElementById('dnd5e-hpmax').value || '10', 10),
    hit_dice: document.getElementById('dnd5e-hd').value.trim(),
    portrait_path: document.getElementById('dnd5e-portrait-path').value.trim(),
    stats: {
      STR: parseInt(document.getElementById('dnd5e-str').value || '10', 10),
      DEX: parseInt(document.getElementById('dnd5e-dex').value || '10', 10),
      CON: parseInt(document.getElementById('dnd5e-con').value || '10', 10),
      INT: parseInt(document.getElementById('dnd5e-int').value || '10', 10),
      WIS: parseInt(document.getElementById('dnd5e-wis').value || '10', 10),
      CHA: parseInt(document.getElementById('dnd5e-cha').value || '10', 10)
    },
    skill_ranks,
    save_profs,
    weapons,
    currency: { gp: document.getElementById('dnd5e-gp').value.trim() },
    proficiencies_lang: document.getElementById('dnd5e-profs').value.trim(),
    equipment: document.getElementById('dnd5e-equip').value.trim(),
    features_traits: document.getElementById('dnd5e-features').value.trim(),
    personality_traits: document.getElementById('dnd5e-traits').value.trim(),
    ideals: document.getElementById('dnd5e-ideals').value.trim(),
    spellcasting: {
      class_name: document.getElementById('dnd5e-sp-class').value.trim(),
      ability: document.getElementById('dnd5e-sp-ab').value,
      slots_1: document.getElementById('dnd5e-sp-s1').value.trim(),
      slots_2: document.getElementById('dnd5e-sp-s2').value.trim(),
      cantrips: document.getElementById('dnd5e-sp-cantrips').value.split(',').map(s => s.trim()).filter(Boolean),
      level_1: document.getElementById('dnd5e-sp-lvl1').value.split(',').map(s => s.trim()).filter(Boolean),
      level_2: document.getElementById('dnd5e-sp-lvl2').value.split(',').map(s => s.trim()).filter(Boolean)
    }
  };
}

function applyDnd5eCharToForm(c) {
  if (!c) return;
  currentDnd5eId = c.id || '';
  document.getElementById('dnd5e-name').value = c.name || '';
  document.getElementById('dnd5e-race').value = c.race || 'Human';
  document.getElementById('dnd5e-class').value = c.class_name || 'Fighter';
  document.getElementById('dnd5e-level').value = c.level ?? 1;
  document.getElementById('dnd5e-bg').value = c.background || '';
  document.getElementById('dnd5e-align').value = c.alignment || '';
  document.getElementById('dnd5e-player').value = c.player_name || '';
  document.getElementById('dnd5e-xp').value = c.xp ?? '0';
  document.getElementById('dnd5e-speed').value = c.speed || '30 ft.';
  document.getElementById('dnd5e-ac').value = c.ac ?? 10;
  document.getElementById('dnd5e-hpcur').value = c.hp_current ?? 10;
  document.getElementById('dnd5e-hpmax').value = c.hp_max ?? 10;
  document.getElementById('dnd5e-hd').value = c.hit_dice || '1d10';
  setDnd5ePortraitPath(c.portrait_path || '');

  const st = c.stats || {};
  const md = c.mods || {};
  ['str','dex','con','int','wis','cha'].forEach(k => {
    const K = k.toUpperCase();
    document.getElementById(`dnd5e-${k}`).value = st[K] ?? 10;
    const m = md[K] ?? Math.floor(((st[K] ?? 10) - 10) / 2);
    document.getElementById(`dnd5e-${k}-m`).textContent = (m >= 0 ? '+' : '') + m;
  });

  const wBox = document.getElementById('dnd5e-weapons');
  wBox.innerHTML = '';
  (c.weapons || []).forEach(w => addDnd5eWeapon(w));

  const sks = Object.entries(c.skill_ranks || {}).filter(([,r]) => r > 0).map(([n]) => n);
  document.getElementById('dnd5e-skills').value = sks.join(', ');
  document.getElementById('dnd5e-saves').value = (c.save_profs || []).join(', ');
  document.getElementById('dnd5e-gp').value = (c.currency && c.currency.gp) || '10';
  document.getElementById('dnd5e-profs').value = c.proficiencies_lang || '';
  document.getElementById('dnd5e-equip').value = c.equipment || '';
  document.getElementById('dnd5e-features').value = c.features_traits || '';
  document.getElementById('dnd5e-traits').value = c.personality_traits || '';
  document.getElementById('dnd5e-ideals').value = c.ideals || '';

  const sp = c.spellcasting || {};
  document.getElementById('dnd5e-sp-class').value = sp.class_name || '';
  document.getElementById('dnd5e-sp-ab').value = sp.ability || '';
  document.getElementById('dnd5e-sp-s1').value = sp.slots_1 || '';
  document.getElementById('dnd5e-sp-s2').value = sp.slots_2 || '';
  document.getElementById('dnd5e-sp-cantrips').value = (sp.cantrips || []).join(', ');
  document.getElementById('dnd5e-sp-lvl1').value = (sp.level_1 || []).join(', ');
  document.getElementById('dnd5e-sp-lvl2').value = (sp.level_2 || []).join(', ');
}

function setDnd5ePortraitPath(diskPath, previewUrl='') {
  document.getElementById('dnd5e-portrait-path').value = diskPath || '';
  const img = document.getElementById('dnd5e-portrait-preview');
  const empty = document.getElementById('dnd5e-portrait-empty');
  if (diskPath) {
    const fname = diskPath.split(/[\\/]/).pop();
    img.src = previewUrl || ('/outputs/images/' + encodeURIComponent(fname));
    img.style.display = 'block';
    empty.style.display = 'none';
  } else {
    img.src = '';
    img.style.display = 'none';
    empty.style.display = 'block';
  }
}

function refreshDnd5ePortraitGallery() { return renderPortraitPicker('dnd5e-portrait-gallery', setDnd5ePortraitPath, 14, 48, 64); }

async function recalcDnd5eChar() {
  const res = await api('/api/dnd5e/calculate', 'POST', getDnd5eCharState());
  if (res.ok && res.character) applyDnd5eCharToForm(res.character);
}

async function saveDnd5eChar() {
  const res = await api('/api/dnd5e/save', 'POST', getDnd5eCharState());
  if (res.ok && res.character) {
    applyDnd5eCharToForm(res.character);
    await refreshDnd5eList(res.character.id);
  }
}

async function deleteDnd5eChar() {
  if (!currentDnd5eId || !confirm('Delete this 5e Character?')) return;
  await api('/api/dnd5e/delete', 'POST', { id: currentDnd5eId });
  await newDnd5eChar();
  await refreshDnd5eList();
}

async function exportDnd5ePdf() {
  const stEl = document.getElementById('dnd5e-export-status');
  stEl.innerHTML = '⏳ Exporting printable 3-page D&D 5e PDF...';
  const res = await api('/api/dnd5e/export-pdf', 'POST', { character: getDnd5eCharState() });
  if (!res.ok) {
    stEl.innerHTML = `<span style="color:#fca5a5;">❌ Export failed: ${escapeHtml(res.error || 'Unknown error')}</span>`;
    return;
  }
  applyDnd5eCharToForm(res.character);
  await refreshDnd5eList(res.character.id);
  stEl.innerHTML = `<div style="color:#6ee7b7; margin-bottom:6px;">✅ Exported to <code>${appDataDir ? `${appDataDir}\\outputs\\dnd5e\\` : 'outputs\\dnd5e\\'}</code>!</div>` +
    `<a href="${res.file.url}" target="_blank" class="btn secondary" style="display:inline-flex; padding:6px 12px; text-decoration:none; border-color:#ef4444; color:#fecaca;">📄 Open / Print 5e Character Sheet (${res.file.filename})</a>`;
}

const RULES_SYS_LABEL = { dcc: 'DCC', dnd5e: 'D&D 5e', sw5e: 'SW5e' };
let rulesIndexPolling = false;

async function refreshRulesIndexStatus() {
  try {
    const st = await api('/api/rules/status');
    const el = document.getElementById('rules-rag-status');
    const banner = document.getElementById('rules-index-banner');
    const p = st.indexed_pages || {};
    if (st.indexing) {
      const pct = st.percent ?? 0;
      if (el) el.innerHTML = `<span style="color:#fde68a;">⏳ Indexing rulebooks ${pct}%</span>`;
      if (banner) {
        banner.style.display = 'block';
        document.getElementById('rules-index-pct').textContent = `${pct}%`;
        document.getElementById('rules-index-bar').style.width = `${pct}%`;
        const sys = RULES_SYS_LABEL[st.current_system] || '';
        document.getElementById('rules-index-label').textContent =
          `📚 Indexing ${sys ? sys + ' — ' : ''}${st.current_book || 'rulebooks'}: page ${st.book_pages_done || 0} of ${st.book_pages_total || '?'}`;
        document.getElementById('rules-index-detail').textContent =
          `Book ${Math.min((st.books_done || 0) + 1, st.books_total || 1)} of ${st.books_total || 1} • ${st.pages_done || 0} / ${st.pages_total || 0} pages total. ` +
          `Rules answers for a book unlock as soon as it finishes.`;
      }
      if (!rulesIndexPolling) {
        rulesIndexPolling = true;
        setTimeout(() => { rulesIndexPolling = false; refreshRulesIndexStatus(); }, 1500);
      }
    } else {
      if (banner) banner.style.display = 'none';
      if (el) el.innerHTML = `📚 Indexed: <b>DCC</b> ${p.dcc || 0}p • <b>5e</b> ${p.dnd5e || 0}p • <b>SW5e</b> ${p.sw5e || 0}p`;
      if (st.last_error && el) el.innerHTML += ` <span style="color:#fca5a5;" title="${escapeHtml(st.last_error)}">⚠️</span>`;
    }
  } catch (e) {}
}

async function reindexRulesNow() {
  await api('/api/rules/reindex', 'POST', { force: false });
  refreshRulesIndexStatus();
}

// ============================================================================
// CAMPAIGN ORGANIZER (DCC CRAWLOPS)
// ============================================================================
let campTree = { hubs: [], nodes: [], beats: [], entities: [], source_files: [] };
let activeCampSystem = 'dcc';
let activeHubId = '';
let activeNodeId = '';
let activeBeatId = '';

const CAMP_SYSTEM_META = {
  dcc: {
    hubLabel: 'F',
    nodeTypes: ['Saferoom','Desperado Venue','Club Vanquisher','Guild Hall','Shop','Tavern','Train Station','Encounter Zone'],
    lootTiers: ['Bronze','Silver','Gold','Platinum','Legendary','Celestial'],
    defaultMix: '1 Bopca Merchant + 1 Rival GMC'
  },
  dnd5e: {
    hubLabel: 'Tier ',
    nodeTypes: ['Tavern','Dungeon Room','Town / Ward','Temple','Guildhall','Wilderness','Boss Lair'],
    lootTiers: ['Tier 1 (CR 0-4)','Tier 2 (CR 5-10)','Tier 3 (CR 11-16)','Tier 4 (CR 17+)'],
    defaultMix: '1 Merchant + 2 Guard / Bandit Enemies'
  },
  sw5e: {
    hubLabel: 'Tier ',
    nodeTypes: ['Cantina','Spaceport','Imperial Base','Asteroid Outpost','Smuggler Den','Bridge / Hangar','Encounter Zone'],
    lootTiers: ['Standard','Premium','Prototype','Advanced','Artifact','Legendary'],
    defaultMix: '1 Underworld Broker + 2 Mercenaries'
  }
};

function applyCampSystemLabels() {
  const meta = CAMP_SYSTEM_META[activeCampSystem] || CAMP_SYSTEM_META.dcc;
  const ntSel = document.getElementById('camp-node-type');
  if (ntSel) ntSel.innerHTML = meta.nodeTypes.map(t => `<option>${t}</option>`).join('');
  const ltSel = document.getElementById('camp-loot-tier');
  if (ltSel) ltSel.innerHTML = meta.lootTiers.map(t => `<option>${t}</option>`).join('');
  const mixEl = document.getElementById('camp-pop-mix');
  if (mixEl) mixEl.value = meta.defaultMix;
}

async function switchCampaignSystem() {
  activeCampSystem = document.getElementById('camp-system')?.value || 'dcc';
  activeHubId = '';
  activeNodeId = '';
  activeBeatId = '';
  applyCampSystemLabels();
  const impSys = document.getElementById('camp-import-system');
  if (impSys) impSys.textContent = ({dcc: 'DCC', dnd5e: 'D&D 5e', sw5e: 'SW5e'})[activeCampSystem] || activeCampSystem;
  document.getElementById('camp-import-preview').innerHTML = '';
  await initCampaignTab();
}

async function initCampaignTab() {
  try {
    activeCampSystem = document.getElementById('camp-system')?.value || activeCampSystem || 'dcc';
    applyCampSystemLabels();
    const res = await api('/api/campaign/tree?system=' + encodeURIComponent(activeCampSystem));
    if (res.ok) {
      campTree = res;
      if (!activeHubId && campTree.hubs.length) activeHubId = campTree.hubs[0].id;
      if (!activeNodeId && campTree.nodes.length) {
        const n = campTree.nodes.find(x => x.hub_id === activeHubId) || campTree.nodes[0];
        if (n) activeNodeId = n.id;
      }
      renderCampaignWorkspace();
    }
    refreshParty();
    initFloorGenerator();
  } catch (e) { console.error('initCampaignTab:', e); }
}

// ============================================================================
// PARTY ROSTER + COMBAT TRACKER
// ============================================================================
const PARTY_SYS_LABEL = { dcc: 'Dungeon Crawler Carl', dnd5e: 'D&D 5e', sw5e: 'SW5e' };
const SHEET_TAB_FOR = { dcc: 'dcc', dnd5e: 'dnd5e', sw5e: 'sw5e' };

async function refreshParty(data) {
  const sys = activeCampSystem || 'dcc';
  const res = data || await api('/api/campaign/party?system=' + encodeURIComponent(sys));
  document.getElementById('camp-party-system').textContent = PARTY_SYS_LABEL[sys] || sys;
  const sel = document.getElementById('camp-party-add');
  const avail = res.available || [];
  sel.innerHTML = avail.length
    ? avail.map(c => `<option value="${escapeHtml(c.id)}">${escapeHtml(c.name)}</option>`).join('')
    : `<option value="">No other saved ${escapeHtml(PARTY_SYS_LABEL[sys] || '')} sheets</option>`;
  const list = document.getElementById('camp-party-list');
  const party = res.party || [];
  if (!party.length) {
    list.innerHTML = `<div style="font-size:12px; color:var(--muted);">No player characters yet. Save a character on the ${escapeHtml(PARTY_SYS_LABEL[sys] || '')} sheet tab, then add it here.</div>`;
    return;
  }
  list.innerHTML = party.map(m => partyCardHtml(m, sys)).join('');
}

function partyHealthHtml(m, sys) {
  const h = m.health || {};
  const cid = jsArg(m.character_id), s = jsArg(sys);
  if (h.type === 'hb') {
    const slots = h.slots || 10, left = slots - (h.damaged || 0);
    let cells = '';
    for (let i = 1; i <= slots; i++) {
      const alive = i <= left;
      const newLost = (i === left) ? slots - (i - 1) : slots - i;
      cells += `<span title="${i * 10}%" onclick="partyHealth(${s}, ${cid}, {value:${newLost}})" style="display:inline-block; width:11px; height:12px; margin-right:1px; border-radius:2px; cursor:pointer; background:${alive ? '#059669' : '#3f1212'}; border:1px solid ${alive ? '#10b981' : '#7f1d1d'};"></span>`;
    }
    return `<div style="margin-top:5px;">${cells}</div>
      <div style="font-size:11px; color:${left ? 'var(--muted)' : '#fca5a5'};">${left}/${slots} slots × ${h.value ?? '?'}${left ? '' : ' — DYING'}</div>`;
  }
  const pct = h.max ? Math.round((h.cur || 0) * 100 / h.max) : 0;
  return `<div style="height:7px; background:#1f2937; border-radius:4px; margin-top:6px; overflow:hidden;"><div style="height:100%; width:${pct}%; background:${pct > 50 ? '#10b981' : pct > 25 ? '#f59e0b' : '#ef4444'};"></div></div>
    <div style="display:flex; gap:4px; align-items:center; margin-top:3px; font-size:11px; color:var(--muted);">HP ${h.cur ?? 0}/${h.max ?? 0}
      <button class="btn secondary" style="padding:0 6px; font-size:11px;" onclick="partyHealth(${s}, ${cid}, {delta:-1})">−</button>
      <button class="btn secondary" style="padding:0 6px; font-size:11px;" onclick="partyHealth(${s}, ${cid}, {delta:1})">+</button></div>`;
}

function partyCardHtml(m, sys) {
  const img = m.portrait_url
    ? `<img src="${escapeHtml(m.portrait_url)}" style="width:46px; height:60px; object-fit:cover; border-radius:5px; border:1px solid var(--border);">`
    : `<div style="width:46px; height:60px; border-radius:5px; border:1px dashed var(--border); display:flex; align-items:center; justify-content:center; color:var(--muted); font-size:18px;">👤</div>`;
  const def = (m.defense || []).map(d => `${escapeHtml(d.label)} ${escapeHtml(d.value)}`).join(' · ');
  return `<div style="display:flex; gap:8px; padding:8px; min-width:230px; background:#0b0f19; border:1px solid var(--border); border-radius:8px;">
    ${img}
    <div style="flex:1; min-width:0;">
      <div style="display:flex; justify-content:space-between; gap:6px;">
        <b style="color:#e5e7eb; cursor:pointer;" title="Open sheet" onclick="openPartySheet(${jsArg(sys)}, ${jsArg(m.character_id)})">${escapeHtml(m.name)}</b>
        <span title="Remove from party" style="cursor:pointer; color:#fca5a5;" onclick="removePartyMember(${jsArg(m.id)})">✕</span>
      </div>
      <div style="font-size:11px; color:var(--muted);">${escapeHtml([m.subtitle, m.level !== '' && m.level != null ? 'Lv ' + m.level : ''].filter(Boolean).join(' · '))}${m.player_name ? ' — ' + escapeHtml(m.player_name) : ''}</div>
      ${m.missing ? '<div style="font-size:11px; color:#fca5a5;">Sheet not found</div>' : `<div style="font-size:11px; color:#c4b5fd;">${def}</div>` + partyHealthHtml(m, sys)}
    </div>
  </div>`;
}

async function addPartyMember() {
  const id = document.getElementById('camp-party-add').value;
  if (!id) return;
  const res = await api('/api/campaign/party', 'POST', { action: 'add', system: activeCampSystem, character_id: id });
  if (!res.ok) alert(res.error || 'Could not add that character.');
  refreshParty(res);
}

async function removePartyMember(memberId) {
  if (!confirm('Remove this character from the party? Their sheet is not deleted.')) return;
  refreshParty(await api('/api/campaign/party', 'POST', { action: 'remove', system: activeCampSystem, member_id: memberId }));
}

async function partyHealth(sys, characterId, change) {
  refreshParty(await api('/api/campaign/party', 'POST', { action: 'health', system: sys, character_id: characterId, ...change }));
}

async function openPartySheet(sys, characterId) {
  const tab = SHEET_TAB_FOR[sys];
  switchTab(tab, document.getElementById('nav-btn-' + tab));
  const loaders = { dcc: refreshDccList, dnd5e: refreshDnd5eList, sw5e: (id) => refreshSw5eLists(id, '') };
  const openers = { dcc: loadSelectedDccCharacter, dnd5e: loadSelectedDnd5eChar, sw5e: loadSelectedSw5eChar };
  try { await loaders[sys](characterId); await openers[sys](); } catch (e) {}
}

async function openCombatTracker() {
  const res = await api('/api/window/tracker', 'POST', { action: 'open', on_top: true });
  if (res.fallback) window.open('/tracker', 'combat-tracker', 'width=470,height=780');
}

// Keep the roster in step with damage dealt in the tracker window
setInterval(() => {
  const tab = document.getElementById('tab-campaign');
  if (tab && tab.classList.contains('active')) refreshParty();
}, 3000);

function toggleCampForm(which) {
  const el = document.getElementById(`camp-add-${which}-form`);
  if (el) el.style.display = el.style.display === 'none' ? 'block' : 'none';
}

function renderCampaignWorkspace() {
  const treeEl = document.getElementById('camp-tree-list');
  if (!treeEl) return;
  treeEl.innerHTML = '';

  if (!campTree.hubs.length) {
    treeEl.innerHTML = '<div style="font-size:12px; color:var(--muted);">No floors yet. Click <b>📥 Import Campaign</b> above, or <b>+ Floor</b>.</div>';
  }

  campTree.hubs.forEach(h => {
    const hBox = document.createElement('div');
    hBox.style.cssText = `padding:8px; border-radius:8px; border:1px solid ${h.id === activeHubId ? '#f59e0b' : 'var(--border)'}; background:#0b0f19;`;
    hBox.innerHTML = `
      <div style="display:flex; justify-content:space-between; align-items:center; cursor:pointer;" onclick="activeHubId=${jsArg(h.id)}; renderCampaignWorkspace();">
        <b style="font-size:12px; color:#fde68a;">F${escapeHtml(h.floor_number)}: ${escapeHtml(h.name)}${gapChip(h.id)}</b>
        <span style="font-size:10px; color:var(--muted);">⏱️ ${escapeHtml(h.collapse_timer_hours)}h</span>
      </div>`;
    const nodes = campTree.nodes.filter(n => n.hub_id === h.id);
    nodes.forEach(n => {
      const nBtn = document.createElement('div');
      nBtn.style.cssText = `margin-top:5px; padding:5px 8px; border-radius:6px; font-size:11px; cursor:pointer; background:${n.id === activeNodeId ? '#312e81' : '#111827'}; border:1px solid ${n.id === activeNodeId ? '#8b5cf6' : 'transparent'};`;
      nBtn.innerHTML = `• ${escapeHtml(n.name)} [${escapeHtml(n.minimap_marker)}]${gapChip(n.id)}`;
      nBtn.onclick = (ev) => { ev.stopPropagation(); activeHubId = h.id; activeNodeId = n.id; activeBeatId = ''; renderCampaignWorkspace(); };
      hBox.appendChild(nBtn);
    });
    treeEl.appendChild(hBox);
  });

  const node = campTree.nodes.find(n => n.id === activeNodeId);
  const hub = campTree.hubs.find(h => h.id === (node ? node.hub_id : activeHubId));
  const titleEl = document.getElementById('camp-node-title');
  const metaEl = document.getElementById('camp-node-meta');
  const bodyEl = document.getElementById('camp-node-body');
  const actEl = document.getElementById('camp-node-actions');

  if (node) {
    const f = hub ? hub.floor_number : 1;
    titleEl.textContent = `${node.name} (${node.node_type})`;
    metaEl.innerHTML = `Floor <b>F=${f}</b> • Marker: <b>${escapeHtml(node.minimap_marker)}</b> • Stat DC: <code>${10+f}</code> • Unopposed DC: <code>${10+2*f}</code>`;
    bodyEl.innerHTML = `<div>${escapeHtml(node.description_md || 'No description yet.').replace(/\n/g, '<br>')}</div>` +
      (node.environmental_hazards ? `<div style="margin-top:6px; color:#fca5a5;"><b>Hazards:</b> ${escapeHtml(node.environmental_hazards)}</div>` : '') +
      gapDetails(node.id) +
      mapPropsPicker('node', node);
    actEl.style.display = 'flex';
  } else {
    titleEl.textContent = hub ? `${hub.name} (Floor ${hub.floor_number})` : 'Select or Create a Floor / Node';
    metaEl.textContent = hub ? `Collapse Timer: ${hub.collapse_timer_hours}h | Faction: ${hub.controlling_faction || 'None'}` : '';
    bodyEl.innerHTML = `<div>${escapeHtml(hub?.summary_md || '').replace(/\n/g, '<br>')}</div>` + (hub ? gapDetails(hub.id) : '');
    actEl.style.display = 'none';
  }

  // Beats & Populate Beat Dropdown
  const beatsEl = document.getElementById('camp-beats-list');
  beatsEl.innerHTML = '';
  const beats = campTree.beats.filter(b => !activeNodeId || b.node_id === activeNodeId);
  const popBeatSel = document.getElementById('camp-pop-beat');
  if (popBeatSel) {
    const prevVal = popBeatSel.value;
    popBeatSel.innerHTML = '<option value="">📍 Persistent in Node (Shopkeeper / Resident)</option>' +
      beats.map(b => `<option value="${escapeHtml(b.id)}">🎬 Beat: ${escapeHtml(b.title)}</option>`).join('');
    if (beats.some(b => b.id === (activeBeatId || prevVal))) popBeatSel.value = activeBeatId || prevVal;
  }
  if (!beats.length) beatsEl.innerHTML = '<div style="font-size:12px; color:var(--muted);">No beats for this node yet.</div>';
  beats.forEach(b => {
    const isSel = b.id === activeBeatId;
    const div = document.createElement('div');
    div.style.cssText = `padding:10px; background:#0b0f19; border:1px solid ${isSel ? '#f59e0b' : 'var(--border)'}; border-radius:8px; cursor:pointer;`;
    div.onclick = (ev) => { if (ev.target.tagName !== 'SELECT') { activeBeatId = isSel ? '' : b.id; renderCampaignWorkspace(); } };
    div.innerHTML = `
      <div style="display:flex; justify-content:space-between; align-items:center; gap:6px;">
        <b style="font-size:12px; color:${isSel ? '#fde68a' : '#e5e7eb'};">${isSel ? '▶ ' : ''}[${escapeHtml(b.beat_type || '?')}] ${escapeHtml(b.title)}${b.loot_reward_tier ? ` <span style="color:#fde68a;">(${escapeHtml(b.loot_reward_tier)})</span>` : ''}${gapChip(b.id)}</b>
        <select style="width:auto; padding:2px 6px; font-size:11px;" onchange="updateCampBeatStatus(${jsArg(b.id)}, this.value)">
          ${['Unplayed','Active','Completed','Skipped'].map(s => `<option ${b.status===s?'selected':''}>${s}</option>`).join('')}
        </select>
      </div>
      ${b.ai_announcement_md ? `<div style="margin-top:6px; padding:6px 8px; background:#1e1b4b; border-left:3px solid #f59e0b; font-size:11px; color:#fde68a;">${escapeHtml(b.ai_announcement_md)}</div>` : ''}
      ${b.gm_notes_md ? `<div style="margin-top:5px; font-size:11px; color:var(--muted);">${escapeHtml(b.gm_notes_md)}</div>` : ''}
      ${isSel ? gapDetails(b.id) + mapPropsPicker('beat', b) : mapPropsSummary(b)}
    `;
    beatsEl.appendChild(div);
  });

  // Entities
  const filterMode = document.getElementById('camp-ent-filter')?.value || 'beat';
  const ents = campTree.entities.filter(e => {
    if (filterMode === 'all' || !activeNodeId) return true;
    if (e.current_node_id !== activeNodeId) return false;
    if (filterMode === 'beat' && activeBeatId) return e.beat_id === activeBeatId;
    return true;
  });
  document.getElementById('camp-ent-count').textContent = ents.length;
  const entEl = document.getElementById('camp-entities-list');
  entEl.innerHTML = '';

  ents.forEach(e => {
    const sb = e.stat_block || {};
    const st = sb.stats || {};
    const md = sb.mods || {};
    let statsHtml = '';
    if (sb.system === 'dnd5e' || sb.system === 'sw5e') {
      const hpCur = sb.hp_current ?? 10;
      const hpMax = sb.hp_max ?? 10;
      statsHtml = `
        <div style="font-size:11px; color:var(--muted); margin-top:2px;">
          AC: <b style="color:#fff;">${sb.ac ?? 12}</b> • HP: <b style="color:#6ee7b7;">${hpCur}/${hpMax}</b> • ${escapeHtml(sb.cr || '')}
        </div>
        <div style="display:flex; gap:4px; margin:5px 0;">
          <button type="button" class="btn secondary" style="padding:2px 7px; font-size:10px; color:#fca5a5;" onclick="updateEntityLive(${jsArg(e.id)}, {hp_delta: -5})">-5</button>
          <button type="button" class="btn secondary" style="padding:2px 7px; font-size:10px; color:#fca5a5;" onclick="updateEntityLive(${jsArg(e.id)}, {hp_delta: -1})">-1</button>
          <button type="button" class="btn secondary" style="padding:2px 7px; font-size:10px; color:#6ee7b7;" onclick="updateEntityLive(${jsArg(e.id)}, {hp_delta: 1})">+1</button>
          <button type="button" class="btn secondary" style="padding:2px 7px; font-size:10px; color:#6ee7b7;" onclick="updateEntityLive(${jsArg(e.id)}, {hp_delta: 5})">+5</button>
        </div>
        <div style="font-size:10px; color:var(--muted);">
          STR ${st.STR||10}(${md.STR>=0?'+':''}${md.STR||0}) DEX ${st.DEX||10}(${md.DEX>=0?'+':''}${md.DEX||0}) CON ${st.CON||10}(${md.CON>=0?'+':''}${md.CON||0}) INT ${st.INT||10}(${md.INT>=0?'+':''}${md.INT||0}) WIS ${st.WIS||10}(${md.WIS>=0?'+':''}${md.WIS||0}) CHA ${st.CHA||10}(${md.CHA>=0?'+':''}${md.CHA||0})
        </div>`;
    } else {
      const slots = sb.hb_slots || 10;
      const dmg = sb.hb_damaged_slots || 0;
      let hbHtml = '';
      for (let i = 0; i < slots; i++) {
        const isDmg = i >= (slots - dmg);
        const newDmg = slots - i;
        const toggleVal = isDmg ? (newDmg - 1) : newDmg;
        hbHtml += `<div class="hb-slot ${isDmg ? 'damaged' : ''}" title="Click to set damaged slots: ${toggleVal}" onclick="setEntityHb(${jsArg(e.id)}, ${toggleVal})"></div>`;
      }
      statsHtml = `
        <div style="font-size:11px; color:var(--muted); margin-top:2px;">
          Evade DC: <b style="color:#fff;">${sb.evade_dc ?? 13}</b> • DR: <b style="color:#fff;">${sb.dr ?? 1}</b> • HB: <b>${slots - dmg}/${slots}</b> (${sb.hb_slot_value ?? 2}/slot)
        </div>
        <div class="hb-bar">${hbHtml}</div>
        <div style="font-size:10px; color:var(--muted);">
          STR ${st.STR||3}(+${md.STR||2}) INT ${st.INT||3}(+${md.INT||2}) CON ${st.CON||3}(+${md.CON||2}) DEX ${st.DEX||3}(+${md.DEX||2}) CHA ${st.CHA||3}(+${md.CHA||2})
        </div>`;
    }
    const card = document.createElement('div');
    card.style.cssText = 'padding:10px; background:#0b0f19; border:1px solid var(--border); border-radius:8px; font-size:12px;';
    card.innerHTML = `
      <div style="display:flex; justify-content:space-between; align-items:center; gap:6px;">
        <b style="color:#c4b5fd;">${escapeHtml(e.name)}${gapChip(e.id)}</b>
        <span style="font-size:10px; color:#6ee7b7;">${escapeHtml(e.entity_category)} • Lv.${escapeHtml(e.level)}</span>
      </div>
      ${statsHtml}
      <div class="row" style="gap:4px; margin-top:6px;">
        <select style="font-size:11px; padding:3px;" onchange="updateEntityLive(${jsArg(e.id)}, {current_node_id: this.value})">
          ${campTree.nodes.map(n => `<option value="${escapeHtml(n.id)}" ${n.id===e.current_node_id?'selected':''}>📍 ${escapeHtml(n.name)}</option>`).join('')}
        </select>
        <select style="font-size:11px; padding:3px; max-width:115px;" onchange="updateEntityLive(${jsArg(e.id)}, {beat_id: this.value})" title="Bind to Beat or keep Persistent in Node">
          <option value="">📍 Persistent</option>
          ${campTree.beats.filter(b => b.node_id === e.current_node_id).map(b => `<option value="${escapeHtml(b.id)}" ${b.id===e.beat_id?'selected':''}>🎬 ${escapeHtml(b.title)}</option>`).join('')}
        </select>
        <select style="font-size:11px; padding:3px; max-width:85px;" onchange="updateEntityLive(${jsArg(e.id)}, {status: this.value})">
          ${['Alive','Hostile','Relocated','Dying','Dead'].map(s => `<option ${e.status===s?'selected':''}>${s}</option>`).join('')}
        </select>
      </div>
    `;
    entEl.appendChild(card);
  });
}

// ---- Map props assigned to a node or beat (used by the floor generator's "From Active Hub") ----
const mapPropsOpen = new Set();

function floorPropSpecs() {
  return Object.values(floorCatalog || {}).filter(s => s.category === 'prop');
}

function mapPropsSummary(item) {
  const cur = item.map_props || {};
  const parts = Object.entries(cur).filter(([, n]) => n > 0)
    .map(([k, n]) => `${n}× ${escapeHtml(floorCatalog[k]?.label || k)}`);
  return parts.length ? `<div style="margin-top:5px; font-size:10px; color:#7dd3fc;">🧱 ${parts.join(', ')}</div>` : '';
}

function mapPropsPicker(kind, item) {
  const specs = floorPropSpecs();
  if (!item || !specs.length || (activeCampSystem || 'dcc') !== 'dcc') return '';
  const cur = item.map_props || {};
  const total = Object.values(cur).reduce((a, n) => a + (n || 0), 0);
  const key = kind + ':' + item.id;
  const rows = specs.map(sp => {
    const n = cur[sp.sku] || 0;
    return `<div style="display:flex; justify-content:space-between; align-items:center; gap:6px; padding:3px 6px; border-radius:5px; background:${n ? '#0c4a6e' : '#111827'};"
                 title="${escapeHtml(sp.traversable || '')}: ${escapeHtml(sp.mechanics || '')}">
      <span style="font-size:11px;"><span style="display:inline-block; width:8px; height:8px; border-radius:2px; background:${escapeHtml(sp.color)}; margin-right:5px;"></span>${escapeHtml(sp.label)} <span style="color:var(--muted);">${sp.gx}×${sp.gy}</span></span>
      <span style="display:flex; align-items:center; gap:4px;">
        <button type="button" class="btn secondary" style="padding:0 7px; font-size:12px;" onclick="event.stopPropagation(); bumpMapProp(${jsArg(kind)}, ${jsArg(item.id)}, ${jsArg(sp.sku)}, -1)">−</button>
        <b style="min-width:14px; text-align:center; font-size:12px;">${n}</b>
        <button type="button" class="btn secondary" style="padding:0 7px; font-size:12px;" onclick="event.stopPropagation(); bumpMapProp(${jsArg(kind)}, ${jsArg(item.id)}, ${jsArg(sp.sku)}, 1)">+</button>
      </span>
    </div>`;
  }).join('');
  const hint = kind === 'node'
    ? 'Props for this node\'s room. Props on its beats are added too. With none assigned, the map maker guesses from the node\'s text.'
    : 'Props this beat needs. They are set in the room of the beat\'s node.';
  return `<details ${(total || mapPropsOpen.has(key)) ? 'open' : ''} onclick="event.stopPropagation()" ontoggle="this.open ? mapPropsOpen.add(${jsArg(key)}) : mapPropsOpen.delete(${jsArg(key)})"
            style="margin-top:8px; padding:6px 8px; background:#0b1220; border:1px solid #1e3a5f; border-radius:8px;">
    <summary style="cursor:pointer; font-size:12px; color:#7dd3fc; font-weight:700;">🧱 Map Props (${total} assigned)</summary>
    <div style="font-size:10px; color:var(--muted); margin:4px 0 6px;">${hint}</div>
    <div style="display:grid; grid-template-columns:1fr; gap:3px;">${rows}</div>
  </details>`;
}

async function bumpMapProp(kind, id, sku, delta) {
  const list = kind === 'node' ? campTree.nodes : campTree.beats;
  const item = list.find(x => x.id === id);
  if (!item) return;
  const props = { ...(item.map_props || {}) };
  props[sku] = Math.max(0, (props[sku] || 0) + delta);
  if (!props[sku]) delete props[sku];
  mapPropsOpen.add(kind + ':' + id);
  const res = await api('/api/campaign/map-props', 'POST', { kind, id, props, campaign_system: activeCampSystem });
  if (res.ok) { campTree = res.tree; renderCampaignWorkspace(); }
}

async function saveCampHub() {
  const res = await api('/api/campaign/hub', 'POST', {
    campaign_system: activeCampSystem,
    name: document.getElementById('camp-hub-name').value.trim(),
    floor_number: parseInt(document.getElementById('camp-hub-floor').value || '1', 10),
    collapse_timer_hours: parseInt(document.getElementById('camp-hub-timer').value || '240', 10),
    controlling_faction: document.getElementById('camp-hub-faction').value.trim()
  });
  if (res.ok) {
    campTree = res.tree;
    activeHubId = res.hub.id;
    toggleCampForm('hub');
    renderCampaignWorkspace();
  }
}

async function saveCampNode() {
  if (!activeHubId) return alert('Create or select a Hub / Floor first.');
  const res = await api('/api/campaign/node', 'POST', {
    campaign_system: activeCampSystem,
    hub_id: activeHubId,
    name: document.getElementById('camp-node-name').value.trim(),
    node_type: document.getElementById('camp-node-type').value,
    minimap_marker: document.getElementById('camp-node-marker').value,
    description_md: document.getElementById('camp-node-desc').value.trim(),
    projector_map_prompt: document.getElementById('camp-node-map').value.trim()
  });
  if (res.ok) {
    campTree = res.tree;
    activeNodeId = res.node.id;
    toggleCampForm('node');
    renderCampaignWorkspace();
  }
}

async function saveCampBeat() {
  if (!activeNodeId) return alert('Select a Micro Node first.');
  const res = await api('/api/campaign/beat', 'POST', {
    campaign_system: activeCampSystem,
    node_id: activeNodeId,
    title: document.getElementById('camp-beat-title').value.trim(),
    beat_type: document.getElementById('camp-beat-type').value,
    loot_reward_tier: document.getElementById('camp-beat-loot').value,
    ai_announcement_md: document.getElementById('camp-beat-ai').value.trim(),
    gm_notes_md: document.getElementById('camp-beat-gm').value.trim()
  });
  if (res.ok) {
    campTree = res.tree;
    toggleCampForm('beat');
    renderCampaignWorkspace();
  }
}

async function updateCampBeatStatus(beatId, status) {
  const b = campTree.beats.find(x => x.id === beatId);
  if (!b) return;
  const res = await api('/api/campaign/beat', 'POST', { ...b, campaign_system: activeCampSystem, status });
  if (res.ok) { campTree = res.tree; renderCampaignWorkspace(); }
}

async function setEntityHb(entId, damagedSlots) {
  await updateEntityLive(entId, { hb_damaged_slots: damagedSlots });
}

async function updateEntityLive(entId, payload) {
  const res = await api('/api/campaign/entity/live', 'POST', { id: entId, campaign_system: activeCampSystem, ...payload });
  if (res.ok) { campTree = res.tree; renderCampaignWorkspace(); }
}

async function populateActiveNodeNow() {
  if (!activeNodeId) return alert('Select a Micro Node first.');
  const stEl = document.getElementById('camp-status');
  stEl.textContent = `⏳ Generating ${activeCampSystem.toUpperCase()} entities for node...`;
  const res = await api('/api/campaign/populate', 'POST', {
    campaign_system: activeCampSystem,
    node_id: activeNodeId,
    beat_id: document.getElementById('camp-pop-beat')?.value || '',
    count: parseInt(document.getElementById('camp-pop-count').value || '2', 10),
    category_mix: document.getElementById('camp-pop-mix').value.trim(),
    hint: document.getElementById('camp-pop-hint').value.trim()
  });
  if (res.ok) {
    campTree = res.tree;
    renderCampaignWorkspace();
    stEl.textContent = `✅ Populated ${(res.created || []).length} persistent entities and synced to campaign_vault/npcs/.`;
  } else {
    stEl.textContent = `❌ ${res.error || 'Failed to populate node.'}`;
  }
}

// ---- Campaign import (fixed format) ----
let campImportFilename = '';
let campImportPlan = null;

function toggleCampImport() {
  const card = document.getElementById('camp-import-card');
  const show = card.style.display === 'none';
  card.style.display = show ? '' : 'none';
  document.getElementById('camp-import-system').textContent = ({dcc: 'DCC', dnd5e: 'D&D 5e', sw5e: 'SW5e'})[activeCampSystem] || activeCampSystem;
  if (show) card.scrollIntoView({block: 'nearest'});
}

async function copyTextToClipboard(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch (e) {}
  const ta = document.createElement('textarea');
  ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
  document.body.appendChild(ta); ta.select();
  let ok = false;
  try { ok = document.execCommand('copy'); } catch (e) {}
  ta.remove();
  return ok;
}

async function copyCampImportPrompt() {
  const res = await api('/api/campaign/import/prompt?system=' + encodeURIComponent(activeCampSystem));
  const ok = await copyTextToClipboard(res.prompt);
  document.getElementById('camp-import-prompt-status').textContent = ok
    ? '✅ Copied. Paste it into your LLM, then add your notes at the bottom.'
    : '⚠️ Couldn\'t reach the clipboard. Use Download instead.';
}

async function downloadCampImportPrompt() {
  const res = await api('/api/campaign/import/prompt?system=' + encodeURIComponent(activeCampSystem));
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([res.prompt], {type: 'text/markdown'}));
  a.download = res.filename;
  document.body.appendChild(a); a.click(); a.remove();
  document.getElementById('camp-import-prompt-status').textContent = `✅ Saved ${res.filename}`;
}

async function loadCampImportFile() {
  const inp = document.getElementById('camp-md-file');
  if (!inp.files || !inp.files.length) return;
  campImportFilename = inp.files[0].name;
  document.getElementById('camp-import-text').value = await inp.files[0].text();
  inp.value = '';
  previewCampImport();
}

function campGapList(items, color) {
  return `<ul style="margin:4px 0 0 18px; padding:0; color:${color};">${items.map(g =>
    `<li style="margin:2px 0;"><span style="color:#e2e8f0;">${escapeHtml(g.where)}</span>: ${escapeHtml(g.missing.join(', '))}</li>`).join('')}</ul>`;
}

async function previewCampImport() {
  const text = document.getElementById('camp-import-text').value;
  const box = document.getElementById('camp-import-preview');
  if (!text.trim()) { box.innerHTML = '<span style="color:var(--muted);">Paste a file first.</span>'; return; }
  const p = await api('/api/campaign/import/preview', 'POST', {content: text, campaign_system: activeCampSystem});
  campImportPlan = p;
  if (!p.structured) {
    box.innerHTML = `<div style="padding:8px 10px; border:1px solid #f59e0b; border-radius:6px; background:rgba(245,158,11,0.08);">
      <b style="color:#fde68a;">This isn't in the import format.</b> The easiest fix: click <b>📋 Copy LLM Prompt</b>, paste it into your LLM with these notes, and paste its reply here.
      <div style="margin-top:8px;"><button class="btn secondary" style="padding:4px 10px; font-size:11px;" onclick="aiIngestCampImport()">🤖 Let the app's AI read it instead</button>
      <span style="color:var(--muted); font-size:11px;">Slower and less reliable, and it needs a model with a big context (see Models &amp; Settings → Context Size Check).</span></div></div>`;
    return;
  }
  const c = p.counts;
  const existing = (p.floors || []).filter(f => campTree.hubs.some(h => h.name.toLowerCase() === f.name.toLowerCase())).map(f => f.name);
  const outline = (p.floors || []).map(f => `<li><b>${escapeHtml(f.name)}</b> (F${f.floor_number})<ul style="margin:2px 0 4px 16px; padding:0;">${f.nodes.map(n =>
    `<li>${escapeHtml(n.name)} <span style="color:var(--muted);">· ${n.beats.length} beat(s) · ${n.entities.reduce((a, e) => a + e.count, 0)} entit${n.entities.reduce((a, e) => a + e.count, 0) === 1 ? 'y' : 'ies'}${n.props ? ' · 🧱 ' + Object.values(n.props).reduce((a, b) => a + b, 0) + ' prop(s)' : ''}</span></li>`).join('')}</ul></li>`).join('');
  let html = `<div style="color:#e2e8f0;"><b>Found:</b> ${c.floors} floor(s), ${c.nodes} node(s), ${c.beats} beat(s), ${c.entities} entit${c.entities === 1 ? 'y' : 'ies'}.</div>
    <details style="margin-top:4px;"><summary style="cursor:pointer; color:#7dd3fc;">Show outline</summary><ul style="margin:4px 0 0 18px; padding:0;">${outline}</ul></details>`;
  if (p.errors.length) html += `<div style="margin-top:8px; color:#fca5a5;"><b>⛔ Can't import yet:</b><ul style="margin:4px 0 0 18px; padding:0;">${p.errors.map(e => `<li>${escapeHtml(e)}</li>`).join('')}</ul></div>`;
  if (p.suggested_fields) html += `<div style="margin-top:8px; color:#c4b5fd;">✨ ${p.suggested_fields} value(s) were filled in by your LLM (marked <code>&lt;!-- suggested --&gt;</code>). Worth a read before game night.</div>`;
  if (p.problems.length) html += `<div style="margin-top:8px; color:#fde68a;"><b>⚠️ Problems to check (${p.problems.length}):</b><ul style="margin:4px 0 0 18px; padding:0;">${p.problems.map(e => `<li>${escapeHtml(e)}</li>`).join('')}</ul></div>`;
  const req = p.gaps.required, rec = p.gaps.recommended;
  html += req.length
    ? `<div style="margin-top:8px;"><b style="color:#fca5a5;">Missing, required (${req.length}):</b> these import as blank with a ⚠️ badge so you can fill them in later.${campGapList(req, '#fca5a5')}</div>`
    : `<div style="margin-top:8px; color:#6ee7b7;">✅ Nothing required is missing.</div>`;
  if (rec.length) html += `<details style="margin-top:6px;"><summary style="cursor:pointer; color:var(--muted);">Recommended, not blocking (${rec.length})</summary>${campGapList(rec, 'var(--muted)')}</details>`;
  if (p.ok) {
    html += `<div style="margin-top:10px; padding:8px 10px; border:1px solid var(--border); border-radius:6px; background:#0b0f19;">
      ${existing.length ? `<div style="margin-bottom:6px; color:#fde68a;">Already in the Organizer: ${existing.map(escapeHtml).join(', ')}</div>` : ''}
      <label style="display:flex; gap:6px; align-items:center; margin:2px 0; font-size:12px; cursor:pointer;"><input type="radio" name="camp-import-mode" value="merge" checked style="width:auto;"> <b>Update</b>: add new items and update ones with the same names. Keeps everything else.</label>
      <label style="display:flex; gap:6px; align-items:center; margin:2px 0; font-size:12px; cursor:pointer;"><input type="radio" name="camp-import-mode" value="replace" style="width:auto;"> <b>Replace</b>: remove these floors' old nodes, beats and entities first, then import.</label>
      <button class="btn" style="margin-top:8px; background:#10b981; color:#042f2e; font-weight:700;" onclick="applyCampImport()">✅ Import</button>
    </div>`;
  }
  box.innerHTML = html;
}

async function applyCampImport() {
  const mode = document.querySelector('input[name="camp-import-mode"]:checked')?.value || 'merge';
  if (mode === 'replace' && !confirm('Replace removes the old nodes, beats and entities of the floors in this file (including any HP or notes changed during play). Continue?')) return;
  const box = document.getElementById('camp-import-preview');
  const res = await api('/api/campaign/import/apply', 'POST', {
    content: document.getElementById('camp-import-text').value, campaign_system: activeCampSystem,
    mode, filename: campImportFilename,
  });
  if (!res.ok) { box.innerHTML = `<span style="color:#fca5a5;">❌ ${escapeHtml(res.error || 'Import failed.')}</span>`; return; }
  campTree = res.tree;
  const c = res.counts;
  const firstHub = campTree.hubs.find(h => (campImportPlan?.floors || []).some(f => f.name.toLowerCase() === h.name.toLowerCase()));
  if (firstHub) { activeHubId = firstHub.id; activeNodeId = ''; activeBeatId = ''; }
  renderCampaignWorkspace();
  box.innerHTML = `<span style="color:#6ee7b7;">✅ Imported ${c.floors} floor(s), ${c.nodes} node(s), ${c.beats} beat(s), ${c.entities} entities${c.replaced_floors ? ` (replaced ${c.replaced_floors} floor(s))` : ''}. Items still missing something show a ⚠️ badge.${res.saved_as ? ` Saved to the vault as <code>${escapeHtml(res.saved_as)}</code>.` : ''}</span>`;
  document.getElementById('camp-status').textContent = `✅ Imported ${c.nodes} node(s) and ${c.beats} beat(s).`;
}

async function aiIngestCampImport() {
  const box = document.getElementById('camp-import-preview');
  box.innerHTML = '⏳ The app\'s AI is reading your notes. This can take a while...';
  const res = await api('/api/campaign/ingest', 'POST', {filename: campImportFilename || 'campaign_notes.md', content: document.getElementById('camp-import-text').value, campaign_system: activeCampSystem});
  if (res.ok) {
    campTree = res.tree;
    if (campTree.hubs.length && !activeHubId) activeHubId = campTree.hubs[0].id;
    renderCampaignWorkspace();
    box.innerHTML = `<span style="color:#6ee7b7;">✅ AI import: ${res.counts.hubs} floor(s), ${res.counts.nodes} node(s), ${res.counts.beats} beat(s), ${res.counts.entities} entities. Check them over: AI imports can miss or merge things.</span>`;
  } else {
    box.innerHTML = `<span style="color:#fca5a5;">❌ ${escapeHtml(res.error || 'AI import failed.')}</span>`;
  }
}

// "Needs info" badge for an item (gaps from the same checklist the import uses)
function gapChip(id) {
  const g = (campTree.gaps || {})[id];
  if (!g) return '';
  const req = g.required || [], rec = g.recommended || [];
  if (!req.length && !rec.length) return '';
  const tip = (req.length ? 'Needs: ' + req.join(', ') : '') + (req.length && rec.length ? '\n' : '') + (rec.length ? 'Recommended: ' + rec.join(', ') : '');
  return req.length
    ? `<span title="${escapeHtml(tip)}" style="margin-left:5px; font-size:10px; padding:1px 6px; border-radius:9px; border:1px solid #ef4444; color:#fca5a5; white-space:nowrap;">⚠️ needs info</span>`
    : `<span title="${escapeHtml(tip)}" style="margin-left:5px; font-size:10px; padding:1px 6px; border-radius:9px; border:1px solid #475569; color:#94a3b8; white-space:nowrap;">ℹ️ ${rec.length}</span>`;
}

function gapDetails(id) {
  const g = (campTree.gaps || {})[id];
  if (!g || (!g.required.length && !g.recommended.length)) return '';
  return `<div style="margin-top:8px; padding:6px 9px; border:1px dashed ${g.required.length ? '#ef4444' : '#475569'}; border-radius:6px; font-size:11px;">
    ${g.required.length ? `<div style="color:#fca5a5;">⚠️ <b>Needs:</b> ${escapeHtml(g.required.join(', '))}</div>` : ''}
    ${g.recommended.length ? `<div style="color:var(--muted);">ℹ️ <b>Recommended:</b> ${escapeHtml(g.recommended.join(', '))}</div>` : ''}
  </div>`;
}

async function scanVaultSourceDocs() {
  const stEl = document.getElementById('camp-status');
  stEl.textContent = `⏳ Scanning campaign_vault/source_docs (${activeCampSystem.toUpperCase()})...`;
  const res = await api('/api/campaign/scan-vault', 'POST', { campaign_system: activeCampSystem });
  if (res.ok) {
    campTree = res.tree;
    renderCampaignWorkspace();
    stEl.textContent = `✅ Scanned ${res.processed} source file(s) from campaign_vault/source_docs/.`;
  }
}

async function rollCampLootBox() {
  const node = campTree.nodes.find(n => n.id === activeNodeId);
  const hub = campTree.hubs.find(h => h.id === (node ? node.hub_id : activeHubId));
  const res = await api('/api/campaign/loot', 'POST', {
    campaign_system: activeCampSystem,
    floor_number: hub ? hub.floor_number : 1,
    tier: document.getElementById('camp-loot-tier').value,
    reason: document.getElementById('camp-loot-reason').value.trim()
  });
  const out = document.getElementById('camp-loot-output');
  out.style.display = 'block';
  out.textContent = res.announcement || '';
}

async function exportSessionRunbookNow() {
  const title = prompt('Session Runbook Title:', 'Session 01 Runbook');
  if (!title) return;
  const res = await api('/api/campaign/runbook', 'POST', { title, node_ids: activeNodeId ? [activeNodeId] : [] });
  if (res.ok) {
    document.getElementById('camp-status').textContent = `✅ Exported Runbook to ${res.path}`;
  }
}

function copyProjectorPrompt() {
  const n = campTree.nodes.find(x => x.id === activeNodeId);
  const p = n?.projector_map_prompt || `Top-down VTT battlemap, ${n?.name || 'dungeon room'}, ${n?.description_md || ''}, 8k`;
  navigator.clipboard.writeText(p);
  document.getElementById('camp-status').textContent = '📋 Copied Projector Map Prompt to clipboard!';
}

async function clearCampaignNow() {
  const sys = activeCampSystem || 'dcc';
  const sysLbl = (typeof PARTY_SYS_LABEL !== 'undefined' && PARTY_SYS_LABEL[sys]) ? PARTY_SYS_LABEL[sys] : sys.toUpperCase();
  if (!confirm(`Clear all ${sysLbl} Hubs, Nodes, Beats, Entities, Party Roster, and Floor Layouts to start fresh?\n\n(Click OK to clear ${sysLbl}, or Cancel to abort.)`)) {
    return;
  }
  const clearAll = confirm('Also clear ALL other rulesets (DCC, D&D 5e, SW5e)?\n\nClick OK to wipe ALL systems, or Cancel to clear ONLY ' + sysLbl + '.');
  const clearDocs = confirm('Also delete imported .md source files in campaign_vault/source_docs/?');
  const res = await api('/api/campaign/clear', 'POST', {
    campaign_system: sys,
    scope: clearAll ? 'all' : 'current',
    clear_source_docs: clearDocs,
  });
  if (res.ok) {
    activeHubId = '';
    activeNodeId = '';
    activeBeatId = '';
    floorCurrentId = '';
    floorPlacements = [];
    await initCampaignTab();
    document.getElementById('camp-status').textContent = `🧹 Cleared ${clearAll ? 'all campaign systems' : sysLbl} — ready for a fresh campaign!`;
  }
}

// ============================================================================
// MODULAR FLOOR TILE GENERATOR UI
// ============================================================================
let floorCatalog = {};
let floorDefaultInv = {};
let floorExpansionInv = {};
let floorSavedLayouts = [];
let floorPlacements = [];
let floorSelectedIdx = -1;
let floorDragIdx = -1;
let floorDragOffX = 0;
let floorDragOffY = 0;
let floorCurrentId = '';
let floorPropsUnplaced = [];
const FLOOR_PX = 18;

function onFloorThemeChange() {
  const t = document.getElementById('floor-theme')?.value || 'auto';
  const expChk = document.getElementById('floor-expansion-chk');
  if (expChk) {
    if (t === 'dcc_base') expChk.checked = false;
    else if (t === 'cave_system' || t === 'mixed_dungeon' || t === 'starship_or_facility') expChk.checked = true;
    else expChk.checked = (activeCampSystem === 'dnd5e' || activeCampSystem === 'sw5e');
  }
  generateProceduralFloor();
}

async function initFloorGenerator() {
  try {
    const res = await api('/api/floor/catalog?system=' + encodeURIComponent(activeCampSystem || 'dcc'));
    if (!res.ok) return;
    floorCatalog = res.catalog || {};
    floorDefaultInv = res.default_inventory || {};
    floorExpansionInv = res.expansion_inventory || {};
    floorSavedLayouts = res.layouts || [];

    const expChk = document.getElementById('floor-expansion-chk');
    if (expChk) {
      expChk.checked = (activeCampSystem === 'dnd5e' || activeCampSystem === 'sw5e');
    }

    const addSel = document.getElementById('floor-add-sku');
    if (addSel && !addSel.options.length) {
      Object.values(floorCatalog).forEach(s => {
        const opt = document.createElement('option');
        opt.value = s.sku;
        opt.textContent = `${s.category === 'prop' ? '[Prop] ' : (s.pack === 'expansion' ? '[Exp] ' : '')}${s.label} (${s.gx}×${s.gy})`;
        addSel.appendChild(opt);
      });
    }
    refreshSavedFloorSelect();
    setupFloorCanvasEvents();
    if (typeof renderCampaignWorkspace === 'function') renderCampaignWorkspace();
    await generateProceduralFloor();
  } catch (e) { console.error('initFloorGenerator:', e); }
}

function refreshSavedFloorSelect() {
  const sel = document.getElementById('floor-saved-select');
  if (!sel) return;
  const prev = floorCurrentId || sel.value;
  sel.innerHTML = '<option value="">-- New / Unsaved Floor --</option>';
  floorSavedLayouts.forEach(l => {
    const opt = document.createElement('option');
    opt.value = l.id;
    opt.textContent = `${l.name} (${(l.validation?.footprint_feet || [0,0]).join('×')} ft)`;
    sel.appendChild(opt);
  });
  if (prev) sel.value = prev;
}

function loadSavedFloorLayout() {
  const id = document.getElementById('floor-saved-select').value;
  floorCurrentId = id;
  if (!id) return;
  const found = floorSavedLayouts.find(l => l.id === id);
  if (!found) return;
  document.getElementById('floor-name').value = found.name || 'Floor Layout';
  document.getElementById('floor-seed').value = found.seed || 0;
  floorPlacements = JSON.parse(JSON.stringify(found.placements || []));
  floorSelectedIdx = -1;
  floorPropsUnplaced = [];
  renderFloorValidation(found.validation || {});
  renderFloorCanvas();
}

async function generateProceduralFloor() {
  floorCurrentId = '';
  const seed = parseInt(document.getElementById('floor-seed').value || '0', 10) || Math.floor(1000 + Math.random() * 90000);
  document.getElementById('floor-seed').value = seed;
  const res = await api('/api/floor/generate', 'POST', {
    mode: 'procedural',
    campaign_system: activeCampSystem || 'dcc',
    theme: document.getElementById('floor-theme')?.value || 'auto',
    include_expansion: document.getElementById('floor-expansion-chk')?.checked || false,
    seed,
    party_size: parseInt(document.getElementById('floor-party-size').value, 10),
    arena_type: document.getElementById('floor-arena-type').value,
    bundle_multiplier: parseInt(document.getElementById('floor-bundle-mult').value, 10),
    include_franchise_hall: document.getElementById('floor-franchise-chk').checked,
    place_props: document.getElementById('floor-props-chk')?.checked !== false,
  });
  if (res.ok) {
    floorPlacements = res.placements || [];
    floorSelectedIdx = -1;
    floorPropsUnplaced = res.props_unplaced || [];
    renderFloorValidation(res.validation || {});
    renderFloorCanvas();
  }
}

function clearFloorCanvas() {
  if (floorPlacements.length && !confirm('Clear every tile, strip and prop off the map? Saved floors are not touched.')) return;
  floorPlacements = [];
  floorSelectedIdx = -1;
  floorDragIdx = -1;
  floorCurrentId = '';
  floorPropsUnplaced = [];
  const sel = document.getElementById('floor-saved-select');
  if (sel) sel.value = '';
  validateCurrentFloor();
  document.getElementById('camp-status').textContent = '🧹 Map cleared. Add pieces by hand, or Generate a new floor.';
}

async function generateHubFloor() {
  if (!activeHubId) return alert('Select a Macro Hub in the Campaign Organizer first.');
  floorCurrentId = '';
  const autoScale = document.getElementById('floor-autoscale-chk')?.checked !== false;
  const res = await api('/api/floor/generate', 'POST', {
    mode: 'hub',
    hub_id: activeHubId,
    campaign_system: activeCampSystem,
    theme: document.getElementById('floor-theme')?.value || 'auto',
    include_expansion: document.getElementById('floor-expansion-chk')?.checked || false,
    seed: parseInt(document.getElementById('floor-seed').value || '0', 10),
    party_size: parseInt(document.getElementById('floor-party-size').value, 10),
    arena_type: document.getElementById('floor-arena-type').value,
    bundle_multiplier: parseInt(document.getElementById('floor-bundle-mult').value, 10),
    auto_scale: autoScale,
    place_props: document.getElementById('floor-props-chk')?.checked !== false,
  });
  if (res.ok) {
    if (res.auto_scaled_bundles && document.getElementById('floor-bundle-mult')) {
      const sel = document.getElementById('floor-bundle-mult');
      if (![...sel.options].some(o => parseInt(o.value, 10) === res.auto_scaled_bundles)) {
        const opt = document.createElement('option');
        opt.value = String(res.auto_scaled_bundles);
        opt.textContent = `${res.auto_scaled_bundles}× Auto-Scaled (${res.auto_scaled_bundles * 35} tiles)`;
        sel.appendChild(opt);
      }
      sel.value = String(res.auto_scaled_bundles);
    }
    floorPlacements = res.placements || [];
    floorSelectedIdx = -1;
    floorPropsUnplaced = res.props_unplaced || [];
    renderFloorValidation(res.validation || {});
    renderFloorCanvas();
    document.getElementById('camp-status').textContent = `🗺️ Mapped ${res.nodes_mapped || 0} Nodes & ${res.beats_mapped || 0} Beats onto floor layout.`;
  } else {
    alert(res.error || 'Failed to build from hub.');
  }
}

async function validateCurrentFloor() {
  const res = await api('/api/floor/validate', 'POST', {
    placements: floorPlacements,
    bundle_multiplier: parseInt(document.getElementById('floor-bundle-mult').value, 10),
    include_expansion: document.getElementById('floor-expansion-chk')?.checked || false,
  });
  if (res.ok) renderFloorValidation(res.validation || {});
  renderFloorCanvas();
}

async function saveCurrentFloor() {
  const name = document.getElementById('floor-name').value.trim() || 'Floor Layout';
  const res = await api('/api/floor/save', 'POST', {
    id: floorCurrentId,
    hub_id: activeHubId || '',
    campaign_system: activeCampSystem || 'dcc',
    name,
    seed: parseInt(document.getElementById('floor-seed').value || '0', 10),
    bundle_multiplier: parseInt(document.getElementById('floor-bundle-mult').value, 10),
    include_expansion: document.getElementById('floor-expansion-chk')?.checked || false,
    placements: floorPlacements,
  });
  if (res.ok) {
    floorCurrentId = res.id;
    floorSavedLayouts = res.layouts || [];
    refreshSavedFloorSelect();
    renderFloorValidation(res.validation || {});
    document.getElementById('camp-status').textContent = `✅ Saved "${name}" & exported build sheet (${res.build_sheet_path || 'vault'})`;
  }
}

async function deleteCurrentFloor() {
  if (!floorCurrentId) {
    alert('This floor has not been saved, so there is nothing to delete. Use 🧹 Clear to empty the map.');
    return;
  }
  const found = floorSavedLayouts.find(l => l.id === floorCurrentId);
  if (!confirm(`Delete the saved floor "${found?.name || 'Floor Layout'}" and its build sheet? This can't be undone.`)) return;
  const res = await api('/api/floor/delete', 'POST', { id: floorCurrentId, campaign_system: activeCampSystem });
  if (res.ok) {
    floorCurrentId = '';
    floorSavedLayouts = res.layouts || [];
    floorPlacements = [];
    floorSelectedIdx = -1;
    floorPropsUnplaced = [];
    refreshSavedFloorSelect();
    validateCurrentFloor();
    document.getElementById('camp-status').textContent = '🗑️ Deleted saved floor layout and cleared the map.';
  }
}

function rotatedSpecJS(sku, rot) {
  const s = floorCatalog[sku];
  if (!s) return { gx: 2, gy: 2, borders: [0,0,0,0], door_notches: [], category: 'room', color: '#1e293b', label: sku };
  let gx = s.gx, gy = s.gy;
  let [bS, bN, bW, bE] = s.borders;
  let notches = JSON.parse(JSON.stringify(s.door_notches || []));
  const steps = ((Math.round(rot / 90) % 4) + 4) % 4;
  for (let i = 0; i < steps; i++) {
    [bS, bN, bW, bE] = [bE, bW, bS, bN];
    notches = notches.map(nt => {
      if (nt.side === 'N') return { side: 'E', offset: nt.offset, length: nt.length };
      if (nt.side === 'E') return { side: 'S', offset: gy - nt.offset - nt.length, length: nt.length };
      if (nt.side === 'S') return { side: 'W', offset: nt.offset, length: nt.length };
      return { side: 'N', offset: gy - nt.offset - nt.length, length: nt.length };
    });
    [gx, gy] = [gy, gx];
  }
  return { ...s, gx, gy, borders: [bS, bN, bW, bE], door_notches: notches };
}

function addFloorTile() {
  const sku = document.getElementById('floor-add-sku').value;
  if (!sku) return;
  floorPlacements.push({ sku, x: 2, y: 2, rotation: 0, label: floorCatalog[sku]?.label || sku, node_id: '' });
  floorSelectedIdx = floorPlacements.length - 1;
  validateCurrentFloor();
}

function rotateSelectedFloorTile() {
  if (floorSelectedIdx < 0 || floorSelectedIdx >= floorPlacements.length) return;
  const p = floorPlacements[floorSelectedIdx];
  p.rotation = ((p.rotation || 0) + 90) % 360;
  validateCurrentFloor();
}

function deleteSelectedFloorTile() {
  if (floorSelectedIdx < 0 || floorSelectedIdx >= floorPlacements.length) return alert('Click a piece on the map first.');
  floorPlacements.splice(floorSelectedIdx, 1);
  floorSelectedIdx = -1;
  validateCurrentFloor();
}

function renderFloorValidation(v) {
  const stBox = document.getElementById('floor-stats-box');
  const valBox = document.getElementById('floor-validation-box');
  const invList = document.getElementById('floor-inventory-list');
  if (!stBox || !valBox || !invList) return;
  const [wFt, hFt] = v.footprint_feet || [0, 0];
  const [wSq, hSq] = v.footprint_squares || [0, 0];
  const stdTiles = v.standard_tile_cap || 35;
  const stdStrips = v.standard_strip_cap || 12;
  const stdClips = v.standard_clip_cap || 75;
  const reqB = v.required_bundles || 1;
  const delta = v.delta_over_standard || {};
  const deltaEntries = Object.entries(delta);
  const deltaHtml = deltaEntries.length
    ? `<div style="margin-top:4px; padding:5px 7px; background:#1e1b4b; border:1px solid #f59e0b; border-radius:6px; font-size:11px; color:#fde68a;">
         <b>Needs ${reqB}× Standard Sets</b> (extra over 1× set: ${deltaEntries.map(([k, n]) => `+${n} ${k}`).join(', ')})
       </div>`
    : `<div style="margin-top:4px; font-size:11px; color:#6ee7b7;">Fits within 1× Standard Bundle (35 tiles / 12 strips / 75 clips)</div>`;

  stBox.innerHTML = `
    <div><b>Footprint:</b> ${wFt}×${hFt} ft (${wSq}×${hSq} in)</div>
    <div><b>Tiles Needed:</b> ${v.total_floor_tiles || 0}/${stdTiles} &nbsp;|&nbsp; <b>Strips:</b> ${v.total_strips || 0}/${stdStrips}</div>
    <div><b>OpenLOCK Clips:</b> <span style="color:${(v.clips_needed||0)>(v.clip_cap||75)?'#fca5a5':'#6ee7b7'}">${v.clips_needed || 0}/${v.clip_cap || 75}</span> (std ${stdClips})</div>
    ${deltaHtml}
  `;
  const errs = (v.errors || []).map(e => `<div style="color:#fca5a5;">❌ ${escapeHtml(e)}</div>`).join('');
  const warns = (v.warnings || []).map(w => `<div style="color:#fde68a;">⚠️ ${escapeHtml(w)}</div>`).join('');
  valBox.innerHTML = (errs || warns) ? (errs + warns) : '<div style="color:#6ee7b7;">✅ All tile seams &amp; inventory valid!</div>';

  const used = v.used_inventory || {};
  const mult = parseInt(document.getElementById('floor-bundle-mult')?.value || '1', 10) || 1;
  const incExp = (document.getElementById('floor-expansion-chk')?.checked || v.uses_expansion) ? true : false;
  const combinedCap = {};
  Object.keys(floorDefaultInv).forEach(k => { combinedCap[k] = (floorDefaultInv[k] || 0) * mult; });
  if (incExp) {
    Object.keys(floorExpansionInv).forEach(k => {
      combinedCap[k] = (combinedCap[k] || 0) + (floorExpansionInv[k] || 0) * mult;
    });
  }
  invList.innerHTML = Object.keys(combinedCap).map(sku => {
    const cap = combinedCap[sku] || 0;
    const u = sku === 'openlock_clip' ? (v.clips_needed || 0) : (used[sku] || 0);
    const over = u > cap;
    return `<div style="display:flex; justify-content:space-between; color:${over ? '#fca5a5' : (u > 0 ? '#e5e7eb' : 'var(--muted)')};"><span>${escapeHtml(sku)}</span><b>${u}/${cap}</b></div>`;
  }).join('');

  // Drop-on props: how many this floor uses vs the standard print pool
  const propsBox = document.getElementById('floor-props-list');
  if (propsBox) {
    const pUsed = v.props_used || {};
    const pool = v.prop_pool || {};
    const keys = Object.keys(pool).concat(Object.keys(pUsed).filter(k => !(k in pool)));
    const rows = keys.map(sku => {
      const u = pUsed[sku] || 0, cap = pool[sku] || 0, extra = Math.max(0, u - cap);
      const sp = floorCatalog[sku] || {};
      return `<div style="display:flex; justify-content:space-between; gap:6px; color:${extra ? '#fbbf24' : (u > 0 ? '#e5e7eb' : 'var(--muted)')};" title="${escapeHtml(sp.mechanics || '')}">
        <span><span style="display:inline-block; width:8px; height:8px; border-radius:2px; background:${escapeHtml(sp.color || '#888')}; margin-right:4px;"></span>${escapeHtml(sp.label || sku)}</span>
        <b>${u}/${cap}${extra ? ` <span style="color:#fbbf24;">(print +${extra})</span>` : ''}</b></div>`;
    }).join('');
    const missing = (floorPropsUnplaced || []).length
      ? `<div style="margin-top:4px; color:#fca5a5;">⚠️ No room for: ${escapeHtml([...new Set(floorPropsUnplaced)].map(n => `${floorPropsUnplaced.filter(x => x === n).length}× ${n}`).join(', '))}. Add a bigger room or set them by hand.</div>`
      : '';
    propsBox.innerHTML = `<div style="color:var(--muted);">Total props on map: <b style="color:#e5e7eb;">${v.total_props || 0}</b></div>` + rows + missing;
  }
  renderFloorSelected();
}

function renderFloorSelected() {
  const box = document.getElementById('floor-selected-box');
  if (!box) return;
  const p = floorPlacements[floorSelectedIdx];
  if (!p) { box.style.display = 'none'; return; }
  const sp = rotatedSpecJS(p.sku, p.rotation || 0);
  box.style.display = 'block';
  box.innerHTML = `<div><b style="color:${sp.category === 'prop' ? '#fbbf24' : '#7dd3fc'};">${escapeHtml(p.label || sp.label)}</b>
      <span style="color:var(--muted);">${escapeHtml(sp.label)} • ${sp.gx}×${sp.gy} at (${p.x}, ${p.y}) • ${p.rotation || 0}°</span></div>` +
    (sp.category === 'prop' ? `<div style="margin-top:3px;"><b>${escapeHtml(sp.traversable || '')}</b>: ${escapeHtml(sp.mechanics || '')}</div>` : '');
}

function renderFloorCanvas() {
  const canvas = document.getElementById('floor-canvas');
  if (!canvas) return;
  // Grow the canvas (scrollable container) so large layouts like the Mega arena are never cut off
  let maxGX = 0, maxGY = 0;
  floorPlacements.forEach(p => {
    const sp = rotatedSpecJS(p.sku, p.rotation || 0);
    maxGX = Math.max(maxGX, (p.x || 0) + sp.gx);
    maxGY = Math.max(maxGY, (p.y || 0) + sp.gy);
  });
  const needW = Math.max(900, (maxGX + 2) * FLOOR_PX);
  const needH = Math.max(540, (maxGY + 2) * FLOOR_PX);
  if (canvas.width !== needW) canvas.width = needW;
  if (canvas.height !== needH) canvas.height = needH;
  const ctx = canvas.getContext('2d');
  const W = canvas.width, H = canvas.height;
  ctx.fillStyle = '#050811';
  ctx.fillRect(0, 0, W, H);

  // Draw 1" and 2" OpenLOCK snap grid
  for (let x = 0; x < W; x += FLOOR_PX) {
    ctx.strokeStyle = ((x / FLOOR_PX) % 2 === 0) ? '#1e293b' : '#0f172a';
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke();
  }
  for (let y = 0; y < H; y += FLOOR_PX) {
    ctx.strokeStyle = ((y / FLOOR_PX) % 2 === 0) ? '#1e293b' : '#0f172a';
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke();
  }

  // Draw floor tiles first, then strips on top
  const layer = (sku) => ({ strip: 1, prop: 2 }[floorCatalog[sku]?.category] || 0);
  const ordered = floorPlacements.map((p, idx) => ({ p, idx })).sort((a, b) => layer(a.p.sku) - layer(b.p.sku));

  ordered.forEach(({ p, idx }) => {
    const sp = rotatedSpecJS(p.sku, p.rotation || 0);
    const px = p.x * FLOOR_PX, py = p.y * FLOOR_PX;
    const pw = sp.gx * FLOOR_PX, ph = sp.gy * FLOOR_PX;
    const [bS, bN, bW, bE] = sp.borders;

    if (sp.category === 'prop') {
      // Drop-on prop: colored token with a dashed outline and a short label
      ctx.globalAlpha = 0.85;
      ctx.fillStyle = sp.color || '#f59e0b';
      ctx.beginPath();
      ctx.roundRect(px + 3, py + 3, pw - 6, ph - 6, 4);
      ctx.fill();
      ctx.globalAlpha = 1;
      ctx.setLineDash([3, 2]);
      ctx.strokeStyle = idx === floorSelectedIdx ? '#38bdf8' : '#fde68a';
      ctx.lineWidth = idx === floorSelectedIdx ? 2.5 : 1.5;
      ctx.beginPath();
      ctx.roundRect(px + 3, py + 3, pw - 6, ph - 6, 4);
      ctx.stroke();
      ctx.setLineDash([]);
      if (p.sku === 'prop_2x4_conveyor_belt') {
        // Chevrons show the belt's direction (East at rotation 0)
        ctx.strokeStyle = '#fde68a'; ctx.lineWidth = 1.5;
        const steps = [[1, 0], [0, 1], [-1, 0], [0, -1]][((Math.round((p.rotation || 0) / 90) % 4) + 4) % 4];
        const n = 3;
        for (let i = 1; i <= n; i++) {
          const cx0 = px + pw * (steps[0] ? i / (n + 1) : 0.5), cy0 = py + ph * (steps[1] ? i / (n + 1) : 0.5);
          ctx.beginPath();
          ctx.moveTo(cx0 - 4 * steps[0] - 4 * steps[1], cy0 - 4 * steps[1] - 4 * steps[0]);
          ctx.lineTo(cx0, cy0);
          ctx.lineTo(cx0 - 4 * steps[0] + 4 * steps[1], cy0 - 4 * steps[1] + 4 * steps[0]);
          ctx.stroke();
        }
      }
      ctx.fillStyle = '#0b0f19';
      ctx.font = 'bold 9px sans-serif';
      const short = (sp.label || '').split(/[ /]+/).map(w => w[0]).join('').slice(0, 3).toUpperCase();
      ctx.fillText(pw >= 50 ? (sp.label || '').slice(0, Math.floor(pw / 6)) : short, px + 5, py + Math.min(ph - 5, 13));
      return;
    }

    if (sp.shape === 'diag_wedge') {
      // Right triangle clipped to the two open orthogonal edges (borders == 0)
      ctx.beginPath();
      if (!bS && !bW) {
        ctx.moveTo(px + 1, py + 1); ctx.lineTo(px + 1, py + ph - 1); ctx.lineTo(px + pw - 1, py + ph - 1);
      } else if (!bN && !bW) {
        ctx.moveTo(px + 1, py + ph - 1); ctx.lineTo(px + 1, py + 1); ctx.lineTo(px + pw - 1, py + 1);
      } else if (!bN && !bE) {
        ctx.moveTo(px + 1, py + 1); ctx.lineTo(px + pw - 1, py + 1); ctx.lineTo(px + pw - 1, py + ph - 1);
      } else {
        ctx.moveTo(px + pw - 1, py + 1); ctx.lineTo(px + pw - 1, py + ph - 1); ctx.lineTo(px + 1, py + ph - 1);
      }
      ctx.closePath();
      ctx.fillStyle = sp.color || '#0f3460';
      ctx.fill();
      ctx.strokeStyle = '#7dd3fc';
      ctx.lineWidth = 2.5;
      ctx.stroke();
    } else {
      ctx.fillStyle = sp.color || '#1e293b';
      if (sp.shape && sp.shape.startsWith('cave')) {
        ctx.beginPath();
        ctx.roundRect(px + 1, py + 1, pw - 2, ph - 2, sp.shape === 'cave_chamber' ? 14 : 6);
        ctx.fill();
      } else {
        ctx.fillRect(px + 1, py + 1, pw - 2, ph - 2);
      }
    }

    // Internal 1" V-groove lines
    if (sp.category !== 'strip') {
      ctx.strokeStyle = 'rgba(255,255,255,0.08)';
      ctx.lineWidth = 1;
      for (let gx = 1; gx < sp.gx; gx++) {
        ctx.beginPath(); ctx.moveTo(px + gx * FLOOR_PX, py); ctx.lineTo(px + gx * FLOOR_PX, py + ph); ctx.stroke();
      }
      for (let gy = 1; gy < sp.gy; gy++) {
        ctx.beginPath(); ctx.moveTo(px, py + gy * FLOOR_PX); ctx.lineTo(px + pw, py + gy * FLOOR_PX); ctx.stroke();
      }

      // Closed 3mm painted perimeter borders [S, N, W, E]
      const [bS, bN, bW, bE] = sp.borders;
      ctx.strokeStyle = '#94a3b8';
      ctx.lineWidth = 3;
      if (bN) { ctx.beginPath(); ctx.moveTo(px, py + 1.5); ctx.lineTo(px + pw, py + 1.5); ctx.stroke(); }
      if (bS) { ctx.beginPath(); ctx.moveTo(px, py + ph - 1.5); ctx.lineTo(px + pw, py + ph - 1.5); ctx.stroke(); }
      if (bW) { ctx.beginPath(); ctx.moveTo(px + 1.5, py); ctx.lineTo(px + 1.5, py + ph); ctx.stroke(); }
      if (bE) { ctx.beginPath(); ctx.moveTo(px + pw - 1.5, py); ctx.lineTo(px + pw - 1.5, py + ph); ctx.stroke(); }

      // Doorway notches
      (sp.door_notches || []).forEach(nt => {
        ctx.strokeStyle = '#10b981';
        ctx.lineWidth = 4;
        if (nt.side === 'S') { ctx.beginPath(); ctx.moveTo(px + nt.offset * FLOOR_PX, py + ph - 1.5); ctx.lineTo(px + (nt.offset + nt.length) * FLOOR_PX, py + ph - 1.5); ctx.stroke(); }
        if (nt.side === 'N') { ctx.beginPath(); ctx.moveTo(px + nt.offset * FLOOR_PX, py + 1.5); ctx.lineTo(px + (nt.offset + nt.length) * FLOOR_PX, py + 1.5); ctx.stroke(); }
        if (nt.side === 'W') { ctx.beginPath(); ctx.moveTo(px + 1.5, py + nt.offset * FLOOR_PX); ctx.lineTo(px + 1.5, py + (nt.offset + nt.length) * FLOOR_PX); ctx.stroke(); }
        if (nt.side === 'E') { ctx.beginPath(); ctx.moveTo(px + pw - 1.5, py + nt.offset * FLOOR_PX); ctx.lineTo(px + pw - 1.5, py + (nt.offset + nt.length) * FLOOR_PX); ctx.stroke(); }
      });
    }

    if (idx === floorSelectedIdx) {
      ctx.strokeStyle = '#38bdf8';
      ctx.lineWidth = 2;
      ctx.strokeRect(px, py, pw, ph);
    } else if (p.node_id && p.node_id === activeNodeId) {
      ctx.strokeStyle = '#f59e0b';
      ctx.lineWidth = 2;
      ctx.strokeRect(px + 1, py + 1, pw - 2, ph - 2);
    }

    ctx.fillStyle = '#e2e8f0';
    ctx.font = '10px sans-serif';
    const txt = p.label || sp.sku;
    if (pw >= 34) ctx.fillText(txt.slice(0, 14), px + 4, py + 13);
  });
}

let floorEventsBound = false;
function setupFloorCanvasEvents() {
  if (floorEventsBound) return;
  const canvas = document.getElementById('floor-canvas');
  if (!canvas) return;
  floorEventsBound = true;

  canvas.addEventListener('mousedown', (ev) => {
    const r = canvas.getBoundingClientRect();
    const gx = (ev.clientX - r.left) / FLOOR_PX;
    const gy = (ev.clientY - r.top) / FLOOR_PX;
    floorSelectedIdx = -1;
    floorDragIdx = -1;
    const layerOf = (i) => ({ strip: 1, prop: 2 }[floorCatalog[floorPlacements[i].sku]?.category] || 0);
    const hitOrder = floorPlacements.map((_, i) => i).sort((a, b) => layerOf(b) - layerOf(a) || b - a);
    for (const i of hitOrder) {
      const p = floorPlacements[i];
      const sp = rotatedSpecJS(p.sku, p.rotation || 0);
      if (gx >= p.x && gx <= p.x + sp.gx && gy >= p.y && gy <= p.y + sp.gy) {
        floorSelectedIdx = i;
        floorDragIdx = i;
        floorDragOffX = gx - p.x;
        floorDragOffY = gy - p.y;
        if (p.node_id && p.node_id !== activeNodeId) {
          activeNodeId = p.node_id;
          renderCampaignWorkspace();
        }
        break;
      }
    }
    renderFloorCanvas();
    renderFloorSelected();
  });

  window.addEventListener('mousemove', (ev) => {
    if (floorDragIdx < 0) return;
    const r = canvas.getBoundingClientRect();
    const gx = (ev.clientX - r.left) / FLOOR_PX - floorDragOffX;
    const gy = (ev.clientY - r.top) / FLOOR_PX - floorDragOffY;
    const p = floorPlacements[floorDragIdx];
    const cat = floorCatalog[p.sku]?.category;
    const step = (cat === 'strip' || cat === 'prop') ? 1 : 2; // floor tiles snap to the 2-inch OpenLOCK grid; strips & props to 1"
    p.x = Math.max(0, Math.round(gx / step) * step);
    p.y = Math.max(0, Math.round(gy / step) * step);
    renderFloorCanvas();
  });

  window.addEventListener('mouseup', () => {
    if (floorDragIdx >= 0) {
      floorDragIdx = -1;
      validateCurrentFloor();
    }
  });
}

async function testGeminiConnection() {
  const st = document.getElementById('gemini-test-status');
  st.style.color = 'var(--amber)';
  st.textContent = '⏳ Saving key & testing Gemini API with BLOCK_NONE...';
  await api('/api/config', 'POST', {
    llm_provider_mode: document.getElementById('cfg-llm-mode').value,
    gemini_model: document.getElementById('cfg-gemini-model').value,
    gemini_api_key: document.getElementById('cfg-gemini-key').value.trim()
  });
  const res = await api('/api/test-gemini', 'POST', {});
  if (res.ok) {
    st.style.color = 'var(--green)';
    st.textContent = '✅ ' + res.reply;
    refreshStatus();
  } else {
    st.style.color = 'var(--red)';
    st.textContent = '❌ ' + (res.error || 'Failed');
  }
}

let pendingUpdateInfo = null;

async function checkForAppUpdates() {
  const box = document.getElementById('update-status-box');
  const token = (document.getElementById('cfg-github-token')?.value || '').trim();
  if (token) {
    await api('/api/config', 'POST', { github_token: token });
  }
  box.innerHTML = '⏳ Checking GitHub for updates...';
  const res = await api('/api/update/check');
  pendingUpdateInfo = res;
  if (res.error) {
    let devBtn = res.has_git
      ? ` <button class="btn secondary" style="padding:4px 10px; font-size:11px; margin-left:8px;" onclick="gitPullAppUpdate()">🔄 Pull Latest (Dev Git)</button>`
      : '';
    box.innerHTML = `<span style="color:var(--amber);">⚠️ ${escapeHtml(res.error)}</span>${devBtn}`;
    return;
  }
  if (res.update_available) {
    let actionHtml = '';
    if (res.download_url) {
      actionHtml = `<button class="btn" style="background:#10b981; color:#042f2e; font-weight:700; margin-top:8px;" onclick="applyAppUpdate()">⬇️ Download &amp; Install v${escapeHtml(res.latest_version)}</button>`;
    } else {
      actionHtml = `<div style="color:var(--amber); margin-top:6px;">Release found, but no installer .exe asset is attached. <a href="${escapeHtml(res.html_url)}" target="_blank" style="color:#7dd3fc;">Open Release</a></div>`;
    }
    if (res.has_git) {
      actionHtml += ` <button class="btn secondary" style="margin-top:8px; margin-left:6px;" onclick="gitPullAppUpdate()">🔄 Pull Latest (Dev Git)</button>`;
    }
    box.innerHTML = `
      <div style="padding:10px; background:#0b0f19; border:1px solid #10b981; border-radius:8px;">
        <div style="color:#6ee7b7; font-weight:700;">✨ Update Available: v${escapeHtml(res.latest_version)} (Current: v${res.current_version})</div>
        ${res.release_notes ? `<pre style="white-space:pre-wrap; font-size:11px; color:var(--muted); margin:6px 0 0 0;">${escapeHtml(res.release_notes)}</pre>` : ''}
        ${actionHtml}
      </div>`;
  } else {
    let devBtn = res.has_git
      ? ` <button class="btn secondary" style="padding:4px 10px; font-size:11px; margin-left:8px;" onclick="gitPullAppUpdate()">🔄 Pull Latest (Dev Git)</button>`
      : '';
    box.innerHTML = `<span style="color:#6ee7b7;">✅ You are up to date (v${res.current_version}).</span>${devBtn}`;
  }
}

async function applyAppUpdate() {
  if (!pendingUpdateInfo || !pendingUpdateInfo.download_url) return;
  const box = document.getElementById('update-status-box');
  box.innerHTML = '⏳ Starting download from GitHub...';
  const poll = setInterval(async () => {
    try {
      const p = await api('/api/update/progress');
      if (p.stage === 'downloading') {
        const mb = n => (n / 1048576).toFixed(1);
        const pct = p.total ? Math.floor(100 * p.done / p.total) : 0;
        box.innerHTML = `⏳ Downloading update: ${mb(p.done)}${p.total ? ` / ${mb(p.total)} MB (${pct}%)` : ' MB'}
          <div style="height:6px; background:#1e293b; border-radius:3px; margin-top:6px;"><div style="height:6px; width:${pct}%; background:#38bdf8; border-radius:3px;"></div></div>`;
      } else if (p.stage === 'verifying' || p.stage === 'installing') {
        box.innerHTML = `⏳ ${escapeHtml(p.message)}`;
      }
    } catch (e) {}
  }, 500);
  let res;
  try {
    res = await api('/api/update/apply', 'POST', { mode: 'release' });
  } catch (e) {
    res = { ok: false, error: e.message };
  } finally {
    clearInterval(poll);
  }
  if (res.ok) {
    box.innerHTML = `<span style="color:#6ee7b7;">✅ ${escapeHtml(res.message)}</span>`;
  } else {
    box.innerHTML = `<span style="color:var(--red);">❌ ${escapeHtml(res.error || 'Update failed')}</span>`;
  }
}

async function gitPullAppUpdate() {
  const box = document.getElementById('update-status-box');
  box.innerHTML = '⏳ Running git pull...';
  const res = await api('/api/update/apply', 'POST', { mode: 'git' });
  if (res.ok) {
    box.innerHTML = `<span style="color:#6ee7b7;">✅ ${escapeHtml(res.output)}${res.updated ? ' — Restart app to load updated Python modules.' : ''}</span>`;
  } else {
    box.innerHTML = `<span style="color:var(--red);">❌ ${escapeHtml(res.error)}</span>`;
  }
}

window.addEventListener('DOMContentLoaded', initDashboard);
</script>
</body>
</html>
"""

# ============================================================================
# HTTP REQUEST HANDLER
# ============================================================================
class AIHubHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_json(self, obj, code=200):
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _host_ok(self):
        host = (self.headers.get("Host") or "").strip().lower()
        if host.startswith("["):
            hostname = host[1:].split("]", 1)[0]
        else:
            hostname = host.rsplit(":", 1)[0] if ":" in host else host
        return hostname in ALLOWED_HOSTNAMES

    def _origin_ok(self):
        origin = (self.headers.get("Origin") or "").strip().lower()
        if not origin:
            return True
        parsed = urllib.parse.urlparse(origin)
        return parsed.scheme == "http" and (parsed.hostname or "") in ALLOWED_HOSTNAMES

    def _token_ok(self):
        supplied = self.headers.get(TOKEN_HEADER) or ""
        return hmac.compare_digest(supplied.encode("utf-8"), SESSION_TOKEN.encode("utf-8"))

    def _reject(self, code, msg):
        self._send_json({"ok": False, "error": msg}, code=code)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if not self._host_ok():
            self._reject(403, "Forbidden host")
            return
        if path.startswith("/api/") and not (self._origin_ok() and self._token_ok()):
            self._reject(403, "Missing or invalid session token")
            return

        if path == "/" or path == "/index.html":
            raw = INDEX_HTML.replace("__HUB_SESSION_TOKEN__", SESSION_TOKEN).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(raw)
            return

        if path == "/api/setup/status":
            cfg = load_config()
            self._send_json({
                "ok": True,
                "data_dir": str(app_paths.DATA_DIR),
                "config": cfg,
                "ollama": llm_router.check_ollama_status(cfg.get("ollama_url", "http://127.0.0.1:11434")),
                "rules_status": rules_rag.get_index_status(),
            })
            return

        if path == "/tracker":
            raw = tracker_ui.TRACKER_HTML.replace("__HUB_SESSION_TOKEN__", SESSION_TOKEN).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(raw)
            return

        if path == "/api/tracker":
            self._send_json({"ok": True, "state": party_tracker.get_state()})
            return

        if path == "/api/campaign/party":
            qs = urllib.parse.parse_qs(parsed.query)
            sys_key = (qs.get("system") or ["dcc"])[0]
            self._send_json({
                "ok": True,
                "party": party_tracker.list_party(sys_key),
                "available": party_tracker.available_characters(sys_key),
            })
            return

        if path == "/api/campaign/tree":
            qs = urllib.parse.parse_qs(parsed.query)
            sys_key = (qs.get("system") or [""])[0]
            self._send_json({"ok": True, **campaign_engine.get_campaign_tree(sys_key)})
            return

        if path == "/api/floor/catalog":
            qs = urllib.parse.parse_qs(parsed.query)
            sys_key = (qs.get("system") or [""])[0]
            self._send_json({
                "ok": True,
                "catalog": floor_generator.TILE_CATALOG,
                "default_inventory": floor_generator.DEFAULT_INVENTORY,
                "expansion_inventory": floor_generator.EXPANSION_INVENTORY,
                "layouts": campaign_engine.list_floor_layouts(sys_key),
            })
            return

        if path == "/api/rules/status":
            self._send_json(rules_rag.get_index_status())
            return

        if path == "/api/rules/search":
            qs = urllib.parse.parse_qs(parsed.query)
            sys_key = (qs.get("system") or ["dnd5e"])[0]
            q = (qs.get("q") or [""])[0]
            self._send_json({"ok": True, "hits": rules_rag.search_rules(sys_key, q, top_k=8)})
            return

        if path.startswith("/outputs/dnd5e/"):
            fname = os.path.basename(path)
            fpath = Path(dnd5e_engine.DND5E_OUTPUTS_DIR) / fname
            if fpath.exists():
                data = fpath.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "application/pdf")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self.send_error(404)
            return

        if path == "/api/dnd5e/characters":
            self._send_json({
                "characters": dnd5e_engine.list_characters(),
                "default_character": dnd5e_engine.default_character(),
            })
            return

        if path == "/api/dnd5e/character":
            qs = urllib.parse.parse_qs(parsed.query)
            cid = (qs.get("id") or [""])[0]
            ch = dnd5e_engine.load_character(cid) if cid else None
            self._send_json({"ok": bool(ch), "character": dnd5e_engine.calculate_character(ch)} if ch else {"ok": False, "error": "Not found"})
            return

        if path.startswith("/outputs/sw5e/"):
            fname = os.path.basename(path)
            fpath = Path(sw5e_engine.SW5E_OUTPUTS_DIR) / fname
            if fpath.exists():
                data = fpath.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "application/pdf")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self.send_error(404)
            return

        if path == "/api/sw5e/state":
            self._send_json({
                "characters": sw5e_engine.list_characters(),
                "ships": sw5e_engine.list_ships(),
                "default_character": sw5e_engine.default_character(),
                "default_ship": sw5e_engine.default_ship(),
            })
            return

        if path == "/api/sw5e/character":
            qs = urllib.parse.parse_qs(parsed.query)
            cid = (qs.get("id") or [""])[0]
            ch = sw5e_engine.load_character(cid) if cid else None
            self._send_json({"ok": bool(ch), "character": sw5e_engine.calculate_character(ch)} if ch else {"ok": False, "error": "Not found"})
            return

        if path == "/api/sw5e/ship":
            qs = urllib.parse.parse_qs(parsed.query)
            sid = (qs.get("id") or [""])[0]
            sh = sw5e_engine.load_ship(sid) if sid else None
            self._send_json({"ok": bool(sh), "ship": sw5e_engine.calculate_ship(sh)} if sh else {"ok": False, "error": "Not found"})
            return

        if path.startswith("/outputs/dcc/"):
            fname = os.path.basename(path)
            fpath = Path(dcc_engine.DCC_OUTPUTS_DIR) / fname
            if fpath.exists():
                data = fpath.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "application/pdf")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self.send_error(404)
            return

        if path == "/api/dcc/characters":
            self._send_json({
                "characters": dcc_engine.list_characters(),
                "rules": dcc_engine.load_rules_config(),
                "default_character": dcc_engine.default_character(),
            })
            return

        if path == "/api/dcc/character":
            qs = urllib.parse.parse_qs(parsed.query)
            cid = (qs.get("id") or [""])[0]
            ch = dcc_engine.load_character(cid) if cid else None
            if not ch:
                self._send_json({"ok": False, "error": "Character not found"})
                return
            self._send_json({"ok": True, "character": dcc_engine.calculate_character(ch)})
            return

        if path.startswith("/outputs/images/"):
            fname = os.path.basename(path)
            fpath = PORTRAITS_DIR / fname
            if fpath.exists():
                mime = mimetypes.guess_type(str(fpath))[0] or "image/png"
                data = fpath.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self.send_error(404)
            return

        if path == "/api/status":
            cfg = load_config()
            self._send_json({
                "llm": check_llm_status(),
                "logs": SERVICE_PROCS["agent_logs"][-80:],
                "data_dir": str(app_paths.DATA_DIR),
                "setup_mode": cfg.get("setup_mode", "hybrid"),
                "app_version": updater.APP_VERSION,
            })
            return

        if path == "/api/campaign/import/prompt":
            qs = urllib.parse.parse_qs(parsed.query)
            sys_key = (qs.get("system") or ["dcc"])[0]
            self._send_json({"ok": True, "system": sys_key, "prompt": campaign_import.build_llm_prompt(sys_key),
                             "filename": f"campaign_import_prompt_{sys_key}.md"})
            return

        if path == "/api/context/check":
            qs = urllib.parse.parse_qs(parsed.query)
            q1 = lambda k: (qs.get(k) or [None])[0]
            probe = q1("probe") == "1"
            if probe:
                context_budget.forget_local_context()
            self._send_json(context_check(
                probe=probe,
                mode=q1("mode"),
                cloud_first=None if q1("cloud_first") is None else q1("cloud_first") == "1",
                cloud_ok=None if q1("cloud_ok") is None else q1("cloud_ok") == "1",
            ))
            return

        if path == "/api/update/progress":
            self._send_json(updater.get_update_progress())
            return

        if path == "/api/update/check":
            cfg = load_config()
            self._send_json(updater.check_for_updates(cfg.get("github_token", "")))
            return

        if path == "/api/config":
            self._send_json(load_config())
            return

        if path == "/api/portraits":
            imgs = []
            for p in sorted(PORTRAITS_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
                if p.suffix.lower() in PORTRAIT_EXTS:
                    imgs.append({
                        "filename": p.name,
                        "url": f"/outputs/images/{urllib.parse.quote(p.name)}",
                        "disk_path": str(p)
                    })
            self._send_json({"images": imgs[:60]})
            return

        self.send_error(404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if not self._host_ok():
            self._reject(403, "Forbidden host")
            return
        if not (self._origin_ok() and self._token_ok()):
            self._reject(403, "Missing or invalid session token")
            return
        try:
            body = self._read_json()

            if path == "/api/test-gemini":
                cfg = load_config()
                key = get_effective_gemini_key(cfg)
                if not key:
                    self._send_json({"ok": False, "error": "Please enter your Gemini API Key first."})
                    return
                model_name = cfg.get("gemini_model", "gemini-2.5-flash")
                out = call_gemini_api(
                    [{"role": "user", "content": "Reply with one short sentence confirming Gemini API is connected with BLOCK_NONE safety settings."}],
                    key,
                    model_name=model_name,
                    temperature=0.3,
                    max_tokens=60
                )
                self._send_json({"ok": True, "reply": f"[{model_name}] {out}"})
                return

            if path == "/api/portraits/upload":
                self._send_json(save_uploaded_portrait(body.get("filename", ""), body.get("data_b64", "")))
                return

            if path == "/api/chat":
                context_budget.clear_notice()
                res = handle_agent_chat(
                    body.get("message", ""),
                    body.get("history", []),
                    dcc_mode=bool(body.get("dcc_mode", False)),
                    dcc_character=body.get("dcc_character"),
                    sw5e_mode=bool(body.get("sw5e_mode", False)),
                    sw5e_character=body.get("sw5e_character"),
                    sw5e_ship=body.get("sw5e_ship"),
                    dm_mode=bool(body.get("dm_mode", False)),
                    dm_system=body.get("dm_system", "dnd5e"),
                    dnd5e_mode=bool(body.get("dnd5e_mode", False)),
                    dnd5e_character=body.get("dnd5e_character")
                )
                notice = context_budget.pop_notice()
                if notice["text"] and isinstance(res, dict):
                    res["context_notice"] = notice
                self._send_json(res)
                return

            if path == "/api/dnd5e/calculate":
                self._send_json({"ok": True, "character": dnd5e_engine.calculate_character(body)})
                return

            if path == "/api/dnd5e/save":
                ch = dnd5e_engine.save_character(body)
                self._send_json({"ok": True, "character": ch, "characters": dnd5e_engine.list_characters()})
                return

            if path == "/api/dnd5e/delete":
                ok = dnd5e_engine.delete_character(body.get("id", ""))
                self._send_json({"ok": ok, "characters": dnd5e_engine.list_characters()})
                return

            if path == "/api/dnd5e/export-pdf":
                res = dnd5e_engine.export_dnd5e_pdf(body.get("character") or body)
                self._send_json({"ok": True, **res, "characters": dnd5e_engine.list_characters()})
                return

            if path == "/api/rules/reindex":
                started = rules_rag.start_background_indexing(force=bool(body.get("force", False)), log_fn=log_agent)
                self._send_json({"ok": True, "started": started, "status": rules_rag.get_index_status()})
                return

            if path == "/api/ollama/pull":
                cfg = load_config()
                ok = llm_router.pull_ollama_model_bg(body.get("model", "qwen2.5:7b"), cfg.get("ollama_url", "http://127.0.0.1:11434"))
                self._send_json({"ok": ok})
                return

            if path == "/api/rules/upload":
                sys_key = body.get("system", "dnd5e")
                folder = rules_rag.SYSTEM_FOLDERS.get(sys_key)
                if not folder:
                    self._send_json({"ok": False, "error": "Invalid system"})
                    return
                folder.mkdir(parents=True, exist_ok=True)
                fname = os.path.basename(body.get("filename", "rulebook.pdf"))
                (folder / fname).write_bytes(base64.b64decode(body["data_b64"]))
                rules_rag.start_background_indexing(force=False, log_fn=log_agent)
                self._send_json({"ok": True, "filename": fname})
                return

            if path == "/api/tracker":
                self._send_json(party_tracker.apply_action(body))
                return

            if path == "/api/window/tracker":
                self._send_json(tracker_window(body.get("action", "open"), body.get("value", body.get("on_top", True))))
                return

            if path == "/api/campaign/party":
                sys_key = body.get("system", "dcc")
                act = body.get("action", "")
                if act == "add":
                    res = party_tracker.add_party_member(sys_key, body.get("character_id", ""))
                elif act == "remove":
                    res = party_tracker.remove_party_member(body.get("member_id", ""))
                elif act == "health":
                    cid = body.get("character_id", "")
                    if sys_key == "dcc":
                        cur = party_tracker._sheet_summary("dcc", cid) or {}
                        lost = (cur.get("health") or {}).get("damaged", 0)
                        new = int(body["value"]) if "value" in body else lost + int(body.get("delta", 0))
                        party_tracker.set_sheet_hb_lost("dcc", cid, new)
                    else:
                        cur = party_tracker._sheet_summary(sys_key, cid) or {}
                        hp = (cur.get("health") or {}).get("cur", 0)
                        new = int(body["value"]) if "value" in body else hp + int(body.get("delta", 0))
                        party_tracker.set_sheet_hp(sys_key, cid, new)
                    res = {"ok": True}
                else:
                    res = {"ok": False, "error": "Unknown party action."}
                res.update({
                    "party": party_tracker.list_party(sys_key),
                    "available": party_tracker.available_characters(sys_key),
                })
                self._send_json(res)
                return

            if path == "/api/campaign/hub":
                row = campaign_engine.upsert_hub(body)
                self._send_json({"ok": True, "hub": row, "tree": campaign_engine.get_campaign_tree(row.get("campaign_system", ""))})
                return

            if path == "/api/campaign/node":
                row = campaign_engine.upsert_node(body)
                self._send_json({"ok": True, "node": row, "tree": campaign_engine.get_campaign_tree(body.get("campaign_system", ""))})
                return

            if path == "/api/campaign/map-props":
                ok = campaign_engine.set_map_props(str(body.get("kind", "")), str(body.get("id", "")), body.get("props") or {})
                self._send_json({"ok": ok, "tree": campaign_engine.get_campaign_tree(body.get("campaign_system", ""))})
                return

            if path == "/api/campaign/beat":
                row = campaign_engine.upsert_beat(body)
                self._send_json({"ok": True, "beat": row, "tree": campaign_engine.get_campaign_tree(body.get("campaign_system", ""))})
                return

            if path == "/api/campaign/entity":
                row = campaign_engine.upsert_entity(body)
                self._send_json({"ok": True, "entity": row, "tree": campaign_engine.get_campaign_tree(body.get("campaign_system", ""))})
                return

            if path == "/api/campaign/entity/live":
                row = campaign_engine.update_entity_live(body.get("id", ""), body)
                self._send_json({"ok": bool(row), "entity": row, "tree": campaign_engine.get_campaign_tree(body.get("campaign_system", ""))})
                return

            if path == "/api/campaign/delete":
                ok = campaign_engine.delete_item(body.get("table", ""), body.get("id", ""))
                self._send_json({"ok": ok, "tree": campaign_engine.get_campaign_tree(body.get("campaign_system", ""))})
                return

            if path == "/api/campaign/import/preview":
                plan = campaign_import.build_plan(body.get("content", ""), body.get("campaign_system", "dcc"))
                self._send_json(plan)
                return

            if path == "/api/campaign/import/apply":
                content = body.get("content", "")
                res = campaign_import.apply_import(content, body.get("campaign_system", "dcc"), body.get("mode", "merge"))
                if res.get("ok"):
                    # Keep the file in the vault so Scan Vault can re-import it later.
                    fname = os.path.basename(body.get("filename") or "") or f"campaign_import_{datetime.now():%Y%m%d_%H%M%S}.md"
                    if not fname.lower().endswith(".md"):
                        fname += ".md"
                    try:
                        (campaign_engine.VAULT_SOURCE_DIR / fname).write_text(campaign_import.extract_import_block(content), encoding="utf-8")
                        res["saved_as"] = fname
                    except Exception:
                        pass
                    res.pop("plan", None)
                self._send_json(res)
                return

            if path == "/api/campaign/ingest":
                res = campaign_engine.ingest_markdown(
                    body.get("filename", "campaign_notes.md"),
                    body.get("content", ""),
                    call_local_llm,
                    system=body.get("campaign_system", "dcc"),
                )
                self._send_json(res)
                return

            if path == "/api/campaign/scan-vault":
                sys_key = body.get("campaign_system", "dcc")
                results = []
                for p in sorted(campaign_engine.VAULT_SOURCE_DIR.glob("*.md")):
                    txt = p.read_text(encoding="utf-8")
                    if campaign_import.looks_like_import_format(txt):
                        results.append(campaign_import.apply_import(txt, sys_key, "merge"))
                    else:
                        results.append(campaign_engine.ingest_markdown(p.name, txt, call_local_llm, system=sys_key))
                self._send_json({"ok": True, "processed": len(results), "tree": campaign_engine.get_campaign_tree(sys_key)})
                return

            if path == "/api/campaign/populate":
                res = campaign_engine.populate_node(
                    body.get("node_id", ""),
                    int(body.get("count", 2)),
                    body.get("category_mix", "1 Bopca Merchant + 1 Rival GMC"),
                    body.get("hint", ""),
                    call_local_llm,
                    beat_id=body.get("beat_id") or None,
                )
                self._send_json(res)
                return

            if path == "/api/campaign/runbook":
                res = campaign_engine.export_session_runbook(
                    body.get("title", "Session Runbook"),
                    body.get("node_ids", []),
                    body.get("beat_ids"),
                )
                self._send_json(res)
                return

            if path == "/api/campaign/loot":
                sys_key = body.get("campaign_system", "dcc")
                if sys_key == "dnd5e":
                    res = campaign_rulesets.roll_dnd5e_treasure(body.get("tier", "Tier 1 (CR 0-4)"), body.get("reason", ""))
                elif sys_key == "sw5e":
                    res = campaign_rulesets.roll_sw5e_loot(body.get("tier", "Standard"), body.get("reason", ""))
                else:
                    res = campaign_dcc.roll_loot_box(
                        int(body.get("floor_number", 1)),
                        body.get("tier", "Bronze"),
                        body.get("reason", ""),
                    )
                self._send_json({"ok": True, **res})
                return

            if path == "/api/campaign/clear":
                res = campaign_engine.clear_campaign_data(
                    body.get("campaign_system", "dcc"),
                    body.get("scope", "current"),
                    bool(body.get("clear_source_docs", False)),
                )
                self._send_json(res)
                return

            if path == "/api/floor/generate":
                mode = body.get("mode", "procedural")
                if mode == "hub" and body.get("hub_id"):
                    tree = campaign_engine.get_campaign_tree(body.get("campaign_system", ""))
                    hub = next((h for h in tree.get("hubs", []) if h["id"] == body["hub_id"]), None)
                    if not hub:
                        self._send_json({"ok": False, "error": "Selected Hub not found."}, code=400)
                        return
                    nodes = [n for n in tree.get("nodes", []) if n.get("hub_id") == hub["id"]]
                    node_id_set = {n["id"] for n in nodes}
                    beats = [b for b in tree.get("beats", []) if b.get("node_id") in node_id_set]
                    res = floor_generator.generate_from_hub(hub, nodes, beats, body)
                else:
                    res = floor_generator.generate_floor(body)
                self._send_json(res)
                return

            if path == "/api/floor/validate":
                inv = floor_generator.scaled_inventory(
                    int(body.get("bundle_multiplier", 1)),
                    body.get("inventory"),
                    include_expansion=bool(body.get("include_expansion", False)),
                )
                val = floor_generator.validate_layout(body.get("placements") or [], inv)
                self._send_json({"ok": True, "inventory": inv, "validation": val})
                return

            if path == "/api/floor/save":
                inv = floor_generator.scaled_inventory(
                    int(body.get("bundle_multiplier", 1)),
                    body.get("inventory"),
                    include_expansion=bool(body.get("include_expansion", False)),
                )
                placements = body.get("placements") or []
                val = floor_generator.validate_layout(placements, inv)
                name = body.get("name") or "Floor Layout"
                md = floor_generator.export_build_sheet_md(name, placements, val)
                saved = campaign_engine.save_floor_layout(
                    {
                        "id": body.get("id") or "",
                        "hub_id": body.get("hub_id") or "",
                        "campaign_system": body.get("campaign_system") or "dcc",
                        "name": name,
                        "seed": int(body.get("seed") or 0),
                        "inventory": inv,
                        "placements": placements,
                        "validation": val,
                    },
                    build_sheet_md=md,
                )
                self._send_json({"ok": True, **saved, "validation": val, "layouts": campaign_engine.list_floor_layouts(body.get("campaign_system") or "")})
                return

            if path == "/api/floor/delete":
                ok = campaign_engine.delete_floor_layout(body.get("id", ""))
                self._send_json({"ok": ok, "layouts": campaign_engine.list_floor_layouts(body.get("campaign_system") or "")})
                return

            if path == "/api/sw5e/calculate-char":
                self._send_json({"ok": True, "character": sw5e_engine.calculate_character(body)})
                return

            if path == "/api/sw5e/calculate-ship":
                self._send_json({"ok": True, "ship": sw5e_engine.calculate_ship(body)})
                return

            if path == "/api/sw5e/save-char":
                ch = sw5e_engine.save_character(body)
                self._send_json({"ok": True, "character": ch, "characters": sw5e_engine.list_characters()})
                return

            if path == "/api/sw5e/save-ship":
                sh = sw5e_engine.save_ship(body)
                self._send_json({"ok": True, "ship": sh, "ships": sw5e_engine.list_ships()})
                return

            if path == "/api/sw5e/delete-char":
                ok = sw5e_engine.delete_character(body.get("id", ""))
                self._send_json({"ok": ok, "characters": sw5e_engine.list_characters()})
                return

            if path == "/api/sw5e/delete-ship":
                ok = sw5e_engine.delete_ship(body.get("id", ""))
                self._send_json({"ok": ok, "ships": sw5e_engine.list_ships()})
                return

            if path == "/api/sw5e/export-pdf":
                res = sw5e_engine.export_sw5e_pdfs(
                    char_data=body.get("character"),
                    ship_data=body.get("ship"),
                )
                self._send_json({
                    "ok": True,
                    **res,
                    "characters": sw5e_engine.list_characters(),
                    "ships": sw5e_engine.list_ships(),
                })
                return

            if path == "/api/dcc/rules":
                saved = dcc_engine.save_rules_config(body)
                self._send_json({"ok": True, "rules": saved})
                return

            if path == "/api/dcc/calculate":
                calc = dcc_engine.calculate_character(body)
                self._send_json({"ok": True, "character": calc})
                return

            if path == "/api/dcc/save":
                saved = dcc_engine.save_character(body)
                self._send_json({"ok": True, "character": saved, "characters": dcc_engine.list_characters()})
                return

            if path == "/api/dcc/delete":
                ok = dcc_engine.delete_character(body.get("id", ""))
                self._send_json({"ok": ok, "characters": dcc_engine.list_characters()})
                return

            if path == "/api/dcc/export-pdf":
                res = dcc_engine.export_character_pdfs(
                    body.get("character") or body,
                    export_sheet=bool(body.get("export_sheet", True)),
                    export_journal=bool(body.get("export_journal", True)),
                )
                self._send_json({"ok": True, **res, "characters": dcc_engine.list_characters()})
                return

            if path == "/api/update/apply":
                cfg = load_config()
                mode = body.get("mode") or "release"
                if mode == "git":
                    self._send_json(updater.git_pull_update())
                else:
                    self._send_json(updater.apply_latest_release_update(cfg.get("github_token", "")))
                return

            if path == "/api/config":
                cfg = load_config()
                for k, v in body.items():
                    cfg[k] = v
                save_config(cfg)
                self._send_json({"ok": True, "config": cfg})
                return

            self.send_error(404)
        except Exception as e:
            log_agent(f"API Error on {path}: {e}")
            self._send_json({"ok": False, "error": str(e)}, code=200)

def main():
    port = SERVER_PORT
    rules_rag.start_background_indexing(force=False, log_fn=log_agent)
    server = ThreadingHTTPServer(("127.0.0.1", port), AIHubHandler)
    log_agent(f"Unified Local AI Hub running at http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main()
