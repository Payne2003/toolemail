"""JobManagerService orchestrating Domain Finder, Country Finder, Email Verification, and Proxy Check jobs.

Features:
- Create, Start, Pause, Resume, Cancel, Stop, Retry
- Duplicate active job prevention
- Incremental result saving & checkpoint persistence after every item
- Crash recovery on restart (RUNNING -> PAUSED)
- Automatic stop on source access denial (HTTP 403/429) or Super Admin session revocation
- Bounded concurrency & transient retry with exponential backoff
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from dataclasses import dataclass, field
from typing import Any

from app.auth.models import SensitiveAction
from app.auth.session_manager import AuthSessionManager
from app.core.events import EventBus
from app.core.exceptions import (
    AccessDeniedBySourceError,
    ProxyRequiredError,
    SessionRevokedError,
    ValidationError,
)
from app.core.logging_setup import redact_secrets
from app.models.email_record import VerificationStatus
from app.models.job import JobRecord, JobStatus, JobType
from app.modules.audit_logs.service import AuditService
from app.modules.country_finder.finder import CountryFinderService, CountrySearchQuery
from app.modules.domain_finder.crawler import CrawlOptions, DomainCrawlerService
from app.modules.domain_finder.parser import DomainTarget
from app.modules.email_verification.verifier import EmailVerifierService
from app.modules.proxy_manager.checker import ProxyManagerService
from app.repositories.email_repo import EmailRepository
from app.repositories.job_repo import JobRepository

logger = logging.getLogger("hanamedia.job_manager")


@dataclass
class JobControl:
    """Per-job cooperative pause/cancel/stop signals."""

    paused: threading.Event = field(default_factory=threading.Event)
    canceled: threading.Event = field(default_factory=threading.Event)
    stopped: threading.Event = field(default_factory=threading.Event)

    def should_halt(self) -> bool:
        return self.canceled.is_set() or self.stopped.is_set()


class JobManagerService:
    """Central orchestrator for background tasks with strict server-side authorization & checkpoint recovery."""

    def __init__(
        self,
        *,
        job_repo: JobRepository,
        email_repo: EmailRepository,
        auth: AuthSessionManager,
        audit: AuditService,
        crawler: DomainCrawlerService,
        country_finder: CountryFinderService,
        proxy_manager: ProxyManagerService,
        email_verifier: EmailVerifierService,
        event_bus: EventBus,
        default_concurrency: int = 4,
        max_retries: int = 2,
    ) -> None:
        self._jobs = job_repo
        self._emails = email_repo
        self._auth = auth
        self._audit = audit
        self._crawler = crawler
        self._country_finder = country_finder
        self._proxies = proxy_manager
        self._verifier = email_verifier
        self._bus = event_bus
        self.default_concurrency = max(1, default_concurrency)
        self.max_retries = max(0, max_retries)

        self._lock = threading.RLock()
        self._controls: dict[int, JobControl] = {}

        # Immediately stop all running jobs if Super Admin session is revoked
        self._auth.register_revocation_hook(self.stop_all_on_revocation)

    def recover_on_startup(self) -> list[JobRecord]:
        recovered = self._jobs.recover_interrupted_jobs()
        if recovered:
            self._audit.log(
                "job.recover",
                details=f"Recovered {len(recovered)} interrupted job(s) into PAUSED state.",
            )
        return recovered

    def list_jobs(self, *, status: str = "") -> list[JobRecord]:
        return self._jobs.list_jobs(status=status)

    def get_job(self, job_id: int) -> JobRecord | None:
        return self._jobs.get_by_id(job_id)

    def get_error_logs(self, job_id: int):
        return self._jobs.list_error_logs(job_id)

    async def create_job(
        self,
        *,
        job_type: JobType,
        name: str,
        params: dict[str, Any],
        total_items: int,
    ) -> JobRecord:
        action = {
            JobType.DOMAIN_FINDER: SensitiveAction.DOMAIN_FINDER_RUN,
            JobType.COUNTRY_FINDER: SensitiveAction.COUNTRY_FINDER_RUN,
            JobType.EMAIL_VERIFICATION: SensitiveAction.EMAIL_VERIFY,
            JobType.PROXY_CHECK: SensitiveAction.PROXY_CHECK,
        }.get(job_type, SensitiveAction.JOB_MANAGE)

        await self._auth.require_server_authorization(action, {"job_type": job_type.value, "name": name})

        sig = self._jobs.compute_signature(job_type.value, params)
        dup = self._jobs.find_active_duplicate(sig)
        if dup is not None:
            raise ValidationError(
                f"An identical active job (#{dup.id} - {dup.status}) already exists. Duplicate jobs are prevented."
            )

        user = self._auth.current_user
        rec = self._jobs.create_job(
            job_type=job_type.value,
            name=name,
            params=params,
            total_items=total_items,
            created_by=user.email if user else "",
        )
        self._audit.log("job.create", resource=f"job:{rec.id}", details=f"{job_type.value}: {name}")
        self._emit_job_update(rec.id)
        return rec

    def pause_job(self, job_id: int) -> None:
        with self._lock:
            ctrl = self._controls.get(job_id)
            if ctrl:
                ctrl.paused.set()
        self._jobs.update_state(job_id, status=JobStatus.PAUSED.value)
        self._audit.log("job.pause", resource=f"job:{job_id}")
        self._emit_job_update(job_id)

    def resume_job_signal(self, job_id: int) -> None:
        with self._lock:
            ctrl = self._controls.get(job_id)
            if ctrl:
                ctrl.paused.clear()
        self._jobs.update_state(job_id, status=JobStatus.RUNNING.value)
        self._audit.log("job.resume", resource=f"job:{job_id}")
        self._emit_job_update(job_id)

    def cancel_job(self, job_id: int) -> None:
        with self._lock:
            ctrl = self._controls.get(job_id)
            if ctrl:
                ctrl.canceled.set()
                ctrl.paused.clear()
        self._jobs.update_state(job_id, status=JobStatus.CANCELED.value, mark_finished=True)
        self._audit.log("job.cancel", resource=f"job:{job_id}")
        self._emit_job_update(job_id)

    def stop_job(self, job_id: int, reason: str = "") -> None:
        with self._lock:
            ctrl = self._controls.get(job_id)
            if ctrl:
                ctrl.stopped.set()
                ctrl.paused.clear()
        self._jobs.update_state(
            job_id,
            status=JobStatus.STOPPED.value,
            last_error=reason or None,
            mark_finished=True,
        )
        self._audit.log("job.stop", resource=f"job:{job_id}", details=reason)
        self._emit_job_update(job_id)

    def stop_all_on_revocation(self, reason: str) -> None:
        with self._lock:
            active_ids = list(self._controls.keys())
        for jid in active_ids:
            self.stop_job(jid, reason=f"Stopped due to session/role revocation: {reason}")

    def shutdown_all(self) -> None:
        with self._lock:
            active_ids = list(self._controls.keys())
        for jid in active_ids:
            self.pause_job(jid)

    async def execute_job(self, job_id: int) -> JobRecord:
        """Run (or resume from checkpoint) a job asynchronously off the UI thread."""
        job = self._jobs.get_by_id(job_id)
        if job is None:
            raise ValidationError(f"Job #{job_id} does not exist.")

        await self._auth.require_server_authorization(
            SensitiveAction.JOB_MANAGE, {"job_id": job_id, "job_type": job.job_type}
        )

        ctrl = JobControl()
        with self._lock:
            self._controls[job_id] = ctrl

        self._jobs.update_state(job_id, status=JobStatus.RUNNING.value, mark_started=True, last_error="")
        self._emit_job_update(job_id)

        try:
            params = json.loads(job.params_json or "{}")
            checkpoint = json.loads(job.checkpoint_json or "{}")

            if job.job_type == JobType.DOMAIN_FINDER.value:
                await self._run_domain_finder_job(job_id, params, checkpoint, ctrl)
            elif job.job_type == JobType.COUNTRY_FINDER.value:
                await self._run_country_finder_job(job_id, params, checkpoint, ctrl)
            elif job.job_type == JobType.EMAIL_VERIFICATION.value:
                await self._run_email_verification_job(job_id, params, checkpoint, ctrl)
            elif job.job_type == JobType.PROXY_CHECK.value:
                await self._run_proxy_check_job(job_id, ctrl)
            else:
                raise ValidationError(f"Unsupported job type: {job.job_type}")

            if ctrl.canceled.is_set():
                self._jobs.update_state(job_id, status=JobStatus.CANCELED.value, mark_finished=True)
            elif ctrl.stopped.is_set():
                self._jobs.update_state(job_id, status=JobStatus.STOPPED.value, mark_finished=True)
            else:
                self._jobs.update_state(job_id, status=JobStatus.COMPLETED.value, mark_finished=True)
                self._audit.log("job.complete", resource=f"job:{job_id}")
        except (ProxyRequiredError, AccessDeniedBySourceError, SessionRevokedError) as exc:
            msg = redact_secrets(str(exc))
            self._jobs.add_error_log(job_id, target="job", error_code=type(exc).__name__, message=msg)
            self._jobs.update_state(
                job_id,
                status=JobStatus.STOPPED.value,
                last_error=msg,
                mark_finished=True,
            )
            self._audit.log("job.stopped", resource=f"job:{job_id}", status="STOPPED", details=msg)
        except Exception as exc:  # noqa: BLE001
            msg = redact_secrets(f"{type(exc).__name__}: {exc}")
            self._jobs.add_error_log(job_id, target="job", error_code=type(exc).__name__, message=msg)
            self._jobs.update_state(
                job_id,
                status=JobStatus.FAILED.value,
                last_error=msg,
                mark_finished=True,
            )
            self._audit.log("job.failed", resource=f"job:{job_id}", status="FAILED", details=msg)
        finally:
            with self._lock:
                self._controls.pop(job_id, None)
            self._emit_job_update(job_id)

        updated = self._jobs.get_by_id(job_id)
        assert updated is not None
        return updated

    async def _wait_if_paused(self, ctrl: JobControl) -> None:
        while ctrl.paused.is_set() and not ctrl.should_halt():
            await asyncio.sleep(0.15)

    async def _run_domain_finder_job(
        self,
        job_id: int,
        params: dict[str, Any],
        checkpoint: dict[str, Any],
        ctrl: JobControl,
    ) -> None:
        _, proxy_url = self._proxies.resolve_proxy_for_task(
            require_proxy=bool(params.get("require_proxy", False)),
            required_country=str(params.get("required_country") or ""),
            explicit_proxy_id=params.get("proxy_id"),
        )

        raw_targets = params.get("targets") or []
        completed_domains: set[str] = set(checkpoint.get("completed_domains") or [])
        job_state = self._jobs.get_by_id(job_id)
        processed = job_state.processed_items if job_state else len(completed_domains)
        found_total = job_state.found_count if job_state else 0
        dup_total = job_state.duplicate_count if job_state else 0
        err_total = job_state.error_count if job_state else 0

        options = CrawlOptions(
            max_depth=int(params.get("max_depth", 2)),
            max_pages=int(params.get("max_pages", 10)),
            rate_limit_rps=float(params.get("rate_limit_rps", 1.5)),
            timeout=float(params.get("timeout", 15.0)),
            respect_robots=bool(params.get("respect_robots", True)),
            use_playwright=bool(params.get("use_playwright", False)),
            proxy_url=proxy_url,
            allow_loopback_for_tests=bool(params.get("allow_loopback_for_tests", False)),
        )

        concurrency = max(1, min(int(params.get("concurrency", self.default_concurrency)), 10))
        sem = asyncio.Semaphore(concurrency)
        state_lock = asyncio.Lock()

        async def _process_one(t_dict: dict[str, Any]) -> None:
            nonlocal processed, found_total, dup_total, err_total
            domain = str(t_dict["domain"])
            if domain in completed_domains:
                return

            await self._wait_if_paused(ctrl)
            if ctrl.should_halt():
                return

            target = DomainTarget(
                domain=domain,
                start_url=str(t_dict["start_url"]),
                company=str(t_dict.get("company") or ""),
                country=str(t_dict.get("country") or ""),
                state=str(t_dict.get("state") or ""),
                city=str(t_dict.get("city") or ""),
                industry=str(t_dict.get("industry") or ""),
            )

            async with sem:
                crawl_res = None
                for attempt in range(self.max_retries + 1):
                    if ctrl.should_halt():
                        return
                    crawl_res = await self._crawler.crawl_domain(
                        target,
                        options,
                        should_stop=ctrl.should_halt,
                    )
                    if crawl_res.stopped_by_access_control:
                        raise AccessDeniedBySourceError(
                            crawl_res.errors[-1] if crawl_res.errors else f"Access denied on {domain}"
                        )
                    if crawl_res.pages_visited > 0 or attempt == self.max_retries:
                        break
                    await asyncio.sleep(0.3 * (attempt + 1))

                assert crawl_res is not None
                async with state_lock:
                    for item in crawl_res.emails:
                        _, created = self._emails.upsert_email(
                            email=item.email,
                            domain=item.domain,
                            company=target.company or item.company_hint,
                            website=target.start_url,
                            country=target.country,
                            state=target.state,
                            city=target.city,
                            industry=target.industry,
                            source_url=item.source_url,
                            verification_status=VerificationStatus.UNVERIFIED.value,
                            job_id=job_id,
                        )
                        if created:
                            found_total += 1
                        else:
                            dup_total += 1

                    for err in crawl_res.errors:
                        err_total += 1
                        self._jobs.add_error_log(job_id, target=domain, error_code="CRAWL_ERROR", message=err)

                    completed_domains.add(domain)
                    processed += 1
                    self._jobs.update_state(
                        job_id,
                        processed_items=processed,
                        found_count=found_total,
                        duplicate_count=dup_total,
                        error_count=err_total,
                        checkpoint={"completed_domains": sorted(completed_domains)},
                    )
                    self._emit_job_update(job_id)

        await asyncio.gather(*(_process_one(t) for t in raw_targets))

    async def _run_country_finder_job(
        self,
        job_id: int,
        params: dict[str, Any],
        _checkpoint: dict[str, Any],
        ctrl: JobControl,
    ) -> None:
        require_us_proxy = bool(params.get("require_us_proxy", False))
        _, proxy_url = self._proxies.resolve_proxy_for_task(
            require_proxy=require_us_proxy,
            required_country="US" if require_us_proxy else "",
            explicit_proxy_id=params.get("proxy_id"),
        )

        query = CountrySearchQuery(
            country=str(params.get("country") or ""),
            state=str(params.get("state") or ""),
            city=str(params.get("city") or ""),
            industry=str(params.get("industry") or ""),
            category=str(params.get("category") or ""),
            company_name=str(params.get("company_name") or ""),
            website=str(params.get("website") or ""),
            domain=str(params.get("domain") or ""),
            data_source=str(params.get("data_source") or "configured_directory_api"),
            max_results=int(params.get("max_results", 25)),
            require_us_proxy=require_us_proxy,
        )

        leads = await self._country_finder.search(
            query,
            proxy_url=proxy_url,
            should_stop=ctrl.should_halt,
        )
        self._jobs.update_state(job_id, total_items=len(leads))
        found_total = 0
        dup_total = 0

        for idx, lead in enumerate(leads, start=1):
            await self._wait_if_paused(ctrl)
            if ctrl.should_halt():
                break
            for email in lead.emails:
                _, created = self._emails.upsert_email(
                    email=email,
                    domain=lead.domain,
                    company=lead.company,
                    website=lead.website,
                    country=lead.country,
                    state=lead.state,
                    city=lead.city,
                    industry=lead.industry,
                    source_url=lead.source_url,
                    verification_status=VerificationStatus.UNVERIFIED.value,
                    job_id=job_id,
                )
                if created:
                    found_total += 1
                else:
                    dup_total += 1
            self._jobs.update_state(
                job_id,
                processed_items=idx,
                found_count=found_total,
                duplicate_count=dup_total,
                checkpoint={"processed_leads": idx},
            )
            self._emit_job_update(job_id)

    async def _run_email_verification_job(
        self,
        job_id: int,
        params: dict[str, Any],
        checkpoint: dict[str, Any],
        ctrl: JobControl,
    ) -> None:
        email_ids: list[int] = [int(i) for i in (params.get("email_ids") or [])]
        done_ids: set[int] = {int(i) for i in (checkpoint.get("done_ids") or [])}
        use_provider = bool(params.get("use_provider_api", False))

        processed = len(done_ids)
        verified_ok = 0
        errors = 0

        for eid in email_ids:
            if eid in done_ids:
                continue
            await self._wait_if_paused(ctrl)
            if ctrl.should_halt():
                break
            rec = self._emails.get_by_id(eid)
            if rec is None:
                done_ids.add(eid)
                continue
            res = await self._verifier.verify_one(rec.email, use_provider_api=use_provider)
            self._emails.update_verification(
                eid,
                status=res.status.value,
                is_business_email=res.is_business_email,
                is_disposable=res.is_disposable,
                notes=res.notes,
            )
            if res.status in (VerificationStatus.MX_AVAILABLE, VerificationStatus.VERIFIED_BY_PROVIDER):
                verified_ok += 1
            elif res.status == VerificationStatus.INVALID:
                errors += 1

            done_ids.add(eid)
            processed += 1
            self._jobs.update_state(
                job_id,
                processed_items=processed,
                found_count=verified_ok,
                error_count=errors,
                checkpoint={"done_ids": sorted(done_ids)},
            )
            self._emit_job_update(job_id)

    async def _run_proxy_check_job(self, job_id: int, ctrl: JobControl) -> None:
        proxies = self._proxies.list_proxies()
        self._jobs.update_state(job_id, total_items=len(proxies))
        online = 0
        failed = 0
        for idx, p in enumerate(proxies, start=1):
            await self._wait_if_paused(ctrl)
            if ctrl.should_halt():
                break
            res = await self._proxies.check_proxy(p.id, require_auth=False)
            if res.status.value == "ONLINE":
                online += 1
            else:
                failed += 1
            self._jobs.update_state(
                job_id,
                processed_items=idx,
                found_count=online,
                error_count=failed,
                checkpoint={"checked_index": idx},
            )
            self._emit_job_update(job_id)

    def _emit_job_update(self, job_id: int) -> None:
        self._bus.publish("job.updated", {"job_id": job_id})
