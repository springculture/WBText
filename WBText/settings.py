"""把窗口偏好记在 %APPDATA%\\WBText\\settings.json 里。"""

from __future__ import annotations

import json
import os
from pathlib import Path

APP_DIR = Path(os.environ.get("APPDATA") or (Path.home() / ".config")) / "WBText"
SETTINGS_FILE = APP_DIR / "settings.json"

DEFAULTS = {
    "theme": "light",
    "font_family": "",
    "font_size": 11,
    "wrap": True,
    "line_numbers": True,
    "geometry": "1120x720+120+70",
    "maximized": False,
    "last_dir": "",
    "recent": [],
}

MAX_RECENT = 8


def load() -> dict:
    data = dict(DEFAULTS)
    data["recent"] = []
    try:
        raw = json.loads(SETTINGS_FILE.read_text("utf-8"))
    except Exception:
        return data
    if not isinstance(raw, dict):
        return data
    for key, default in DEFAULTS.items():
        if key not in raw:
            continue
        value = raw[key]
        if key == "recent":
            if isinstance(value, list):
                data[key] = [str(v) for v in value][:MAX_RECENT]
        elif isinstance(value, type(default)) and not (isinstance(value, bool) and not isinstance(default, bool)):
            data[key] = value
    if data["theme"] not in ("light", "dark"):
        data["theme"] = "light"
    if not (6 <= int(data["font_size"]) <= 40):
        data["font_size"] = DEFAULTS["font_size"]
    return data


def save(cfg: dict) -> None:
    try:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), "utf-8")
    except Exception:
        pass


def push_recent(cfg: dict, path: str) -> None:
    recent = [p for p in cfg.get("recent", []) if p.lower() != path.lower()]
    recent.insert(0, path)
    cfg["recent"] = recent[:MAX_RECENT]
