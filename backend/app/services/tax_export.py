"""Generazione dello ZIP "Prepara per il commercialista".

Garanzie richieste dal PRD:
  * gli originali non vengono mai alterati (si legge e si copia);
  * ogni export e' tracciato in `ExportJob` con hash SHA-256;
  * lo ZIP contiene le cartelle per categoria, un riepilogo leggibile e
    `manifest_documenti.csv` con l'hash di ogni file;
  * gli export temporanei scadono e vengono ripuliti dallo scheduler.
"""

from __future__ import annotations

import csv
import io
import unicodedata
import uuid
import zipfile
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.crypto import sha256_file
from app.core.logging import get_logger
from app.models.enums import ExportStatus
from app.models.tax import ExportJob, TaxDocument, TaxYear
from app.models.user import User
from app.services import storage

logger = get_logger(__name__)

MANIFEST_FILENAME = "manifest_documenti.csv"
README_FILENAME = "00_README_Riepilogo.txt"


class ExportError(RuntimeError):
    """L'export non e' stato completato."""


def _slug(value: str) -> str:
    """Nome sicuro per cartelle e file dentro lo ZIP."""
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return "_".join(part for part in normalized.replace("/", "-").split()) or "Senza_nome"


def export_path(relative_path: str) -> Path:
    """Risolve un percorso dentro `EXPORTS_DIR`, bloccando i path traversal."""
    root = settings.exports_dir.resolve()
    candidate = (root / relative_path).resolve()
    if not candidate.is_relative_to(root):
        raise ExportError(f"Percorso di export non valido: {relative_path!r}")
    return candidate


def _load_tax_year(db: Session, tax_year_id: int) -> TaxYear:
    tax_year = db.scalar(
        select(TaxYear)
        .options(
            selectinload(TaxYear.member),
            selectinload(TaxYear.documents).selectinload(TaxDocument.document),
            selectinload(TaxYear.documents).selectinload(TaxDocument.category),
        )
        .where(TaxYear.id == tax_year_id)
    )
    if tax_year is None:
        raise ExportError(f"Raccolta fiscale {tax_year_id} inesistente.")
    return tax_year


def preview_export(db: Session, tax_year_id: int) -> dict:
    """Anteprima dello step 3 del wizard: cosa entra e cosa resta fuori."""
    tax_year = _load_tax_year(db, tax_year_id)
    included: list[dict] = []
    excluded: list[dict] = []

    for tax_doc in tax_year.documents:
        row = {
            "tax_document_id": tax_doc.id,
            "document_id": tax_doc.document_id,
            "title": tax_doc.document.title if tax_doc.document else "(documento mancante)",
            "category_code": tax_doc.category.code,
            "category_name": tax_doc.category.name,
            "document_date": tax_doc.document_date,
            "amount": tax_doc.amount,
            "issuer": tax_doc.issuer,
            "verification_status": tax_doc.verification_status,
        }
        (included if tax_doc.is_exportable else excluded).append(row)

    totals: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    for row in included:
        if row["amount"] is not None:
            totals[row["category_name"]] += Decimal(str(row["amount"]))

    return {
        "tax_year_id": tax_year.id,
        "year": tax_year.year,
        "member_name": tax_year.member.display_name,
        "status": tax_year.status,
        "included": included,
        "excluded": excluded,
        "included_count": len(included),
        "excluded_count": len(excluded),
        "totals_by_category": {k: str(v) for k, v in sorted(totals.items())},
        "total_amount": str(sum(totals.values()) if totals else Decimal("0")),
    }


