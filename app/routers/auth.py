from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.config import SESSION_COOKIE_NAME
from app.database import db_session
from app.domain import compute_user_queue_badges, now_utc_iso
from app.security import (
    clear_login_failures,
    clear_session_cookie,
    create_session,
    delete_session,
    delete_user_sessions,
    get_client_ip,
    get_current_user,
    hash_password,
    login_is_throttled,
    record_login_failure,
    set_session_cookie,
    user_row_to_dict,
    validate_password_policy,
    verify_password,
    verify_password_or_dummy,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Záznam přihlášení jde do běžného výstupu aplikace (docker compose logs).
audit_log = logging.getLogger("rm.audit")


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=100)
    password: str = Field(..., min_length=1, max_length=256)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=256)
    new_password: str = Field(..., max_length=256)


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response) -> dict[str, Any]:
    username = payload.username.strip()
    client_ip = get_client_ip(request)

    with db_session(write=True) as conn:
        throttled = login_is_throttled(conn, username, client_ip)
    if throttled:
        audit_log.warning("prihlaseni pozastaveno: uzivatel=%r adresa=%s", username, client_ip)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Příliš mnoho neúspěšných pokusů o přihlášení. Zkuste to znovu za pět minut.",
            headers={"Retry-After": "300"},
        )

    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username,)
        ).fetchone()
    password_ok = verify_password_or_dummy(payload.password, row["password_hash"] if row is not None else None)

    if row is None or not password_ok:
        with db_session(write=True) as conn:
            record_login_failure(conn, username, client_ip)
        audit_log.warning("prihlaseni odmitnuto: uzivatel=%r adresa=%s", username, client_ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Uživatelské jméno nebo heslo nesouhlasí. Zkontrolujte je a zkuste to znovu.",
        )
    if not row["is_active"]:
        audit_log.warning("prihlaseni odmitnuto, ucet je deaktivovany: uzivatel=%r adresa=%s", username, client_ip)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Účet je deaktivovaný. Obraťte se na administrátora aplikace.",
        )

    with db_session(write=True) as conn:
        clear_login_failures(conn, username, client_ip)
        raw_token = create_session(conn, int(row["id"]))
        user = user_row_to_dict(row)
        pending_count, conflicts_count = (
            (0, 0) if user["must_change_password"] else compute_user_queue_badges(conn, user)
        )
    audit_log.info("prihlaseni: uzivatel=%r adresa=%s", row["username"], client_ip)

    set_session_cookie(response, raw_token)
    return {
        "user": user,
        "pending_queue_count": pending_count,
        "pending_conflicts_count": conflicts_count,
    }


@router.post("/logout")
def logout(request: Request, response: Response) -> dict[str, Any]:
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if raw_token:
        with db_session(write=True) as conn:
            delete_session(conn, raw_token)
    clear_session_cookie(response)
    return {"ok": True}


@router.get("/me")
def me(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    user = {k: v for k, v in current_user.items() if not k.startswith("_")}
    with db_session() as conn:
        pending_count, conflicts_count = compute_user_queue_badges(conn, user)
    return {
        "user": user,
        "pending_queue_count": pending_count,
        "pending_conflicts_count": conflicts_count,
    }


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    validate_password_policy(payload.new_password)
    if payload.new_password == payload.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nové heslo je stejné jako současné. Zvolte jiné.",
        )

    uid = int(current_user["id"])
    with db_session(write=True) as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (uid,)).fetchone()
        if row is None or not verify_password(payload.current_password, row["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Současné heslo nesouhlasí. Zadejte ho znovu.",
            )
        conn.execute(
            """
            UPDATE users
            SET password_hash = ?, must_change_password = 0, updated_at = ?
            WHERE id = ?
            """,
            (hash_password(payload.new_password), now_utc_iso(), uid),
        )
        # Invalidate other sessions of this user while keeping current session active
        delete_user_sessions(conn, uid, keep_token=current_user.get("_session_token"))
    return {"ok": True, "message": "Heslo bylo úspěšně změněno."}
