from __future__ import annotations

import io
import sqlite3
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, Field

from app.config import ALLOWED_IMAGE_TYPES, MAX_ATTACHMENT_BYTES, get_upload_dir
from app.database import db_session
from app.domain import (
    can_view_attachment,
    evaluate_version_scenario,
    load_executions_bundle,
    load_group_deputies_map,
    load_users_map,
    load_vgs_map,
    load_version_scenarios_evaluated,
    now_utc_iso,
)
from app.security import get_current_user, require_admin

router = APIRouter(prefix="/api", tags=["testing"])

EXT_MAP = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "image/gif": ".gif",
}


class ExecuteScenarioRequest(BaseModel):
    result: str = Field(..., pattern="^(passed|failed|not_testable)$")
    note: str = Field(default="", max_length=4000)
    hd_link: str | None = Field(default=None, max_length=1000)
    is_blocker: bool = False


class EditExecutionRequest(BaseModel):
    result: str = Field(..., pattern="^(passed|failed|not_testable)$")
    note: str = Field(default="", max_length=4000)
    hd_link: str | None = Field(default=None, max_length=1000)
    is_blocker: bool = False
    reason: str = Field(default="", max_length=1000)


class ReclassifyBlockerRequest(BaseModel):
    is_blocker: bool
    reason: str = Field(default="", max_length=1000)


class ResolveConflictRequest(BaseModel):
    result: str = Field(..., pattern="^(passed|failed|not_testable)$")
    hd_link: str | None = Field(default=None, max_length=1000)
    is_blocker: bool = False
    note: str = Field(default="", max_length=4000)
    reason: str = Field(default="", max_length=1000)


def _is_http_url(value: str) -> bool:
    if any(ch.isspace() for ch in value) or "\\" in value:
        return False
    try:
        parts = urlsplit(value)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname)


def _normalize_hd_link(result: str, hd_link: str | None) -> str | None:
    """Zadání žádá u neúspěšného testu odkaz na požadavek v helpdesku, ne volný text."""
    cleaned = (hd_link or "").strip()
    if result == "failed" and not cleaned:
        raise HTTPException(
            status_code=400,
            detail="Doplňte požadavek v helpdesku. Bez něj nejde neúspěšný test uložit.",
        )
    if cleaned and not _is_http_url(cleaned):
        raise HTTPException(
            status_code=400,
            detail="Požadavek v helpdesku vložte jako odkaz. Zkopírujte celou adresu včetně https://.",
        )
    return cleaned or None


def _load_single_vs_evaluated(
    conn: sqlite3.Connection,
    vs_id: int,
    viewer_user: dict[str, Any],
    mode: str = "auto",
) -> tuple[dict[str, Any] | None, sqlite3.Row | None, sqlite3.Row | None]:
    vs_row = conn.execute("SELECT * FROM version_scenarios WHERE id = ?", (vs_id,)).fetchone()
    if vs_row is None:
        return None, None, None
    version_row = conn.execute("SELECT * FROM versions WHERE id = ?", (int(vs_row["version_id"]),)).fetchone()
    scenario_row = conn.execute("SELECT * FROM test_scenarios WHERE id = ?", (int(vs_row["scenario_id"]),)).fetchone()
    group_row = conn.execute("SELECT * FROM test_groups WHERE id = ?", (int(scenario_row["group_id"]),)).fetchone()
    users_map = load_users_map(conn)
    deputies_map = load_group_deputies_map(conn)
    vgs_map = load_vgs_map(conn, [int(version_row["id"])])
    execs_by_vs, atts_by_exec, hist_by_vs = load_executions_bundle(conn, [vs_id])

    exec_list = execs_by_vs.get(vs_id, [])
    eval_mode = mode
    if mode == "auto":
        # Allow the single executor of a blind 1/2 check to see their own entry only; everyone else sees public masked
        if bool(vs_row["double_check_enabled"]) and len(exec_list) == 1:
            if int(exec_list[0]["executed_by_user_id"]) == int(viewer_user["id"]):
                eval_mode = "self"
            else:
                eval_mode = "public"
        else:
            eval_mode = "public"

    item = evaluate_version_scenario(
        vs_row=vs_row,
        version_row=version_row,
        group_row=group_row,
        scenario_row=scenario_row,
        deputy_ids=deputies_map.get(int(group_row["id"]), []),
        executions=exec_list,
        attachments_by_exec=atts_by_exec,
        history_rows=hist_by_vs.get(vs_id, []),
        users_map=users_map,
        vgs_row=vgs_map.get((int(version_row["id"]), int(group_row["id"]))),
        viewer_user=viewer_user,
        mode=eval_mode,
    )
    return item, vs_row, version_row


