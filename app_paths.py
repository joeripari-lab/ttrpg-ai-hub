import os
import sys
from pathlib import Path

if getattr(sys, "frozen", False):
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", os.path.dirname(sys.executable)))
    _EXE_DIR = Path(sys.executable).resolve().parent
else:
    BUNDLE_DIR = Path(__file__).resolve().parent
    _EXE_DIR = BUNDLE_DIR

if os.environ.get("TTRPG_HUB_DATA_DIR"):
    DATA_DIR = Path(os.environ["TTRPG_HUB_DATA_DIR"]).expanduser().resolve()
elif not getattr(sys, "frozen", False) or (_EXE_DIR / "config.json").exists():
    DATA_DIR = _EXE_DIR
else:
    DATA_DIR = Path(os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))) / "TTRPG_AI_Hub"


def get_resource_path(rel_path: str) -> Path:
    p_data = DATA_DIR / rel_path
    if p_data.exists():
        return p_data
    p_bundle = BUNDLE_DIR / rel_path
    if p_bundle.exists():
        return p_bundle
    return p_data


def ensure_data_dirs() -> None:
    for rel in [
        "outputs/images",
        "outputs/dcc",
        "outputs/sw5e",
        "outputs/dnd5e",
        "Rules/DCC TTRPG",
        "Rules/DnD 5e",
        "Rules/SW5e",
        "campaign_vault/source_docs",
        "campaign_vault/floors",
        "campaign_vault/npcs",
        "campaign_vault/sessions",
        "dcc_assets/characters",
        "sw5e_assets/characters",
        "sw5e_assets/ships",
        "dnd5e_assets/characters",
    ]:
        (DATA_DIR / rel).mkdir(parents=True, exist_ok=True)


ensure_data_dirs()
