from __future__ import annotations

import os
from pathlib import Path

MIN_PASSWORD_LENGTH = 12
DEADLINE_HOURS = 48
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif"}
# Největší přijímaný požadavek: jeden snímek a rezerva na obálku formuláře.
MAX_REQUEST_BYTES = MAX_ATTACHMENT_BYTES + 1024 * 1024
# Po tolika neúspěšných pokusech ze stejné adresy na stejné jméno se přihlášení na čas zastaví.
LOGIN_MAX_FAILURES = 10
LOGIN_WINDOW_SECONDS = 300
SESSION_COOKIE_NAME = "rm_session"

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"


def get_data_dir() -> Path:
    return Path(os.environ.get("RM_DATA_DIR", str(BASE_DIR / "data")))


def get_db_path() -> Path:
    explicit = os.environ.get("RM_DB_PATH")
    if explicit:
        return Path(explicit)
    return get_data_dir() / "rm.db"


def get_upload_dir() -> Path:
    explicit = os.environ.get("RM_UPLOAD_DIR")
    if explicit:
        return Path(explicit)
    return get_data_dir() / "uploads"


def get_admin_username() -> str:
    return os.environ.get("RM_ADMIN_USERNAME", "admin").strip() or "admin"


def get_admin_password() -> str:
    """Počáteční heslo administrátora. Nemá výchozí hodnotu, prázdná instalace bez něj nenastartuje."""
    return os.environ.get("RM_ADMIN_PASSWORD", "")


def get_admin_name() -> str:
    return os.environ.get("RM_ADMIN_NAME", "Administrátor RM").strip() or "Administrátor RM"


def get_session_hours() -> int:
    try:
        return max(1, int(os.environ.get("RM_SESSION_HOURS", "12")))
    except ValueError:
        return 12


def get_cookie_secure() -> bool:
    return os.environ.get("RM_COOKIE_SECURE", "false").strip().lower() in ("1", "true", "yes", "on")


def get_api_docs() -> bool:
    """Popis API (/docs, /openapi.json) je vypnutý, dokud ho provozovatel výslovně nezapne."""
    return os.environ.get("RM_API_DOCS", "false").strip().lower() in ("1", "true", "yes", "on")


def get_seed_demo() -> bool:
    return os.environ.get("RM_SEED_DEMO", "false").strip().lower() in ("1", "true", "yes", "on")
