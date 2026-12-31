"""Industrial Employee Portal endpoints: tasks, inventory, maintenance, documents, daily reports."""
from __future__ import annotations

from datetime import datetime, timezone

from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.deps import require_employee, write_audit_log
from app.core.config import DATA_DIR
from app.database.session import get_db
from app.models.models import Document, EmployeeTask, InventoryItem, MaintenanceRequest, User
from app.schemas.schemas import DailyReportRequest, MaintenanceCreateRequest, TaskCompleteRequest

router = APIRouter(prefix="/api/employee", tags=["Employee Portal"])
UPLOAD_DIR = DATA_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
ALLOWED_EXTS = {".pdf", ".xlsx", ".xls", ".doc", ".docx", ".ppt", ".pptx", ".csv", ".txt"}


class MailSendPayload(BaseModel):
    recipient: str
    subject: str
    body: str
    attachment_name: str | None = None


class SheetSavePayload(BaseModel):
    sheet_title: str = "Production Shift Sheet"
    rows: list[list[str]]


@router.get("/tasks")
def get_tasks(user: User = Depends(require_employee), db: Session = Depends(get_db)):
    q = db.query(EmployeeTask)
    if user.role == "employee":
        q = q.filter(EmployeeTask.assigned_to == user.id)
    rows = q.order_by(EmployeeTask.created_at.desc()).limit(40).all()
    if not rows and user.role == "employee":
        # Show shared sample tasks if newly registered employee has none assigned yet
        rows = db.query(EmployeeTask).order_by(EmployeeTask.created_at.desc()).limit(5).all()
    return [
        {
            "id": t.id,
            "title": t.title,
            "description": t.description,
            "category": t.category,
            "priority": t.priority,
            "status": t.status,
            "checklist": t.checklist or [],
            "due_date": t.due_date.isoformat() if t.due_date else None,
            "completed_at": t.completed_at.isoformat() if t.completed_at else None,
        }
        for t in rows
    ]


