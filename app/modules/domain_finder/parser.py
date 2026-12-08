"""Domain and website target parsers supporting manual text, TXT, CSV, and Excel (.xlsx)."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

from app.core.exceptions import ValidationError
from app.security.sanitization import normalize_domain, normalize_url

_SPLIT_RE = re.compile(r"[\r\n,;]+")


@dataclass(frozen=True)
class DomainTarget:
    domain: str
    start_url: str
    company: str = ""
    country: str = ""
    state: str = ""
    city: str = ""
    industry: str = ""


def parse_domain_text(raw_text: str) -> list[DomainTarget]:
    """Parse manual single or multi-line domains/websites and deduplicate by normalized domain."""
    targets: list[DomainTarget] = []
    seen: set[str] = set()
    for token in _SPLIT_RE.split(str(raw_text or "")):
        item = token.strip()
        if not item or item.startswith("#"):
            continue
        try:
            domain = normalize_domain(item)
            url = normalize_url(item)
        except ValidationError:
            continue
        if domain in seen:
            continue
        seen.add(domain)
        targets.append(DomainTarget(domain=domain, start_url=url))
    return targets


def parse_domain_file(file_path: Path) -> list[DomainTarget]:
    """Import domains/websites from TXT, CSV, or Excel (.xlsx)."""
    path = Path(file_path)
    if not path.is_file():
        raise ValidationError(f"Import file not found: {path}")

    suffix = path.suffix.lower()
    if suffix == ".txt":
        return parse_domain_text(path.read_text(encoding="utf-8-sig"))

    if suffix == ".csv":
        return _parse_csv(path)

    if suffix in (".xlsx", ".xlsm"):
        return _parse_xlsx(path)

    raise ValidationError(f"Unsupported domain import format '{suffix}'. Use TXT, CSV, or XLSX.")


def _target_from_mapping(row: dict[str, str]) -> DomainTarget | None:
    norm = {str(k).strip().lower(): str(v or "").strip() for k, v in row.items() if k is not None}
    raw_target = norm.get("website") or norm.get("url") or norm.get("domain") or ""
    if not raw_target:
        # Fallback to first non-empty value
        for val in norm.values():
            if "." in val:
                raw_target = val
                break
    if not raw_target:
        return None
    try:
        domain = normalize_domain(raw_target)
        url = normalize_url(raw_target)
    except ValidationError:
        return None
    return DomainTarget(
        domain=domain,
        start_url=url,
        company=norm.get("company") or norm.get("company_name") or "",
        country=norm.get("country") or "",
        state=norm.get("state") or "",
        city=norm.get("city") or "",
        industry=norm.get("industry") or "",
    )


def _parse_csv(path: Path) -> list[DomainTarget]:
    targets: list[DomainTarget] = []
    seen: set[str] = set()
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        sample = fh.read(2048)
        fh.seek(0)
        has_header = any(h in sample.lower() for h in ("domain", "website", "url", "company"))
        if has_header:
            for row in csv.DictReader(fh):
                target = _target_from_mapping(row)
                if target and target.domain not in seen:
                    seen.add(target.domain)
                    targets.append(target)
        else:
            for row_vals in csv.reader(fh):
                for cell in row_vals:
                    for t in parse_domain_text(cell):
                        if t.domain not in seen:
                            seen.add(t.domain)
                            targets.append(t)
    return targets


def _parse_xlsx(path: Path) -> list[DomainTarget]:
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = wb.active
        if sheet is None:
            return []
        rows = list(sheet.iter_rows(values_only=True))
    finally:
        wb.close()

    if not rows:
        return []

    first_row = [str(c or "").strip().lower() for c in rows[0]]
    has_header = any(h in first_row for h in ("domain", "website", "url", "company"))

    targets: list[DomainTarget] = []
    seen: set[str] = set()
    if has_header:
        headers = [str(c or "").strip() for c in rows[0]]
        for vals in rows[1:]:
            mapping = {headers[i]: str(vals[i] or "") for i in range(min(len(headers), len(vals)))}
            target = _target_from_mapping(mapping)
            if target and target.domain not in seen:
                seen.add(target.domain)
                targets.append(target)
    else:
        for vals in rows:
            for cell in vals:
                if cell is None:
                    continue
                for t in parse_domain_text(str(cell)):
                    if t.domain not in seen:
                        seen.add(t.domain)
                        targets.append(t)
    return targets
