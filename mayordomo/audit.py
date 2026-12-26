"""Append-only audit log.

Two layers:
  1. SQLite triggers refuse UPDATE, DELETE and out-of-order INSERT.
  2. Each entry stores a fingerprint (SHA-256) of itself plus the previous
     entry's fingerprint, so a change made behind the triggers' back shows up.

Honest limit: someone who controls the whole computer can rebuild the file
from scratch. Only a copy of head() kept somewhere else reveals that.
"""
import hashlib
import json
import sqlite3
import threading
from datetime import datetime, timezone

START = "0" * 64

SCHEMA = """
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY,
    at TEXT NOT NULL,
    event TEXT NOT NULL,
    data TEXT NOT NULL,
    previous TEXT NOT NULL,
    fingerprint TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_in_order BEFORE INSERT ON audit
WHEN NEW.id IS NOT (SELECT COALESCE(MAX(id), 0) + 1 FROM audit)
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
"""


def _fingerprint(number, at, event, data, previous):
    text = json.dumps([number, at, event, data, previous], ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


class AuditLog:
    def __init__(self, path=":memory:"):
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.executescript(SCHEMA)

    def write(self, event, **data):
        """Add one entry. Raises if it can't be saved."""
        with self._lock, self._db:
            number, previous = self._last()
            number += 1
            at = datetime.now(timezone.utc).isoformat()
            body = json.dumps(data, ensure_ascii=False, sort_keys=True)
            self._db.execute(
                "INSERT INTO audit VALUES (?, ?, ?, ?, ?, ?)",
                (number, at, event, body, previous,
                 _fingerprint(number, at, event, body, previous)),
            )

    def entries(self):
        with self._lock:
            rows = self._db.execute("SELECT id, at, event, data FROM audit ORDER BY id").fetchall()
        return [{"id": i, "at": at, "event": event, **json.loads(data)} for i, at, event, data in rows]

    def head(self):
        """Fingerprint of the newest entry. Keep a copy elsewhere."""
        with self._lock:
            return self._last()[1]

    def verify(self, expected_head=None):
        """True if no entry was changed, removed or reordered.

        Entries cut off the END are only noticed when expected_head is given.
        """
        with self._lock:
            rows = self._db.execute("SELECT * FROM audit ORDER BY id").fetchall()
        previous = START
        for position, (number, at, event, data, stored_previous, stored) in enumerate(rows, 1):
            if number != position or stored_previous != previous:
                return False
            if stored != _fingerprint(number, at, event, data, previous):
                return False
            previous = stored
        return expected_head is None or previous == expected_head

    def close(self):
        self._db.close()

    def _last(self):
        row = self._db.execute("SELECT id, fingerprint FROM audit ORDER BY id DESC LIMIT 1").fetchone()
        return row or (0, START)
