"""Punto di ingresso dell'API CiCasa."""

from __future__ import annotations

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.api.routers import (
    analytics,
    auth,
    categories,
    deadlines,
    devices,
    documents,
    family,
    notifications,
    properties,
    smarthome,
    system,
    tax,
)
from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.services.permissions import PermissionDenied

logger = get_logger(__name__)

DESCRIPTION = """
API dell'applicazione **CiCasa** per la gestione integrata di casa, famiglia,
documenti, scadenze e raccolta fiscale.

* **Self-hosted**: nessuna dipendenza da servizi cloud.
* **Multi-casa**: ogni documento, bolletta e scadenza e' filtrabile per abitazione.
* **Privacy-first**: i documenti sensibili sono cifrati a riposo (AES-256-GCM).
* **Mobile-first**: pensata per l'uso quotidiano da iPhone come PWA installata.

L'autenticazione usa un cookie di sessione `HttpOnly`; per script e integrazioni
locali e' accettato anche l'header `Authorization: Bearer <token>`.
"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    settings.ensure_data_dirs()

    for warning in settings.security_warnings():
        logger.warning("configurazione: %s", warning)

    logger.info(
        "avvio applicazione",
        extra={
            "version": settings.app_version,
            "role": settings.role,
            "scheduler": settings.enable_scheduler,
            "encryption": settings.encrypt_documents_at_rest,
        },
    )
    yield
    logger.info("arresto applicazione")


app = FastAPI(
    title=settings.app_name,
    description=DESCRIPTION,
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url=None,
    openapi_url="/openapi.json",
    contact={"name": "CiCasa", "url": settings.app_base_url},
    license_info={"name": "Uso domestico"},
)

# In produzione il frontend e' servito dallo stesso host tramite Caddy, quindi
# non serve CORS. In sviluppo il dev server Vite gira su un'altra porta.
if settings.environment == "development":
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "https://localhost:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Header di sicurezza e tempo di risposta, utile a diagnosticare i NAS lenti."""
    started = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - started) * 1000

    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["X-Response-Time"] = f"{elapsed_ms:.0f}ms"

    if elapsed_ms > 2000:
        logger.warning(
            "richiesta lenta",
            extra={"path": request.url.path, "method": request.method, "ms": int(elapsed_ms)},
        )
    return response


# ---------------------------------------------------------- gestione errori
@app.exception_handler(PermissionDenied)
async def permission_denied_handler(request: Request, exc: PermissionDenied):
    return JSONResponse(status_code=status.HTTP_403_FORBIDDEN, content={"detail": exc.message})


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    """Messaggi di validazione in italiano, leggibili nella UI."""
    problems = []
    for error in exc.errors():
        location = " → ".join(str(part) for part in error["loc"] if part != "body")
        problems.append(f"{location}: {error['msg']}" if location else error["msg"])
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "detail": "Dati non validi: " + "; ".join(problems),
            "errors": problems,
        },
    )


@app.exception_handler(IntegrityError)
async def integrity_handler(request: Request, exc: IntegrityError):
    logger.warning("violazione di vincolo", extra={"path": request.url.path})
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={
            "detail": (
                "Operazione in conflitto con un dato gia' presente "
                "(valore duplicato o riferimento mancante)."
            )
        },
    )


@app.exception_handler(Exception)
async def unhandled_handler(request: Request, exc: Exception):
    # Nessun dettaglio interno verso il client: finirebbe nei log del browser.
    logger.exception("errore non gestito", extra={"path": request.url.path})
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Errore interno del server. Consultare i log per i dettagli."},
    )


# --------------------------------------------------------------------- rotte
API_PREFIX = "/api"

app.include_router(system.router, prefix=API_PREFIX)
app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(family.router, prefix=API_PREFIX)
app.include_router(properties.router, prefix=API_PREFIX)
app.include_router(devices.router, prefix=API_PREFIX)
app.include_router(categories.router, prefix=API_PREFIX)
app.include_router(documents.router, prefix=API_PREFIX)
app.include_router(deadlines.router, prefix=API_PREFIX)
app.include_router(tax.router, prefix=API_PREFIX)
app.include_router(analytics.router, prefix=API_PREFIX)
app.include_router(notifications.router, prefix=API_PREFIX)
app.include_router(smarthome.router, prefix=API_PREFIX)


@app.get("/api", tags=["Sistema"], summary="Informazioni sull'API")
def api_root():
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "documentation": "/docs",
        "health": "/api/health",
    }