def _readme_text(tax_year: TaxYear, rows: list[dict], excluded_count: int) -> str:
    by_category: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_category[row["folder"]].append(row)

    lines = [
        "=" * 72,
        f"DICHIARAZIONE DEI REDDITI — ANNO D'IMPOSTA {tax_year.year}",
        f"Contribuente: {tax_year.member.display_name}",
        "=" * 72,
        "",
        f"Export generato il : {datetime.now(UTC).astimezone().strftime('%d/%m/%Y %H:%M')}",
        f"Documenti inclusi  : {len(rows)}",
        f"Documenti esclusi  : {excluded_count} (marcati come esclusi o duplicati)",
        "",
        "-" * 72,
        "CONTENUTO PER CATEGORIA",
        "-" * 72,
    ]

    grand_total = Decimal("0")
    for folder in sorted(by_category):
        items = by_category[folder]
        subtotal = sum(
            (Decimal(str(i["amount"])) for i in items if i["amount"] not in (None, "")),
            Decimal("0"),
        )
        grand_total += subtotal
        lines.append("")
        plural = "documento" if len(items) == 1 else "documenti"
        lines.append(f"{folder}  ({len(items)} {plural} — totale {subtotal:.2f} EUR)")
        for item in sorted(items, key=lambda i: (str(i["date"] or ""), i["filename"])):
            amount = f"{Decimal(str(item['amount'])):.2f} EUR" if item["amount"] else "—"
            date_str = item["date"] or "data non indicata"
            lines.append(f"    · {item['filename']}  |  {date_str}  |  {amount}")

    lines += [
        "",
        "-" * 72,
        f"TOTALE COMPLESSIVO DICHIARATO: {grand_total:.2f} EUR",
        "-" * 72,
        "",
        "NOTE",
        "  · Gli importi sono quelli inseriti manualmente in fase di caricamento",
        "    e non sostituiscono la verifica del professionista.",
        f"  · Il file {MANIFEST_FILENAME} riporta l'hash SHA-256 di ogni documento,",
        "    utile per verificare che nulla sia stato alterato durante la consegna.",
        "  · I documenti sono copie: gli originali restano nell'archivio di famiglia.",
        "",
    ]
    if tax_year.notes:
        lines += ["NOTE DELLA RACCOLTA", f"  {tax_year.notes}", ""]
    return "\n".join(lines)


