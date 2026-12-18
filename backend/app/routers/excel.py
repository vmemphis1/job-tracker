from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import Response

from app.database import db_session, load_setting, save_setting
from app.services.excel_io import export_workbook_bytes, import_workbook_bytes
from app.services.lifecycle import sync_job_lifecycle

router = APIRouter(prefix="/api/excel", tags=["excel"])


MAX_UPLOAD_BYTES = 20 * 1024 * 1024


@router.post("/import")
async def import_excel(
    file: UploadFile = File(...),
    overwrite_existing: bool = Query(default=False),
) -> dict[str, Any]:
    if not file.filename or not file.filename.lower().endswith((".xlsx", ".xlsm")):
        raise HTTPException(status_code=400, detail="Please upload an .xlsx Excel workbook.")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Workbooks larger than 20 MB are not accepted.")
    try:
        with db_session() as conn:
            # Legacy workbook labels can still refer to a former region name.
            known_regions = [region["name"] for region in load_setting(conn, "search_profile").get("regions", [])]
            stats = import_workbook_bytes(
                conn,
                content=content,
                known_regions=known_regions,
                overwrite_existing=overwrite_existing,
            )
            save_setting(conn, "_excel_imported", {"imported": True})
            sync_job_lifecycle(conn)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Failed to parse Excel workbook: {exc}") from exc
    return stats


@router.get("/export")
def export_excel() -> Response:
    with db_session() as conn:
        data = export_workbook_bytes(conn)
    filename = f"job_tracker_export_{date.today().isoformat()}.xlsx"
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
