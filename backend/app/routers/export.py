import sqlite3

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from ..database import get_db
from ..deps import assert_plan_owner, get_current_user
from ..services.export_docx import build_docx

router = APIRouter(prefix="/api/plans", tags=["export"])

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@router.get("/{plan_id}/export.docx")
def export_docx(
    plan_id: int,
    conn: sqlite3.Connection = Depends(get_db),
    user: sqlite3.Row = Depends(get_current_user),
):
    assert_plan_owner(conn, plan_id, user["id"])
    buf, filename = build_docx(conn, plan_id)
    return StreamingResponse(
        buf,
        media_type=DOCX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
