from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.database import db_session
from app.domain import load_group_deputies_map, load_users_map, now_utc_iso
from app.security import get_current_user, require_admin

router = APIRouter(prefix="/api", tags=["catalog"])


class GroupCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    description: str = Field(default="", max_length=1000)
    lead_tester_id: int | None = None
    deputy_ids: list[int] = Field(default_factory=list)
    sort_order: int = 0


class GroupUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    lead_tester_id: int | None = None
    lead_tester_set: bool = False
    deputy_ids: list[int] | None = None
    sort_order: int | None = None


class ScenarioCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    description: str = Field(default="", max_length=4000)
    steps: str = Field(default="", max_length=8000)
    expected_result: str = Field(default="", max_length=4000)
    sort_order: int = 0


class ScenarioUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    steps: str | None = Field(default=None, max_length=8000)
    expected_result: str | None = Field(default=None, max_length=4000)
    sort_order: int | None = None


def _validate_tester_matrix(
    conn: sqlite3.Connection,
    lead_tester_id: int | None,
    deputy_ids: list[int],
) -> list[int]:
    unique_deputies = list(dict.fromkeys(int(x) for x in deputy_ids))
    if lead_tester_id is not None and int(lead_tester_id) in unique_deputies:
        raise HTTPException(
            status_code=400,
            detail="Hlavní tester nemůže být zároveň zástupem téže skupiny. Zrušte jednu z voleb.",
        )

    to_check = list(unique_deputies)
    if lead_tester_id is not None:
        to_check.append(int(lead_tester_id))

    if to_check:
        ph = ",".join("?" for _ in to_check)
        rows = conn.execute(
            f"SELECT id, full_name, is_tester, is_active FROM users WHERE id IN ({ph})",
            to_check,
        ).fetchall()
        found = {int(r["id"]): r for r in rows}
        for uid in to_check:
            u = found.get(uid)
            if u is None:
                raise HTTPException(status_code=400, detail="Vybraný tester už neexistuje. Vyberte jiného.")
            if not u["is_active"]:
                raise HTTPException(
                    status_code=400,
                    detail=f"{u['full_name']} má deaktivovaný účet. Vyberte jiného testera.",
                )
            if not u["is_tester"]:
                raise HTTPException(
                    status_code=400,
                    detail=f"{u['full_name']} nemá roli tester. Přidejte ji v části Uživatelé.",
                )
    return unique_deputies


def _brief(users_map: dict[int, dict[str, Any]], uid: int | None) -> dict[str, Any] | None:
    if uid is None:
        return None
    u = users_map.get(int(uid))
    if not u:
        return None
    return {
        "id": u["id"],
        "username": u["username"],
        "full_name": u["full_name"],
        "is_active": u["is_active"],
    }


def _fetch_group_dict(
    conn: sqlite3.Connection,
    group_row: sqlite3.Row,
    users_map: dict[int, dict[str, Any]],
    deputies_map: dict[int, list[int]],
    current_user: dict[str, Any],
    include_archived: bool = False,
) -> dict[str, Any]:
    gid = int(group_row["id"])
    dep_ids = deputies_map.get(gid, [])
    lead_id = int(group_row["lead_tester_id"]) if group_row["lead_tester_id"] is not None else None

    if include_archived:
        s_rows = conn.execute(
            "SELECT * FROM test_scenarios WHERE group_id = ? ORDER BY is_archived ASC, sort_order ASC, id ASC",
            (gid,),
        ).fetchall()
    else:
        s_rows = conn.execute(
            "SELECT * FROM test_scenarios WHERE group_id = ? AND is_archived = 0 ORDER BY sort_order ASC, id ASC",
            (gid,),
        ).fetchall()

    uid = int(current_user["id"])
    is_member = current_user["is_tester"] and (uid == lead_id or uid in dep_ids)
    can_add_scenario = (not bool(group_row["is_archived"])) and (current_user["is_admin"] or is_member)

    return {
        "id": gid,
        "name": group_row["name"],
        "description": group_row["description"] or "",
        "lead_tester": _brief(users_map, lead_id),
        "deputies": [u for did in dep_ids if (u := _brief(users_map, did)) is not None],
        "sort_order": int(group_row["sort_order"]),
        "is_archived": bool(group_row["is_archived"]),
        "archived_at": group_row["archived_at"],
        "created_at": group_row["created_at"],
        "can_add_scenario": can_add_scenario,
        "scenarios": [
            {
                "id": int(sr["id"]),
                "group_id": gid,
                "title": sr["title"],
                "description": sr["description"] or "",
                "steps": sr["steps"] or "",
                "expected_result": sr["expected_result"] or "",
                "sort_order": int(sr["sort_order"]),
                "is_archived": bool(sr["is_archived"]),
                "archived_at": sr["archived_at"],
                "created_by": _brief(users_map, sr["created_by"]),
                "created_at": sr["created_at"],
            }
            for sr in s_rows
        ],
    }


