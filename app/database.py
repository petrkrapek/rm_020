from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from app.config import (
    MIN_PASSWORD_LENGTH,
    get_admin_name,
    get_admin_password,
    get_admin_username,
    get_data_dir,
    get_db_path,
    get_upload_dir,
)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    is_admin INTEGER NOT NULL DEFAULT 0 CHECK (is_admin IN (0, 1)),
    is_tester INTEGER NOT NULL DEFAULT 0 CHECK (is_tester IN (0, 1)),
    is_supervisor INTEGER NOT NULL DEFAULT 0 CHECK (is_supervisor IN (0, 1)),
    can_edit_confirmed_results INTEGER NOT NULL DEFAULT 0 CHECK (can_edit_confirmed_results IN (0, 1)),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    must_change_password INTEGER NOT NULL DEFAULT 0 CHECK (must_change_password IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_expires_at ON sessions(expires_at);

CREATE TABLE IF NOT EXISTS test_groups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    lead_tester_id INTEGER,
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_archived INTEGER NOT NULL DEFAULT 0 CHECK (is_archived IN (0, 1)),
    archived_at TEXT,
    created_by INTEGER,
    created_at TEXT NOT NULL,
    FOREIGN KEY (lead_tester_id) REFERENCES users(id) ON DELETE SET NULL,
    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS group_deputies (
    group_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    PRIMARY KEY (group_id, user_id),
    FOREIGN KEY (group_id) REFERENCES test_groups(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS test_scenarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    steps TEXT NOT NULL DEFAULT '',
    expected_result TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_archived INTEGER NOT NULL DEFAULT 0 CHECK (is_archived IN (0, 1)),
    archived_at TEXT,
    created_by INTEGER,
    created_at TEXT NOT NULL,
    FOREIGN KEY (group_id) REFERENCES test_groups(id) ON DELETE RESTRICT,
    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_scenarios_group_id ON test_scenarios(group_id);

CREATE TABLE IF NOT EXISTS versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    version_number TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL CHECK (kind IN ('main', 'incremental')),
    parent_version_id INTEGER,
    note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'deployed', 'rejected', 'withdrawn')),
    created_by INTEGER,
    created_at TEXT NOT NULL,
    due_at TEXT NOT NULL,
    approved_by TEXT,
    approved_at TEXT,
    status_changed_by INTEGER,
    status_changed_at TEXT,
    locked_at TEXT,
    FOREIGN KEY (parent_version_id) REFERENCES versions(id) ON DELETE RESTRICT,
    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL,
    FOREIGN KEY (status_changed_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_versions_parent ON versions(parent_version_id);
CREATE INDEX IF NOT EXISTS idx_versions_kind_status ON versions(kind, status);

CREATE TABLE IF NOT EXISTS version_group_settings (
    version_id INTEGER NOT NULL,
    group_id INTEGER NOT NULL,
    double_check_enabled INTEGER NOT NULL DEFAULT 0 CHECK (double_check_enabled IN (0, 1)),
    slot1_delegate_user_id INTEGER,
    slot2_delegate_user_id INTEGER,
    PRIMARY KEY (version_id, group_id),
    FOREIGN KEY (version_id) REFERENCES versions(id) ON DELETE CASCADE,
    FOREIGN KEY (group_id) REFERENCES test_groups(id) ON DELETE CASCADE,
    FOREIGN KEY (slot1_delegate_user_id) REFERENCES users(id) ON DELETE SET NULL,
    FOREIGN KEY (slot2_delegate_user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS version_scenarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    version_id INTEGER NOT NULL,
    scenario_id INTEGER NOT NULL,
    double_check_enabled INTEGER NOT NULL DEFAULT 0 CHECK (double_check_enabled IN (0, 1)),
    slot1_delegate_user_id INTEGER,
    slot2_delegate_user_id INTEGER,
    admin_blocker_override INTEGER CHECK (admin_blocker_override IN (0, 1) OR admin_blocker_override IS NULL),
    resolved_result TEXT CHECK (resolved_result IN ('passed', 'failed', 'not_testable') OR resolved_result IS NULL),
    resolved_hd_link TEXT,
    resolved_is_blocker INTEGER NOT NULL DEFAULT 0 CHECK (resolved_is_blocker IN (0, 1)),
    resolved_note TEXT,
    resolved_by_user_id INTEGER,
    resolved_at TEXT,
    added_at TEXT NOT NULL,
    UNIQUE (version_id, scenario_id),
    FOREIGN KEY (version_id) REFERENCES versions(id) ON DELETE CASCADE,
    FOREIGN KEY (scenario_id) REFERENCES test_scenarios(id) ON DELETE RESTRICT,
    FOREIGN KEY (slot1_delegate_user_id) REFERENCES users(id) ON DELETE SET NULL,
    FOREIGN KEY (slot2_delegate_user_id) REFERENCES users(id) ON DELETE SET NULL,
    FOREIGN KEY (resolved_by_user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_vs_version_id ON version_scenarios(version_id);
CREATE INDEX IF NOT EXISTS idx_vs_scenario_id ON version_scenarios(scenario_id);

CREATE TABLE IF NOT EXISTS test_executions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    version_scenario_id INTEGER NOT NULL,
    slot INTEGER NOT NULL CHECK (slot IN (1, 2)),
    executed_by_user_id INTEGER NOT NULL,
    executed_role TEXT NOT NULL CHECK (executed_role IN ('lead', 'deputy', 'delegate_lead', 'delegate_deputy')),
    result TEXT NOT NULL CHECK (result IN ('passed', 'failed', 'not_testable')),
    note TEXT NOT NULL DEFAULT '',
    hd_link TEXT,
    is_blocker INTEGER NOT NULL DEFAULT 0 CHECK (is_blocker IN (0, 1)),
    executed_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (version_scenario_id, slot),
    FOREIGN KEY (version_scenario_id) REFERENCES version_scenarios(id) ON DELETE CASCADE,
    FOREIGN KEY (executed_by_user_id) REFERENCES users(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_exec_vs_id ON test_executions(version_scenario_id);

CREATE TABLE IF NOT EXISTS test_attachments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    execution_id INTEGER NOT NULL,
    original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL UNIQUE,
    content_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    uploaded_by_user_id INTEGER NOT NULL,
    uploaded_at TEXT NOT NULL,
    FOREIGN KEY (execution_id) REFERENCES test_executions(id) ON DELETE CASCADE,
    FOREIGN KEY (uploaded_by_user_id) REFERENCES users(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_attach_exec_id ON test_attachments(execution_id);

CREATE TABLE IF NOT EXISTS execution_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    version_scenario_id INTEGER NOT NULL,
    execution_id INTEGER,
    change_type TEXT NOT NULL CHECK (change_type IN ('result_edit', 'blocker_reclassify', 'conflict_resolution')),
    changed_by_user_id INTEGER NOT NULL,
    changed_at TEXT NOT NULL,
    old_result TEXT,
    old_note TEXT,
    old_hd_link TEXT,
    old_is_blocker INTEGER,
    new_result TEXT,
    new_note TEXT,
    new_hd_link TEXT,
    new_is_blocker INTEGER,
    reason TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (version_scenario_id) REFERENCES version_scenarios(id) ON DELETE CASCADE,
    FOREIGN KEY (execution_id) REFERENCES test_executions(id) ON DELETE SET NULL,
    FOREIGN KEY (changed_by_user_id) REFERENCES users(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_hist_vs_id ON execution_history(version_scenario_id);
"""


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    target = Path(db_path) if db_path is not None else get_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=10.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


@contextmanager
def db_session(db_path: Path | None = None, write: bool = False) -> Iterator[sqlite3.Connection]:
    """Otevře spojení na jeden požadavek.

    S ``write=True`` si transakce zamkne zápis hned na začátku (BEGIN IMMEDIATE). Kontrola stavu
    a následný zápis tak proběhnou jako jeden krok a dva souběžné požadavky se nemohou předběhnout.
    """
    conn = get_connection(db_path)
    try:
        if write:
            conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# Převody databáze. Základní schéma (SCHEMA_SQL) odpovídá verzi 0 a jde spustit opakovaně.
# Každou další změnu struktury přidejte na konec jako novou položku s číslem o jedna vyšším;
# při startu se provedou jen ty, které daná databáze ještě nemá (PRAGMA user_version).
MIGRATIONS: list[tuple[int, str]] = [
    (
        1,
        """
        CREATE TABLE IF NOT EXISTS login_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL COLLATE NOCASE,
            client_ip TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_login_attempts_lookup
            ON login_attempts(username, client_ip, created_at);
        """,
    ),
]


def get_schema_version(conn: sqlite3.Connection) -> int:
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def run_migrations(conn: sqlite3.Connection) -> list[int]:
    """Provede chybějící převody v pořadí a vrátí čísla těch, které právě proběhly."""
    applied: list[int] = []
    current = get_schema_version(conn)
    for version, sql in sorted(MIGRATIONS):
        if version <= current:
            continue
        conn.commit()
        conn.executescript(f"BEGIN IMMEDIATE;\n{sql}\nPRAGMA user_version = {int(version)};\nCOMMIT;")
        applied.append(version)
    return applied


def init_db(db_path: Path | None = None) -> None:
    from app.security import hash_password

    get_data_dir().mkdir(parents=True, exist_ok=True)
    get_upload_dir().mkdir(parents=True, exist_ok=True)

    with db_session(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        run_migrations(conn)
        user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if user_count == 0:
            admin_password = get_admin_password()
            if len(admin_password) < MIN_PASSWORD_LENGTH:
                raise RuntimeError(
                    "Databáze zatím nemá žádný účet. Nastavte proměnnou RM_ADMIN_PASSWORD "
                    f"(nejméně {MIN_PASSWORD_LENGTH} znaků) a aplikaci spusťte znovu. "
                    "Heslo slouží jen k prvnímu přihlášení, administrátor si ho hned změní."
                )
            now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            conn.execute(
                """
                INSERT INTO users (
                    username, full_name, password_hash,
                    is_admin, is_tester, is_supervisor,
                    can_edit_confirmed_results, is_active, must_change_password,
                    created_at, updated_at
                ) VALUES (?, ?, ?, 1, 1, 0, 1, 1, 1, ?, ?)
                """,
                (
                    get_admin_username(),
                    get_admin_name(),
                    hash_password(admin_password),
                    now_iso,
                    now_iso,
                ),
            )
