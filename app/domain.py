from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from app.config import DEADLINE_HOURS

PRAGUE_TZ = ZoneInfo("Europe/Prague")

VERSION_STATUS_LABELS = {
    "open": "Otevřená",
    "deployed": "Nasazená (uzamčená)",
    "rejected": "Zamítnutá",
    "withdrawn": "Stažená",
}

VERSION_KIND_LABELS = {
    "main": "Hlavní",
    "incremental": "Přírůstková",
}

RESULT_LABELS = {
    "passed": "Úspěšný",
    "failed": "Neúspěšný",
    "not_testable": "Nelze otestovat",
    "pending": "Neprovedený",
    "blind_waiting": "Čeká na 2. kontrolu",
    "conflict": "Rozpor dvojí kontroly",
}

ROLE_LABELS = {
    "lead": "Hlavní tester",
    "deputy": "Zástup",
    "delegate_lead": "Ad hoc delegát (za hlavního)",
    "delegate_deputy": "Ad hoc delegát (za zástup)",
}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def now_utc_iso() -> str:
    return now_utc().strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    val = value.strip()
    if val.endswith("Z"):
        val = val[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(val)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def add_hours_iso(iso_str: str, hours: int = DEADLINE_HOURS) -> str:
    base = parse_utc_iso(iso_str) or now_utc()
    return (base + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


def format_cz_datetime(iso_str: str | None) -> str:
    dt = parse_utc_iso(iso_str)
    if dt is None:
        return ""
    return dt.astimezone(PRAGUE_TZ).strftime("%d.%m.%Y %H:%M")


def format_cz_date(date_str: str | None) -> str:
    if not date_str:
        return ""
    try:
        if "T" in date_str:
            dt = parse_utc_iso(date_str)
            return dt.astimezone(PRAGUE_TZ).strftime("%d.%m.%Y") if dt else date_str
        parts = date_str.split("-")
        if len(parts) == 3:
            return f"{parts[2]}.{parts[1]}.{parts[0]}"
    except Exception:
        pass
    return date_str


def load_users_map(conn: sqlite3.Connection) -> dict[int, dict[str, Any]]:
    rows = conn.execute(
        "SELECT id, username, full_name, is_admin, is_tester, is_supervisor, can_edit_confirmed_results, is_active FROM users"
    ).fetchall()
    return {
        int(r["id"]): {
            "id": int(r["id"]),
            "username": r["username"],
            "full_name": r["full_name"],
            "is_admin": bool(r["is_admin"]),
            "is_tester": bool(r["is_tester"]),
            "is_supervisor": bool(r["is_supervisor"]),
            "can_edit_confirmed_results": bool(r["can_edit_confirmed_results"]),
            "is_active": bool(r["is_active"]),
        }
        for r in rows
    }


def _brief_user(users_map: dict[int, dict[str, Any]], user_id: int | None) -> dict[str, Any] | None:
    if user_id is None:
        return None
    u = users_map.get(int(user_id))
    if not u:
        return None
    return {
        "id": u["id"],
        "username": u["username"],
        "full_name": u["full_name"],
        "is_active": u["is_active"],
    }


def load_group_deputies_map(conn: sqlite3.Connection) -> dict[int, list[int]]:
    rows = conn.execute(
        "SELECT group_id, user_id FROM group_deputies ORDER BY group_id, user_id"
    ).fetchall()
    out: dict[int, list[int]] = {}
    for r in rows:
        out.setdefault(int(r["group_id"]), []).append(int(r["user_id"]))
    return out


def load_vgs_map(conn: sqlite3.Connection, version_ids: list[int]) -> dict[tuple[int, int], sqlite3.Row]:
    if not version_ids:
        return {}
    placeholders = ",".join("?" for _ in version_ids)
    rows = conn.execute(
        f"SELECT * FROM version_group_settings WHERE version_id IN ({placeholders})",
        version_ids,
    ).fetchall()
    return {(int(r["version_id"]), int(r["group_id"])): r for r in rows}


def load_executions_bundle(
    conn: sqlite3.Connection, vs_ids: list[int]
) -> tuple[dict[int, list[sqlite3.Row]], dict[int, list[sqlite3.Row]], dict[int, list[sqlite3.Row]]]:
    execs_by_vs: dict[int, list[sqlite3.Row]] = {}
    attachments_by_exec: dict[int, list[sqlite3.Row]] = {}
    history_by_vs: dict[int, list[sqlite3.Row]] = {}
    if not vs_ids:
        return execs_by_vs, attachments_by_exec, history_by_vs

    placeholders = ",".join("?" for _ in vs_ids)
    exec_rows = conn.execute(
        f"SELECT * FROM test_executions WHERE version_scenario_id IN ({placeholders}) ORDER BY slot ASC",
        vs_ids,
    ).fetchall()
    exec_ids: list[int] = []
    for er in exec_rows:
        execs_by_vs.setdefault(int(er["version_scenario_id"]), []).append(er)
        exec_ids.append(int(er["id"]))

    if exec_ids:
        ep = ",".join("?" for _ in exec_ids)
        att_rows = conn.execute(
            f"SELECT * FROM test_attachments WHERE execution_id IN ({ep}) ORDER BY id ASC",
            exec_ids,
        ).fetchall()
        for ar in att_rows:
            attachments_by_exec.setdefault(int(ar["execution_id"]), []).append(ar)

    hist_rows = conn.execute(
        f"SELECT * FROM execution_history WHERE version_scenario_id IN ({placeholders}) ORDER BY changed_at DESC, id DESC",
        vs_ids,
    ).fetchall()
    for hr in hist_rows:
        history_by_vs.setdefault(int(hr["version_scenario_id"]), []).append(hr)

    return execs_by_vs, attachments_by_exec, history_by_vs


def _serialize_attachment(ar: sqlite3.Row, users_map: dict[int, dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": int(ar["id"]),
        "execution_id": int(ar["execution_id"]),
        "original_filename": ar["original_filename"],
        "content_type": ar["content_type"],
        "size_bytes": int(ar["size_bytes"]),
        "uploaded_by": _brief_user(users_map, ar["uploaded_by_user_id"]),
        "uploaded_at": ar["uploaded_at"],
        "uploaded_at_cz": format_cz_datetime(ar["uploaded_at"]),
        "url": f"/api/attachments/{int(ar['id'])}",
    }


def _serialize_execution(
    er: sqlite3.Row,
    attachments_by_exec: dict[int, list[sqlite3.Row]],
    users_map: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    exec_id = int(er["id"])
    return {
        "id": exec_id,
        "version_scenario_id": int(er["version_scenario_id"]),
        "slot": int(er["slot"]),
        "executed_by": _brief_user(users_map, er["executed_by_user_id"]),
        "executed_by_user_id": int(er["executed_by_user_id"]),
        "executed_role": er["executed_role"],
        "executed_role_label": ROLE_LABELS.get(er["executed_role"], er["executed_role"]),
        "result": er["result"],
        "result_label": RESULT_LABELS.get(er["result"], er["result"]),
        "note": er["note"] or "",
        "hd_link": er["hd_link"],
        "is_blocker": bool(er["is_blocker"]),
        "executed_at": er["executed_at"],
        "executed_at_cz": format_cz_datetime(er["executed_at"]),
        "updated_at": er["updated_at"],
        "updated_at_cz": format_cz_datetime(er["updated_at"]),
        "attachments": [
            _serialize_attachment(ar, users_map) for ar in attachments_by_exec.get(exec_id, [])
        ],
    }


def _serialize_history(hr: sqlite3.Row, users_map: dict[int, dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": int(hr["id"]),
        "version_scenario_id": int(hr["version_scenario_id"]),
        "execution_id": hr["execution_id"],
        "change_type": hr["change_type"],
        "changed_by": _brief_user(users_map, hr["changed_by_user_id"]),
        "changed_at": hr["changed_at"],
        "changed_at_cz": format_cz_datetime(hr["changed_at"]),
        "old_result": hr["old_result"],
        "old_result_label": RESULT_LABELS.get(hr["old_result"], hr["old_result"]) if hr["old_result"] else None,
        "old_note": hr["old_note"],
        "old_hd_link": hr["old_hd_link"],
        "old_is_blocker": bool(hr["old_is_blocker"]) if hr["old_is_blocker"] is not None else None,
        "new_result": hr["new_result"],
        "new_result_label": RESULT_LABELS.get(hr["new_result"], hr["new_result"]) if hr["new_result"] else None,
        "new_note": hr["new_note"],
        "new_hd_link": hr["new_hd_link"],
        "new_is_blocker": bool(hr["new_is_blocker"]) if hr["new_is_blocker"] is not None else None,
        "reason": hr["reason"] or "",
    }


def get_effective_delegates(
    vs_row: sqlite3.Row,
    vgs_row: sqlite3.Row | None,
) -> tuple[int | None, int | None]:
    slot1_del = vs_row["slot1_delegate_user_id"]
    if slot1_del is None and vgs_row is not None:
        slot1_del = vgs_row["slot1_delegate_user_id"]
    slot2_del = vs_row["slot2_delegate_user_id"]
    if slot2_del is None and vgs_row is not None:
        slot2_del = vgs_row["slot2_delegate_user_id"]
    return (
        int(slot1_del) if slot1_del is not None else None,
        int(slot2_del) if slot2_del is not None else None,
    )


def evaluate_version_scenario(
    vs_row: sqlite3.Row,
    version_row: sqlite3.Row,
    group_row: sqlite3.Row,
    scenario_row: sqlite3.Row,
    deputy_ids: list[int],
    executions: list[sqlite3.Row],
    attachments_by_exec: dict[int, list[sqlite3.Row]],
    history_rows: list[sqlite3.Row],
    users_map: dict[int, dict[str, Any]],
    vgs_row: sqlite3.Row | None = None,
    viewer_user: dict[str, Any] | None = None,
    mode: str = "public",
    reference_now: datetime | None = None,
) -> dict[str, Any]:
    ref_now = reference_now or now_utc()
    double_check = bool(vs_row["double_check_enabled"])
    lead_id = int(group_row["lead_tester_id"]) if group_row["lead_tester_id"] is not None else None
    deputy_set = {int(uid) for uid in deputy_ids}

    slot1_del, slot2_del = get_effective_delegates(vs_row, vgs_row)

    slot1_exec = next((e for e in executions if int(e["slot"]) == 1), None)
    slot2_exec = next((e for e in executions if int(e["slot"]) == 2), None)

    slot1_allowed: set[int] = set()
    if slot1_del is not None:
        slot1_allowed = {slot1_del}
    elif lead_id is not None:
        slot1_allowed = {lead_id}

    slot2_allowed: set[int] = set()
    if slot2_del is not None:
        slot2_allowed = {slot2_del}
    else:
        slot2_allowed = {uid for uid in deputy_set if uid not in slot1_allowed}

    # Ensure same user cannot occupy both slots in double-check mode.
    if double_check:
        if slot1_exec is not None:
            slot2_allowed.discard(int(slot1_exec["executed_by_user_id"]))
        if slot2_exec is not None:
            slot1_allowed.discard(int(slot2_exec["executed_by_user_id"]))

    admin_override = (
        bool(vs_row["admin_blocker_override"])
        if vs_row["admin_blocker_override"] is not None
        else None
    )

    is_blind_hidden = double_check and len(executions) == 1
    has_conflict = False
    conflict_resolved = False
    conflict_decider_ids: list[int] = []
    conflict_decider_label: str | None = None
    waiting_for_role: str | None = None
    waiting_for_users: list[dict[str, Any]] = []

    effective_status = "pending"
    effective_hd_link: str | None = None
    effective_is_blocker = False
    base_is_blocker = False
    effective_note = ""

    if not double_check:
        if len(executions) == 0:
            effective_status = "pending"
        else:
            # Prefer latest updated execution if somehow both exist (e.g. turned off double-check later)
            primary = executions[0]
            if len(executions) == 2:
                # If conflict was resolved use resolution; otherwise slot 1
                if vs_row["resolved_result"]:
                    effective_status = vs_row["resolved_result"]
                    effective_hd_link = vs_row["resolved_hd_link"]
                    base_is_blocker = bool(vs_row["resolved_is_blocker"]) if effective_status == "failed" else False
                    effective_note = vs_row["resolved_note"] or ""
                else:
                    primary = slot1_exec or executions[0]
                    effective_status = primary["result"]
                    effective_hd_link = primary["hd_link"]
                    base_is_blocker = bool(primary["is_blocker"]) if effective_status == "failed" else False
                    effective_note = primary["note"] or ""
            else:
                effective_status = primary["result"]
                effective_hd_link = primary["hd_link"]
                base_is_blocker = bool(primary["is_blocker"]) if effective_status == "failed" else False
                effective_note = primary["note"] or ""

            if effective_status == "failed":
                effective_is_blocker = admin_override if admin_override is not None else base_is_blocker
            else:
                effective_is_blocker = False
    else:
        if len(executions) == 0:
            effective_status = "pending"
        elif len(executions) == 1:
            effective_status = "blind_waiting"
            if slot1_exec is None:
                waiting_for_role = "delegate_lead" if slot1_del is not None else "lead"
                waiting_for_users = [
                    u for uid in sorted(slot1_allowed) if (u := _brief_user(users_map, uid)) is not None
                ]
            else:
                waiting_for_role = "delegate_deputy" if slot2_del is not None else "deputy"
                waiting_for_users = [
                    u for uid in sorted(slot2_allowed) if (u := _brief_user(users_map, uid)) is not None
                ]
        else:
            assert slot1_exec is not None and slot2_exec is not None
            agreed = (slot1_exec["result"] == slot2_exec["result"]) and (
                slot1_exec["result"] != "failed"
                or bool(slot1_exec["is_blocker"]) == bool(slot2_exec["is_blocker"])
            )
            if agreed:
                effective_status = slot1_exec["result"]
                effective_hd_link = slot1_exec["hd_link"] or slot2_exec["hd_link"]
                base_is_blocker = bool(slot1_exec["is_blocker"]) if effective_status == "failed" else False
                effective_note = slot1_exec["note"] or slot2_exec["note"] or ""
                if effective_status == "failed":
                    effective_is_blocker = admin_override if admin_override is not None else base_is_blocker
                else:
                    effective_is_blocker = False
            else:
                has_conflict = True
                if slot1_exec["executed_role"] == "delegate_lead":
                    deciders: set[int] = set(deputy_set)
                    if slot2_exec["executed_role"] == "deputy":
                        deciders.add(int(slot2_exec["executed_by_user_id"]))
                    if not deciders and lead_id is not None:
                        deciders.add(lead_id)
                    conflict_decider_ids = sorted(deciders)
                    conflict_decider_label = "Oficiálně nastavený zástup"
                else:
                    decider_id = lead_id if lead_id is not None else int(slot1_exec["executed_by_user_id"])
                    conflict_decider_ids = [decider_id]
                    conflict_decider_label = "Hlavní tester"

                if vs_row["resolved_result"]:
                    conflict_resolved = True
                    effective_status = vs_row["resolved_result"]
                    effective_hd_link = vs_row["resolved_hd_link"]
                    base_is_blocker = bool(vs_row["resolved_is_blocker"]) if effective_status == "failed" else False
                    effective_note = vs_row["resolved_note"] or ""
                    if effective_status == "failed":
                        effective_is_blocker = admin_override if admin_override is not None else base_is_blocker
                    else:
                        effective_is_blocker = False
                else:
                    effective_status = "conflict"
                    effective_is_blocker = False
                    effective_hd_link = None

    due_dt = parse_utc_iso(version_row["due_at"])
    is_open = version_row["status"] == "open"
    is_incomplete = effective_status in ("pending", "blind_waiting", "conflict")
    is_overdue = bool(is_open and is_incomplete and due_dt is not None and ref_now > due_dt)
    overdue_hours = 0
    if is_overdue and due_dt is not None:
        overdue_hours = max(1, int((ref_now - due_dt).total_seconds() // 3600))

    # Viewer permissions
    viewer_id = int(viewer_user["id"]) if viewer_user else None
    viewer_is_admin = bool(viewer_user["is_admin"]) if viewer_user else False
    viewer_is_tester = bool(viewer_user["is_tester"]) if viewer_user else False
    viewer_can_edit = bool(viewer_user["can_edit_confirmed_results"]) if viewer_user else False

    viewer_can_execute = False
    viewer_execute_slot: int | None = None
    viewer_execute_role: str | None = None
    viewer_has_executed = False
    if viewer_id is not None:
        viewer_has_executed = any(int(e["executed_by_user_id"]) == viewer_id for e in executions)
        is_explicit_delegate = viewer_id in {slot1_del, slot2_del}
        if is_open and (viewer_is_tester or is_explicit_delegate) and not viewer_has_executed:
            if not double_check and len(executions) == 0:
                if viewer_id in slot1_allowed:
                    viewer_can_execute = True
                    viewer_execute_slot = 1
                    viewer_execute_role = "delegate_lead" if slot1_del == viewer_id else "lead"
                elif viewer_id in slot2_allowed:
                    viewer_can_execute = True
                    viewer_execute_slot = 2
                    viewer_execute_role = "delegate_deputy" if slot2_del == viewer_id else "deputy"
            elif double_check and len(executions) < 2:
                if slot1_exec is None and viewer_id in slot1_allowed:
                    viewer_can_execute = True
                    viewer_execute_slot = 1
                    viewer_execute_role = "delegate_lead" if slot1_del == viewer_id else "lead"
                elif slot2_exec is None and viewer_id in slot2_allowed:
                    viewer_can_execute = True
                    viewer_execute_slot = 2
                    viewer_execute_role = "delegate_deputy" if slot2_del == viewer_id else "deputy"

    viewer_can_resolve_conflict = bool(
        is_open
        and has_conflict
        and not conflict_resolved
        and viewer_id is not None
        and viewer_id in conflict_decider_ids
    )

    viewer_can_reclassify_blocker = bool(
        is_open
        and viewer_is_admin
        and not is_blind_hidden
        and effective_status == "failed"
    )

    # STRICT BLIND MASKING
    serialized_execs: list[dict[str, Any]] = []
    serialized_history: list[dict[str, Any]] = []
    blind_completed_by_names: list[str] = []

    if is_blind_hidden:
        single_exec = executions[0]
        owner_id = int(single_exec["executed_by_user_id"])
        owner_user = users_map.get(owner_id)
        if owner_user:
            blind_completed_by_names.append(owner_user["full_name"])
        if mode == "self" and viewer_id == owner_id:
            serialized_execs = [_serialize_execution(single_exec, attachments_by_exec, users_map)]
            # Only expose history rows for their own execution if any
            serialized_history = [
                _serialize_history(hr, users_map)
                for hr in history_rows
                if hr["execution_id"] is not None and int(hr["execution_id"]) == int(single_exec["id"])
            ]
        else:
            # NEVER leak result, note, hd_link, is_blocker, attachments, or history!
            serialized_execs = []
            serialized_history = []
    else:
        serialized_execs = [
            _serialize_execution(er, attachments_by_exec, users_map) for er in executions
        ]
        serialized_history = [_serialize_history(hr, users_map) for hr in history_rows]

    # Attach viewer edit flag per visible execution
    for ex in serialized_execs:
        ex["viewer_can_edit"] = bool(is_open and viewer_can_edit)

    resolution = None
    if has_conflict and conflict_resolved and not is_blind_hidden:
        resolution = {
            "result": vs_row["resolved_result"],
            "result_label": RESULT_LABELS.get(vs_row["resolved_result"], vs_row["resolved_result"]),
            "hd_link": vs_row["resolved_hd_link"],
            "is_blocker": bool(vs_row["resolved_is_blocker"]),
            "note": vs_row["resolved_note"] or "",
            "resolved_by": _brief_user(users_map, vs_row["resolved_by_user_id"]),
            "resolved_at": vs_row["resolved_at"],
            "resolved_at_cz": format_cz_datetime(vs_row["resolved_at"]),
        }

    return {
        "id": int(vs_row["id"]),
        "version_id": int(version_row["id"]),
        "version_number": version_row["version_number"],
        "version_kind": version_row["kind"],
        "version_status": version_row["status"],
        "version_due_at": version_row["due_at"],
        "version_due_at_cz": format_cz_datetime(version_row["due_at"]),
        "group_id": int(group_row["id"]),
        "group_name": group_row["name"],
        "group_sort_order": int(group_row["sort_order"]),
        "group_lead_tester": _brief_user(users_map, lead_id),
        "group_deputies": [
            u for uid in deputy_ids if (u := _brief_user(users_map, uid)) is not None
        ],
        "scenario_id": int(scenario_row["id"]),
        "scenario_title": scenario_row["title"],
        "scenario_description": scenario_row["description"] or "",
        "scenario_steps": scenario_row["steps"] or "",
        "scenario_expected_result": scenario_row["expected_result"] or "",
        "scenario_is_archived": bool(scenario_row["is_archived"]),
        "scenario_sort_order": int(scenario_row["sort_order"]),
        "double_check_enabled": double_check,
        "slot1_delegate": _brief_user(users_map, slot1_del),
        "slot2_delegate": _brief_user(users_map, slot2_del),
        "slot1_delegate_own": _brief_user(users_map, vs_row["slot1_delegate_user_id"]),
        "slot2_delegate_own": _brief_user(users_map, vs_row["slot2_delegate_user_id"]),
        "completed_slots": len(executions),
        "required_slots": 2 if double_check else 1,
        "is_blind_hidden": is_blind_hidden,
        "blind_completed_by_names": blind_completed_by_names if (viewer_is_admin or mode == "self") else [],
        "waiting_for_role": waiting_for_role,
        "waiting_for_users": waiting_for_users if (viewer_is_admin or viewer_is_tester) else [],
        "effective_status": effective_status,
        "effective_status_label": RESULT_LABELS.get(effective_status, effective_status),
        "effective_hd_link": effective_hd_link,
        "effective_is_blocker": effective_is_blocker,
        "admin_blocker_override": admin_override if not is_blind_hidden else None,
        "effective_note": effective_note if not is_blind_hidden else "",
        "is_overdue": is_overdue,
        "overdue_hours": overdue_hours,
        "has_conflict": has_conflict,
        "conflict_resolved": conflict_resolved,
        "conflict_decider_label": conflict_decider_label,
        "conflict_deciders": [
            u for uid in conflict_decider_ids if (u := _brief_user(users_map, uid)) is not None
        ],
        "resolution": resolution,
        "executions": serialized_execs,
        "history": serialized_history,
        "viewer_can_execute": viewer_can_execute,
        "viewer_execute_slot": viewer_execute_slot,
        "viewer_execute_role": viewer_execute_role,
        "viewer_has_executed": viewer_has_executed,
        "viewer_can_resolve_conflict": viewer_can_resolve_conflict,
        "viewer_can_reclassify_blocker": viewer_can_reclassify_blocker,
        "viewer_can_edit_confirmed": bool(is_open and viewer_can_edit and not is_blind_hidden and len(executions) > 0),
        "added_at": vs_row["added_at"],
        "added_at_cz": format_cz_datetime(vs_row["added_at"]),
    }


def _empty_counts() -> dict[str, int]:
    return {
        "total": 0,
        "passed": 0,
        "failed": 0,
        "blockers": 0,
        "not_testable": 0,
        "pending": 0,
        "blind_waiting": 0,
        "conflicts": 0,
        "overdue": 0,
    }


def _add_item_to_counts(counts: dict[str, int], status: str, is_blocker: bool, is_overdue: bool) -> None:
    counts["total"] += 1
    if status == "passed":
        counts["passed"] += 1
    elif status == "failed":
        counts["failed"] += 1
        if is_blocker:
            counts["blockers"] += 1
    elif status == "not_testable":
        counts["not_testable"] += 1
    elif status == "blind_waiting":
        counts["pending"] += 1
        counts["blind_waiting"] += 1
    elif status == "conflict":
        counts["pending"] += 1
        counts["conflicts"] += 1
    else:
        counts["pending"] += 1
    if is_overdue:
        counts["overdue"] += 1


def serialize_version_meta(row: sqlite3.Row, users_map: dict[int, dict[str, Any]], ref_now: datetime | None = None) -> dict[str, Any]:
    now = ref_now or now_utc()
    due_dt = parse_utc_iso(row["due_at"])
    is_past_due = row["status"] == "open" and due_dt is not None and now > due_dt
    return {
        "id": int(row["id"]),
        "version_number": row["version_number"],
        "kind": row["kind"],
        "kind_label": VERSION_KIND_LABELS.get(row["kind"], row["kind"]),
        "parent_version_id": int(row["parent_version_id"]) if row["parent_version_id"] is not None else None,
        "note": row["note"] or "",
        "status": row["status"],
        "status_label": VERSION_STATUS_LABELS.get(row["status"], row["status"]),
        "created_by": _brief_user(users_map, row["created_by"]),
        "created_at": row["created_at"],
        "created_at_cz": format_cz_datetime(row["created_at"]),
        "due_at": row["due_at"],
        "due_at_cz": format_cz_datetime(row["due_at"]),
        "is_past_due": is_past_due,
        "approved_by": row["approved_by"],
        "approved_at": row["approved_at"],
        "approved_at_cz": format_cz_date(row["approved_at"]),
        "status_changed_by": _brief_user(users_map, row["status_changed_by"]),
        "status_changed_at": row["status_changed_at"],
        "status_changed_at_cz": format_cz_datetime(row["status_changed_at"]),
        "locked_at": row["locked_at"],
        "locked_at_cz": format_cz_datetime(row["locked_at"]),
    }


def load_version_scenarios_evaluated(
    conn: sqlite3.Connection,
    version_rows: list[sqlite3.Row],
    users_map: dict[int, dict[str, Any]],
    deputies_map: dict[int, list[int]],
    viewer_user: dict[str, Any] | None,
    mode: str = "public",
    reference_now: datetime | None = None,
) -> list[dict[str, Any]]:
    if not version_rows:
        return []
    version_ids = [int(v["id"]) for v in version_rows]
    version_by_id = {int(v["id"]): v for v in version_rows}
    placeholders = ",".join("?" for _ in version_ids)

    vs_rows = conn.execute(
        f"""
        SELECT vs.*, s.group_id AS s_group_id
        FROM version_scenarios vs
        JOIN test_scenarios s ON s.id = vs.scenario_id
        WHERE vs.version_id IN ({placeholders})
        ORDER BY vs.id ASC
        """,
        version_ids,
    ).fetchall()
    if not vs_rows:
        return []

    scenario_ids = list({int(r["scenario_id"]) for r in vs_rows})
    group_ids = list({int(r["s_group_id"]) for r in vs_rows})
    vs_ids = [int(r["id"]) for r in vs_rows]

    sp = ",".join("?" for _ in scenario_ids)
    scenario_rows = {
        int(r["id"]): r
        for r in conn.execute(f"SELECT * FROM test_scenarios WHERE id IN ({sp})", scenario_ids).fetchall()
    }
    gp = ",".join("?" for _ in group_ids)
    group_rows = {
        int(r["id"]): r
        for r in conn.execute(f"SELECT * FROM test_groups WHERE id IN ({gp})", group_ids).fetchall()
    }
    vgs_map = load_vgs_map(conn, version_ids)
    execs_by_vs, atts_by_exec, hist_by_vs = load_executions_bundle(conn, vs_ids)

    items: list[dict[str, Any]] = []
    for vs in vs_rows:
        vid = int(vs["version_id"])
        sid = int(vs["scenario_id"])
        sr = scenario_rows[sid]
        gid = int(sr["group_id"])
        gr = group_rows[gid]
        vr = version_by_id[vid]
        vgs = vgs_map.get((vid, gid))
        items.append(
            evaluate_version_scenario(
                vs_row=vs,
                version_row=vr,
                group_row=gr,
                scenario_row=sr,
                deputy_ids=deputies_map.get(gid, []),
                executions=execs_by_vs.get(int(vs["id"]), []),
                attachments_by_exec=atts_by_exec,
                history_rows=hist_by_vs.get(int(vs["id"]), []),
                users_map=users_map,
                vgs_row=vgs,
                viewer_user=viewer_user,
                mode=mode,
                reference_now=reference_now,
            )
        )
    items.sort(key=lambda x: (x["group_sort_order"], x["group_name"].lower(), x["scenario_sort_order"], x["scenario_id"]))
    return items


def _combined_item_state(
    main_item: dict[str, Any] | None,
    active_inc_items: list[dict[str, Any]],
) -> dict[str, Any]:
    if active_inc_items:
        # Check open incrementals first for active issues or pending retests
        open_incs = [it for it in active_inc_items if it["version_status"] == "open"]
        blockers = [it for it in open_incs if it["effective_status"] == "failed" and it["effective_is_blocker"]]
        if blockers:
            chosen = blockers[-1]
            return {"item": chosen, "source": "incremental", "retest_in": chosen["version_number"]}
        conflicts = [it for it in open_incs if it["effective_status"] == "conflict"]
        if conflicts:
            chosen = conflicts[-1]
            return {"item": chosen, "source": "incremental", "retest_in": chosen["version_number"]}
        pendings = [it for it in open_incs if it["effective_status"] in ("pending", "blind_waiting")]
        if pendings:
            # Prefer overdue pending if any
            overdue_p = [it for it in pendings if it["is_overdue"]]
            chosen = overdue_p[-1] if overdue_p else pendings[-1]
            return {"item": chosen, "source": "incremental", "retest_in": chosen["version_number"]}
        chosen = active_inc_items[-1]
        return {"item": chosen, "source": "incremental", "retest_in": chosen["version_number"]}
    assert main_item is not None
    return {"item": main_item, "source": "main", "retest_in": None}


def build_dashboard_data(
    conn: sqlite3.Connection,
    viewer_user: dict[str, Any] | None,
    main_version_id: int | None = None,
) -> dict[str, Any]:
    ref_now = now_utc()
    users_map = load_users_map(conn)
    deputies_map = load_group_deputies_map(conn)

    if main_version_id is not None:
        main_row = conn.execute(
            "SELECT * FROM versions WHERE id = ? AND kind = 'main'", (main_version_id,)
        ).fetchone()
    else:
        main_row = conn.execute(
            "SELECT * FROM versions WHERE kind = 'main' AND status = 'open' ORDER BY created_at DESC, id DESC LIMIT 1"
        ).fetchone()
        if main_row is None:
            main_row = conn.execute(
                "SELECT * FROM versions WHERE kind = 'main' ORDER BY created_at DESC, id DESC LIMIT 1"
            ).fetchone()

    if main_row is None:
        return {
            "has_version": False,
            "main_version": None,
            "incremental_versions": [],
            "combined_counts": _empty_counts(),
            "groups": [],
            "pending_items": [],
            "conflicts": [],
            "group_settings": {},
        }

    inc_rows = conn.execute(
        "SELECT * FROM versions WHERE parent_version_id = ? ORDER BY created_at ASC, id ASC",
        (int(main_row["id"]),),
    ).fetchall()
    all_version_rows = [main_row, *inc_rows]

    all_items = load_version_scenarios_evaluated(
        conn,
        all_version_rows,
        users_map,
        deputies_map,
        viewer_user=viewer_user,
        mode="public",
        reference_now=ref_now,
    )

    items_by_version: dict[int, list[dict[str, Any]]] = {int(v["id"]): [] for v in all_version_rows}
    for it in all_items:
        items_by_version.setdefault(it["version_id"], []).append(it)

    main_meta = serialize_version_meta(main_row, users_map, ref_now)
    main_counts = _empty_counts()
    for it in items_by_version.get(main_meta["id"], []):
        _add_item_to_counts(main_counts, it["effective_status"], it["effective_is_blocker"], it["is_overdue"])
    main_meta["counts"] = main_counts
    main_meta["group_count"] = len({it["group_id"] for it in items_by_version.get(main_meta["id"], [])})

    inc_metas: list[dict[str, Any]] = []
    inc_order_by_id: dict[int, int] = {}
    for idx, ir in enumerate(inc_rows):
        im = serialize_version_meta(ir, users_map, ref_now)
        ic = _empty_counts()
        i_items = items_by_version.get(im["id"], [])
        for it in i_items:
            _add_item_to_counts(ic, it["effective_status"], it["effective_is_blocker"], it["is_overdue"])
        im["counts"] = ic
        im["group_count"] = len({it["group_id"] for it in i_items})
        inc_metas.append(im)
        inc_order_by_id[im["id"]] = idx

    # Build combined view across main + non-rejected/non-withdrawn incrementals
    active_inc_ids = {im["id"] for im in inc_metas if im["status"] in ("open", "deployed")}
    scenario_bucket: dict[int, dict[str, Any]] = {}
    for it in all_items:
        sid = it["scenario_id"]
        entry = scenario_bucket.setdefault(
            sid,
            {
                "group_id": it["group_id"],
                "group_name": it["group_name"],
                "group_sort_order": it["group_sort_order"],
                "group_lead_tester": it["group_lead_tester"],
                "group_deputies": it["group_deputies"],
                "scenario_id": sid,
                "scenario_title": it["scenario_title"],
                "scenario_sort_order": it["scenario_sort_order"],
                "scenario_is_archived": it["scenario_is_archived"],
                "main_item": None,
                "incremental_items": [],
            },
        )
        if it["version_id"] == main_meta["id"]:
            entry["main_item"] = it
        else:
            entry["incremental_items"].append(it)

    groups_dict: dict[int, dict[str, Any]] = {}
    combined_counts = _empty_counts()
    for entry in scenario_bucket.values():
        gid = entry["group_id"]
        g = groups_dict.setdefault(
            gid,
            {
                "group_id": gid,
                "group_name": entry["group_name"],
                "group_sort_order": entry["group_sort_order"],
                "lead_tester": entry["group_lead_tester"],
                "deputies": entry["group_deputies"],
                "counts": _empty_counts(),
                "main_counts": _empty_counts(),
                "scenarios": [],
            },
        )
        entry["incremental_items"].sort(key=lambda x: inc_order_by_id.get(x["version_id"], 999))
        active_incs = [it for it in entry["incremental_items"] if it["version_id"] in active_inc_ids]
        combined = _combined_item_state(entry["main_item"], active_incs)
        c_item = combined["item"]

        _add_item_to_counts(g["counts"], c_item["effective_status"], c_item["effective_is_blocker"], c_item["is_overdue"])
        _add_item_to_counts(combined_counts, c_item["effective_status"], c_item["effective_is_blocker"], c_item["is_overdue"])
        if entry["main_item"] is not None:
            mi = entry["main_item"]
            _add_item_to_counts(g["main_counts"], mi["effective_status"], mi["effective_is_blocker"], mi["is_overdue"])

        g["scenarios"].append(
            {
                "scenario_id": entry["scenario_id"],
                "scenario_title": entry["scenario_title"],
                "scenario_sort_order": entry["scenario_sort_order"],
                "scenario_is_archived": entry["scenario_is_archived"],
                "combined_source": combined["source"],
                "combined_version_number": combined["retest_in"] or main_meta["version_number"],
                "combined": c_item,
                "main_item": entry["main_item"],
                "incremental_items": entry["incremental_items"],
            }
        )

    groups_list = sorted(groups_dict.values(), key=lambda x: (x["group_sort_order"], x["group_name"].lower()))
    for g in groups_list:
        g["scenarios"].sort(key=lambda s: (s["scenario_sort_order"], s["scenario_id"]))

    # Group settings for main + incrementals (for admin quick drawer/modal reference)
    vgs_map = load_vgs_map(conn, [int(v["id"]) for v in all_version_rows])
    group_settings: dict[str, dict[str, Any]] = {}
    for (vid, gid), row in vgs_map.items():
        group_settings[f"{vid}:{gid}"] = {
            "version_id": vid,
            "group_id": gid,
            "double_check_enabled": bool(row["double_check_enabled"]),
            "slot1_delegate": _brief_user(users_map, row["slot1_delegate_user_id"]),
            "slot2_delegate": _brief_user(users_map, row["slot2_delegate_user_id"]),
        }

    # Pending items & conflicts across main + incrementals (for PDF & quick panels)
    pending_items = [
        it for it in all_items if it["effective_status"] in ("pending", "blind_waiting", "conflict")
    ]
    pending_items.sort(
        key=lambda x: (
            0 if x["is_overdue"] else 1,
            0 if x["version_id"] == main_meta["id"] else 1,
            x["version_number"],
            x["group_sort_order"],
            x["scenario_sort_order"],
        )
    )
    conflicts = [it for it in all_items if it["has_conflict"]]

    return {
        "has_version": True,
        "generated_at": ref_now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generated_at_cz": format_cz_datetime(ref_now.strftime("%Y-%m-%dT%H:%M:%SZ")),
        "main_version": main_meta,
        "incremental_versions": inc_metas,
        "combined_counts": combined_counts,
        "groups": groups_list,
        "version_items": {str(vid): items for vid, items in items_by_version.items()},
        "pending_items": pending_items,
        "conflicts": conflicts,
        "group_settings": group_settings,
    }


def can_view_attachment(conn: sqlite3.Connection, attachment_id: int, user: dict[str, Any]) -> tuple[bool, sqlite3.Row | None]:
    row = conn.execute(
        """
        SELECT a.*, e.version_scenario_id, e.executed_by_user_id,
               vs.double_check_enabled,
               (SELECT COUNT(*) FROM test_executions e2 WHERE e2.version_scenario_id = vs.id) AS exec_count
        FROM test_attachments a
        JOIN test_executions e ON e.id = a.execution_id
        JOIN version_scenarios vs ON vs.id = e.version_scenario_id
        WHERE a.id = ?
        """,
        (attachment_id,),
    ).fetchone()
    if row is None:
        return False, None

    is_blind_hidden = bool(row["double_check_enabled"]) and int(row["exec_count"]) == 1
    if is_blind_hidden and int(user["id"]) != int(row["executed_by_user_id"]):
        return False, row
    return True, row


def compute_user_queue_badges(conn: sqlite3.Connection, user: dict[str, Any]) -> tuple[int, int]:
    if not user["is_tester"] and not user["is_admin"]:
        # Still check if explicitly delegated somewhere
        uid = int(user["id"])
        has_del = conn.execute(
            """
            SELECT 1 FROM version_scenarios vs
            JOIN versions v ON v.id = vs.version_id
            WHERE v.status = 'open' AND (vs.slot1_delegate_user_id = ? OR vs.slot2_delegate_user_id = ?)
            LIMIT 1
            """,
            (uid, uid),
        ).fetchone()
        if not has_del:
            return 0, 0

    open_versions = conn.execute(
        "SELECT * FROM versions WHERE status = 'open' ORDER BY created_at DESC"
    ).fetchall()
    if not open_versions:
        return 0, 0
    users_map = load_users_map(conn)
    deputies_map = load_group_deputies_map(conn)
    items = load_version_scenarios_evaluated(
        conn, open_versions, users_map, deputies_map, viewer_user=user, mode="public"
    )
    pending_count = sum(1 for it in items if it["viewer_can_execute"])
    conflicts_count = sum(1 for it in items if it["viewer_can_resolve_conflict"])
    return pending_count, conflicts_count
