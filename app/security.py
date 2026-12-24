from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, HTTPException, Request, Response, status

from app.config import (
    LOGIN_MAX_FAILURES,
    LOGIN_WINDOW_SECONDS,
    MIN_PASSWORD_LENGTH,
    SESSION_COOKIE_NAME,
    get_cookie_secure,
    get_session_hours,
)
from app.database import db_session

SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32


def validate_password_policy(password: str) -> None:
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Heslo musí mít nejméně {MIN_PASSWORD_LENGTH} znaků.",
        )


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        parts = stored_hash.split("$")
        if len(parts) != 6 or parts[0] != "scrypt":
            return False
        n = int(parts[1])
        r = int(parts[2])
        p = int(parts[3])
        salt = bytes.fromhex(parts[4])
        expected = bytes.fromhex(parts[5])
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            dklen=len(expected),
        )
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


# Hash, proti kterému se ověřuje heslo neexistujícího účtu. Odpověď pak trvá stejně dlouho
# jako u existujícího účtu a z doby odezvy nejde poznat, která jména v aplikaci jsou.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(24))


def verify_password_or_dummy(password: str, stored_hash: str | None) -> bool:
    if stored_hash is None:
        verify_password(password, _DUMMY_HASH)
        return False
    return verify_password(password, stored_hash)


def get_client_ip(request: Request) -> str:
    """Adresa klienta, jak ji vidí server. Za reverzní proxy ji uvicorn bere z hlavičky
    X-Forwarded-For, pokud je proxy uvedená ve FORWARDED_ALLOW_IPS."""
    return request.client.host if request.client else "unknown"


def _utc_iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def login_is_throttled(conn: Any, username: str, client_ip: str) -> bool:
    """Omezení se počítá na dvojici jméno a adresa. Kdo hádá cizí heslo, zablokuje jen sebe,
    majitel účtu se ze svého počítače přihlásí dál."""
    now = datetime.now(timezone.utc)
    window_start = _utc_iso(now - timedelta(seconds=LOGIN_WINDOW_SECONDS))
    conn.execute("DELETE FROM login_attempts WHERE created_at < ?", (window_start,))
    count = conn.execute(
        "SELECT COUNT(*) FROM login_attempts WHERE username = ? AND client_ip = ? AND created_at >= ?",
        (username, client_ip, window_start),
    ).fetchone()[0]
    return int(count) >= LOGIN_MAX_FAILURES


def record_login_failure(conn: Any, username: str, client_ip: str) -> None:
    conn.execute(
        "INSERT INTO login_attempts (username, client_ip, created_at) VALUES (?, ?, ?)",
        (username[:100], client_ip[:64], _utc_iso(datetime.now(timezone.utc))),
    )


def clear_login_failures(conn: Any, username: str, client_ip: str) -> None:
    conn.execute(
        "DELETE FROM login_attempts WHERE username = ? AND client_ip = ?",
        (username, client_ip),
    )


def hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_session(conn: Any, user_id: int) -> str:
    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_session_token(raw_token)
    now = datetime.now(timezone.utc)
    expires = now + timedelta(hours=get_session_hours())
    conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (_utc_iso(now),))
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
        (
            token_hash,
            user_id,
            now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            expires.strftime("%Y-%m-%dT%H:%M:%SZ"),
        ),
    )
    return raw_token


def delete_session(conn: Any, raw_token: str) -> None:
    if not raw_token:
        return
    conn.execute("DELETE FROM sessions WHERE token_hash = ?", (hash_session_token(raw_token),))


def delete_user_sessions(conn: Any, user_id: int, keep_token: str | None = None) -> None:
    if keep_token:
        conn.execute(
            "DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
            (user_id, hash_session_token(keep_token)),
        )
    else:
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))


def set_session_cookie(response: Response, raw_token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        max_age=get_session_hours() * 3600,
        httponly=True,
        samesite="lax",
        secure=get_cookie_secure(),
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")


def user_row_to_dict(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "username": row["username"],
        "full_name": row["full_name"],
        "is_admin": bool(row["is_admin"]),
        "is_tester": bool(row["is_tester"]),
        "is_supervisor": bool(row["is_supervisor"]),
        "can_edit_confirmed_results": bool(row["can_edit_confirmed_results"]),
        "is_active": bool(row["is_active"]),
        "must_change_password": bool(row["must_change_password"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


# Co smí účet s dočasným heslem, než si zvolí vlastní.
PASSWORD_CHANGE_PATHS = {"/api/auth/me", "/api/auth/change-password", "/api/auth/logout"}


def get_current_user(request: Request) -> dict[str, Any]:
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Nejste přihlášení. Přihlaste se prosím.",
        )

    token_hash = hash_session_token(raw_token)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    with db_session() as conn:
        row = conn.execute(
            """
            SELECT u.*, s.expires_at
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ?
            """,
            (token_hash,),
        ).fetchone()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Přihlášení vypršelo. Přihlaste se prosím znovu.",
            )
        if row["expires_at"] <= now_iso:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Přihlášení vypršelo. Přihlaste se prosím znovu.",
            )
        if not row["is_active"]:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Účet je deaktivovaný. Obraťte se na administrátora aplikace.",
            )
        user = user_row_to_dict(row)
        user["_session_token"] = raw_token

    if user["must_change_password"] and request.url.path not in PASSWORD_CHANGE_PATHS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Nejdřív si zvolte vlastní heslo. Do té doby aplikace nic dalšího nepovolí.",
        )
    return user


def require_admin(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if not user["is_admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tohle může udělat jen administrátor.",
        )
    return user


def require_tester(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if not user["is_tester"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tohle může udělat jen tester.",
        )
    return user


def require_admin_or_supervisor(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if not (user["is_admin"] or user["is_supervisor"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tohle může udělat jen administrátor nebo dohled.",
        )
    return user
