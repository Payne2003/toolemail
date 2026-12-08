"""OS-backed secure credential storage using keyring (Windows Credential Locker / SecretService)."""

from __future__ import annotations

import logging
import threading
from contextlib import suppress

import keyring
from keyring.errors import KeyringError, NoKeyringError

logger = logging.getLogger("hanamedia.security.credentials")


class CredentialStore:
    """Stores sensitive tokens and proxy passwords securely in OS keyring.

    Never writes plaintext credentials to SQLite or disk files.
    Falls back to an ephemeral in-memory dictionary ONLY when the host OS has no keyring backend
    (e.g., headless CI Linux runners), so credentials vanish when the process exits.
    """

    SERVICE_NAME = "HanaMediaEmailFinderPro"

    def __init__(self, service_name: str = SERVICE_NAME, *, memory_only: bool = False) -> None:
        self._service_name = service_name
        self._memory_only = memory_only
        self._lock = threading.RLock()
        self._ephemeral: dict[str, str] = {}

    def set_secret(self, key: str, secret: str) -> None:
        if not key:
            raise ValueError("Credential key must not be empty.")
        with self._lock:
            if not self._memory_only:
                try:
                    keyring.set_password(self._service_name, key, secret)
                    self._ephemeral.pop(key, None)
                    return
                except (NoKeyringError, KeyringError, RuntimeError) as exc:
                    logger.warning(
                        "OS keyring unavailable (%s); using ephemeral in-memory credential store.",
                        type(exc).__name__,
                    )
            self._ephemeral[key] = secret

    def get_secret(self, key: str) -> str | None:
        if not key:
            return None
        with self._lock:
            if key in self._ephemeral:
                return self._ephemeral[key]
            if not self._memory_only:
                try:
                    return keyring.get_password(self._service_name, key)
                except (NoKeyringError, KeyringError, RuntimeError):
                    return None
            return None

    def delete_secret(self, key: str) -> None:
        if not key:
            return
        with self._lock:
            self._ephemeral.pop(key, None)
            if not self._memory_only:
                with suppress(NoKeyringError, KeyringError, RuntimeError):
                    keyring.delete_password(self._service_name, key)

    def clear_ephemeral(self) -> None:
        with self._lock:
            self._ephemeral.clear()
