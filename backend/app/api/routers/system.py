"""Amministrazione: stato sistema, backup, integrita', audit, job."""

from __future__ import annotations

from fastapi import APIRouter, Query, Request
from sqlalchemy import func, select

from app.api.deps import AdminUser, DbSession, bad_request
from app.core.config import settings
from app.core.crypto import master_key_fingerprint
from app.models.audit import AuditLog, SystemJobRun
from app.models.document import Document, FileBlob
from app.models.enums import AuditAction
from app.models.property import Property
from app.models.user import User
from app.schemas.common import OperationResult, Page
from app.services import audit, backup, storage, tax_export

router = APIRouter(tags=["Sistema"])


@router.get("/health", summary="Stato di salute del servizio")
def health(db: DbSession):
    """Endpoint dell'healthcheck del container: nessuna autenticazione."""
    try:
        db.execute(select(1))
        database_ok = True
    except Exception:
        database_ok = False
    return {
        "status": "ok" if database_ok else "degraded",
        "app": settings.app_name,
        "version": settings.app_version,
        "database": "ok" if database_ok else "unreachable",
        "role": settings.role,
    }


@router.get("/system/info", response_model=dict, summary="Informazioni di sistema")
def system_info(db: DbSession, admin: AdminUser):
    usage = storage.storage_usage()
    return {
        "app": {
            "name": settings.app_name,
            "version": settings.app_version,
            "environment": settings.environment,
            "timezone": settings.tz,
            "base_url": settings.app_base_url,
        },
        "features": {
            "previews": settings.enable_previews,
            "ocr": settings.enable_ocr,
            "scheduler": settings.enable_scheduler,
            "encryption_at_rest": settings.encrypt_documents_at_rest,
            "smtp": settings.smtp_enabled,
            "telegram": settings.telegram_enabled,
            "home_assistant": settings.home_assistant_enabled,
        },
        "limits": {
            "max_upload_mb": settings.max_upload_mb,
            "export_retention_days": settings.export_retention_days,
            "backup_retention_days": settings.backup_retention_days,
        },
        "storage": {
            **usage,
            "total_bytes": sum(usage.values()),
            "free_disk_bytes": storage.disk_free_bytes(),
        },
        "counts": {
            "users": int(db.scalar(select(func.count(User.id))) or 0),
            "properties": int(db.scalar(select(func.count(Property.id))) or 0),
            "documents": int(db.scalar(select(func.count(Document.id))) or 0),
            "blobs": int(db.scalar(select(func.count(FileBlob.id))) or 0),
        },
        "security": {
            # Impronta pubblica: consente di verificare che dopo un restore la
            # chiave master sia la stessa con cui i documenti erano cifrati.
            "master_key_fingerprint": master_key_fingerprint(),
            "warnings": settings.security_warnings(),
        },
    }


# ------------------------------------------------------------------- backup
@router.get("/backups", response_model=list[dict], summary="Elenco dei backup disponibili")
def list_backups(admin: AdminUser):
    return backup.list_backups()


@router.post("/backups", response_model=dict, summary="Esegue subito un backup del database")
def create_backup(request: Request, db: DbSession, admin: AdminUser):
    try:
        path = backup.dump_database()
    except backup.BackupError as exc:
        raise bad_request(str(exc)) from exc

    removed = backup.purge_old_backups()
    audit.record(
        db,
        AuditAction.BACKUP,
        user=admin,
        summary=f"Backup creato: {path.name}",
        details={"rotated": removed},
        request=request,
    )
    db.commit()
    return {
        "filename": path.name,
        "size_bytes": path.stat().st_size,
        "rotated": removed,
        "detail": (
            "Backup completato. Il dump contiene solo il database: i documenti "
            "vanno copiati separatamente (vedi scripts/backup.sh)."
        ),
    }