def generate_export(db: Session, tax_year_id: int, requested_by: User | None = None) -> ExportJob:
    """Genera lo ZIP strutturato e registra il job. Non modifica gli originali."""
    tax_year = _load_tax_year(db, tax_year_id)
    member_slug = _slug(tax_year.member.display_name)

    job = ExportJob(
        uid=uuid.uuid4().hex,
        tax_year_id=tax_year.id,
        member_id=tax_year.member_id,
        requested_by_id=requested_by.id if requested_by else None,
        year=tax_year.year,
        status=ExportStatus.RUNNING,
    )
    db.add(job)
    db.flush()

    filename = f"Dichiarazione_{tax_year.year}_{member_slug}_{job.uid[:8]}.zip"
    relative_path = f"{tax_year.year}/{filename}"
    destination = export_path(relative_path)
    destination.parent.mkdir(parents=True, exist_ok=True)

    manifest_rows: list[dict] = []
    excluded_count = 0
    used_names: set[str] = set()

    try:
        # Scrittura su file temporaneo: uno ZIP parziale non deve mai essere
        # scaricabile se la generazione fallisce a meta'.
        temporary = destination.with_suffix(".zip.part")
        with zipfile.ZipFile(
            temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        ) as archive:
            for tax_doc in tax_year.documents:
                if not tax_doc.is_exportable:
                    excluded_count += 1
                    continue
                document = tax_doc.document
                if document is None or document.blob is None:
                    logger.warning(
                        "documento fiscale senza blob, saltato",
                        extra={"tax_document_id": tax_doc.id},
                    )
                    excluded_count += 1
                    continue

                blob = document.blob
                try:
                    content = storage.read_bytes(
                        blob.relative_path, blob.is_encrypted, blob.wrapped_key, blob.nonce
                    )
                except Exception as exc:
                    raise ExportError(f"Documento «{document.title}» non leggibile: {exc}") from exc

                folder = tax_doc.category.folder_name
                base_name = storage.sanitize_filename(blob.original_filename)
                # Prefisso con la data per un ordinamento naturale nella cartella.
                if tax_doc.document_date:
                    base_name = f"{tax_doc.document_date.isoformat()}_{base_name}"
                arc_name = f"{folder}/{base_name}"

                # Disambigua i nomi ripetuti dentro la stessa cartella.
                if arc_name in used_names:
                    stem, dot, suffix = base_name.rpartition(".")
                    counter = 2
                    while arc_name in used_names:
                        candidate = (
                            f"{stem}_{counter}.{suffix}" if dot else f"{base_name}_{counter}"
                        )
                        arc_name = f"{folder}/{candidate}"
                        counter += 1
                used_names.add(arc_name)

                archive.writestr(arc_name, content)
                manifest_rows.append(
                    {
                        "filename": arc_name.split("/", 1)[1],
                        "folder": folder,
                        "category": tax_doc.category.name,
                        "date": tax_doc.document_date.isoformat() if tax_doc.document_date else "",
                        "amount": str(tax_doc.amount) if tax_doc.amount is not None else "",
                        "member": tax_year.member.display_name,
                        "issuer": tax_doc.issuer or "",
                        "notes": tax_doc.accountant_notes or "",
                        "sha256": blob.sha256,
                    }
                )

            # Se una categoria era presente nella raccolta ma tutti i suoi
            # documenti sono stati esclusi, si lascia comunque la cartella con
            # un segnaposto: il commercialista vede che quella voce e' stata
            # considerata e volutamente svuotata, non dimenticata.
            for category in sorted(
                {td.category for td in tax_year.documents}, key=lambda c: c.code
            ):
                folder = category.folder_name
                if not any(row["folder"] == folder for row in manifest_rows):
                    archive.writestr(f"{folder}/.vuota", "")

            archive.writestr(README_FILENAME, _readme_text(tax_year, manifest_rows, excluded_count))

            buffer = io.StringIO()
            writer = csv.DictWriter(
                buffer,
                fieldnames=[
                    "filename",
                    "folder",
                    "category",
                    "date",
                    "amount",
                    "member",
                    "issuer",
                    "notes",
                    "sha256",
                ],
                delimiter=";",
                quoting=csv.QUOTE_MINIMAL,
            )
            writer.writeheader()
            writer.writerows(manifest_rows)
            # BOM UTF-8: Excel in italiano apre il CSV con gli accenti corretti.
            archive.writestr(MANIFEST_FILENAME, "﻿" + buffer.getvalue())

        temporary.replace(destination)

    except Exception as exc:
        destination.with_suffix(".zip.part").unlink(missing_ok=True)
        job.status = ExportStatus.FAILED
        job.error_message = str(exc)[:2000]
        db.flush()
        logger.error("export fiscale fallito", extra={"job": job.uid, "error": str(exc)})
        raise

    total = sum((Decimal(row["amount"]) for row in manifest_rows if row["amount"]), Decimal("0"))
    job.status = ExportStatus.COMPLETED
    job.filename = filename
    job.relative_path = relative_path
    job.size_bytes = destination.stat().st_size
    job.sha256 = sha256_file(destination)
    job.document_count = len(manifest_rows)
    job.excluded_count = excluded_count
    job.total_amount = total
    job.completed_at = datetime.now(UTC)
    job.expires_at = datetime.now(UTC) + timedelta(days=max(settings.export_retention_days, 1))
    job.summary = {
        "categories": sorted({row["folder"] for row in manifest_rows}),
        "documents": len(manifest_rows),
        "excluded": excluded_count,
        "total_amount": str(total),
    }
    db.flush()

    logger.info(
        "export fiscale completato",
        extra={"job": job.uid, "year": job.year, "documents": job.document_count},
    )
    return job


def purge_expired_exports(db: Session) -> int:
    """Elimina gli ZIP scaduti dal disco e ne marca il job."""
    now = datetime.now(UTC)
    jobs = list(
        db.scalars(
            select(ExportJob).where(
                ExportJob.status == ExportStatus.COMPLETED,
                ExportJob.expires_at.is_not(None),
                ExportJob.expires_at < now,
            )
        ).all()
    )
    removed = 0
    for job in jobs:
        if job.relative_path:
            try:
                export_path(job.relative_path).unlink(missing_ok=True)
                removed += 1
            except (ExportError, OSError) as exc:
                logger.warning("export non eliminabile: %s", exc)
        job.status = ExportStatus.EXPIRED
        job.relative_path = None
    db.commit()
    return removed
