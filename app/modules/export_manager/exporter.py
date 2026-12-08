"""ExportManagerService exporting B2B email records to XLSX, CSV, TXT, and JSON with formula-injection guards."""

from __future__ import annotations

import csv
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from app.auth.models import SensitiveAction
from app.auth.session_manager import AuthSessionManager
from app.core.exceptions import ValidationError
from app.models.email_record import EmailRecord
from app.modules.audit_logs.service import AuditService
from app.repositories.email_repo import EmailFilter, EmailRepository
from app.security.sanitization import sanitize_csv_cell, sanitize_excel_cell, sanitize_filename

EXPORT_HEADERS: list[str] = [
    "ID",
    "Email",
    "Domain",
    "Company",
    "Website",
    "Country",
    "State",
    "City",
    "Industry",
    "Source URL",
    "Verification Status",
    "Collection Date",
    "Last Verification Date",
    "Job ID",
]


class ExportFormat(StrEnum):
    XLSX = "xlsx"
    CSV = "csv"
    TXT = "txt"
    JSON = "json"


@dataclass
class ExportResult:
    file_path: Path
    fmt: ExportFormat
    row_count: int


def _record_to_row(rec: EmailRecord) -> list[str]:
    return [
        str(rec.id),
        rec.email,
        rec.domain,
        rec.company,
        rec.website,
        rec.country,
        rec.state,
        rec.city,
        rec.industry,
        rec.source_url,
        rec.verification_status,
        rec.collection_date.isoformat() if rec.collection_date else "",
        rec.last_verification_date.isoformat() if rec.last_verification_date else "",
        str(rec.job_id) if rec.job_id is not None else "",
    ]


class ExportManagerService:
    """Server-authorized exporter supporting XLSX, CSV, TXT, JSON with progress reporting and formula safety."""

    def __init__(
        self,
        email_repo: EmailRepository,
        auth: AuthSessionManager,
        audit: AuditService,
    ) -> None:
        self._repo = email_repo
        self._auth = auth
        self._audit = audit

    async def export_emails(
        self,
        *,
        output_dir: Path,
        fmt: ExportFormat,
        flt: EmailFilter,
        filename_prefix: str = "hanamedia_emails",
        progress_cb: Callable[[int, int], None] | None = None,
    ) -> ExportResult:
        await self._auth.require_server_authorization(
            SensitiveAction.EXPORT_EXECUTE,
            {"format": fmt.value, "country": flt.country, "domain": flt.domain, "job_id": flt.job_id},
        )

        out_dir = Path(output_dir).expanduser().resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        if not out_dir.is_dir():
            raise ValidationError(f"Output directory is not writable: {out_dir}")

        records = self._repo.list_all_matching(flt)
        total = len(records)
        stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        safe_prefix = sanitize_filename(filename_prefix, "hanamedia_emails")
        target_path = out_dir / f"{safe_prefix}_{stamp}.{fmt.value}"

        if fmt == ExportFormat.XLSX:
            self._write_xlsx(target_path, records, progress_cb)
        elif fmt == ExportFormat.CSV:
            self._write_csv(target_path, records, progress_cb)
        elif fmt == ExportFormat.TXT:
            self._write_txt(target_path, records, progress_cb)
        elif fmt == ExportFormat.JSON:
            self._write_json(target_path, records, progress_cb)
        else:
            raise ValidationError(f"Unsupported export format: {fmt}")

        if progress_cb:
            progress_cb(total, total)

        self._audit.log(
            "export.execute",
            resource=str(target_path.name),
            details=f"Exported {total} rows as {fmt.value.upper()}",
        )
        return ExportResult(file_path=target_path, fmt=fmt, row_count=total)

    @staticmethod
    def _write_xlsx(
        path: Path,
        records: list[EmailRecord],
        progress_cb: Callable[[int, int], None] | None,
    ) -> None:
        wb = Workbook()
        ws = wb.active
        assert ws is not None
        ws.title = "HanaMedia Emails"

        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
        header_align = Alignment(horizontal="left", vertical="center")

        ws.append(EXPORT_HEADERS)
        for col_idx in range(1, len(EXPORT_HEADERS) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_align
        ws.freeze_panes = "A2"

        total = len(records)
        for idx, rec in enumerate(records, start=1):
            safe_row = [sanitize_excel_cell(val) for val in _record_to_row(rec)]
            ws.append(safe_row)
            if progress_cb and (idx % 25 == 0 or idx == total):
                progress_cb(idx, total)

        # Reasonable column widths
        widths = [8, 34, 24, 26, 30, 18, 16, 16, 22, 38, 22, 24, 24, 10]
        for col_idx, width in enumerate(widths, start=1):
            col_letter = ws.cell(row=1, column=col_idx).column_letter
            ws.column_dimensions[col_letter].width = width

        wb.save(path)
        wb.close()

    @staticmethod
    def _write_csv(
        path: Path,
        records: list[EmailRecord],
        progress_cb: Callable[[int, int], None] | None,
    ) -> None:
        total = len(records)
        with path.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(EXPORT_HEADERS)
            for idx, rec in enumerate(records, start=1):
                writer.writerow([sanitize_csv_cell(val) for val in _record_to_row(rec)])
                if progress_cb and (idx % 25 == 0 or idx == total):
                    progress_cb(idx, total)

    @staticmethod
    def _write_txt(
        path: Path,
        records: list[EmailRecord],
        progress_cb: Callable[[int, int], None] | None,
    ) -> None:
        total = len(records)
        lines: list[str] = []
        for idx, rec in enumerate(records, start=1):
            lines.append(rec.email)
            if progress_cb and (idx % 50 == 0 or idx == total):
                progress_cb(idx, total)
        path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

    @staticmethod
    def _write_json(
        path: Path,
        records: list[EmailRecord],
        progress_cb: Callable[[int, int], None] | None,
    ) -> None:
        total = len(records)
        items: list[dict] = []
        for idx, rec in enumerate(records, start=1):
            items.append(
                {
                    "id": rec.id,
                    "email": rec.email,
                    "domain": rec.domain,
                    "company": rec.company,
                    "website": rec.website,
                    "country": rec.country,
                    "state": rec.state,
                    "city": rec.city,
                    "industry": rec.industry,
                    "source_url": rec.source_url,
                    "verification_status": rec.verification_status,
                    "is_business_email": rec.is_business_email,
                    "is_disposable": rec.is_disposable,
                    "collection_date": rec.collection_date.isoformat() if rec.collection_date else None,
                    "last_verification_date": (
                        rec.last_verification_date.isoformat() if rec.last_verification_date else None
                    ),
                    "job_id": rec.job_id,
                }
            )
            if progress_cb and (idx % 50 == 0 or idx == total):
                progress_cb(idx, total)
        path.write_text(json.dumps({"count": total, "items": items}, ensure_ascii=False, indent=2), encoding="utf-8")
