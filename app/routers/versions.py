from __future__ import annotations

import re
import sqlite3
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.config import DEADLINE_HOURS
from app.database import db_session
from app.domain import (
    _add_item_to_counts,
    _empty_counts,
    add_hours_iso,
    load_group_deputies_map,
    load_users_map,
    load_version_scenarios_evaluated,
    now_utc,
    now_utc_iso,
    serialize_version_meta,
)
from app.security import get_current_user, require_admin

router = APIRouter(prefix="/api", tags=["versions"])

VERSION_NUM_RE = re.compile(r"^\d{3}$")


class CreateVersionRequest(BaseModel):
    version_number: str = Field(..., min_length=1, max_length=20)
    kind: str = Field(..., pattern="^(main|incremental)$")
    parent_version_id: int | None = None
    note: str = Field(default="", max_length=2000)
    scenario_ids: list[int] = Field(default_factory=list)


class UpdateScopeRequest(BaseModel):
    scenario_ids: list[int] = Field(default_factory=list)


class VersionStatusRequest(BaseModel):
    status: str = Field(..., pattern="^(deployed|rejected|withdrawn)$")
    approved_by: str | None = Field(default=None, max_length=150)
    approved_at: str | None = Field(default=None, max_length=20)


class SettingsUpdateRequest(BaseModel):
    double_check_enabled: bool
    slot1_delegate_user_id: int | None = None
    slot2_delegate_user_id: int | None = None


def _validate_delegates(
    conn: sqlite3.Connection,
    slot1_del: int | None,
    slot2_del: int | None,
) -> None:
    if slot1_del is not None and slot2_del is not None and int(slot1_del) == int(slot2_del):
        raise HTTPException(
            status_code=400,
            detail="Hlavního testera a zástup nemůže nahradit stejná osoba. Vyberte dva různé uživatele.",
        )
    for uid in (slot1_del, slot2_del):
        if uid is None:
            continue
        u = conn.execute("SELECT id, full_name, is_active FROM users WHERE id = ?", (int(uid),)).fetchone()
        if u is None:
            raise HTTPException(status_code=400, detail="Vybraný delegát už neexistuje. Vyberte jiného.")
        if not u["is_active"]:
            raise HTTPException(
                status_code=400,
                detail=f"{u['full_name']} má deaktivovaný účet. Vyberte jiného delegáta.",
            )


def _check_delegate_conflict_with_execs(
    conn: sqlite3.Connection,
    vs_id: int,
    slot1_del: int | None,
    slot2_del: int | None,
) -> None:
    execs = conn.execute(
        "SELECT slot, executed_by_user_id FROM test_executions WHERE version_scenario_id = ?",
        (vs_id,),
    ).fetchall()
    for ex in execs:
        if int(ex["slot"]) == 1 and slot2_del is not None and int(slot2_del) == int(ex["executed_by_user_id"]):
            raise HTTPException(
                status_code=400,
                detail="Tento uživatel už test provedl za hlavního testera. Místo zástupu vyberte někoho jiného.",
            )
        if int(ex["slot"]) == 2 and slot1_del is not None and int(slot1_del) == int(ex["executed_by_user_id"]):
            raise HTTPException(
                status_code=400,
                detail="Tento uživatel už test provedl za zástup. Místo hlavního testera vyberte někoho jiného.",
            )


def _refuse_double_check_off(conn: sqlite3.Connection, vs_ids: list[int]) -> None:
    """Dvojí kontrolu nejde vypnout, jakmile u scénáře existuje výsledek.

    Po prvním provedení by vypnutí odkrylo skrytý výsledek dřív, než test potvrdí druhý tester.
    Po obou provedeních by zahodilo druhé potvrzení.
    """
    if not vs_ids:
        return
    ph = ",".join("?" for _ in vs_ids)
    row = conn.execute(
        f"""
        SELECT s.title
        FROM version_scenarios vs
        JOIN test_scenarios s ON s.id = vs.scenario_id
        WHERE vs.id IN ({ph})
          AND vs.double_check_enabled = 1
          AND EXISTS (SELECT 1 FROM test_executions e WHERE e.version_scenario_id = vs.id)
        ORDER BY s.sort_order ASC, s.id ASC
        LIMIT 1
        """,
        vs_ids,
    ).fetchone()
    if row is not None:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Scénář „{row['title']}“ už má v dvojí kontrole zapsaný výsledek, dvojí kontrolu u něj nejde vypnout. "
                "Výsledek prvního testera zůstává skrytý, dokud test nepotvrdí i druhý."
            ),
        )


