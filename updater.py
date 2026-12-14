"""
In-app updater for TTRPG AI Hub.
- Installed (frozen) mode: checks GitHub Releases for a newer TTRPG_AI_Hub_Setup.exe,
  downloads it to %TEMP%, launches silent Inno Setup upgrade, and exits cleanly.
- Source (dev) mode: also supports checking/pulling the current git branch.
"""
import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

APP_VERSION = "1.3.0"
GITHUB_REPO = "joeripari-lab/ttrpg-ai-hub"
INSTALLER_ASSET_PREFIX = "TTRPG_AI_Hub_Setup"
# Installer downloads must start on one of these hosts (GitHub then redirects to its asset CDN).
ALLOWED_DOWNLOAD_HOSTS = {"github.com", "api.github.com"}

# Live progress of an in-app update, polled by the UI while the installer downloads.
_progress_lock = threading.Lock()
UPDATE_PROGRESS: dict = {"stage": "idle", "done": 0, "total": 0, "message": ""}


def _set_progress(**kw) -> None:
    with _progress_lock:
        UPDATE_PROGRESS.update(kw)


def get_update_progress() -> dict:
    with _progress_lock:
        return dict(UPDATE_PROGRESS)


def _installer_env() -> dict:
    """
    Environment for the installer (and the app it relaunches) without this frozen app's
    PyInstaller variables, so the new copy starts as a fresh top-level process.
    """
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("_PYI_", "_MEI"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def launch_installer(installer: Path, log_path: Path) -> subprocess.Popen:
    """
    Start the Inno Setup installer directly (no cmd.exe: quoting a `start "" "..."` line through
    subprocess turned the quotes into \\" and the installer never ran), detached from this process.
    """
    args = [
        str(installer),
        "/SILENT", "/SP-", "/SUPPRESSMSGBOXES", "/NORESTART",
        "/CLOSEAPPLICATIONS",
        f"/LOG={log_path}",
    ]
    flags = (getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
             | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
             | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0x01000000))
    try:
        return subprocess.Popen(args, creationflags=flags, close_fds=True, env=_installer_env(),
                                cwd=str(installer.parent))
    except OSError:
        # Some launchers run us in a job that forbids breakaway; start without it.
        flags &= ~getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0x01000000)
        return subprocess.Popen(args, creationflags=flags, close_fds=True, env=_installer_env(),
                                cwd=str(installer.parent))


