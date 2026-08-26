"""Attende che il database accetti connessioni (avvio container)."""

from __future__ import annotations

import sys
import time

from sqlalchemy import text

from app.core.config import settings
from app.db.session import engine

MAX_ATTEMPTS = 60
DELAY_SECONDS = 2


def wait(max_attempts: int = MAX_ATTEMPTS, delay: float = DELAY_SECONDS) -> bool:
    for attempt in range(1, max_attempts + 1):
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            print(f"[db] connessione stabilita al tentativo {attempt}.", flush=True)
            return True
        except Exception as exc:
            print(
                f"[db] tentativo {attempt}/{max_attempts} non riuscito: {type(exc).__name__}",
                flush=True,
            )
            time.sleep(delay)
    return False


if __name__ == "__main__":
    settings.ensure_data_dirs()
    if not wait():
        print("[db] database non raggiungibile: avvio interrotto.", file=sys.stderr)
        sys.exit(1)
