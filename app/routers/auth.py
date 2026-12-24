from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.config import SESSION_COOKIE_NAME
from app.database import db_session
from app.domain import compute_user_queue_badges, now_utc_iso
from app.security import (
    clear_session_cookie,
    create_session,
    delete_session,
    delete_user_sessions,
    get_current_user,
    hash_password,
    set_session_cookie,
    user_row_to_dict,
    validate_password_policy,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=100)
    password: str = Field(..., min_length=1, max_length=256)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=256)
    new_password: str = Field(..., max_length=256)


@router.post("/login")
def login(payload: LoginRequest, response: Response) -> dict[str, Any]:
    username = payload.username.strip()
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username,)
        ).fetchone()
        if row is None or not verify_password(payload.password, row["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Uživatelské jméno nebo heslo nesouhlasí. Zkontrolujte je a zkuste to znovu.",
            )
        if not row["is_active"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Účet je deaktivovaný. Obraťte se na administrátora aplikace.",
            )
        raw_token = create_session(conn, int(row["id"]))
        user = user_row_to_dict(row)
        pending_count, conflicts_count = compute_user_queue_badges(conn, user)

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
        with db_session() as conn:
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
    with db_session() as conn:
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
