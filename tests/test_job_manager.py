"""Job Manager tests: lifecycle, dedup active jobs, checkpoint recovery, access-denied stop, and auth revocation halt."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.core.exceptions import SessionRevokedError, ValidationError
from app.models.job import JobStatus, JobType


@pytest.mark.integration
async def test_job_create_dedup_execute_and_checkpoint_recovery(authed_container) -> None:
    class DemoHandler(BaseHTTPRequestHandler):
        def log_message(self, _fmt, *_args):
            return

        def do_GET(self):  # noqa: N802
            body = b"<html><body><footer>Email: info@jobdemo.io</footer></body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), DemoHandler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        params = {
            "targets": [
                {
                    "domain": "127.0.0.1",
                    "start_url": f"http://127.0.0.1:{httpd.server_port}/",
                    "company": "JobDemo Co",
                    "country": "United States",
                }
            ],
            "max_depth": 0,
            "max_pages": 2,
            "rate_limit_rps": 10.0,
            "respect_robots": False,
            "allow_loopback_for_tests": True,
        }

        job = await authed_container.job_manager.create_job(
            job_type=JobType.DOMAIN_FINDER,
            name="Test Domain Crawl",
            params=params,
            total_items=1,
        )

        # Duplicate active job MUST be rejected
        with pytest.raises(ValidationError, match="Duplicate jobs are prevented"):
            await authed_container.job_manager.create_job(
                job_type=JobType.DOMAIN_FINDER,
                name="Test Domain Crawl",
                params=params,
                total_items=1,
            )

        finished = await authed_container.job_manager.execute_job(job.id)
        assert finished.status == JobStatus.COMPLETED.value
        assert finished.processed_items == 1
        assert finished.found_count == 1
        saved = authed_container.email_repo.get_by_email("info@jobdemo.io")
        assert saved is not None
        assert saved.job_id == job.id
    finally:
        httpd.shutdown()
        httpd.server_close()


async def test_job_crash_recovery_marks_running_as_paused(authed_container) -> None:
    job = await authed_container.job_manager.create_job(
        job_type=JobType.EMAIL_VERIFICATION,
        name="Interrupted Verify Job",
        params={"email_ids": [1, 2, 3]},
        total_items=3,
    )
    authed_container.job_repo.update_state(job.id, status=JobStatus.RUNNING.value)

    recovered = authed_container.job_manager.recover_on_startup()
    assert any(j.id == job.id for j in recovered)
    reloaded = authed_container.job_manager.get_job(job.id)
    assert reloaded is not None and reloaded.status == JobStatus.PAUSED.value


async def test_job_stops_safely_when_us_proxy_missing(authed_container) -> None:
    job = await authed_container.job_manager.create_job(
        job_type=JobType.DOMAIN_FINDER,
        name="US Proxy Required Job",
        params={
            "targets": [{"domain": "acme.test", "start_url": "https://acme.test"}],
            "require_proxy": True,
            "required_country": "US",
        },
        total_items=1,
    )
    result = await authed_container.job_manager.execute_job(job.id)
    assert result.status == JobStatus.STOPPED.value
    assert "real-IP leak" in result.last_error or "US proxy" in result.last_error


@pytest.mark.security
async def test_revoked_super_admin_halts_jobs(authed_container, mock_auth_server) -> None:
    job = await authed_container.job_manager.create_job(
        job_type=JobType.EMAIL_VERIFICATION,
        name="Pre-Revocation Job",
        params={"email_ids": []},
        total_items=0,
    )
    # Revoke Super Admin role on backend
    mock_auth_server.demote_super_admin()
    with pytest.raises(SessionRevokedError):
        await authed_container.job_manager.execute_job(job.id)
