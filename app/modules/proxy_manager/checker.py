"""Proxy health checking, geo inspection, and strict fail-closed US/required proxy enforcement."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from app.auth.models import SensitiveAction
from app.auth.session_manager import AuthSessionManager
from app.core.exceptions import ProxyRequiredError
from app.core.logging_setup import redact_secrets
from app.models.proxy import ProxyRecord, ProxyStatus
from app.modules.audit_logs.service import AuditService
from app.modules.proxy_manager.parser import parse_proxy_file
from app.repositories.proxy_repo import ProxyRepository
from app.security.ssrf import tls_ssl_context

logger = logging.getLogger("hanamedia.proxy_manager")

DEFAULT_GEO_CHECK_URL = "https://ipwho.is/"


@dataclass
class ProxyCheckResult:
    proxy_id: int
    status: ProxyStatus
    external_ip: str = ""
    country_code: str = ""
    country_name: str = ""
    state: str = ""
    city: str = ""
    latency_ms: float | None = None
    error: str = ""


class ProxyManagerService:
    """Manages proxy CRUD, health/geo verification, and strict fail-closed proxy resolution."""

    def __init__(
        self,
        repo: ProxyRepository,
        auth: AuthSessionManager,
        audit: AuditService,
        *,
        geo_check_url: str = DEFAULT_GEO_CHECK_URL,
        timeout: float = 10.0,
    ) -> None:
        self._repo = repo
        self._auth = auth
        self._audit = audit
        self.geo_check_url = geo_check_url
        self.timeout = timeout

    def list_proxies(self, *, country_code: str = "", only_enabled: bool = False) -> list[ProxyRecord]:
        return self._repo.list_all(country_code=country_code, only_enabled=only_enabled)

    async def add_proxy(
        self,
        *,
        scheme: str,
        host: str,
        port: int,
        username: str = "",
        password: str = "",
        label: str = "",
        is_static: bool = True,
        enabled: bool = True,
        is_default: bool = False,
        country_code: str = "",
    ) -> ProxyRecord:
        await self._auth.require_server_authorization(
            SensitiveAction.PROXY_MANAGE, {"op": "add", "host": host, "port": port}
        )
        rec = self._repo.add_proxy(
            scheme=scheme,
            host=host,
            port=port,
            username=username,
            password=password,
            label=label,
            is_static=is_static,
            enabled=enabled,
            is_default=is_default,
            country_code=country_code,
        )
        self._audit.log("proxy.add", resource=self._repo.masked_endpoint(rec))
        return rec

    async def update_proxy(self, proxy_id: int, **kwargs) -> ProxyRecord | None:
        await self._auth.require_server_authorization(
            SensitiveAction.PROXY_MANAGE, {"op": "update", "proxy_id": proxy_id}
        )
        rec = self._repo.update_proxy(proxy_id, **kwargs)
        if rec:
            self._audit.log("proxy.update", resource=self._repo.masked_endpoint(rec))
        return rec

    async def delete_proxy(self, proxy_id: int) -> bool:
        await self._auth.require_server_authorization(
            SensitiveAction.PROXY_MANAGE, {"op": "delete", "proxy_id": proxy_id}
        )
        rec = self._repo.get_by_id(proxy_id)
        deleted = self._repo.delete_proxy(proxy_id)
        if deleted and rec:
            self._audit.log("proxy.delete", resource=self._repo.masked_endpoint(rec))
        return deleted

    async def import_from_file(self, file_path: Path) -> int:
        await self._auth.require_server_authorization(
            SensitiveAction.PROXY_MANAGE, {"op": "import", "file": file_path.name}
        )
        parsed = parse_proxy_file(file_path)
        count = 0
        for item in parsed:
            self._repo.add_proxy(
                scheme=item.scheme,
                host=item.host,
                port=item.port,
                username=item.username,
                password=item.password,
                label=item.label,
                country_code=item.country_code,
            )
            count += 1
        self._audit.log("proxy.import", resource=file_path.name, details=f"Imported {count} proxies")
        return count

    async def check_proxy(self, proxy_id: int, *, require_auth: bool = True) -> ProxyCheckResult:
        """Check connectivity, auth, latency, external IP, country, state, and city of one proxy."""
        if require_auth:
            await self._auth.require_server_authorization(
                SensitiveAction.PROXY_CHECK, {"proxy_id": proxy_id}
            )
        proxy = self._repo.get_by_id(proxy_id)
        if proxy is None:
            return ProxyCheckResult(proxy_id=proxy_id, status=ProxyStatus.OFFLINE, error="Proxy not found")

        proxy_url = self._repo.build_proxy_url(proxy)
        start = time.perf_counter()
        result: ProxyCheckResult
        try:
            async with httpx.AsyncClient(
                proxy=proxy_url,
                verify=tls_ssl_context(),
                timeout=httpx.Timeout(self.timeout),
                follow_redirects=False,
            ) as client:
                resp = await client.get(self.geo_check_url, headers={"Accept": "application/json"})
                latency_ms = round((time.perf_counter() - start) * 1000.0, 1)

                if resp.status_code == 407:
                    result = ProxyCheckResult(
                        proxy_id=proxy_id,
                        status=ProxyStatus.AUTH_FAILED,
                        latency_ms=latency_ms,
                        error="Proxy authentication failed (HTTP 407).",
                    )
                elif resp.status_code >= 400:
                    result = ProxyCheckResult(
                        proxy_id=proxy_id,
                        status=ProxyStatus.OFFLINE,
                        latency_ms=latency_ms,
                        error=f"Geo check endpoint returned HTTP {resp.status_code}.",
                    )
                else:
                    data = resp.json() if resp.content else {}
                    ip = str(data.get("ip") or data.get("query") or "").strip()
                    cc = str(data.get("country_code") or data.get("countryCode") or "").strip().upper()
                    country = str(data.get("country") or data.get("country_name") or "").strip()
                    state = str(data.get("region") or data.get("regionName") or data.get("state") or "").strip()
                    city = str(data.get("city") or "").strip()

                    if not ip or not cc:
                        result = ProxyCheckResult(
                            proxy_id=proxy_id,
                            status=ProxyStatus.UNKNOWN_LOCATION,
                            external_ip=ip,
                            country_code=cc,
                            country_name=country,
                            state=state,
                            city=city,
                            latency_ms=latency_ms,
                            error="Proxy reachable, but geolocation metadata was incomplete.",
                        )
                    else:
                        result = ProxyCheckResult(
                            proxy_id=proxy_id,
                            status=ProxyStatus.ONLINE,
                            external_ip=ip,
                            country_code=cc,
                            country_name=country,
                            state=state,
                            city=city,
                            latency_ms=latency_ms,
                        )
        except httpx.TimeoutException:
            result = ProxyCheckResult(
                proxy_id=proxy_id,
                status=ProxyStatus.TIMEOUT,
                error=f"Proxy timed out after {self.timeout}s.",
            )
        except httpx.ProxyError as exc:
            msg = redact_secrets(str(exc))
            status = ProxyStatus.AUTH_FAILED if ("407" in msg or "auth" in msg.lower()) else ProxyStatus.OFFLINE
            result = ProxyCheckResult(proxy_id=proxy_id, status=status, error=msg)
        except Exception as exc:  # noqa: BLE001
            result = ProxyCheckResult(
                proxy_id=proxy_id,
                status=ProxyStatus.OFFLINE,
                error=redact_secrets(f"{type(exc).__name__}: {exc}"),
            )

        self._repo.update_health(
            proxy_id,
            status=result.status.value,
            external_ip=result.external_ip,
            country_code=result.country_code,
            country_name=result.country_name,
            state=result.state,
            city=result.city,
            latency_ms=result.latency_ms,
            last_error=result.error,
        )
        return result

    async def check_all_proxies(self, concurrency: int = 5) -> list[ProxyCheckResult]:
        await self._auth.require_server_authorization(SensitiveAction.PROXY_CHECK, {"op": "check_all"})
        proxies = self._repo.list_all()
        sem = asyncio.Semaphore(max(1, concurrency))

        async def _run_one(pid: int) -> ProxyCheckResult:
            async with sem:
                return await self.check_proxy(pid, require_auth=False)

        results = await asyncio.gather(*(_run_one(p.id) for p in proxies))
        self._audit.log(
            "proxy.check_all",
            details=f"Checked {len(results)} proxies; online={sum(1 for r in results if r.status == ProxyStatus.ONLINE)}",
        )
        return list(results)

    def resolve_proxy_for_task(
        self,
        *,
        require_proxy: bool = False,
        required_country: str = "",
        explicit_proxy_id: int | None = None,
    ) -> tuple[ProxyRecord | None, str | None]:
        """Resolve an active proxy URL strictly adhering to fail-closed policy.

        If `require_proxy` is True or `required_country` is specified (e.g. 'US'):
        NEVER fall back to the direct/real IP if no matching ONLINE proxy is available!
        Raises ProxyRequiredError so the job stops safely.
        """
        country = required_country.strip().upper()
        must_use_proxy = require_proxy or bool(country) or (explicit_proxy_id is not None)

        if explicit_proxy_id is not None:
            rec = self._repo.get_by_id(explicit_proxy_id)
            if rec is None or not rec.enabled or rec.status != ProxyStatus.ONLINE.value:
                raise ProxyRequiredError(
                    f"Selected proxy #{explicit_proxy_id} is unavailable or not ONLINE. Task halted safely (no real-IP fallback)."
                )
            if country and rec.country_code.upper() != country:
                raise ProxyRequiredError(
                    f"Selected proxy #{explicit_proxy_id} country '{rec.country_code}' does not match required '{country}'."
                )
            return rec, self._repo.build_proxy_url(rec)

        if country:
            rec = self._repo.get_best_online_proxy(country_code=country)
            if rec is None:
                raise ProxyRequiredError(
                    f"No enabled ONLINE {country} proxy is available. Task halted safely to prevent real-IP leak."
                )
            return rec, self._repo.build_proxy_url(rec)

        default_proxy = self._repo.get_default_proxy()
        if default_proxy is not None:
            if default_proxy.status == ProxyStatus.ONLINE.value:
                return default_proxy, self._repo.build_proxy_url(default_proxy)
            if must_use_proxy:
                raise ProxyRequiredError(
                    f"Default proxy '{default_proxy.label}' is {default_proxy.status}. Task halted safely."
                )
            return None, None

        if must_use_proxy:
            rec = self._repo.get_best_online_proxy()
            if rec is None:
                raise ProxyRequiredError(
                    "Proxy mode is required, but no enabled ONLINE proxy is available. Task halted safely."
                )
            return rec, self._repo.build_proxy_url(rec)

        return None, None