@router.post("/tasks/{task_id}/complete")
def complete_task(
    task_id: str,
    payload: TaskCompleteRequest,
    user: User = Depends(require_employee),
    db: Session = Depends(get_db),
):
    task = db.query(EmployeeTask).filter(EmployeeTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    task.status = "completed"
    task.completed_at = datetime.now(timezone.utc)
    if payload.checklist is not None:
        task.checklist = payload.checklist
    db.commit()
    write_audit_log(db, user, "TASK_COMPLETED", "employee_task", task.id, {"title": task.title})
    return {"ok": True, "id": task.id, "status": "completed"}


@router.get("/inventory")
def get_inventory(user: User = Depends(require_employee), db: Session = Depends(get_db)):
    rows = db.query(InventoryItem).order_by(InventoryItem.name.asc()).all()
    return [
        {
            "id": item.id,
            "sku": item.sku,
            "name": item.name,
            "category": item.category,
            "quantity": item.quantity,
            "unit": item.unit,
            "reorder_level": item.reorder_level,
            "location_bay": item.location_bay,
            "status": item.status,
        }
        for item in rows
    ]


@router.get("/maintenance")
def get_maintenance(user: User = Depends(require_employee), db: Session = Depends(get_db)):
    rows = db.query(MaintenanceRequest).order_by(MaintenanceRequest.created_at.desc()).limit(30).all()
    return [
        {
            "id": m.id,
            "machine_code": m.machine_code,
            "machine_name": m.machine_name,
            "issue_summary": m.issue_summary,
            "description": m.description,
            "severity": m.severity,
            "status": m.status,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
        for m in rows
    ]


@router.post("/maintenance")
def create_maintenance(
    payload: MaintenanceCreateRequest,
    user: User = Depends(require_employee),
    db: Session = Depends(get_db),
):
    ticket = MaintenanceRequest(
        reported_by=user.id,
        machine_code=payload.machine_code.strip(),
        machine_name=payload.machine_name.strip(),
        issue_summary=payload.issue_summary.strip(),
        description=payload.description,
        severity=payload.severity,
        status="open",
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    write_audit_log(db, user, "MAINTENANCE_REPORTED", "maintenance_request", ticket.id, {"machine_code": ticket.machine_code})
    return {"ok": True, "id": ticket.id, "status": ticket.status}


@router.get("/documents")
def get_documents(user: User = Depends(require_employee), db: Session = Depends(get_db)):
    rows = db.query(Document).order_by(Document.created_at.desc()).all()
    return [
        {
            "id": d.id,
            "title": d.title,
            "doc_type": d.doc_type,
            "department": d.department,
            "file_name": d.file_name,
            "content_preview": d.content_preview,
            "created_at": d.created_at.isoformat() if d.created_at else None,
        }
        for d in rows
    ]


@router.post("/reports")
def submit_daily_report(
    payload: DailyReportRequest,
    user: User = Depends(require_employee),
    db: Session = Depends(get_db),
):
    doc = Document(
        title=payload.title.strip(),
        doc_type="Production",
        department=user.department,
        allowed_role="employee",
        file_name=f"report-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M')}.txt",
        content_preview=f"Shift: {payload.shift} | Units: {payload.units_produced} | Safety incidents: {payload.safety_incidents}\n{payload.summary}",
        uploaded_by=user.id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    write_audit_log(db, user, "DAILY_REPORT_SUBMITTED", "document", doc.id, {"shift": payload.shift})
    return {"ok": True, "id": doc.id, "title": doc.title}


@router.post("/attachments")
async def upload_attachment(
    file: UploadFile = File(...),
    title: str = Form(default=""),
    doc_type: str = Form(default="Attachment"),
    user: User = Depends(require_employee),
    db: Session = Depends(get_db),
):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: PDF, Excel, Word, PPT, CSV, TXT.",
        )
    content = await file.read()
    if len(content) > 15 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File exceeds 15 MB limit.")
    safe_name = f"{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}_{Path(file.filename or 'file').name}"
    (UPLOAD_DIR / safe_name).write_bytes(content)

    doc = Document(
        title=title.strip() or (file.filename or "Uploaded File"),
        doc_type=doc_type or ext.upper().lstrip("."),
        department=user.department,
        allowed_role="employee",
        file_name=file.filename or safe_name,
        content_preview=f"Attached {ext.upper().lstrip('.')} file ({round(len(content) / 1024, 1)} KB) uploaded by {user.full_name}.",
        uploaded_by=user.id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    write_audit_log(db, user, "FILE_ATTACHED", "document", doc.id, {"file_name": doc.file_name, "size_kb": round(len(content) / 1024, 1)})
    return {"ok": True, "id": doc.id, "file_name": doc.file_name, "size_kb": round(len(content) / 1024, 1)}


@router.post("/mail/send")
def send_work_mail(
    payload: MailSendPayload,
    user: User = Depends(require_employee),
    db: Session = Depends(get_db),
):
    doc = Document(
        title=f"Mail: {payload.subject}",
        doc_type="Mail",
        department=user.department,
        allowed_role="employee",
        file_name=payload.attachment_name or "mail-message.txt",
        content_preview=f"To: {payload.recipient}\nSubject: {payload.subject}\n{payload.body}",
        uploaded_by=user.id,
    )
    db.add(doc)
    db.commit()
    write_audit_log(db, user, "MAIL_SENT", "document", doc.id, {"to": payload.recipient, "subject": payload.subject})
    return {"ok": True, "message": f"Mail sent to {payload.recipient}."}


@router.post("/sheet")
def save_sheet_data(
    payload: SheetSavePayload,
    user: User = Depends(require_employee),
    db: Session = Depends(get_db),
):
    preview = "\n".join([", ".join(r) for r in payload.rows[:10]])
    doc = Document(
        title=f"Sheet: {payload.sheet_title}",
        doc_type="Excel Sheet",
        department=user.department,
        allowed_role="employee",
        file_name=f"{payload.sheet_title.lower().replace(' ', '-')}.csv",
        content_preview=preview,
        uploaded_by=user.id,
    )
    db.add(doc)
    db.commit()
    write_audit_log(db, user, "SHEET_SAVED", "document", doc.id, {"rows": len(payload.rows)})
    return {"ok": True, "id": doc.id, "rows_saved": len(payload.rows)}
