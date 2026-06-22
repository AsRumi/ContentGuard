import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path

from scanner.timeline import TimelineStore

_THIRTY_DAYS = 30 * 24 * 3600


class ScanCache:
    def __init__(self, db_path: str = None):
        if db_path is None:
            cache_dir = Path.home() / '.contentguard'
            cache_dir.mkdir(parents=True, exist_ok=True)
            db_path = str(cache_dir / 'cache.db')
        self._db_path = db_path
        self._init_db()
        self._expire_old()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS scan_cache (
                    file_hash TEXT PRIMARY KEY,
                    scanned_at REAL,
                    markers_json TEXT
                )
            """)

    def _expire_old(self):
        cutoff = time.time() - _THIRTY_DAYS
        with self._connect() as conn:
            conn.execute("DELETE FROM scan_cache WHERE scanned_at < ?", (cutoff,))

    def compute_hash(self, file_path: str) -> str:
        with open(file_path, 'rb') as f:
            chunk = f.read(10 * 1024 * 1024)
        file_size = os.path.getsize(file_path)
        return hashlib.md5(chunk + str(file_size).encode()).hexdigest()

    def get(self, file_hash: str) -> TimelineStore | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT markers_json FROM scan_cache WHERE file_hash = ?", (file_hash,)
            ).fetchone()
        if row is None:
            return None
        try:
            data = json.loads(row['markers_json'])
            return TimelineStore.from_dict_list(data)
        except Exception as e:
            print(f"[WARNING] Failed to deserialise cache entry: {e}")
            return None

    def save(self, file_hash: str, timeline: TimelineStore) -> None:
        markers_json = json.dumps(timeline.to_dict_list())
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO scan_cache (file_hash, scanned_at, markers_json) VALUES (?, ?, ?)",
                (file_hash, time.time(), markers_json)
            )

    def delete(self, file_hash: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM scan_cache WHERE file_hash = ?", (file_hash,))
