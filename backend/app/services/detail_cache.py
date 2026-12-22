"""Keep downloaded ads for a few days. Opening the app starts a scan, which would otherwise download them all again."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta, timezone

from app.database import db_session

KEEP = timedelta(days=3)


class DetailCache:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._added: dict[str, str] = {}
        self._now = datetime.now(timezone.utc)
        with db_session() as conn:
            conn.execute("DELETE FROM job_details WHERE fetched_at < ?", ((self._now - KEEP).isoformat(),))
            self._saved = {row["key"]: row["fetched_at"] for row in conn.execute("SELECT key, fetched_at FROM job_details")}

    @staticmethod
    def _key(request: tuple) -> str:
        return " ".join(request)

    def has(self, request: tuple, within: timedelta = KEEP) -> bool:
        saved_at = self._saved.get(self._key(request))
        return saved_at is not None and saved_at >= (self._now - within).isoformat()

    def get(self, request: tuple, within: timedelta = KEEP) -> dict | None:
        if not self.has(request, within):
            return None
        with db_session() as conn:
            row = conn.execute("SELECT detail_json FROM job_details WHERE key=?", (self._key(request),)).fetchone()
        return json.loads(row["detail_json"]) if row else None

    def add(self, request: tuple, detail: dict) -> None:
        saved = json.dumps(detail)  # The scan may still change the original, for example to save memory.
        with self._lock:
            self._added[self._key(request)] = saved

    def save(self) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, db_session() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO job_details (key, detail_json, fetched_at) VALUES (?, ?, ?)",
                [(key, saved, now) for key, saved in self._added.items()],
            )
            self._added.clear()
