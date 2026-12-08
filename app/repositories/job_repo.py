"""JobRepository managing background jobs, deduplication, checkpoints, and error logs."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import desc, select

from app.core.logging_setup import redact_secrets
from app.database.base import DatabaseManager
from app.models.job import ACTIVE_JOB_STATUSES, JobErrorLog, JobRecord, JobStatus


class JobRepository:
    """Persists job lifecycle, checkpoints, progress counters, and redacted error logs."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    @staticmethod
    def compute_signature(job_type: str, params: dict[str, Any]) -> str:
        canonical = json.dumps({"type": job_type, "params": params}, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def find_active_duplicate(self, signature: str) -> JobRecord | None:
        with self._db.session() as session:
            return session.scalar(
                select(JobRecord).where(
                    JobRecord.signature == signature,
                    JobRecord.status.in_(ACTIVE_JOB_STATUSES),
                )
            )

    def create_job(
        self,
        *,
        job_type: str,
        name: str,
        params: dict[str, Any],
        total_items: int = 0,
        created_by: str = "",
    ) -> JobRecord:
        signature = self.compute_signature(job_type, params)
        with self._db.session() as session:
            record = JobRecord(
                job_type=job_type,
                name=name[:200],
                signature=signature,
                status=JobStatus.PENDING.value,
                params_json=json.dumps(params, ensure_ascii=False),
                checkpoint_json="{}",
                total_items=total_items,
                created_by=created_by[:160],
            )
            session.add(record)
            session.flush()
            return record

    def get_by_id(self, job_id: int) -> JobRecord | None:
        with self._db.session() as session:
            return session.get(JobRecord, job_id)

    def list_jobs(self, *, status: str = "", limit: int = 200) -> list[JobRecord]:
        with self._db.session() as session:
            stmt = select(JobRecord).order_by(desc(JobRecord.created_at), desc(JobRecord.id)).limit(limit)
            if status:
                stmt = stmt.where(JobRecord.status == status)
            return list(session.scalars(stmt).all())

    def update_state(
        self,
        job_id: int,
        *,
        status: str | None = None,
        total_items: int | None = None,
        processed_items: int | None = None,
        found_count: int | None = None,
        duplicate_count: int | None = None,
        error_count: int | None = None,
        last_error: str | None = None,
        checkpoint: dict[str, Any] | None = None,
        mark_started: bool = False,
        mark_finished: bool = False,
    ) -> JobRecord | None:
        with self._db.session() as session:
            rec = session.get(JobRecord, job_id)
            if rec is None:
                return None
            if status is not None:
                rec.status = status
            if total_items is not None:
                rec.total_items = total_items
            if processed_items is not None:
                rec.processed_items = processed_items
            if found_count is not None:
                rec.found_count = found_count
            if duplicate_count is not None:
                rec.duplicate_count = duplicate_count
            if error_count is not None:
                rec.error_count = error_count
            if last_error is not None:
                rec.last_error = redact_secrets(last_error)[:2000]
            if checkpoint is not None:
                rec.checkpoint_json = json.dumps(checkpoint, ensure_ascii=False)
            if mark_started and rec.started_at is None:
                rec.started_at = datetime.now(UTC)
            if mark_finished:
                rec.finished_at = datetime.now(UTC)
            session.flush()
            return rec

    def add_error_log(self, job_id: int, *, target: str, error_code: str, message: str) -> JobErrorLog:
        with self._db.session() as session:
            entry = JobErrorLog(
                job_id=job_id,
                target=redact_secrets(target)[:512],
                error_code=error_code[:64],
                message=redact_secrets(message)[:2000],
            )
            session.add(entry)
            session.flush()
            return entry

    def list_error_logs(self, job_id: int, limit: int = 200) -> list[JobErrorLog]:
        with self._db.session() as session:
            stmt = (
                select(JobErrorLog)
                .where(JobErrorLog.job_id == job_id)
                .order_by(desc(JobErrorLog.id))
                .limit(limit)
            )
            return list(session.scalars(stmt).all())

    def recover_interrupted_jobs(self) -> list[JobRecord]:
        """Mark jobs left in RUNNING state after an unexpected crash/restart as PAUSED so they can resume cleanly."""
        recovered: list[JobRecord] = []
        with self._db.session() as session:
            running = list(
                session.scalars(select(JobRecord).where(JobRecord.status == JobStatus.RUNNING.value)).all()
            )
            for job in running:
                job.status = JobStatus.PAUSED.value
                job.last_error = "Paused automatically after application restart (checkpoint preserved)."
                recovered.append(job)
        return recovered
