"""Generazione di anteprime (thumbnail) per PDF e immagini.

Job opzionale e non bloccante: su NAS entry-level puo' essere disattivato con
`ENABLE_PREVIEWS=false` senza impatti sulle funzionalita' principali.
Le anteprime sono rigenerabili dagli originali, quindi non vanno backuppate.
"""

from __future__ import annotations

import contextlib
import io
from pathlib import Path

from app.core.config import settings
from app.core.logging import get_logger
from app.models.document import FileBlob
from app.services import storage

logger = get_logger(__name__)

PREVIEW_MAX_SIZE = (1200, 1200)
THUMBNAIL_MAX_SIZE = (400, 400)
PREVIEW_FORMAT = "WEBP"
PREVIEW_QUALITY = 82

PREVIEWABLE_MIME_PREFIXES = ("image/",)
PREVIEWABLE_MIME_TYPES = ("application/pdf",)


def can_preview(mime_type: str) -> bool:
    return mime_type in PREVIEWABLE_MIME_TYPES or mime_type.startswith(PREVIEWABLE_MIME_PREFIXES)


def preview_path(relative_path: str) -> Path:
    """Risolve un percorso dentro `PREVIEWS_DIR`, bloccando i path traversal."""
    root = settings.previews_dir.resolve()
    candidate = (root / relative_path).resolve()
    if not candidate.is_relative_to(root):
        raise ValueError(f"Percorso anteprima non valido: {relative_path!r}")
    return candidate


def _render_pdf_first_page(content: bytes) -> bytes | None:
    try:
        import pypdfium2 as pdfium
    except ImportError:  # pragma: no cover - dipende dall'immagine
        logger.warning("pypdfium2 non disponibile: anteprime PDF disattivate")
        return None

    document = None
    try:
        document = pdfium.PdfDocument(content)
        if len(document) == 0:
            return None
        # Scala 2x rispetto ai 72 dpi nativi: leggibile anche su schermi Retina.
        bitmap = document[0].render(scale=2)
        image = bitmap.to_pil()
        buffer = io.BytesIO()
        image.thumbnail(PREVIEW_MAX_SIZE)
        image.convert("RGB").save(buffer, PREVIEW_FORMAT, quality=PREVIEW_QUALITY, method=4)
        return buffer.getvalue()
    except Exception as exc:
        logger.warning("anteprima PDF non generata: %s", exc)
        return None
    finally:
        if document is not None:
            # Chiusura best effort: un errore qui non deve mascherare
            # l'eventuale eccezione originale del rendering.
            with contextlib.suppress(Exception):
                document.close()


def _render_image(content: bytes) -> bytes | None:
    try:
        from PIL import Image, ImageOps
    except ImportError:  # pragma: no cover
        return None
    try:
        with Image.open(io.BytesIO(content)) as image:
            # Applica l'orientamento EXIF: le foto scattate da iPhone in
            # verticale arriverebbero altrimenti ruotate di 90 gradi.
            image = ImageOps.exif_transpose(image)
            image.thumbnail(PREVIEW_MAX_SIZE)
            buffer = io.BytesIO()
            image.convert("RGB").save(buffer, PREVIEW_FORMAT, quality=PREVIEW_QUALITY, method=4)
            return buffer.getvalue()
    except Exception as exc:
        logger.warning("anteprima immagine non generata: %s", exc)
        return None


def generate_for_blob(blob: FileBlob) -> str | None:
    """Genera l'anteprima di un blob e restituisce il percorso relativo."""
    if not settings.enable_previews or not can_preview(blob.mime_type):
        return None
    try:
        content = storage.read_bytes(
            blob.relative_path, blob.is_encrypted, blob.wrapped_key, blob.nonce
        )
    except Exception as exc:
        logger.warning("originale non leggibile per l'anteprima: %s", exc)
        return None

    rendered = (
        _render_pdf_first_page(content)
        if blob.mime_type == "application/pdf"
        else _render_image(content)
    )
    if rendered is None:
        return None

    relative = f"{blob.uid[:2]}/{blob.uid}.webp"
    destination = preview_path(relative)
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        destination.write_bytes(rendered)
    except OSError as exc:
        logger.warning("anteprima non salvata: %s", exc)
        return None

    logger.info("anteprima generata", extra={"blob": blob.uid, "bytes": len(rendered)})
    return relative


def read_preview(relative_path: str) -> bytes | None:
    try:
        path = preview_path(relative_path)
    except ValueError:
        return None
    return path.read_bytes() if path.exists() else None


def delete_preview(relative_path: str | None) -> bool:
    if not relative_path:
        return False
    try:
        path = preview_path(relative_path)
    except ValueError:
        return False
    if path.exists():
        path.unlink()
        return True
    return False
