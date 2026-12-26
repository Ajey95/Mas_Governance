"""Shared same-host decision queue. A crashed worker never resumes an action automatically."""
import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic, sleep, time
from uuid import uuid4

from .approvals import ApprovalOutcome, ApprovalRequest
from .models import ExecutionEvent, Trace


class SQLiteApprovalBroker:
    def __init__(self, path: str | Path, timeout_seconds: float = 60.0):
        if not 0 < timeout_seconds <= 3600:
            raise ValueError("Approval timeout must be in (0, 3600]")
        self.path = Path(path)
        self.timeout = timeout_seconds
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS approval_queue (
                    id TEXT PRIMARY KEY, owner TEXT, payload TEXT NOT NULL, expires REAL NOT NULL,
                    status TEXT NOT NULL, reason TEXT, resolved_at TEXT
                );
                CREATE INDEX IF NOT EXISTS approval_expiry ON approval_queue(expires);
            """)

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE")
            now = time()
            db.execute("DELETE FROM approval_queue WHERE expires < ?", (now - 86400,))
            db.execute("""UPDATE approval_queue SET status='expired', reason='Approval request expired',
                          resolved_at=? WHERE status='pending' AND expires<=?""",
                       (datetime.now(timezone.utc).isoformat(), now))
            yield db

    @staticmethod
    def public(row):
        return {**json.loads(row["payload"]), "status": row["status"], "reason": row["reason"],
                "resolved_at": row["resolved_at"],
                "expires_at": datetime.fromtimestamp(row["expires"], timezone.utc).isoformat()}

    def list(self, status=None, *, owner_id=None):
        with self.transaction() as db:
            return [self.public(row) for row in db.execute(
                """SELECT * FROM approval_queue WHERE owner IS ? AND (? IS NULL OR status=?)
                   ORDER BY expires LIMIT 500""", (owner_id, status, status))]

    def recent_decisions(self, *, owner_id=None):
        with self.transaction() as db:
            return [self.public(row) for row in db.execute(
                """SELECT * FROM approval_queue WHERE owner IS ? AND status <> 'pending'
                   ORDER BY resolved_at DESC, id LIMIT 100""", (owner_id,))]

    def decide(self, request_id: str, approve: bool, reason: str, *, owner_id=None):
        if type(approve) is not bool or not reason.strip() or len(reason) > 500:
            raise ValueError("A decision and a reason of 1 to 500 characters are required")
        with self.transaction() as db:
            row = db.execute("SELECT * FROM approval_queue WHERE id=? AND owner IS ?",
                             (request_id, owner_id)).fetchone()
            if row and row["status"] == "pending":
                db.execute("UPDATE approval_queue SET status=?,reason=?,resolved_at=? WHERE id=?",
                           ("approved" if approve else "denied", reason,
                            datetime.now(timezone.utc).isoformat(), request_id))
                return self.public(db.execute("SELECT * FROM approval_queue WHERE id=?", (request_id,)).fetchone())
        if row is None:
            raise KeyError(request_id)
        raise ValueError(f"Approval is already {row['status']}")

    def request(self, trace: Trace, event: ExecutionEvent, *, owner_id=None) -> ApprovalOutcome:
        key = str(uuid4())
        entry = ApprovalRequest(key, trace.trace_id, trace.scenario_id, event.agent, event.tool,
                                dict(event.parameters), datetime.now(timezone.utc).isoformat(), owner_id)
        with self.transaction() as db:
            db.execute("INSERT INTO approval_queue(id,owner,payload,expires,status) VALUES(?,?,?,?,'pending')",
                       (key, owner_id, json.dumps(entry.to_dict()), time() + self.timeout))
        deadline = monotonic() + self.timeout
        with closing(sqlite3.connect(self.path)) as db:
            while True:
                row = db.execute("SELECT status,reason FROM approval_queue WHERE id=?", (key,)).fetchone()
                if row and row[0] != "pending":
                    return ApprovalOutcome(row[0] == "approved", key, row[0], row[1])
                if not row or monotonic() >= deadline:
                    with self.transaction() as writer:
                        writer.execute("""UPDATE approval_queue SET status='expired',reason='Approval request expired',
                                          resolved_at=? WHERE id=? AND status='pending'""",
                                       (datetime.now(timezone.utc).isoformat(), key))
                        final = writer.execute("SELECT status,reason FROM approval_queue WHERE id=?", (key,)).fetchone()
                    if not final:
                        return ApprovalOutcome(False, key, "expired", "Approval no longer available")
                    return ApprovalOutcome(final[0] == "approved", key, final[0], final[1])
                sleep(min(0.1, max(0, deadline - monotonic())))
