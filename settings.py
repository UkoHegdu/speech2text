"""
User settings that persist between runs, stored in ~/.speech2text/settings.json.

config.py holds the defaults; anything saved here overrides them at startup.
Currently persisted:
  stt_engine           — "whisper" | "parakeet" (changed from the tray menu)
  whisper_device       — "auto" | "cuda" | "cpu" (edit the file by hand)
  whisper_compute_type — "auto" | "float16" | "int8_float16" | "int8" (edit by hand)

Example ~/.speech2text/settings.json:
  {"stt_engine": "whisper", "whisper_device": "cuda", "whisper_compute_type": "float16"}
"""
import json
from pathlib import Path

import config

SETTINGS_PATH = Path.home() / ".speech2text" / "settings.json"

VALID_ENGINES = ("whisper", "parakeet")
VALID_DEVICES = ("auto", "cuda", "cpu")
VALID_COMPUTE_TYPES = ("auto", "float16", "int8_float16", "int8", "float32")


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

    for key, attr, valid in (
        ("whisper_device", "WHISPER_DEVICE", VALID_DEVICES),
        ("whisper_compute_type", "WHISPER_COMPUTE_TYPE", VALID_COMPUTE_TYPES),
    ):
        value = data.get(key)
        if value in valid:
            setattr(config, attr, value)
        elif value is not None:
            print(f"[Settings] Ignoring unknown {key} '{value}' (expected one of {valid}).")


def set_engine(engine: str) -> None:
    """Set the active engine on config and persist it."""
    if engine not in VALID_ENGINES:
        raise ValueError(f"Unknown engine '{engine}'")
    config.STT_ENGINE = engine
    data = _read()
    data["stt_engine"] = engine
    _write(data)
