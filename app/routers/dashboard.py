from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from app.database import db_session
from app.domain import build_dashboard_data
from app.pdf_report import generate_version_report_pdf
from app.security import get_current_user, require_admin_or_supervisor

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard")
def get_dashboard(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    with db_session() as conn:
        return build_dashboard_data(conn, current_user)


@router.get("/versions/{main_id}/report.pdf")
def export_version_report_pdf(
    main_id: int,
    user: dict[str, Any] = Depends(require_admin_or_supervisor),
) -> Response:
    with db_session() as conn:
        row = conn.execute(
            "SELECT id, version_number, kind, parent_version_id FROM versions WHERE id = ?",
            (main_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Verze nebyla nalezena.")
        # If someone passes an incremental ID, resolve to its parent main version
        target_main_id = int(row["parent_version_id"]) if row["kind"] == "incremental" else int(row["id"])
        # Always evaluate with mode='public' inside build_dashboard_data so 1/2 blind checks NEVER leak!
        report_data = build_dashboard_data(conn, viewer_user=user, main_version_id=target_main_id)
        if not report_data.get("has_version"):
            raise HTTPException(status_code=404, detail="Hlavní verze nebyla nalezena.")

    pdf_bytes = generate_version_report_pdf(report_data, exported_by_name=user["full_name"])
    vnum = report_data["main_version"]["version_number"]
    filename = f"RM_Chameleon_v{vnum}_report.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
