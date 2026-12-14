# 🎲 TTRPG AI Hub

A standalone Windows desktop app (`pywebview` + a local Python server) that works as a **DM assistant** for three tabletop RPGs:

- **💣 Dungeon Crawler Carl TTRPG** (shortened to **DCC** throughout the app)
- **🚀 Star Wars 5e (SW5e)**
- **🐉 D&D 5e**

It runs on **Local**, **Cloud**, or **Hybrid** AI.

---

## ✨ What it does

- **💬 DM Assistant chat**
  - **Rules questions with citations:** turn on *DM Companion Mode* and answers are grounded in your own rulebook PDFs, with book and page citations (local SQLite FTS5 index, `rules_rag.py`).
  - **Session 0 character building:** `/dcc`, `/sw5e`, and `/dnd5e` modes walk a player through character creation and fill in the matching sheet as you go.
  - Campaign context from the Campaign Organizer is pulled into DM answers automatically.
- **📄 Character sheets with fillable PDF export**
  - **DCC:** Session 0 Character Sheet + 8-page Character Journal (`dcc_engine.py`). Upload a character portrait and it's placed on journal page 3 and sheet page 1.
  - **SW5e:** Character Sheet + Starship Sheet (`sw5e_engine.py`).
  - **D&D 5e:** 3-page Character Sheet with spellcasting (`dnd5e_engine.py`), with optional portrait.
- **🗺️ Campaign Organizer**
  - Tracks Hubs (floors), Nodes, Beats, and the NPCs/monsters/loot bound to them in SQLite (`campaign_ops.db`), with Markdown notes written to `campaign_vault/`.
  - **📥 Import Campaign:** copy the built-in LLM prompt into ChatGPT, Claude or Gemini with your notes. It converts them to the app's import format, lists what's missing, and offers to help fill the gaps. Paste the reply back to preview it (counts, problems, missing items) and import it, updating or replacing matching floors. The format is read directly, with no AI and no context limits (`campaign_import.py`).
  - Items still missing required info show a ⚠️ **needs info** badge (ℹ️ for recommended extras).
  - Export a Session Runbook.
- **🧙 Setup Wizard** with three compute modes:
  - **🏠 Local:** fully offline via Ollama (e.g. `qwen2.5:7b`) or LM Studio.
  - **☁️ Cloud:** Google Gemini, OpenAI, or Anthropic Claude. No GPU needed.
  - **⚡ Hybrid:** cloud first with local fallback, or the reverse.
- **🔄 In-app updater** that installs new GitHub Releases in place (verified against GitHub's SHA-256 digest) without touching your characters, rules, or settings.

---

## 📚 Rulebooks & copyright

No copyrighted rulebook PDFs are included in this repository or the installer.
To unlock rulebook-cited answers for a system, add your own PDFs through the **Setup Wizard**, or place them in your data folder under:

- `Rules/DCC TTRPG/`
- `Rules/DnD 5e/`
- `Rules/SW5e/`

---

## 🚀 Getting started

### Option 1: Windows installer (recommended)
1. Download `TTRPG_AI_Hub_Setup.exe` from the [GitHub Releases](https://github.com/joeripari-lab/ttrpg-ai-hub/releases) page.
2. Run the installer. It installs to `%LOCALAPPDATA%\Programs\TTRPG_AI_Hub` and creates Start Menu / Desktop shortcuts.
3. Launch **TTRPG AI Hub** and complete the Setup Wizard.
   - Your data (characters, portraits, rulebook index, campaign vault, exported PDFs) is stored in `%LOCALAPPDATA%\TTRPG_AI_Hub`, or in `TTRPG_HUB_DATA_DIR` if that's set.

### Option 2: Run from source (development)
1. Create and activate a Python virtual environment (`venv`) and install the dependencies (`pywebview`, `pymupdf`, etc.).
2. *(Optional)* Copy `config.example.json` to `config.json`. Never commit `config.json`; it's in `.gitignore`.
3. Launch the desktop window:
   ```powershell
   .\venv\Scripts\python.exe desktop_launcher.py
   ```

---

## 🛠️ Building & publishing a release

1. Bump `APP_VERSION` in `updater.py` and `AppVersion` in `installer.iss`.
2. Build the PyInstaller bundle (`--onedir --windowed`), then compile `installer.iss` with Inno Setup 6 (`ISCC.exe`):
   ```powershell
   .\venv\Scripts\python.exe build_installer.py
   & "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" installer.iss
   ```
3. Commit and tag the release (`vX.Y.Z`) on `main`, then attach `dist\TTRPG_AI_Hub_Setup.exe` to the GitHub Release under that exact name, so installed copies can update in-app from **Models & Settings → App Updates**.

---

## 📁 Project structure

| File / Folder | Purpose |
| :--- | :--- |
| `desktop_launcher.py` | Starts `hub_server` in a background thread and opens the native `pywebview` window |
| `hub_server.py` | Local HTTP API (session-token protected) and the single-page web UI |
| `app_paths.py` | Bundled-files vs. user-data-folder resolution (`DATA_DIR`) |
| `llm_router.py` | Ollama status/model pulls and the OpenAI / Anthropic chat clients |
| `rules_rag.py` | Rulebook PDF indexer and SQLite FTS5 retrieval for the DM Companion |
| `updater.py` | In-app GitHub Releases updater (SHA-256 verified) + silent Inno Setup upgrade |
| `dcc_engine.py`, `sw5e_engine.py`, `dnd5e_engine.py` | Rules calculations and fillable PDF exporters |
| `campaign_engine.py`, `campaign_dcc.py`, `campaign_rulesets.py` | Campaign Organizer, beat-entity bindings, AI Markdown import, and vault notes |
| `campaign_import.py` | Campaign import format: parser, gap check, preview/apply, and the copy-paste LLM prompt |
| `dcc_assets/`, `sw5e_assets/`, `dnd5e_assets/` | Fillable PDF templates, field maps, and system guides |
| `build_installer.py`, `installer.iss` | PyInstaller and Inno Setup 6 build scripts |
