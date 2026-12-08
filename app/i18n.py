"""Interface language: Portuguese source strings translated through app/locales/<lang>.json.

Usage:  from i18n import tr      tr("Baixar")      tr("{count} arquivos", count=3)
The Portuguese text is the key, so untranslated strings simply show in Portuguese.
"""
from pathlib import Path
import ctypes
import json
import os

ROOT = Path(__file__).resolve().parents[1]
LOCALES = Path(__file__).with_name("locales")
LANGUAGES = {"pt": "Português", "en": "English", "es": "Español"}


def settings_path():
    local = ROOT / "fita_settings.json"
    if os.access(ROOT, os.W_OK):
        return local
    return Path(os.environ.get("APPDATA", str(Path.home()))) / "Fita" / "fita_settings.json"


def load_settings():
    try:
        return json.loads(settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_setting(key, value):
    data = load_settings()
    data[key] = value
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def system_language():
    try:
        primary = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
    except (AttributeError, OSError):
        return "en"
    return {0x16: "pt", 0x0A: "es"}.get(primary, "en")


def _load(language):
    if language == "pt":
        return {}
    try:
        return json.loads((LOCALES / f"{language}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


LANGUAGE = load_settings().get("language") or system_language()
if LANGUAGE not in LANGUAGES:
    LANGUAGE = "en"
TABLE = _load(LANGUAGE)


def tr(text, **fields):
    translated = TABLE.get(text) or text
    return translated.format(**fields) if fields else translated