def _parse_version(ver: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", ver or "")
    return tuple(int(n) for n in nums) if nums else (0,)


def _github_headers(accept: str = "application/vnd.github+json") -> dict[str, str]:
    return {
        "Accept": accept,
        "User-Agent": f"TTRPG-AI-Hub/{APP_VERSION}",
    }


def _github_request(url: str, token: str = "", accept: str = "application/vnd.github+json") -> urllib.request.Request:
    req = urllib.request.Request(url, headers=_github_headers(accept=accept))
    if token.strip():
        # Unredirected: never forward the GitHub token to the asset CDN after a redirect.
        req.add_unredirected_header("Authorization", f"Bearer {token.strip()}")
    return req


def check_for_updates(github_token: str = "") -> dict:
    is_frozen = getattr(sys, "frozen", False)
    repo_root = Path(__file__).resolve().parent
    has_git = (not is_frozen) and (repo_root / ".git").exists()

    result = {
        "ok": True,
        "current_version": APP_VERSION,
        "repo": GITHUB_REPO,
        "is_frozen": is_frozen,
        "has_git": has_git,
        "update_available": False,
        "latest_version": APP_VERSION,
        "release_name": "",
        "release_notes": "",
        "download_url": "",
        "asset_name": "",
        "asset_sha256": "",
        "html_url": f"https://github.com/{GITHUB_REPO}/releases",
        "error": "",
    }

    api_url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
    req = _github_request(api_url, github_token)
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            result["error"] = (
                "No GitHub Release found yet (or repository is private — add a GitHub Token below if private)."
            )
        elif e.code in (401, 403):
            result["error"] = f"GitHub API auth/rate-limit error (HTTP {e.code}). Check your GitHub Token."
        else:
            result["error"] = f"GitHub API error (HTTP {e.code})."
        return result
    except Exception as e:
        result["error"] = f"Could not reach GitHub: {e}"
        return result

    tag = (data.get("tag_name") or "").strip()
    latest = tag.lstrip("vV") or APP_VERSION
    result["latest_version"] = latest
    result["release_name"] = data.get("name") or tag
    result["release_notes"] = (data.get("body") or "").strip()
    result["html_url"] = data.get("html_url") or result["html_url"]

    assets = data.get("assets") or []
    chosen = None
    for a in assets:
        name = a.get("name") or ""
        if name.lower().endswith(".exe") and INSTALLER_ASSET_PREFIX.lower() in name.lower():
            chosen = a
            break
    if not chosen:
        for a in assets:
            if (a.get("name") or "").lower().endswith(".exe"):
                chosen = a
                break

    if chosen:
        result["asset_name"] = chosen.get("name") or "TTRPG_AI_Hub_Setup.exe"
        # Use API asset URL when token is provided (required for private repos), else browser_download_url
        result["download_url"] = (
            chosen.get("url") if github_token.strip() else chosen.get("browser_download_url")
        ) or chosen.get("browser_download_url") or ""
        digest = (chosen.get("digest") or "").strip().lower()
        if digest.startswith("sha256:"):
            result["asset_sha256"] = digest.split(":", 1)[1]

    if _parse_version(latest) > _parse_version(APP_VERSION):
        result["update_available"] = True

    return result


def apply_latest_release_update(github_token: str = "") -> dict:
    """Look up the latest release ourselves and install it. Never trusts a URL from the UI."""
    info = check_for_updates(github_token)
    if info.get("error"):
        return {"ok": False, "error": info["error"]}
    if not info.get("update_available"):
        return {"ok": False, "error": f"Already up to date (v{APP_VERSION})."}
    return download_and_apply_update(
        info.get("download_url", ""),
        info.get("asset_name") or "TTRPG_AI_Hub_Setup.exe",
        github_token,
        info.get("asset_sha256", ""),
    )


def download_and_apply_update(
    download_url: str,
    asset_name: str = "TTRPG_AI_Hub_Setup.exe",
    github_token: str = "",
    expected_sha256: str = "",
) -> dict:
    if not download_url:
        return {"ok": False, "error": "No installer download URL found in the latest release."}

    parsed = urllib.parse.urlparse(download_url)
    if parsed.scheme != "https" or (parsed.hostname or "").lower() not in ALLOWED_DOWNLOAD_HOSTS:
        return {"ok": False, "error": "Refusing to download an update from a non-GitHub URL."}
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256 or ""):
        return {
            "ok": False,
            "error": "The release asset has no SHA-256 digest from GitHub, so it can't be verified. "
                     "Download the installer manually from the Releases page.",
        }

    safe_name = os.path.basename(asset_name) or "TTRPG_AI_Hub_Setup.exe"
    if not safe_name.lower().endswith(".exe"):
        safe_name += ".exe"

    upd_dir = Path(tempfile.gettempdir()) / "TTRPG_AI_Hub_Update"
    upd_dir.mkdir(parents=True, exist_ok=True)
    dest = upd_dir / safe_name

    accept = "application/octet-stream" if "api.github.com" in download_url else "*/*"
    req = _github_request(download_url, github_token, accept=accept)
    hasher = hashlib.sha256()
    _set_progress(stage="downloading", done=0, total=0, message=f"Downloading {safe_name}...")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp, open(dest, "wb") as f:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            _set_progress(total=total)
            while True:
                chunk = resp.read(1024 * 256)
                if not chunk:
                    break
                hasher.update(chunk)
                f.write(chunk)
                done += len(chunk)
                _set_progress(done=done)
    except Exception as e:
        _set_progress(stage="error", message=f"Failed to download update: {e}")
        return {"ok": False, "error": f"Failed to download update: {e}"}

    _set_progress(stage="verifying", message="Verifying the download...")
    if not hmac.compare_digest(hasher.hexdigest(), expected_sha256):
        dest.unlink(missing_ok=True)
        _set_progress(stage="error", message="SHA-256 verification failed.")
        return {"ok": False, "error": "Downloaded installer failed SHA-256 verification and was deleted."}

    if not dest.exists() or dest.stat().st_size < 100_000:
        _set_progress(stage="error", message="Downloaded installer is incomplete.")
        return {"ok": False, "error": "Downloaded installer file is invalid or incomplete."}

    log_path = upd_dir / "install.log"
    try:
        launch_installer(dest, log_path)
    except Exception as e:
        _set_progress(stage="error", message=f"Could not start the installer: {e}")
        return {
            "ok": False,
            "error": f"Downloaded the update but could not start the installer ({e}). "
                     f"Run it yourself: {dest}",
            "installer_path": str(dest),
        }

    # Exit so the installer can replace our files; it reopens the app when it finishes.
    _set_progress(stage="installing", message="Installing... the app will close and reopen in a moment.")
    threading.Timer(1.5, lambda: os._exit(0)).start()
    return {
        "ok": True,
        "restarting": True,
        "installer_path": str(dest),
        "log_path": str(log_path),
        "message": f"Downloaded and verified {safe_name}. Installing now: the app will close and reopen in a moment.",
    }


def git_pull_update() -> dict:
    repo_root = Path(__file__).resolve().parent
    if not (repo_root / ".git").exists():
        return {"ok": False, "error": "Not a git source checkout."}
    try:
        proc = subprocess.run(
            ["git", "pull", "--ff-only"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=30,
        )
        out = (proc.stdout + "\n" + proc.stderr).strip()
        if proc.returncode != 0:
            return {"ok": False, "error": out or "git pull failed"}
        return {"ok": True, "output": out, "updated": "Already up to date." not in out}
    except Exception as e:
        return {"ok": False, "error": str(e)}
