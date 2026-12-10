"""
User settings that persist between runs, stored in ~/.speech2text/settings.json.

config.py holds the defaults; anything saved here overrides them at startup.
Currently persisted:
  stt_engine — "whisper" | "parakeet" (changed from the tray menu)
"""
import json
from pathlib import Path

import config

SETTINGS_PATH = Path.home() / ".speech2text" / "settings.json"

VALID_ENGINES = ("whisper", "parakeet")


def _read() -> dict:
    if not SETTINGS_PATH.exists():
        return {}
    try:
        return json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[Settings] Could not read {SETTINGS_PATH} ({exc}). Using defaults.")
        return {}


def _write(data: dict) -> None:
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


def load() -> None:
    """Apply saved settings onto config. Call once at startup."""
    data = _read()
    engine = data.get("stt_engine")
    if engine in VALID_ENGINES:
        config.STT_ENGINE = engine
    elif engine is not None:
        print(f"[Settings] Ignoring unknown stt_engine '{engine}'.")


def set_engine(engine: str) -> None:
    """Set the active engine on config and persist it."""
    if engine not in VALID_ENGINES:
        raise ValueError(f"Unknown engine '{engine}'")
    config.STT_ENGINE = engine
    data = _read()
    data["stt_engine"] = engine
    _write(data)
