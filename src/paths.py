"""
BIU Smart Bot — Path Resolution
================================
Centralised path helper that works in both development mode
(running from source) and frozen mode (PyInstaller .exe).
"""

import os
import sys
import shutil


def _get_project_root() -> str:
    """Return the project root directory, handling both dev and frozen modes."""
    if getattr(sys, "frozen", False):
        # Running as PyInstaller .exe — the exe lives inside dist/BIU-Smart-Bot/
        # Config/data should be next to the exe folder
        return os.path.dirname(sys.executable)
    else:
        # Running from source — src/ is one level below the project root
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


PROJECT_ROOT = _get_project_root()
CONFIG_DIR   = os.path.join(PROJECT_ROOT, "config")
DATA_DIR     = os.path.join(PROJECT_ROOT, "data")
ENV_FILE     = os.path.join(CONFIG_DIR, ".env")
TOKEN_PATH   = os.path.join(CONFIG_DIR, "token.json")
CREDS_PATH   = os.path.join(CONFIG_DIR, "credentials.json")
TASKS_FILE   = os.path.join(DATA_DIR, "lemida_tasks.json")
PROFILE_DIR  = os.path.join(PROJECT_ROOT, "lemida_profile")


def ensure_dirs():
    """Create config/ and data/ directories if they don't exist (first run)."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    os.makedirs(DATA_DIR, exist_ok=True)

    # Create a default .env if missing
    if not os.path.exists(ENV_FILE):
        with open(ENV_FILE, "w", encoding="utf-8") as f:
            f.write("# BIU Smart Bot — Configuration\n")
            f.write("GEMINI_API_KEY=\n")
            f.write("MOODLE_TOKEN=\n")
