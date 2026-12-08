"""Database repository and Export Manager tests (XLSX, CSV, TXT, JSON + formula injection protection)."""

from __future__ import annotations

import csv
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from openpyxl import load_workbook

from app.models.email_record import EmailRecord, VerificationStatus
from app.modules.export_manager.exporter import ExportFormat
from app.repositories.email_repo import EmailFilter


async def test_database_crud_filter_pagination_dedup_retention_and_exports(authed_container, tmp_path: Path) -> None:
    repo = authed_container.email_repo

    # Insert records including formula-injection payload in company name!
    r1, created1 = repo.upsert_email(
        email="INFO@Alpha.com",
        domain="alpha.com",
        company="=CMD|' /C calc'!A0",
        website="https://alpha.com",
        country="United States",
        state="California",
        city="Los Angeles",
        industry="Media & Entertainment",
        source_url="https://alpha.com/contact",
        verification_status=VerificationStatus.MX_AVAILABLE.value,
    )
    assert created1 is True
    assert r1.email == "info@alpha.com"

    # Duplicate upsert enriches rather than duplicating
    r1_dup, created_dup = repo.upsert_email(
        email="info@alpha.com",
        domain="alpha.com",
        company="Alpha Media",
    )
    assert created_dup is False
    assert r1_dup.id == r1.id

    r2, _ = repo.upsert_email(
        email="contact@beta.vn",
        domain="beta.vn",
        company="Beta Vietnam",
        website="https://beta.vn",
        country="Vietnam",
        city="Ho Chi Minh City",
        industry="Information Technology & SaaS",
        source_url="https://beta.vn/contact",
        verification_status=VerificationStatus.UNVERIFIED.value,
    )

    # Search & filter & pagination
    us_only = repo.list_paged(EmailFilter(country="United States", page=1, page_size=10))
    assert us_only.total == 1
    assert us_only.items[0].email == "info@alpha.com"

    metrics = repo.dashboard_metrics()
    assert metrics.total_emails == 2
    assert metrics.total_domains == 2
    assert metrics.unverified_emails == 1
    assert metrics.checked_emails == 1

    # Export XLSX & verify formula injection neutralized
    progress_calls: list[tuple[int, int]] = []
    xlsx_res = await authed_container.export_manager.export_emails(
        output_dir=tmp_path / "out",
        fmt=ExportFormat.XLSX,
        flt=EmailFilter(),
        progress_cb=lambda c, t: progress_calls.append((c, t)),
    )
    assert xlsx_res.file_path.is_file()
    assert xlsx_res.row_count == 2
    assert progress_calls[-1] == (2, 2)

    wb = load_workbook(xlsx_res.file_path)
    ws = wb.active
    assert ws is not None
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    assert rows[0][1] == "Email"
    alpha_row = [row for row in rows[1:] if row[1] == "info@alpha.com"][0]
    assert str(alpha_row[3]).startswith("'=CMD")  # Formula injection neutralized!

    # Export CSV
    csv_res = await authed_container.export_manager.export_emails(
        output_dir=tmp_path / "out",
        fmt=ExportFormat.CSV,
        flt=EmailFilter(country="United States"),
    )
    with csv_res.file_path.open("r", encoding="utf-8-sig") as fh:
        csv_rows = list(csv.reader(fh))
    assert len(csv_rows) == 2
    assert csv_rows[1][3].startswith("'=CMD")

    # Export TXT
    txt_res = await authed_container.export_manager.export_emails(
        output_dir=tmp_path / "out",
        fmt=ExportFormat.TXT,
        flt=EmailFilter(selected_ids=[r2.id]),
    )
    assert txt_res.file_path.read_text(encoding="utf-8").strip() == "contact@beta.vn"

    # Export JSON
    json_res = await authed_container.export_manager.export_emails(
        output_dir=tmp_path / "out",
        fmt=ExportFormat.JSON,
        flt=EmailFilter(),
    )
    parsed_json = json.loads(json_res.file_path.read_text(encoding="utf-8"))
    assert parsed_json["count"] == 2

    # Retention purge test
    with authed_container.db.session() as s:
        old = s.get(EmailRecord, r2.id)
        assert old is not None
        old.collection_date = datetime.now(UTC) - timedelta(days=365)
    purged = repo.purge_older_than(180)
    assert purged == 1
    assert repo.get_by_id(r2.id) is None