@router.post("/backups/verify", response_model=dict, summary="Verifica integrita' dei documenti")
def verify_integrity(
    request: Request,
    db: DbSession,
    admin: AdminUser,
    deep: bool = Query(default=False, description="Ricalcola l'hash di ogni file"),
):
    """Confronta i metadati con i file su disco e segnala assenze o alterazioni."""
    report = backup.verify_integrity(db, deep=deep)
    audit.record(
        db,
        AuditAction.INTEGRITY_CHECK,
        user=admin,
        summary=(
            f"Verifica integrita': {len(report['missing_files'])} mancanti, "
            f"{len(report['corrupted_files'])} corrotti"
        ),
        success=report["healthy"],
        request=request,
    )
    db.commit()
    return report


@router.post("/exports/purge", response_model=OperationResult, summary="Elimina gli export scaduti")
def purge_exports(db: DbSession, admin: AdminUser):
    removed = tax_export.purge_expired_exports(db)
    return OperationResult(detail=f"Eliminati {removed} export scaduti.", affected=removed)


# --------------------------------------------------------------------- audit
@router.get("/audit", response_model=Page[dict], summary="Registro di audit")
def list_audit(
    db: DbSession,
    admin: AdminUser,
    action: str | None = None,
    entity_type: str | None = None,
    user_id: int | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
):
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if user_id is not None:
        stmt = stmt.where(AuditLog.user_id == user_id)

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()

    items = [
        {
            "id": r.id,
            "created_at": r.created_at,
            "user_email": r.user_email,
            "action": r.action,
            "entity_type": r.entity_type,
            "entity_id": r.entity_id,
            "summary": r.summary,
            "success": r.success,
            "ip_address": r.ip_address,
            "details": r.details,
        }
        for r in rows
    ]
    return Page.build(items, total, page, page_size)


@router.delete("/audit", response_model=OperationResult, summary="Pulisce il registro di audit")
def purge_audit(
    db: DbSession,
    admin: AdminUser,
    retention_days: int = Query(
        default=0, ge=0, le=3650, description="0 = usa la retention configurata"
    ),
):
    days = retention_days or settings.log_retention_days
    removed = audit.purge_old_entries(db, days)
    return OperationResult(
        detail=f"Rimosse {removed} voci piu' vecchie di {days} giorni.", affected=removed
    )


# ----------------------------------------------------------------------- job
@router.get("/system/jobs", response_model=list[dict], summary="Ultime esecuzioni dei job")
def list_job_runs(db: DbSession, admin: AdminUser, limit: int = Query(default=20, ge=1, le=100)):
    rows = db.scalars(
        select(SystemJobRun).order_by(SystemJobRun.started_at.desc()).limit(limit)
    ).all()
    return [
        {
            "id": r.id,
            "job_name": r.job_name,
            "started_at": r.started_at,
            "finished_at": r.finished_at,
            "status": r.status,
            "items_processed": r.items_processed,
            "message": r.message,
            "details": r.details,
        }
        for r in rows
    ]


@router.post(
    "/system/jobs/{job_name}/run",
    response_model=OperationResult,
    summary="Esegue un job su richiesta",
)
def run_job(job_name: str, request: Request, db: DbSession, admin: AdminUser):
    """Esecuzione manuale dei job dello scheduler, utile per test e diagnosi."""
    from app.workers import jobs

    available = {
        "reminders": jobs.run_reminders,
        "backup": jobs.run_backup,
        "integrity": jobs.run_integrity_check,
        "cleanup": jobs.run_cleanup,
        "smart_refresh": jobs.run_smart_refresh,
    }
    if job_name not in available:
        raise bad_request(
            f"Job sconosciuto: {job_name}. Disponibili: {', '.join(sorted(available))}."
        )

    result = available[job_name](db)
    audit.record(
        db,
        AuditAction.BACKUP if job_name == "backup" else AuditAction.NOTIFY,
        user=admin,
        summary=f"Job «{job_name}» eseguito manualmente",
        request=request,
    )
    db.commit()
    return OperationResult(
        detail=result.get("message", "Job completato."),
        affected=int(result.get("items_processed", 0)),
        success=result.get("status") != "failed",
    )
