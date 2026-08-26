"""Job asincroni: reminder, backup, verifica integrita', pulizia, smart home.

Ogni job registra la propria esecuzione in `SystemJobRun`, cosi' che dalla
sezione Impostazioni si veda sempre cosa e' stato eseguito e con quale esito.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import get_logger
from app.models.audit import SystemJobRun
from app.models.deadline import Deadline, Notification
from app.models.document import FileBlob
from app.models.enums import DeadlineStatus, NotificationStatus
from app.services import audit, backup, home_assistant, notifications, previews, tax_export

logger = get_logger(__name__)


def _start(db: Session, job_name: str) -> SystemJobRun:
    run = SystemJobRun(job_name=job_name, started_at=datetime.now(UTC), status="running")
    db.add(run)
    db.commit()
    return run


def _finish(
    db: Session,
    run: SystemJobRun,
    status: str,
    message: str,
    items: int = 0,
    details: dict | None = None,
) -> dict:
    run.finished_at = datetime.now(UTC)
    run.status = status
    run.message = message[:2000]
    run.items_processed = items
    run.details = details
    db.commit()
    logger.info(
        "job completato",
        extra={"job": run.job_name, "status": status, "items": items},
    )
    return {
        "job": run.job_name,
        "status": status,
        "message": message,
        "items_processed": items,
        "details": details,
    }


# ------------------------------------------------------------------ reminder
def run_reminders(db: Session, today: date | None = None) -> dict:
    """Genera e recapita i promemoria dovuti oggi per le scadenze aperte."""
    run = _start(db, "reminders")
    today = today or date.today()
    created = sent = failed = 0

    try:
        # Orizzonte massimo: 90 giorni, il reminder piu' anticipato previsto.
        horizon = today + timedelta(days=91)
        deadlines = db.scalars(
            select(Deadline).where(
                Deadline.status == DeadlineStatus.OPEN, Deadline.due_date <= horizon
            )
        ).all()

        for deadline in deadlines:
            for notification in notifications.create_reminders(db, deadline, today):
                created += 1
                if notifications.dispatch(db, notification):
                    sent += 1
                else:
                    failed += 1
        db.commit()

        # Nuovo tentativo per gli invii esterni falliti nelle ultime 24 ore.
        retry_since = datetime.now(UTC) - timedelta(hours=24)
        pending = db.scalars(
            select(Notification).where(
                Notification.status == NotificationStatus.FAILED,
                Notification.attempts < 3,
                Notification.created_at >= retry_since,
            )
        ).all()
        for notification in pending:
            if notifications.dispatch(db, notification):
                sent += 1
        db.commit()

        return _finish(
            db,
            run,
            "success",
            f"{created} promemoria generati, {sent} recapitati, {failed} non riusciti.",
            items=created,
            details={"created": created, "sent": sent, "failed": failed},
        )
    except Exception as exc:
        db.rollback()
        logger.exception("job reminder non riuscito")
        return _finish(db, run, "failed", f"Errore: {exc}")


# -------------------------------------------------------------------- backup
def run_backup(db: Session) -> dict:
    run = _start(db, "backup")
    try:
        if settings.is_sqlite:
            return _finish(
                db,
                run,
                "skipped",
                "Backup automatico disponibile solo su PostgreSQL.",
            )
        path = backup.dump_database()
        rotated = backup.purge_old_backups()
        audit.record(
            db,
            "backup",
            summary=f"Backup automatico: {path.name}",
            details={"rotated": rotated},
            commit=True,
        )
        return _finish(
            db,
            run,
            "success",
            f"Backup creato ({path.stat().st_size // 1024} KB), {rotated} ruotati.",
            items=1,
            details={"filename": path.name, "rotated": rotated},
        )
    except Exception as exc:
        db.rollback()
        logger.exception("job backup non riuscito")
        return _finish(db, run, "failed", f"Errore: {exc}")


# --------------------------------------------------------------- integrita'
def run_integrity_check(db: Session, deep: bool = False) -> dict:
    run = _start(db, "integrity")
    try:
        report = backup.verify_integrity(db, deep=deep)
        missing = len(report["missing_files"])
        corrupted = len(report["corrupted_files"])
        status = "success" if report["healthy"] else "warning"

        if not report["healthy"]:
            # Un file mancante o alterato va segnalato subito agli amministratori.
            from app.models.user import User

            for admin in db.scalars(
                select(User).where(User.role == "admin", User.is_active.is_(True))
            ).all():
                notifications.notify_user(
                    db,
                    admin,
                    title="Verifica integrita': anomalie rilevate",
                    body=(
                        f"{missing} file mancanti e {corrupted} file non verificabili "
                        f"su {report['total_blobs']} documenti. "
                        "Controllare i volumi e valutare un restore."
                    ),
                    severity="urgent",
                    link="/impostazioni/sistema",
                )
            db.commit()

        return _finish(
            db,
            run,
            status,
            f"{report['total_blobs']} documenti verificati: "
            f"{missing} mancanti, {corrupted} corrotti.",
            items=report["total_blobs"],
            details={"missing": missing, "corrupted": corrupted, "deep": deep},
        )
    except Exception as exc:
        db.rollback()
        logger.exception("job integrita' non riuscito")
        return _finish(db, run, "failed", f"Errore: {exc}")


# -------------------------------------------------------------------- pulizia
def run_cleanup(db: Session) -> dict:
    """Export scaduti, audit oltre retention e anteprime orfane."""
    run = _start(db, "cleanup")
    try:
        exports = tax_export.purge_expired_exports(db)
        audit_rows = audit.purge_old_entries(db, settings.log_retention_days)

        # Anteprime rimaste senza il blob di origine.
        orphans = 0
        if settings.previews_dir.exists():
            known = {
                blob.preview_path
                for blob in db.scalars(select(FileBlob)).all()
                if blob.preview_path
            }
            for path in settings.previews_dir.rglob("*.webp"):
                relative = str(path.relative_to(settings.previews_dir))
                if relative not in known:
                    path.unlink(missing_ok=True)
                    orphans += 1

        total = exports + audit_rows + orphans
        return _finish(
            db,
            run,
            "success",
            f"{exports} export scaduti, {audit_rows} voci di audit e "
            f"{orphans} anteprime orfane rimossi.",
            items=total,
            details={"exports": exports, "audit": audit_rows, "previews": orphans},
        )
    except Exception as exc:
        db.rollback()
        logger.exception("job pulizia non riuscito")
        return _finish(db, run, "failed", f"Errore: {exc}")


# ---------------------------------------------------------------- smart home
def run_smart_refresh(db: Session) -> dict:
    run = _start(db, "smart_refresh")
    try:
        if not home_assistant.is_configured():
            return _finish(db, run, "skipped", "Home Assistant non configurato.")
        updated = home_assistant.refresh_integrations(db)
        return _finish(
            db, run, "success", f"Stati aggiornati per {updated} dispositivi.", items=updated
        )
    except Exception as exc:
        db.rollback()
        logger.exception("job smart refresh non riuscito")
        return _finish(db, run, "failed", f"Errore: {exc}")


# ---------------------------------------------------------------- anteprime
def run_missing_previews(db: Session, limit: int = 200) -> dict:
    """Genera le anteprime mancanti, a lotti per non saturare NAS modesti."""
    run = _start(db, "previews")
    try:
        if not settings.enable_previews:
            return _finish(db, run, "skipped", "Anteprime disattivate.")

        blobs = db.scalars(
            select(FileBlob).where(FileBlob.preview_path.is_(None)).limit(limit)
        ).all()
        generated = 0
        for blob in blobs:
            if not previews.can_preview(blob.mime_type):
                continue
            path = previews.generate_for_blob(blob)
            if path:
                blob.preview_path = path
                blob.preview_generated_at = datetime.now(UTC)
                generated += 1
        db.commit()
        return _finish(db, run, "success", f"{generated} anteprime generate.", items=generated)
    except Exception as exc:
        db.rollback()
        logger.exception("job anteprime non riuscito")
        return _finish(db, run, "failed", f"Errore: {exc}")