def _archive_scenario_safely(conn: sqlite3.Connection, scenario_id: int, now_iso: str) -> None:
    conn.execute(
        "UPDATE test_scenarios SET is_archived = 1, archived_at = ? WHERE id = ?",
        (now_iso, scenario_id),
    )
    # Remove from open versions ONLY where 0 executions exist; preserve everything executed & historical
    conn.execute(
        """
        DELETE FROM version_scenarios
        WHERE scenario_id = ?
          AND version_id IN (SELECT id FROM versions WHERE status = 'open')
          AND NOT EXISTS (
              SELECT 1 FROM test_executions e WHERE e.version_scenario_id = version_scenarios.id
          )
        """,
        (scenario_id,),
    )


@router.get("/groups")
def list_groups(
    include_archived: bool = Query(default=False),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    with db_session() as conn:
        users_map = load_users_map(conn)
        deputies_map = load_group_deputies_map(conn)
        if include_archived and current_user["is_admin"]:
            g_rows = conn.execute(
                "SELECT * FROM test_groups ORDER BY is_archived ASC, sort_order ASC, name COLLATE NOCASE ASC"
            ).fetchall()
        else:
            g_rows = conn.execute(
                "SELECT * FROM test_groups WHERE is_archived = 0 ORDER BY sort_order ASC, name COLLATE NOCASE ASC"
            ).fetchall()
        groups = [
            _fetch_group_dict(
                conn,
                gr,
                users_map,
                deputies_map,
                current_user,
                include_archived=(include_archived and current_user["is_admin"]),
            )
            for gr in g_rows
        ]
    return {"groups": groups}


@router.post("/groups", status_code=status.HTTP_201_CREATED)
def create_group(
    payload: GroupCreateRequest,
    admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    now_iso = now_utc_iso()
    with db_session(write=True) as conn:
        dep_ids = _validate_tester_matrix(conn, payload.lead_tester_id, payload.deputy_ids)
        cur = conn.execute(
            """
            INSERT INTO test_groups (name, description, lead_tester_id, sort_order, is_archived, created_by, created_at)
            VALUES (?, ?, ?, ?, 0, ?, ?)
            """,
            (
                payload.name.strip(),
                payload.description.strip(),
                payload.lead_tester_id,
                payload.sort_order,
                int(admin["id"]),
                now_iso,
            ),
        )
        gid = int(cur.lastrowid)
        for did in dep_ids:
            conn.execute(
                "INSERT INTO group_deputies (group_id, user_id) VALUES (?, ?)", (gid, did)
            )
        gr = conn.execute("SELECT * FROM test_groups WHERE id = ?", (gid,)).fetchone()
        return {
            "group": _fetch_group_dict(
                conn, gr, load_users_map(conn), load_group_deputies_map(conn), admin, include_archived=True
            )
        }


@router.patch("/groups/{group_id}")
def update_group(
    group_id: int,
    payload: GroupUpdateRequest,
    admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    with db_session(write=True) as conn:
        gr = conn.execute("SELECT * FROM test_groups WHERE id = ?", (group_id,)).fetchone()
        if gr is None:
            raise HTTPException(status_code=404, detail="Skupina nebyla nalezena.")

        new_name = payload.name.strip() if payload.name is not None else gr["name"]
        new_desc = payload.description.strip() if payload.description is not None else gr["description"]
        new_sort = payload.sort_order if payload.sort_order is not None else int(gr["sort_order"])
        new_lead = (
            payload.lead_tester_id
            if (payload.lead_tester_set or payload.lead_tester_id is not None)
            else gr["lead_tester_id"]
        )
        current_deps = [
            int(r["user_id"])
            for r in conn.execute("SELECT user_id FROM group_deputies WHERE group_id = ?", (group_id,)).fetchall()
        ]
        target_deps = payload.deputy_ids if payload.deputy_ids is not None else current_deps
        validated_deps = _validate_tester_matrix(conn, new_lead, target_deps)

        conn.execute(
            """
            UPDATE test_groups
            SET name = ?, description = ?, lead_tester_id = ?, sort_order = ?
            WHERE id = ?
            """,
            (new_name, new_desc, new_lead, new_sort, group_id),
        )
        if payload.deputy_ids is not None:
            conn.execute("DELETE FROM group_deputies WHERE group_id = ?", (group_id,))
            for did in validated_deps:
                conn.execute(
                    "INSERT INTO group_deputies (group_id, user_id) VALUES (?, ?)",
                    (group_id, did),
                )
        updated = conn.execute("SELECT * FROM test_groups WHERE id = ?", (group_id,)).fetchone()
        return {
            "group": _fetch_group_dict(
                conn, updated, load_users_map(conn), load_group_deputies_map(conn), admin, include_archived=True
            )
        }


@router.delete("/groups/{group_id}")
def archive_group(
    group_id: int,
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    now_iso = now_utc_iso()
    with db_session(write=True) as conn:
        gr = conn.execute("SELECT * FROM test_groups WHERE id = ?", (group_id,)).fetchone()
        if gr is None:
            raise HTTPException(status_code=404, detail="Skupina nebyla nalezena.")
        s_rows = conn.execute(
            "SELECT id FROM test_scenarios WHERE group_id = ? AND is_archived = 0", (group_id,)
        ).fetchall()
        for sr in s_rows:
            _archive_scenario_safely(conn, int(sr["id"]), now_iso)
        conn.execute(
            "UPDATE test_groups SET is_archived = 1, archived_at = ? WHERE id = ?",
            (now_iso, group_id),
        )
    return {"ok": True, "message": "Skupina a její scénáře byly archivovány."}


@router.post("/groups/{group_id}/scenarios", status_code=status.HTTP_201_CREATED)
def create_scenario(
    group_id: int,
    payload: ScenarioCreateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    now_iso = now_utc_iso()
    with db_session(write=True) as conn:
        gr = conn.execute(
            "SELECT * FROM test_groups WHERE id = ? AND is_archived = 0", (group_id,)
        ).fetchone()
        if gr is None:
            raise HTTPException(status_code=404, detail="Aktivní skupina nebyla nalezena.")

        uid = int(current_user["id"])
        if not current_user["is_admin"]:
            if not current_user["is_tester"]:
                raise HTTPException(
                    status_code=403,
                    detail="Scénáře může přidávat jen administrátor nebo tester skupiny.",
                )
            dep_row = conn.execute(
                "SELECT 1 FROM group_deputies WHERE group_id = ? AND user_id = ?",
                (group_id, uid),
            ).fetchone()
            is_lead = gr["lead_tester_id"] is not None and int(gr["lead_tester_id"]) == uid
            if not (is_lead or dep_row is not None):
                raise HTTPException(
                    status_code=403,
                    detail="Scénáře můžete přidávat jen do skupin, kde jste hlavní tester nebo zástup.",
                )

        cur = conn.execute(
            """
            INSERT INTO test_scenarios (
                group_id, title, description, steps, expected_result,
                sort_order, is_archived, created_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                group_id,
                payload.title.strip(),
                payload.description.strip(),
                payload.steps.strip(),
                payload.expected_result.strip(),
                payload.sort_order,
                uid,
                now_iso,
            ),
        )
        sid = int(cur.lastrowid)

        # Automatically enter all currently open MAIN versions, inheriting group double-check settings
        open_mains = conn.execute(
            "SELECT id FROM versions WHERE kind = 'main' AND status = 'open'"
        ).fetchall()
        added_to_versions: list[int] = []
        for mv in open_mains:
            vid = int(mv["id"])
            vgs = conn.execute(
                "SELECT * FROM version_group_settings WHERE version_id = ? AND group_id = ?",
                (vid, group_id),
            ).fetchone()
            dc = int(vgs["double_check_enabled"]) if vgs is not None else 0
            s1 = vgs["slot1_delegate_user_id"] if vgs is not None else None
            s2 = vgs["slot2_delegate_user_id"] if vgs is not None else None
            conn.execute(
                """
                INSERT OR IGNORE INTO version_scenarios (
                    version_id, scenario_id, double_check_enabled,
                    slot1_delegate_user_id, slot2_delegate_user_id, added_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (vid, sid, dc, s1, s2, now_iso),
            )
            added_to_versions.append(vid)

        sr = conn.execute("SELECT * FROM test_scenarios WHERE id = ?", (sid,)).fetchone()
        users_map = load_users_map(conn)
        return {
            "scenario": {
                "id": sid,
                "group_id": group_id,
                "title": sr["title"],
                "description": sr["description"] or "",
                "steps": sr["steps"] or "",
                "expected_result": sr["expected_result"] or "",
                "sort_order": int(sr["sort_order"]),
                "is_archived": bool(sr["is_archived"]),
                "archived_at": sr["archived_at"],
                "created_by": _brief(users_map, sr["created_by"]),
                "created_at": sr["created_at"],
            },
            "added_to_open_main_versions": added_to_versions,
        }


@router.patch("/scenarios/{scenario_id}")
def update_scenario(
    scenario_id: int,
    payload: ScenarioUpdateRequest,
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    with db_session(write=True) as conn:
        sr = conn.execute("SELECT * FROM test_scenarios WHERE id = ?", (scenario_id,)).fetchone()
        if sr is None:
            raise HTTPException(status_code=404, detail="Scénář nebyl nalezen.")
        if sr["is_archived"]:
            raise HTTPException(status_code=400, detail="Scénář je archivovaný, upravit ho nejde.")

        conn.execute(
            """
            UPDATE test_scenarios
            SET title = ?, description = ?, steps = ?, expected_result = ?, sort_order = ?
            WHERE id = ?
            """,
            (
                payload.title.strip() if payload.title is not None else sr["title"],
                payload.description.strip() if payload.description is not None else sr["description"],
                payload.steps.strip() if payload.steps is not None else sr["steps"],
                payload.expected_result.strip() if payload.expected_result is not None else sr["expected_result"],
                payload.sort_order if payload.sort_order is not None else int(sr["sort_order"]),
                scenario_id,
            ),
        )
        updated = conn.execute("SELECT * FROM test_scenarios WHERE id = ?", (scenario_id,)).fetchone()
        users_map = load_users_map(conn)
        return {
            "scenario": {
                "id": int(updated["id"]),
                "group_id": int(updated["group_id"]),
                "title": updated["title"],
                "description": updated["description"] or "",
                "steps": updated["steps"] or "",
                "expected_result": updated["expected_result"] or "",
                "sort_order": int(updated["sort_order"]),
                "is_archived": bool(updated["is_archived"]),
                "archived_at": updated["archived_at"],
                "created_by": _brief(users_map, updated["created_by"]),
                "created_at": updated["created_at"],
            }
        }


@router.delete("/scenarios/{scenario_id}")
def archive_scenario(
    scenario_id: int,
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    now_iso = now_utc_iso()
    with db_session(write=True) as conn:
        sr = conn.execute("SELECT * FROM test_scenarios WHERE id = ?", (scenario_id,)).fetchone()
        if sr is None:
            raise HTTPException(status_code=404, detail="Scénář nebyl nalezen.")
        _archive_scenario_safely(conn, scenario_id, now_iso)
    return {"ok": True, "message": "Scénář byl archivován (výsledky předchozích verzí zůstávají zachovány)."}
