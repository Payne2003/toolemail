"""EmailRepository: CRUD, search, filter, sort, pagination, dedup, retention, and dashboard analytics."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import asc, delete, desc, func, or_, select
from sqlalchemy.exc import IntegrityError

from app.database.base import DatabaseManager
from app.models.email_record import EmailRecord, VerificationStatus
from app.models.job import JobRecord, JobStatus
from app.models.proxy import ProxyRecord, ProxyStatus


@dataclass
class EmailFilter:
    """Filter criteria for searching, viewing, or exporting emails."""

    search: str = ""
    domain: str = ""
    country: str = ""
    state: str = ""
    city: str = ""
    industry: str = ""
    verification_status: str = ""
    job_id: int | None = None
    selected_ids: list[int] = field(default_factory=list)
    sort_by: str = "collection_date"
    sort_desc: bool = True
    page: int = 1
    page_size: int = 50


@dataclass
class PagedEmails:
    items: list[EmailRecord]
    total: int
    page: int
    page_size: int

    @property
    def total_pages(self) -> int:
        return max(1, (self.total + self.page_size - 1) // self.page_size)


@dataclass
class DashboardMetrics:
    total_emails: int
    total_domains: int
    total_companies: int
    checked_emails: int
    unverified_emails: int
    duplicate_emails: int
    online_proxies: int
    error_proxies: int
    running_jobs: int
    completed_jobs: int
    by_country: list[tuple[str, int]]
    over_time: list[tuple[str, int]]


_ALLOWED_SORT_COLS = {
    "id": EmailRecord.id,
    "email": EmailRecord.email,
    "domain": EmailRecord.domain,
    "company": EmailRecord.company,
    "country": EmailRecord.country,
    "industry": EmailRecord.industry,
    "verification_status": EmailRecord.verification_status,
    "collection_date": EmailRecord.collection_date,
    "last_verification_date": EmailRecord.last_verification_date,
}


class EmailRepository:
    """Parameterized SQLAlchemy repository for B2B email records."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def upsert_email(
        self,
        *,
        email: str,
        domain: str,
        company: str = "",
        website: str = "",
        country: str = "",
        state: str = "",
        city: str = "",
        industry: str = "",
        source_url: str = "",
        verification_status: str = VerificationStatus.UNVERIFIED.value,
        is_business_email: bool = True,
        is_disposable: bool = False,
        verification_notes: str = "",
        job_id: int | None = None,
    ) -> tuple[EmailRecord, bool]:
        """Insert a normalized email or enrich an existing one without creating duplicates.

        Returns (record, created_bool).
        """
        normalized = email.strip().lower()
        clean_domain = domain.strip().lower()

        with self._db.session() as session:
            existing = session.scalar(select(EmailRecord).where(EmailRecord.email == normalized))
            if existing is not None:
                # Enrich missing metadata fields cleanly without clobbering richer existing data
                if company and not existing.company:
                    existing.company = company[:255]
                if website and not existing.website:
                    existing.website = website[:512]
                if country and not existing.country:
                    existing.country = country[:120]
                if state and not existing.state:
                    existing.state = state[:120]
                if city and not existing.city:
                    existing.city = city[:120]
                if industry and not existing.industry:
                    existing.industry = industry[:160]
                if source_url and not existing.source_url:
                    existing.source_url = source_url[:1024]
                if job_id is not None and existing.job_id is None:
                    existing.job_id = job_id
                session.flush()
                return existing, False

            record = EmailRecord(
                email=normalized,
                domain=clean_domain,
                company=company[:255],
                website=website[:512],
                country=country[:120],
                state=state[:120],
                city=city[:120],
                industry=industry[:160],
                source_url=source_url[:1024],
                verification_status=verification_status,
                is_business_email=is_business_email,
                is_disposable=is_disposable,
                verification_notes=verification_notes,
                collection_date=datetime.now(UTC),
                job_id=job_id,
            )
            session.add(record)
            try:
                session.flush()
                return record, True
            except IntegrityError:
                session.rollback()
                existing = session.scalar(select(EmailRecord).where(EmailRecord.email == normalized))
                assert existing is not None
                return existing, False

    def get_by_id(self, record_id: int) -> EmailRecord | None:
        with self._db.session() as session:
            return session.get(EmailRecord, record_id)

    def get_by_email(self, email: str) -> EmailRecord | None:
        with self._db.session() as session:
            return session.scalar(select(EmailRecord).where(EmailRecord.email == email.strip().lower()))

    def update_verification(
        self,
        email_id: int,
        *,
        status: str,
        is_business_email: bool | None = None,
        is_disposable: bool | None = None,
        notes: str = "",
    ) -> EmailRecord | None:
        with self._db.session() as session:
            rec = session.get(EmailRecord, email_id)
            if rec is None:
                return None
            rec.verification_status = status
            if is_business_email is not None:
                rec.is_business_email = is_business_email
            if is_disposable is not None:
                rec.is_disposable = is_disposable
            rec.verification_notes = notes
            rec.last_verification_date = datetime.now(UTC)
            session.flush()
            return rec

    def _apply_filters(self, stmt, flt: EmailFilter):
        if flt.selected_ids:
            stmt = stmt.where(EmailRecord.id.in_(flt.selected_ids))
        if flt.search.strip():
            term = f"%{flt.search.strip().lower()}%"
            stmt = stmt.where(
                or_(
                    func.lower(EmailRecord.email).like(term),
                    func.lower(EmailRecord.domain).like(term),
                    func.lower(EmailRecord.company).like(term),
                    func.lower(EmailRecord.city).like(term),
                    func.lower(EmailRecord.industry).like(term),
                )
            )
        if flt.domain.strip():
            stmt = stmt.where(func.lower(EmailRecord.domain).like(f"%{flt.domain.strip().lower()}%"))
        if flt.country.strip():
            stmt = stmt.where(func.lower(EmailRecord.country) == flt.country.strip().lower())
        if flt.state.strip():
            stmt = stmt.where(func.lower(EmailRecord.state) == flt.state.strip().lower())
        if flt.city.strip():
            stmt = stmt.where(func.lower(EmailRecord.city).like(f"%{flt.city.strip().lower()}%"))
        if flt.industry.strip():
            stmt = stmt.where(func.lower(EmailRecord.industry).like(f"%{flt.industry.strip().lower()}%"))
        if flt.verification_status.strip():
            stmt = stmt.where(EmailRecord.verification_status == flt.verification_status.strip())
        if flt.job_id is not None:
            stmt = stmt.where(EmailRecord.job_id == flt.job_id)
        return stmt

    def list_paged(self, flt: EmailFilter) -> PagedEmails:
        page = max(1, flt.page)
        page_size = max(1, min(500, flt.page_size))
        sort_col = _ALLOWED_SORT_COLS.get(flt.sort_by, EmailRecord.collection_date)
        order_expr = desc(sort_col) if flt.sort_desc else asc(sort_col)

        with self._db.session() as session:
            count_stmt = self._apply_filters(select(func.count(EmailRecord.id)), flt)
            total = int(session.scalar(count_stmt) or 0)

            data_stmt = (
                self._apply_filters(select(EmailRecord), flt)
                .order_by(order_expr, desc(EmailRecord.id))
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            items = list(session.scalars(data_stmt).all())

        return PagedEmails(items=items, total=total, page=page, page_size=page_size)

    def list_all_matching(self, flt: EmailFilter) -> list[EmailRecord]:
        sort_col = _ALLOWED_SORT_COLS.get(flt.sort_by, EmailRecord.collection_date)
        order_expr = desc(sort_col) if flt.sort_desc else asc(sort_col)
        with self._db.session() as session:
            stmt = self._apply_filters(select(EmailRecord), flt).order_by(order_expr, desc(EmailRecord.id))
            return list(session.scalars(stmt).all())

    def delete_by_ids(self, ids: list[int]) -> int:
        if not ids:
            return 0
        with self._db.session() as session:
            result = session.execute(delete(EmailRecord).where(EmailRecord.id.in_(ids)))
            return int(result.rowcount or 0)

    def deduplicate(self) -> int:
        """Remove any case/whitespace duplicate records and normalize all stored email strings."""
        removed = 0
        with self._db.session() as session:
            rows = list(session.scalars(select(EmailRecord).order_by(asc(EmailRecord.id))).all())
            seen: dict[str, EmailRecord] = {}
            for row in rows:
                norm = row.email.strip().lower()
                if norm in seen:
                    session.delete(row)
                    removed += 1
                else:
                    if row.email != norm:
                        row.email = norm
                    seen[norm] = row
        return removed

    def purge_older_than(self, retention_days: int) -> int:
        cutoff = datetime.now(UTC) - timedelta(days=max(1, retention_days))
        with self._db.session() as session:
            result = session.execute(delete(EmailRecord).where(EmailRecord.collection_date < cutoff))
            return int(result.rowcount or 0)

    def distinct_values(self, column: str) -> list[str]:
        col_map = {
            "country": EmailRecord.country,
            "industry": EmailRecord.industry,
            "domain": EmailRecord.domain,
            "verification_status": EmailRecord.verification_status,
        }
        col = col_map.get(column)
        if col is None:
            return []
        with self._db.session() as session:
            vals = session.scalars(select(func.distinct(col)).where(col != "").order_by(asc(col))).all()
            return [str(v) for v in vals if v]

    def dashboard_metrics(self, days: int = 14) -> DashboardMetrics:
        """Compute live KPI counts and chart series directly from SQLite (zero fake data)."""
        with self._db.session() as session:
            total_emails = int(session.scalar(select(func.count(EmailRecord.id))) or 0)
            total_domains = int(
                session.scalar(select(func.count(func.distinct(EmailRecord.domain))).where(EmailRecord.domain != ""))
                or 0
            )
            total_companies = int(
                session.scalar(
                    select(func.count(func.distinct(EmailRecord.company))).where(EmailRecord.company != "")
                )
                or 0
            )
            unverified_emails = int(
                session.scalar(
                    select(func.count(EmailRecord.id)).where(
                        EmailRecord.verification_status == VerificationStatus.UNVERIFIED.value
                    )
                )
                or 0
            )
            duplicate_emails = int(
                session.scalar(
                    select(func.count(EmailRecord.id)).where(
                        EmailRecord.verification_status == VerificationStatus.DUPLICATE.value
                    )
                )
                or 0
            ) + int(session.scalar(select(func.coalesce(func.sum(JobRecord.duplicate_count), 0))) or 0)
            checked_emails = max(0, total_emails - unverified_emails)

            online_proxies = int(
                session.scalar(
                    select(func.count(ProxyRecord.id)).where(ProxyRecord.status == ProxyStatus.ONLINE.value)
                )
                or 0
            )
            error_proxies = int(
                session.scalar(
                    select(func.count(ProxyRecord.id)).where(
                        ProxyRecord.status.in_(
                            [
                                ProxyStatus.OFFLINE.value,
                                ProxyStatus.TIMEOUT.value,
                                ProxyStatus.AUTH_FAILED.value,
                                ProxyStatus.UNKNOWN_LOCATION.value,
                            ]
                        )
                    )
                )
                or 0
            )
            running_jobs = int(
                session.scalar(select(func.count(JobRecord.id)).where(JobRecord.status == JobStatus.RUNNING.value))
                or 0
            )
            completed_jobs = int(
                session.scalar(select(func.count(JobRecord.id)).where(JobRecord.status == JobStatus.COMPLETED.value))
                or 0
            )

            country_rows = session.execute(
                select(EmailRecord.country, func.count(EmailRecord.id).label("cnt"))
                .group_by(EmailRecord.country)
                .order_by(desc("cnt"))
                .limit(8)
            ).all()
            by_country = [(str(c or "Unknown"), int(cnt)) for c, cnt in country_rows]

            today = datetime.now(UTC).date()
            start_day = today - timedelta(days=days - 1)
            day_rows = session.execute(
                select(func.date(EmailRecord.collection_date), func.count(EmailRecord.id))
                .where(EmailRecord.collection_date >= datetime(start_day.year, start_day.month, start_day.day, tzinfo=UTC))
                .group_by(func.date(EmailRecord.collection_date))
            ).all()
            counts_by_day = {str(d): int(c) for d, c in day_rows}
            over_time: list[tuple[str, int]] = []
            for offset in range(days):
                day = start_day + timedelta(days=offset)
                key = day.isoformat()
                over_time.append((day.strftime("%m-%d"), counts_by_day.get(key, 0)))

        return DashboardMetrics(
            total_emails=total_emails,
            total_domains=total_domains,
            total_companies=total_companies,
            checked_emails=checked_emails,
            unverified_emails=unverified_emails,
            duplicate_emails=duplicate_emails,
            online_proxies=online_proxies,
            error_proxies=error_proxies,
            running_jobs=running_jobs,
            completed_jobs=completed_jobs,
            by_country=by_country,
            over_time=over_time,
        )
