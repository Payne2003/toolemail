"""SettingsRepository persisting non-secret runtime user preferences in SQLite."""

from __future__ import annotations

from sqlalchemy import select

from app.database.base import DatabaseManager
from app.models.setting import AppSettingRecord

_FORBIDDEN_KEYS = ("password", "secret", "token", "api_key", "apikey", "private_key")


class SettingsRepository:
    """Stores non-secret UI and operational preferences (rejects secret keys)."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def set_value(self, key: str, value: str) -> None:
        lower = key.lower()
        if any(bad in lower for bad in _FORBIDDEN_KEYS):
            raise ValueError(f"Refusing to store sensitive key '{key}' in SQLite; use CredentialStore.")
        with self._db.session() as session:
            rec = session.get(AppSettingRecord, key)
            if rec is None:
                session.add(AppSettingRecord(key=key, value=str(value)))
            else:
                rec.value = str(value)

    def get_value(self, key: str, default: str = "") -> str:
        with self._db.session() as session:
            rec = session.get(AppSettingRecord, key)
            return rec.value if rec is not None else default

    def all_values(self) -> dict[str, str]:
        with self._db.session() as session:
            rows = session.scalars(select(AppSettingRecord)).all()
            return {r.key: r.value for r in rows}