@router.get("/versions")
def list_versions(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    ref_now = now_utc()
    with db_session() as conn:
        users_map = load_users_map(conn)
        deputies_map = load_group_deputies_map(conn)
        rows = conn.execute(
            "SELECT * FROM versions ORDER BY created_at DESC, id DESC"
        ).fetchall()
        version_map = {int(r["id"]): r for r in rows}

        # Evaluate scenarios for accurate counts
        all_items = load_version_scenarios_evaluated(
            conn, rows, users_map, deputies_map, viewer_user=current_user, mode="public", reference_now=ref_now
        )
        items_by_vid: dict[int, list[dict[str, Any]]] = {}
        for it in all_items:
            items_by_vid.setdefault(it["version_id"], []).append(it)

        versions_out: list[dict[str, Any]] = []
        for r in rows:
            vm = serialize_version_meta(r, users_map, ref_now)
            counts = _empty_counts()
            v_items = items_by_vid.get(vm["id"], [])
            for it in v_items:
                _add_item_to_counts(counts, it["effective_status"], it["effective_is_blocker"], it["is_overdue"])
            vm["counts"] = counts
            vm["group_count"] = len({it["group_id"] for it in v_items})
            if vm["parent_version_id"] is not None and vm["parent_version_id"] in version_map:
                vm["parent_version_number"] = version_map[vm["parent_version_id"]]["version_number"]
            else:
                vm["parent_version_number"] = None
            versions_out.append(vm)

    return {"versions": versions_out}


@router.get("/versions/{main_id}/incremental-prefill")
def get_incremental_prefill(
    main_id: int,
    admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    with db_session() as conn:
        main_row = conn.execute(
            "SELECT * FROM versions WHERE id = ? AND kind = 'main'", (main_id,)
        ).fetchone()
        if main_row is None:
            raise HTTPException(status_code=404, detail="Hlavní verze nebyla nalezena.")

        users_map = load_users_map(conn)
        deputies_map = load_group_deputies_map(conn)
        main_items = load_version_scenarios_evaluated(
            conn, [main_row], users_map, deputies_map, viewer_user=admin, mode="public"
        )
        blocker_sids = {
            it["scenario_id"]
            for it in main_items
            if it["effective_status"] == "failed" and it["effective_is_blocker"]
        }
        status_by_sid = {
            it["scenario_id"]: {
                "effective_status": it["effective_status"],
                "effective_status_label": it["effective_status_label"],
                "effective_is_blocker": it["effective_is_blocker"],
                "effective_hd_link": it["effective_hd_link"],
            }
            for it in main_items
        }

        # Check which scenarios are already in open incremental versions of this main version
        open_inc_rows = conn.execute(
            """
            SELECT vs.scenario_id, v.version_number
            FROM version_scenarios vs
            JOIN versions v ON v.id = vs.version_id
            WHERE v.parent_version_id = ? AND v.status = 'open'
            ORDER BY v.version_number ASC
            """,
            (main_id,),
        ).fetchall()
        already_in_incs: dict[int, list[str]] = {}
        for r in open_inc_rows:
            already_in_incs.setdefault(int(r["scenario_id"]), []).append(r["version_number"])

        g_rows = conn.execute(
            "SELECT * FROM test_groups WHERE is_archived = 0 ORDER BY sort_order ASC, name COLLATE NOCASE ASC"
        ).fetchall()
        groups_out: list[dict[str, Any]] = []
        for gr in g_rows:
            gid = int(gr["id"])
            s_rows = conn.execute(
                "SELECT * FROM test_scenarios WHERE group_id = ? AND is_archived = 0 ORDER BY sort_order ASC, id ASC",
                (gid,),
            ).fetchall()
            scenarios_out = []
            for sr in s_rows:
                sid = int(sr["id"])
                main_info = status_by_sid.get(sid)
                scenarios_out.append(
                    {
                        "id": sid,
                        "title": sr["title"],
                        "preselected": sid in blocker_sids,
                        "main_status": main_info["effective_status"] if main_info else None,
                        "main_status_label": main_info["effective_status_label"] if main_info else None,
                        "main_is_blocker": main_info["effective_is_blocker"] if main_info else False,
                        "main_hd_link": main_info["effective_hd_link"] if main_info else None,
                        "in_open_incrementals": already_in_incs.get(sid, []),
                    }
                )
            groups_out.append(
                {
                    "id": gid,
                    "name": gr["name"],
                    "scenarios": scenarios_out,
                    "preselected_count": sum(1 for s in scenarios_out if s["preselected"]),
                }
            )

    return {
        "main_version_id": main_id,
        "main_version_number": main_row["version_number"],
        "groups": groups_out,
        "blocker_count": len(blocker_sids),
    }


@router.get("/versions/{version_id}/scope")
def get_version_scope(
    version_id: int,
    admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    with db_session() as conn:
        vr = conn.execute("SELECT * FROM versions WHERE id = ?", (version_id,)).fetchone()
        if vr is None:
            raise HTTPException(status_code=404, detail="Verze nebyla nalezena.")

        users_map = load_users_map(conn)
        deputies_map = load_group_deputies_map(conn)
        vgs_rows = {
            int(r["group_id"]): r
            for r in conn.execute(
                "SELECT * FROM version_group_settings WHERE version_id = ?", (version_id,)
            ).fetchall()
        }
        items = load_version_scenarios_evaluated(
            conn, [vr], users_map, deputies_map, viewer_user=admin, mode="public"
        )
        selected_sids = {it["scenario_id"] for it in items}
        locked_sids = {it["scenario_id"] for it in items if it["completed_slots"] > 0}

        g_rows = conn.execute(
            "SELECT * FROM test_groups WHERE is_archived = 0 ORDER BY sort_order ASC, name COLLATE NOCASE ASC"
        ).fetchall()
        groups_out = []
        for gr in g_rows:
            gid = int(gr["id"])
            vgs = vgs_rows.get(gid)
            s_rows = conn.execute(
                "SELECT id, title FROM test_scenarios WHERE group_id = ? AND is_archived = 0 ORDER BY sort_order ASC, id ASC",
                (gid,),
            ).fetchall()
            groups_out.append(
                {
                    "id": gid,
                    "name": gr["name"],
                    "double_check_enabled": bool(vgs["double_check_enabled"]) if vgs else False,
                    "slot1_delegate_user_id": vgs["slot1_delegate_user_id"] if vgs else None,
                    "slot2_delegate_user_id": vgs["slot2_delegate_user_id"] if vgs else None,
                    "scenarios": [
                        {
                            "id": int(sr["id"]),
                            "title": sr["title"],
                            "selected": int(sr["id"]) in selected_sids,
                            "has_executions": int(sr["id"]) in locked_sids,
                        }
                        for sr in s_rows
                    ],
                }
            )
    return {
        "version": serialize_version_meta(vr, users_map),
        "groups": groups_out,
        "items": items,
    }


@router.post("/versions", status_code=status.HTTP_201_CREATED)
def create_version(
    payload: CreateVersionRequest,
    admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    vnum = payload.version_number.strip()
    if not VERSION_NUM_RE.match(vnum):
        raise HTTPException(
            status_code=400,
            detail="Číslo verze musí mít přesně tři číslice, například 678.",
        )

    now_iso = now_utc_iso()
    due_iso = add_hours_iso(now_iso, DEADLINE_HOURS)

    with db_session(write=True) as conn:
        if payload.kind == "main":
            parent_id = None
            target_sids = [
                int(r["id"])
                for r in conn.execute(
                    """
                    SELECT s.id
                    FROM test_scenarios s
                    JOIN test_groups g ON g.id = s.group_id
                    WHERE s.is_archived = 0 AND g.is_archived = 0
                    ORDER BY g.sort_order ASC, s.sort_order ASC, s.id ASC
                    """
                ).fetchall()
            ]
        else:
            if payload.parent_version_id is None:
                raise HTTPException(
                    status_code=400,
                    detail="Vyberte hlavní verzi, kterou přírůstková verze opravuje.",
                )
            parent = conn.execute(
                "SELECT * FROM versions WHERE id = ? AND kind = 'main'",
                (payload.parent_version_id,),
            ).fetchone()
            if parent is None:
                raise HTTPException(
                    status_code=404,
                    detail="Nadřazená hlavní verze nebyla nalezena.",
                )
            if parent["status"] != "open":
                raise HTTPException(
                    status_code=400,
                    detail="Hlavní verze už je uzavřená. Přírůstkovou verzi jde založit jen k otevřené.",
                )
            parent_id = int(parent["id"])
            unique_sids = list(dict.fromkeys(int(sid) for sid in payload.scenario_ids))
            if not unique_sids:
                raise HTTPException(
                    status_code=400,
                    detail="Vyberte alespoň jeden scénář, který se má otestovat.",
                )
            ph = ",".join("?" for _ in unique_sids)
            valid_rows = conn.execute(
                f"SELECT id FROM test_scenarios WHERE id IN ({ph}) AND is_archived = 0",
                unique_sids,
            ).fetchall()
            valid_set = {int(r["id"]) for r in valid_rows}
            if len(valid_set) != len(unique_sids):
                raise HTTPException(
                    status_code=400,
                    detail="Některý z vybraných scénářů mezitím někdo archivoval. Zavřete okno a vyberte scénáře znovu.",
                )
            target_sids = unique_sids

        try:
            cur = conn.execute(
                """
                INSERT INTO versions (
                    version_number, kind, parent_version_id, note, status,
                    created_by, created_at, due_at
                ) VALUES (?, ?, ?, ?, 'open', ?, ?, ?)
                """,
                (vnum, payload.kind, parent_id, payload.note.strip(), int(admin["id"]), now_iso, due_iso),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Verze {vnum} už existuje. Zadejte jiné číslo.",
            )
        vid = int(cur.lastrowid)

        for sid in target_sids:
            conn.execute(
                """
                INSERT INTO version_scenarios (version_id, scenario_id, double_check_enabled, added_at)
                VALUES (?, ?, 0, ?)
                """,
                (vid, sid, now_iso),
            )

        vr = conn.execute("SELECT * FROM versions WHERE id = ?", (vid,)).fetchone()
        meta = serialize_version_meta(vr, load_users_map(conn))
        meta["scenario_count"] = len(target_sids)

    return {"version": meta}


@router.put("/versions/{version_id}/scope")
def update_incremental_scope(
    version_id: int,
    payload: UpdateScopeRequest,
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    now_iso = now_utc_iso()
    with db_session(write=True) as conn:
        vr = conn.execute("SELECT * FROM versions WHERE id = ?", (version_id,)).fetchone()
        if vr is None:
            raise HTTPException(status_code=404, detail="Verze nebyla nalezena.")
        if vr["status"] != "open":
            raise HTTPException(status_code=400, detail="Verze je uzavřená, scénáře v ní už nejde měnit.")
        if vr["kind"] != "incremental":
            raise HTTPException(status_code=400, detail="Scénáře jde vybírat jen u přírůstkové verze. Hlavní verze obsahuje všechny.")

        target_sids = list(dict.fromkeys(int(x) for x in payload.scenario_ids))
        if not target_sids:
            raise HTTPException(
                status_code=400,
                detail="Vyberte alespoň jeden scénář, který se má otestovat.",
            )
        ph = ",".join("?" for _ in target_sids)
        valid_rows = conn.execute(
            f"SELECT id, group_id FROM test_scenarios WHERE id IN ({ph}) AND is_archived = 0",
            target_sids,
        ).fetchall()
        group_by_sid = {int(r["id"]): int(r["group_id"]) for r in valid_rows}
        if len(group_by_sid) != len(target_sids):
            raise HTTPException(status_code=400, detail="Některý z vybraných scénářů mezitím někdo archivoval. Zavřete okno a vyberte scénáře znovu.")

        existing_rows = conn.execute(
            """
            SELECT vs.id, vs.scenario_id, s.title,
                   (SELECT COUNT(*) FROM test_executions e WHERE e.version_scenario_id = vs.id) AS exec_count
            FROM version_scenarios vs
            JOIN test_scenarios s ON s.id = vs.scenario_id
            WHERE vs.version_id = ?
            """,
            (version_id,),
        ).fetchall()
        existing_map = {int(r["scenario_id"]): r for r in existing_rows}
        target_set = set(target_sids)

        for sid, row in existing_map.items():
            if sid not in target_set:
                if int(row["exec_count"]) > 0:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Scénář „{row['title']}“ už někdo otestoval, z verze ho nejde odebrat.",
                    )
                conn.execute("DELETE FROM version_scenarios WHERE id = ?", (int(row["id"]),))

        for sid in target_sids:
            if sid not in existing_map:
                gid = group_by_sid[sid]
                vgs = conn.execute(
                    "SELECT * FROM version_group_settings WHERE version_id = ? AND group_id = ?",
                    (version_id, gid),
                ).fetchone()
                conn.execute(
                    """
                    INSERT INTO version_scenarios (
                        version_id, scenario_id, double_check_enabled,
                        slot1_delegate_user_id, slot2_delegate_user_id, added_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        version_id,
                        sid,
                        int(vgs["double_check_enabled"]) if vgs else 0,
                        vgs["slot1_delegate_user_id"] if vgs else None,
                        vgs["slot2_delegate_user_id"] if vgs else None,
                        now_iso,
                    ),
                )

    return {"ok": True, "scenario_count": len(target_sids)}


@router.post("/versions/{version_id}/status")
def transition_version_status(
    version_id: int,
    payload: VersionStatusRequest,
    admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    now_iso = now_utc_iso()
    approved_by: str | None = None
    approved_at: str | None = None

    if payload.status == "deployed":
        approved_by = (payload.approved_by or "").strip()
        approved_at = (payload.approved_at or "").strip()
        if not approved_by:
            raise HTTPException(
                status_code=400,
                detail="Vyplňte, kdo nasazení schválil.",
            )
        try:
            date.fromisoformat(approved_at)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="Vyberte platné datum schválení.",
            )

    with db_session(write=True) as conn:
        vr = conn.execute("SELECT * FROM versions WHERE id = ?", (version_id,)).fetchone()
        if vr is None:
            raise HTTPException(status_code=404, detail="Verze nebyla nalezena.")
        if vr["status"] != "open":
            raise HTTPException(
                status_code=400,
                detail="Verze je uzavřená, její stav už nejde změnit.",
            )

        conn.execute(
            """
            UPDATE versions
            SET status = ?, approved_by = ?, approved_at = ?,
                status_changed_by = ?, status_changed_at = ?, locked_at = ?
            WHERE id = ?
            """,
            (
                payload.status,
                approved_by,
                approved_at,
                int(admin["id"]),
                now_iso,
                now_iso,
                version_id,
            ),
        )

        # Uzavřením hlavní verze se uzavřou i její dosud otevřené přírůstkové verze, a to ve stejném
        # stavu. Souhrnný report hlavní verze se tak po uzavření už nemůže změnit.
        auto_locked_incrementals: list[str] = []
        if vr["kind"] == "main":
            open_children = conn.execute(
                "SELECT id, version_number FROM versions WHERE parent_version_id = ? AND status = 'open'",
                (version_id,),
            ).fetchall()
            for child in open_children:
                conn.execute(
                    """
                    UPDATE versions
                    SET status = ?, approved_by = ?, approved_at = ?,
                        status_changed_by = ?, status_changed_at = ?, locked_at = ?
                    WHERE id = ?
                    """,
                    (
                        payload.status,
                        approved_by,
                        approved_at,
                        int(admin["id"]),
                        now_iso,
                        now_iso,
                        int(child["id"]),
                    ),
                )
                auto_locked_incrementals.append(child["version_number"])

        updated = conn.execute("SELECT * FROM versions WHERE id = ?", (version_id,)).fetchone()
        meta = serialize_version_meta(updated, load_users_map(conn))

    return {"version": meta, "auto_locked_incrementals": auto_locked_incrementals}


@router.put("/versions/{version_id}/groups/{group_id}/settings")
def update_version_group_settings(
    version_id: int,
    group_id: int,
    payload: SettingsUpdateRequest,
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    with db_session(write=True) as conn:
        vr = conn.execute("SELECT * FROM versions WHERE id = ?", (version_id,)).fetchone()
        if vr is None:
            raise HTTPException(status_code=404, detail="Verze nebyla nalezena.")
        if vr["status"] != "open":
            raise HTTPException(status_code=400, detail="Verze je uzavřená, přiřazení testerů už nejde měnit.")

        gr = conn.execute("SELECT id FROM test_groups WHERE id = ?", (group_id,)).fetchone()
        if gr is None:
            raise HTTPException(status_code=404, detail="Skupina nebyla nalezena.")

        _validate_delegates(conn, payload.slot1_delegate_user_id, payload.slot2_delegate_user_id)

        vs_rows = conn.execute(
            """
            SELECT vs.id
            FROM version_scenarios vs
            JOIN test_scenarios s ON s.id = vs.scenario_id
            WHERE vs.version_id = ? AND s.group_id = ?
            """,
            (version_id, group_id),
        ).fetchall()

        if not payload.double_check_enabled:
            _refuse_double_check_off(conn, [int(r["id"]) for r in vs_rows])

        # Verify delegates don't collide with existing opposite-slot executions in this group
        for r in vs_rows:
            _check_delegate_conflict_with_execs(
                conn, int(r["id"]), payload.slot1_delegate_user_id, payload.slot2_delegate_user_id
            )

        conn.execute(
            """
            INSERT INTO version_group_settings (
                version_id, group_id, double_check_enabled,
                slot1_delegate_user_id, slot2_delegate_user_id
            ) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(version_id, group_id) DO UPDATE SET
                double_check_enabled = excluded.double_check_enabled,
                slot1_delegate_user_id = excluded.slot1_delegate_user_id,
                slot2_delegate_user_id = excluded.slot2_delegate_user_id
            """,
            (
                version_id,
                group_id,
                int(payload.double_check_enabled),
                payload.slot1_delegate_user_id,
                payload.slot2_delegate_user_id,
            ),
        )

        # Propagate to all scenarios of this group in this version (including already once-executed)
        for r in vs_rows:
            conn.execute(
                """
                UPDATE version_scenarios
                SET double_check_enabled = ?,
                    slot1_delegate_user_id = ?,
                    slot2_delegate_user_id = ?
                WHERE id = ?
                """,
                (
                    int(payload.double_check_enabled),
                    payload.slot1_delegate_user_id,
                    payload.slot2_delegate_user_id,
                    int(r["id"]),
                ),
            )

    return {"ok": True, "updated_scenarios": len(vs_rows)}


@router.put("/version-scenarios/{vs_id}/settings")
def update_version_scenario_settings(
    vs_id: int,
    payload: SettingsUpdateRequest,
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    with db_session(write=True) as conn:
        vs = conn.execute(
            """
            SELECT vs.*, v.status AS version_status
            FROM version_scenarios vs
            JOIN versions v ON v.id = vs.version_id
            WHERE vs.id = ?
            """,
            (vs_id,),
        ).fetchone()
        if vs is None:
            raise HTTPException(status_code=404, detail="Scénář ve verzi nebyl nalezen.")
        if vs["version_status"] != "open":
            raise HTTPException(status_code=400, detail="Verze je uzavřená, přiřazení testerů už nejde měnit.")

        if not payload.double_check_enabled:
            _refuse_double_check_off(conn, [vs_id])
        _validate_delegates(conn, payload.slot1_delegate_user_id, payload.slot2_delegate_user_id)
        _check_delegate_conflict_with_execs(
            conn, vs_id, payload.slot1_delegate_user_id, payload.slot2_delegate_user_id
        )

        conn.execute(
            """
            UPDATE version_scenarios
            SET double_check_enabled = ?,
                slot1_delegate_user_id = ?,
                slot2_delegate_user_id = ?
            WHERE id = ?
            """,
            (
                int(payload.double_check_enabled),
                payload.slot1_delegate_user_id,
                payload.slot2_delegate_user_id,
                vs_id,
            ),
        )
    return {"ok": True}
