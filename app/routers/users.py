from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.database import db_session
from app.domain import now_utc_iso
from app.security import (
    delete_user_sessions,
    get_current_user,
    hash_password,
    require_admin,
    user_row_to_dict,
    validate_password_policy,
)

router = APIRouter(prefix="/api/users", tags=["users"])


class CreateUserRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., max_length=256)
    is_admin: bool = False
    is_tester: bool = False
    is_supervisor: bool = False
    can_edit_confirmed_results: bool = False
    # Heslo od administrátora je dočasné, uživatel si po přihlášení zvolí vlastní.
    must_change_password: bool = True


class UpdateUserRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    is_admin: bool | None = None
    is_tester: bool | None = None
    is_supervisor: bool | None = None
    can_edit_confirmed_results: bool | None = None
    is_active: bool | None = None


class ResetPasswordRequest(BaseModel):
    new_password: str = Field(..., max_length=256)
    must_change_password: bool = True


@router.get("")
def list_users(_admin: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM users ORDER BY is_active DESC, full_name COLLATE NOCASE ASC, username ASC"
        ).fetchall()
    return {"users": [user_row_to_dict(r) for r in rows]}


@router.get("/directory")
def users_directory(_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT id, username, full_name, is_admin, is_tester, is_supervisor
            FROM users
            WHERE is_active = 1
            ORDER BY full_name COLLATE NOCASE ASC, username ASC
            """
        ).fetchall()
    return {
        "users": [
            {
                "id": int(r["id"]),
                "username": r["username"],
                "full_name": r["full_name"],
                "is_admin": bool(r["is_admin"]),
                "is_tester": bool(r["is_tester"]),
                "is_supervisor": bool(r["is_supervisor"]),
            }
            for r in rows
        ]
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: CreateUserRequest,
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    username = payload.username.strip()
    full_name = payload.full_name.strip()
    if not username or " " in username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uživatelské jméno napište bez mezer.",
        )
    if not (payload.is_admin or payload.is_tester or payload.is_supervisor):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Vyberte alespoň jednu roli.",
        )
    validate_password_policy(payload.password)
    now_iso = now_utc_iso()

    with db_session(write=True) as conn:
        try:
            cur = conn.execute(
                """
                INSERT INTO users (
                    username, full_name, password_hash,
                    is_admin, is_tester, is_supervisor,
                    can_edit_confirmed_results, is_active, must_change_password,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
                """,
                (
                    username,
                    full_name,
                    hash_password(payload.password),
                    int(payload.is_admin),
                    int(payload.is_tester),
                    int(payload.is_supervisor),
                    int(payload.can_edit_confirmed_results),
                    int(payload.must_change_password),
                    now_iso,
                    now_iso,
                ),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Uživatelské jméno {username} už někdo používá. Zvolte jiné.",
            )
        row = conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
    return {"user": user_row_to_dict(row)}


@router.patch("/{user_id}")
def update_user(
    user_id: int,
    payload: UpdateUserRequest,
    admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    with db_session(write=True) as conn:
        existing = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="Uživatel nebyl nalezen.")

        new_full_name = payload.full_name.strip() if payload.full_name is not None else existing["full_name"]
        new_is_admin = payload.is_admin if payload.is_admin is not None else bool(existing["is_admin"])
        new_is_tester = payload.is_tester if payload.is_tester is not None else bool(existing["is_tester"])
        new_is_supervisor = payload.is_supervisor if payload.is_supervisor is not None else bool(existing["is_supervisor"])
        new_can_edit = (
            payload.can_edit_confirmed_results
            if payload.can_edit_confirmed_results is not None
            else bool(existing["can_edit_confirmed_results"])
        )
        new_is_active = payload.is_active if payload.is_active is not None else bool(existing["is_active"])

        if user_id == int(admin["id"]):
            if not new_is_admin:
                raise HTTPException(
                    status_code=400,
                    detail="Vlastnímu účtu nemůžete odebrat roli administrátor. Požádejte jiného administrátora.",
                )
            if not new_is_active:
                raise HTTPException(
                    status_code=400,
                    detail="Vlastní účet nemůžete deaktivovat. Požádejte jiného administrátora.",
                )

        if not (new_is_admin or new_is_tester or new_is_supervisor):
            raise HTTPException(
                status_code=400,
                detail="Vyberte alespoň jednu roli.",
            )

        conn.execute(
            """
            UPDATE users
            SET full_name = ?, is_admin = ?, is_tester = ?, is_supervisor = ?,
                can_edit_confirmed_results = ?, is_active = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                new_full_name,
                int(new_is_admin),
                int(new_is_tester),
                int(new_is_supervisor),
                int(new_can_edit),
                int(new_is_active),
                now_utc_iso(),
                user_id,
            ),
        )
        if not new_is_active:
            delete_user_sessions(conn, user_id)

        updated = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return {"user": user_row_to_dict(updated)}


@router.post("/{user_id}/reset-password")
def reset_password(
    user_id: int,
    payload: ResetPasswordRequest,
    admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    validate_password_policy(payload.new_password)
    with db_session(write=True) as conn:
        existing = conn.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="Uživatel nebyl nalezen.")
        conn.execute(
            """
            UPDATE users
            SET password_hash = ?, must_change_password = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                hash_password(payload.new_password),
                int(payload.must_change_password),
                now_utc_iso(),
                user_id,
            ),
        )
        # Always invalidate target user's old sessions (keep admin's own session if self-reset)
        if user_id == int(admin["id"]):
            delete_user_sessions(conn, user_id, keep_token=admin.get("_session_token"))
        else:
            delete_user_sessions(conn, user_id)
    return {"ok": True, "message": "Heslo uživatele bylo obnoveno a staré relace byly ukončeny."}
