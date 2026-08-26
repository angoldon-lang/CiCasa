"""Scheduler dei job periodici (processo `worker` del Compose).

Si usa APScheduler in-process invece di Redis + Celery: per un'installazione
domestica riduce i servizi da mantenere sul NAS senza perdere affidabilita'.
Redis resta agganciabile in Fase 2 se il carico lo richiede.
"""

from __future__ import annotations

import signal
import sys
from datetime import datetime

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.db.session import session_scope
from app.workers import jobs

logger = get_logger(__name__)


def _run(job_function, *args, **kwargs) -> None:
    """Esegue un job con sessione dedicata, senza mai propagare eccezioni."""
    try:
        with session_scope() as db:
            job_function(db, *args, **kwargs)
    except Exception:
        # Un job fallito non deve fermare lo scheduler: l'esito e' gia'
        # registrato in SystemJobRun e nei log.
        logger.exception("esecuzione job non riuscita", extra={"job": job_function.__name__})


def build_scheduler() -> BlockingScheduler:
    scheduler = BlockingScheduler(timezone=settings.tz)

    reminder_hour, reminder_minute = settings.reminder_job_time.split(":")
    backup_hour, backup_minute = settings.backup_job_time.split(":")

    scheduler.add_job(
        _run,
        CronTrigger(hour=int(reminder_hour), minute=int(reminder_minute)),
        args=[jobs.run_reminders],
        id="reminders",
        name="Promemoria scadenze",
        misfire_grace_time=3600,
        coalesce=True,
    )
    scheduler.add_job(
        _run,
        CronTrigger(hour=int(backup_hour), minute=int(backup_minute)),
        args=[jobs.run_backup],
        id="backup",
        name="Backup database",
        misfire_grace_time=7200,
        coalesce=True,
    )
    # Verifica leggera ogni notte; quella profonda (ricalcolo hash) resta
    # manuale, per non impegnare la CPU del NAS ogni giorno.
    scheduler.add_job(
        _run,
        CronTrigger(hour=4, minute=30),
        args=[jobs.run_integrity_check],
        id="integrity",
        name="Verifica integrita'",
        misfire_grace_time=7200,
        coalesce=True,
    )
    scheduler.add_job(
        _run,
        CronTrigger(hour=5, minute=0),
        args=[jobs.run_cleanup],
        id="cleanup",
        name="Pulizia export e log",
        misfire_grace_time=7200,
        coalesce=True,
    )
    if settings.enable_previews:
        scheduler.add_job(
            _run,
            CronTrigger(minute=15),
            args=[jobs.run_missing_previews],
            id="previews",
            name="Anteprime mancanti",
            misfire_grace_time=1800,
            coalesce=True,
        )
    if settings.home_assistant_enabled:
        scheduler.add_job(
            _run,
            CronTrigger(minute="*/10"),
            args=[jobs.run_smart_refresh],
            id="smart_refresh",
            name="Stati smart home",
            misfire_grace_time=300,
            coalesce=True,
        )
    return scheduler


def main() -> None:
    configure_logging()
    settings.ensure_data_dirs()

    if not settings.enable_scheduler:
        logger.warning("scheduler disattivato (ENABLE_SCHEDULER=false): processo inattivo")
        # Il container resta vivo per non entrare in loop di restart.
        signal.pause()
        return

    scheduler = build_scheduler()
    for job in scheduler.get_jobs():
        logger.info("job pianificato", extra={"job": job.id, "trigger": str(job.trigger)})

    def _shutdown(signum, _frame):
        logger.info("arresto scheduler", extra={"signal": signum})
        scheduler.shutdown(wait=False)
        sys.exit(0)

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    logger.info(
        "scheduler avviato",
        extra={"timezone": settings.tz, "started": datetime.now().isoformat()},
    )
    scheduler.start()


if __name__ == "__main__":
    main()