@router.get("/queue")
def get_queue(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    with db_session() as conn:
        open_versions = conn.execute(
            "SELECT * FROM versions WHERE status = 'open' ORDER BY kind ASC, created_at ASC, id ASC"
        ).fetchall()
        if not open_versions:
            return {
                "pending_groups": [],
                "pending_conflicts": [],
                "completed_items": [],
                "counts": {"pending": 0, "conflicts": 0, "completed": 0, "overdue": 0},
            }

        users_map = load_users_map(conn)
        deputies_map = load_group_deputies_map(conn)

        # Public evaluation for pending queue & conflicts (strict blind hiding!)
        items_public = load_version_scenarios_evaluated(
            conn, open_versions, users_map, deputies_map, viewer_user=current_user, mode="public"
        )
        # Self evaluation strictly for user's own completed items tab
        items_self = load_version_scenarios_evaluated(
            conn, open_versions, users_map, deputies_map, viewer_user=current_user, mode="self"
        )

        pending_groups_map: dict[int, dict[str, Any]] = {}
        pending_conflicts: list[dict[str, Any]] = []
        pending_count = 0
        overdue_count = 0

        for it in items_public:
            if it["viewer_can_execute"]:
                pending_count += 1
                if it["is_overdue"]:
                    overdue_count += 1
                g = pending_groups_map.setdefault(
                    it["group_id"],
                    {
                        "group_id": it["group_id"],
                        "group_name": it["group_name"],
                        "group_sort_order": it["group_sort_order"],
                        "items": [],
                    },
                )
                g["items"].append(it)
            if it["viewer_can_resolve_conflict"]:
                pending_conflicts.append(it)

        pending_groups = sorted(
            pending_groups_map.values(),
            key=lambda x: (x["group_sort_order"], x["group_name"].lower()),
        )
        for g in pending_groups:
            g["items"].sort(
                key=lambda x: (
                    0 if x["is_overdue"] else 1,
                    0 if x["version_kind"] == "incremental" else 1,
                    x["version_number"],
                    x["scenario_sort_order"],
                    x["scenario_id"],
                )
            )

        completed_items = [
            it
            for it in items_self
            if it["viewer_has_executed"]
            or (
                current_user["can_edit_confirmed_results"]
                and not it["is_blind_hidden"]
                and it["completed_slots"] > 0
            )
        ]
        completed_items.sort(
            key=lambda x: (0 if x["viewer_has_executed"] else 1, x["group_sort_order"], x["scenario_sort_order"])
        )

    return {
        "pending_groups": pending_groups,
        "pending_conflicts": pending_conflicts,
        "completed_items": completed_items,
        "counts": {
            "pending": pending_count,
            "conflicts": len(pending_conflicts),
            "completed": len(completed_items),
            "overdue": overdue_count,
        },
    }


@router.get("/version-scenarios/{vs_id}")
def get_version_scenario_detail(
    vs_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    with db_session() as conn:
        item, _vs, _vr = _load_single_vs_evaluated(conn, vs_id, current_user, mode="auto")
        if item is None:
            raise HTTPException(status_code=404, detail="Scénář ve verzi nebyl nalezen.")
    return {"item": item}


@router.post("/version-scenarios/{vs_id}/execute", status_code=status.HTTP_201_CREATED)
def execute_scenario(
    vs_id: int,
    payload: ExecuteScenarioRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    hd_link = _normalize_hd_link(payload.result, payload.hd_link)
    is_blocker = bool(payload.is_blocker) if payload.result == "failed" else False
    now_iso = now_utc_iso()

    with db_session(write=True) as conn:
        item, _vs, version_row = _load_single_vs_evaluated(conn, vs_id, current_user, mode="public")
        if item is None or version_row is None:
            raise HTTPException(status_code=404, detail="Scénář ve verzi nebyl nalezen.")
        if version_row["status"] != "open":
            raise HTTPException(status_code=400, detail="Verze je uzavřená, výsledky už nejde zapisovat.")
        if item["viewer_has_executed"]:
            raise HTTPException(
                status_code=400,
                detail="Tento scénář už jste v této verzi otestovali. Druhou kontrolu musí provést někdo jiný.",
            )
        if item["completed_slots"] >= item["required_slots"]:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Tento test mezitím dokončil někdo jiný. Obnovte stránku.",
            )
        if not item["viewer_can_execute"] or item["viewer_execute_slot"] is None:
            raise HTTPException(
                status_code=403,
                detail="Tento test není přiřazený vám. O přiřazení požádejte administrátora.",
            )

        slot = int(item["viewer_execute_slot"])
        role = str(item["viewer_execute_role"])

        try:
            cur = conn.execute(
                """
                INSERT INTO test_executions (
                    version_scenario_id, slot, executed_by_user_id, executed_role,
                    result, note, hd_link, is_blocker, executed_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    vs_id,
                    slot,
                    int(current_user["id"]),
                    role,
                    payload.result,
                    payload.note.strip(),
                    hd_link,
                    int(is_blocker),
                    now_iso,
                    now_iso,
                ),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Tento test mezitím dokončil někdo jiný. Obnovte stránku.",
            )

        exec_id = int(cur.lastrowid)
        updated_item, _, _ = _load_single_vs_evaluated(conn, vs_id, current_user, mode="auto")

    return {"execution_id": exec_id, "item": updated_item}


@router.patch("/executions/{execution_id}")
def edit_execution(
    execution_id: int,
    payload: EditExecutionRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    if not current_user["can_edit_confirmed_results"]:
        raise HTTPException(
            status_code=403,
            detail="Uložený výsledek nemůžete změnit. Oprávnění vám může přidělit administrátor.",
        )

    hd_link = _normalize_hd_link(payload.result, payload.hd_link)
    is_blocker = bool(payload.is_blocker) if payload.result == "failed" else False
    now_iso = now_utc_iso()

    with db_session(write=True) as conn:
        ex = conn.execute(
            """
            SELECT e.*, vs.double_check_enabled, v.status AS version_status,
                   (SELECT COUNT(*) FROM test_executions e2 WHERE e2.version_scenario_id = e.version_scenario_id) AS exec_count
            FROM test_executions e
            JOIN version_scenarios vs ON vs.id = e.version_scenario_id
            JOIN versions v ON v.id = vs.version_id
            WHERE e.id = ?
            """,
            (execution_id,),
        ).fetchone()
        if ex is None:
            raise HTTPException(status_code=404, detail="Záznam testu nebyl nalezen.")
        if ex["version_status"] != "open":
            raise HTTPException(status_code=400, detail="Verze je uzavřená, výsledky už nejde měnit.")

        is_blind_hidden = bool(ex["double_check_enabled"]) and int(ex["exec_count"]) == 1
        if is_blind_hidden and int(ex["executed_by_user_id"]) != int(current_user["id"]):
            raise HTTPException(
                status_code=403,
                detail="Výsledek je skrytý, dokud test nedokončí i druhý tester. Do té doby ho může změnit jen autor.",
            )

        vs_id = int(ex["version_scenario_id"])

        conn.execute(
            """
            INSERT INTO execution_history (
                version_scenario_id, execution_id, change_type, changed_by_user_id, changed_at,
                old_result, old_note, old_hd_link, old_is_blocker,
                new_result, new_note, new_hd_link, new_is_blocker, reason
            ) VALUES (?, ?, 'result_edit', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                vs_id,
                execution_id,
                int(current_user["id"]),
                now_iso,
                ex["result"],
                ex["note"] or "",
                ex["hd_link"],
                int(ex["is_blocker"]),
                payload.result,
                payload.note.strip(),
                hd_link,
                int(is_blocker),
                payload.reason.strip(),
            ),
        )

        conn.execute(
            """
            UPDATE test_executions
            SET result = ?, note = ?, hd_link = ?, is_blocker = ?, updated_at = ?
            WHERE id = ?
            """,
            (payload.result, payload.note.strip(), hd_link, int(is_blocker), now_iso, execution_id),
        )

        # Reset stale admin blocker override if result changed away from failed
        if payload.result != "failed":
            conn.execute(
                "UPDATE version_scenarios SET admin_blocker_override = NULL WHERE id = ?",
                (vs_id,),
            )

        # Reset stale conflict resolution when either execution changes so conflict gets re-evaluated cleanly
        if int(ex["exec_count"]) == 2:
            conn.execute(
                """
                UPDATE version_scenarios
                SET resolved_result = NULL, resolved_hd_link = NULL, resolved_is_blocker = 0,
                    resolved_note = NULL, resolved_by_user_id = NULL, resolved_at = NULL,
                    admin_blocker_override = NULL
                WHERE id = ?
                """,
                (vs_id,),
            )

        updated_item, _, _ = _load_single_vs_evaluated(conn, vs_id, current_user, mode="auto")

    return {"item": updated_item}


@router.post("/version-scenarios/{vs_id}/reclassify-blocker")
def reclassify_blocker(
    vs_id: int,
    payload: ReclassifyBlockerRequest,
    admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    now_iso = now_utc_iso()
    with db_session(write=True) as conn:
        item, _vs, version_row = _load_single_vs_evaluated(conn, vs_id, admin, mode="public")
        if item is None or version_row is None:
            raise HTTPException(status_code=404, detail="Scénář ve verzi nebyl nalezen.")
        if version_row["status"] != "open":
            raise HTTPException(status_code=400, detail="Verze je uzavřená, závažnost chyby už nejde měnit.")
        if item["is_blind_hidden"]:
            raise HTTPException(
                status_code=400,
                detail="Závažnost chyby půjde změnit, až test dokončí i druhý tester.",
            )
        if item["effective_status"] != "failed":
            raise HTTPException(
                status_code=400,
                detail="Závažnost jde změnit jen u neúspěšného testu.",
            )

        old_blocker = bool(item["effective_is_blocker"])
        new_blocker = bool(payload.is_blocker)
        conn.execute(
            "UPDATE version_scenarios SET admin_blocker_override = ? WHERE id = ?",
            (int(new_blocker), vs_id),
        )
        conn.execute(
            """
            INSERT INTO execution_history (
                version_scenario_id, execution_id, change_type, changed_by_user_id, changed_at,
                old_result, old_note, old_hd_link, old_is_blocker,
                new_result, new_note, new_hd_link, new_is_blocker, reason
            ) VALUES (?, NULL, 'blocker_reclassify', ?, ?, 'failed', ?, ?, ?, 'failed', ?, ?, ?, ?)
            """,
            (
                vs_id,
                int(admin["id"]),
                now_iso,
                item["effective_note"],
                item["effective_hd_link"],
                int(old_blocker),
                item["effective_note"],
                item["effective_hd_link"],
                int(new_blocker),
                payload.reason.strip(),
            ),
        )
        updated_item, _, _ = _load_single_vs_evaluated(conn, vs_id, admin, mode="public")

    return {"item": updated_item}


@router.post("/version-scenarios/{vs_id}/resolve-conflict")
def resolve_conflict(
    vs_id: int,
    payload: ResolveConflictRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    hd_link = _normalize_hd_link(payload.result, payload.hd_link)
    is_blocker = bool(payload.is_blocker) if payload.result == "failed" else False
    now_iso = now_utc_iso()

    with db_session(write=True) as conn:
        item, _vs, version_row = _load_single_vs_evaluated(conn, vs_id, current_user, mode="public")
        if item is None or version_row is None:
            raise HTTPException(status_code=404, detail="Scénář ve verzi nebyl nalezen.")
        if version_row["status"] != "open":
            raise HTTPException(status_code=400, detail="Verze je uzavřená, rozpor už nejde rozhodnout.")
        if not item["has_conflict"] or item["effective_status"] != "conflict":
            raise HTTPException(status_code=400, detail="Tento rozpor už někdo rozhodl. Obnovte stránku.")
        if not item["viewer_can_resolve_conflict"]:
            label = item["conflict_decider_label"] or "oprávněný tester"
            raise HTTPException(
                status_code=403,
                detail=f"Tento rozpor může rozhodnout jen {label[:1].lower() + label[1:]}.",
            )

        note_val = payload.note.strip() or payload.reason.strip()
        conn.execute(
            """
            UPDATE version_scenarios
            SET resolved_result = ?, resolved_hd_link = ?, resolved_is_blocker = ?,
                resolved_note = ?, resolved_by_user_id = ?, resolved_at = ?,
                admin_blocker_override = NULL
            WHERE id = ?
            """,
            (
                payload.result,
                hd_link,
                int(is_blocker),
                note_val,
                int(current_user["id"]),
                now_iso,
                vs_id,
            ),
        )
        conn.execute(
            """
            INSERT INTO execution_history (
                version_scenario_id, execution_id, change_type, changed_by_user_id, changed_at,
                old_result, old_note, old_hd_link, old_is_blocker,
                new_result, new_note, new_hd_link, new_is_blocker, reason
            ) VALUES (?, NULL, 'conflict_resolution', ?, ?, 'conflict', NULL, NULL, NULL, ?, ?, ?, ?, ?)
            """,
            (
                vs_id,
                int(current_user["id"]),
                now_iso,
                payload.result,
                note_val,
                hd_link,
                int(is_blocker),
                payload.reason.strip() or note_val,
            ),
        )
        updated_item, _, _ = _load_single_vs_evaluated(conn, vs_id, current_user, mode="public")

    return {"item": updated_item}


@router.post("/executions/{execution_id}/attachments", status_code=status.HTTP_201_CREATED)
async def upload_attachment(
    execution_id: int,
    file: UploadFile = File(...),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    data = await file.read(MAX_ATTACHMENT_BYTES + 1)
    if len(data) == 0:
        raise HTTPException(status_code=400, detail="Soubor je prázdný. Vyberte jiný.")
    if len(data) > MAX_ATTACHMENT_BYTES:
        raise HTTPException(status_code=400, detail="Obrázek je větší než 10 MB. Zmenšete ho a přiložte znovu.")

    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Soubor není obrázek. Přiložit jde PNG, JPEG, WEBP nebo GIF.",
        )

    try:
        img = Image.open(io.BytesIO(data))
        img.verify()
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(
            status_code=400,
            detail="Obrázek je poškozený a nejde otevřít. Vyberte jiný.",
        )

    with db_session(write=True) as conn:
        ex = conn.execute(
            """
            SELECT e.*, vs.double_check_enabled, v.status AS version_status,
                   (SELECT COUNT(*) FROM test_executions e2 WHERE e2.version_scenario_id = e.version_scenario_id) AS exec_count
            FROM test_executions e
            JOIN version_scenarios vs ON vs.id = e.version_scenario_id
            JOIN versions v ON v.id = vs.version_id
            WHERE e.id = ?
            """,
            (execution_id,),
        ).fetchone()
        if ex is None:
            raise HTTPException(status_code=404, detail="Záznam testu nebyl nalezen.")
        if ex["version_status"] != "open":
            raise HTTPException(status_code=400, detail="Verze je uzavřená, snímky už nejde přidávat.")

        is_owner = int(ex["executed_by_user_id"]) == int(current_user["id"])
        is_blind_hidden = bool(ex["double_check_enabled"]) and int(ex["exec_count"]) == 1
        if is_blind_hidden and not is_owner:
            raise HTTPException(status_code=403, detail="Test je skrytý, dokud ho nedokončí i druhý tester.")
        if not (is_owner or current_user["can_edit_confirmed_results"]):
            raise HTTPException(
                status_code=403,
                detail="Snímky může přidávat autor testu nebo uživatel, který smí měnit výsledky.",
            )

        ext = EXT_MAP[content_type]
        stored_name = f"{uuid.uuid4().hex}{ext}"
        upload_dir = get_upload_dir()
        upload_dir.mkdir(parents=True, exist_ok=True)
        dest_path = upload_dir / stored_name
        dest_path.write_bytes(data)

        orig_name = Path(file.filename or f"snimek{ext}").name[:180]
        now_iso = now_utc_iso()
        cur = conn.execute(
            """
            INSERT INTO test_attachments (
                execution_id, original_filename, stored_filename,
                content_type, size_bytes, uploaded_by_user_id, uploaded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (execution_id, orig_name, stored_name, content_type, len(data), int(current_user["id"]), now_iso),
        )
        att_id = int(cur.lastrowid)

    return {
        "attachment": {
            "id": att_id,
            "execution_id": execution_id,
            "original_filename": orig_name,
            "content_type": content_type,
            "size_bytes": len(data),
            "uploaded_at": now_iso,
            "url": f"/api/attachments/{att_id}",
        }
    }


@router.get("/attachments/{attachment_id}")
def get_attachment(
    attachment_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> FileResponse:
    with db_session() as conn:
        allowed, row = can_view_attachment(conn, attachment_id, current_user)
        if row is None:
            raise HTTPException(status_code=404, detail="Snímek už neexistuje.")
        if not allowed:
            raise HTTPException(
                status_code=403,
                detail="Snímek je skrytý, dokud test nedokončí i druhý tester.",
            )
        file_path = get_upload_dir() / row["stored_filename"]
        if not file_path.is_file():
            raise HTTPException(status_code=404, detail="Soubor snímku na serveru chybí. Obraťte se na administrátora aplikace.")
        return FileResponse(
            path=str(file_path),
            media_type=row["content_type"],
            filename=row["original_filename"],
            content_disposition_type="inline",
        )


@router.delete("/attachments/{attachment_id}")
def delete_attachment(
    attachment_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    with db_session(write=True) as conn:
        row = conn.execute(
            """
            SELECT a.*, e.executed_by_user_id, vs.double_check_enabled, v.status AS version_status,
                   (SELECT COUNT(*) FROM test_executions e2 WHERE e2.version_scenario_id = e.version_scenario_id) AS exec_count
            FROM test_attachments a
            JOIN test_executions e ON e.id = a.execution_id
            JOIN version_scenarios vs ON vs.id = e.version_scenario_id
            JOIN versions v ON v.id = vs.version_id
            WHERE a.id = ?
            """,
            (attachment_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Snímek už neexistuje.")
        if row["version_status"] != "open":
            raise HTTPException(status_code=400, detail="Verze je uzavřená, snímky už nejde odebírat.")

        is_owner = int(row["executed_by_user_id"]) == int(current_user["id"])
        is_blind_hidden = bool(row["double_check_enabled"]) and int(row["exec_count"]) == 1
        if is_blind_hidden and not is_owner:
            raise HTTPException(status_code=403, detail="Snímek je skrytý, dokud test nedokončí i druhý tester.")
        if not (is_owner or current_user["can_edit_confirmed_results"]):
            raise HTTPException(status_code=403, detail="Snímek může odebrat jen autor testu nebo uživatel, který smí měnit výsledky.")

        conn.execute("DELETE FROM test_attachments WHERE id = ?", (attachment_id,))
        stored = row["stored_filename"]

    file_path = get_upload_dir() / stored
    if file_path.is_file():
        file_path.unlink(missing_ok=True)
    return {"ok": True}
