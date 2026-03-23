"""
BIU Smart Bot — Auto-Updater
=============================
Checks the GitHub repo for new releases and applies updates automatically.
Uses the GitHub API (no auth needed for public repos).
"""

import os
import io
import zipfile
import shutil
import requests
import threading
from version import __version__, REPO_OWNER, REPO_NAME

_API = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}"
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Files/dirs that should NEVER be overwritten during update
_PROTECTED = {
    "config",          # user secrets
    "data",            # user task data
    "lemida_profile",  # browser session
    ".env",
    ".venv",
    "venv",
}


def check_for_updates() -> dict:
    """
    Check GitHub for a newer version.
    Returns {"available": bool, "latest": str, "current": str, "url": str}
    """
    try:
        # Try releases first
        resp = requests.get(f"{_API}/releases/latest", timeout=8)
        if resp.status_code == 200:
            data = resp.json()
            latest = data.get("tag_name", "").lstrip("v")
            dl_url = data.get("zipball_url", "")
            if latest and latest != __version__:
                return {"available": True, "latest": latest, "current": __version__, "url": dl_url,
                        "notes": data.get("body", ""), "method": "release"}

        # Fallback: compare latest commit SHA
        resp = requests.get(f"{_API}/commits/main", timeout=8)
        if resp.status_code != 200:
            resp = requests.get(f"{_API}/commits/master", timeout=8)
        if resp.status_code == 200:
            data = resp.json()
            remote_sha = data.get("sha", "")[:7]
            local_sha = _get_local_sha()
            if local_sha and remote_sha and remote_sha != local_sha:
                return {"available": True, "latest": f"commit {remote_sha}",
                        "current": f"commit {local_sha}", "url": f"{_API}/zipball",
                        "notes": data.get("commit", {}).get("message", ""), "method": "commit"}

        return {"available": False, "latest": __version__, "current": __version__, "url": ""}
    except Exception as e:
        return {"available": False, "latest": __version__, "current": __version__,
                "url": "", "error": str(e)}


def _get_local_sha() -> str:
    """Read the local git HEAD SHA (first 7 chars)."""
    head_file = os.path.join(_PROJECT_ROOT, ".git", "HEAD")
    try:
        with open(head_file, "r") as f:
            content = f.read().strip()
        if content.startswith("ref:"):
            ref_path = os.path.join(_PROJECT_ROOT, ".git", content.split("ref: ")[1].strip())
            with open(ref_path, "r") as f:
                return f.read().strip()[:7]
        return content[:7]
    except Exception:
        return ""


def apply_update(zip_url: str, progress_cb=None) -> dict:
    """
    Download and apply an update from GitHub.
    Protected files (config, data, etc.) are NEVER overwritten.
    Returns {"success": bool, "error": str or None}
    """
    try:
        if progress_cb:
            progress_cb("Downloading update…")

        resp = requests.get(zip_url, timeout=30, stream=True)
        if resp.status_code != 200:
            return {"success": False, "error": f"Download failed (HTTP {resp.status_code})"}

        if progress_cb:
            progress_cb("Extracting…")

        zip_data = io.BytesIO(resp.content)
        with zipfile.ZipFile(zip_data) as zf:
            # GitHub zips have a top-level dir like "User-Repo-SHA/"
            top_dirs = set()
            for name in zf.namelist():
                parts = name.split("/")
                if len(parts) > 1:
                    top_dirs.add(parts[0])

            prefix = list(top_dirs)[0] + "/" if len(top_dirs) == 1 else ""

            if progress_cb:
                progress_cb("Applying update…")

            for member in zf.namelist():
                # Strip the GitHub top-level directory
                rel = member[len(prefix):] if prefix and member.startswith(prefix) else member
                if not rel or rel.endswith("/"):
                    continue

                # Skip protected files/dirs
                top_part = rel.split("/")[0]
                if top_part in _PROTECTED:
                    continue

                dest = os.path.join(_PROJECT_ROOT, rel)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with zf.open(member) as src, open(dest, "wb") as dst:
                    dst.write(src.read())

        if progress_cb:
            progress_cb("Update complete! Restart to apply.")

        return {"success": True, "error": None}
    except Exception as e:
        return {"success": False, "error": str(e)}
