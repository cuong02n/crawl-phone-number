import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime
from enum import Enum

ROOT_DIR = os.path.dirname(os.path.dirname(__file__))
DB_PATH = os.path.join(ROOT_DIR, "jobs.db")
DATA_DIR = os.path.join(ROOT_DIR, "data")
LOG_DIR = os.path.join(ROOT_DIR, "logs")


class JobStatus(str, Enum):
    PENDING   = "pending"
    RUNNING   = "running"
    PAUSED    = "paused"
    COMPLETED = "completed"
    PARTIAL   = "completed_with_errors"
    FAILED    = "failed"


class JobStore:
    MAX_RETRIES = 5

    def __init__(self, db_path: str = DB_PATH):
        os.makedirs(DATA_DIR, exist_ok=True)
        os.makedirs(LOG_DIR, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._db_lock = threading.Lock()
        self._init_schema()

    def _init_schema(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS jobs (
                id          TEXT PRIMARY KEY,
                network     TEXT NOT NULL,
                pattern     TEXT NOT NULL,
                status      TEXT NOT NULL DEFAULT 'pending',
                total_saved INTEGER DEFAULT 0,
                output_file TEXT,
                log_file    TEXT,
                created_at  TEXT,
                updated_at  TEXT,
                meta        TEXT DEFAULT '{}'
            );

            CREATE TABLE IF NOT EXISTS queue (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id  TEXT NOT NULL REFERENCES jobs(id),
                pattern TEXT NOT NULL,
                status  TEXT NOT NULL DEFAULT 'pending'
            );

            CREATE INDEX IF NOT EXISTS idx_queue_lookup
                ON queue(job_id, status);
            CREATE INDEX IF NOT EXISTS idx_queue_pattern ON queue(job_id, pattern);
        """)
        self.conn.commit()

        # migrate: add columns if missing
        cols = [r[1] for r in self.conn.execute("PRAGMA table_info(jobs)").fetchall()]
        if "meta" not in cols:
            self.conn.execute("ALTER TABLE jobs ADD COLUMN meta TEXT DEFAULT '{}'")
            self.conn.commit()
        if "fail_reason" not in cols:
            self.conn.execute("ALTER TABLE jobs ADD COLUMN fail_reason TEXT DEFAULT ''")
            self.conn.commit()

        queue_columns = {r[1] for r in self.conn.execute("PRAGMA table_info(queue)")}
        if "retry_count" not in queue_columns:
            self.conn.execute("ALTER TABLE queue ADD COLUMN retry_count INTEGER NOT NULL DEFAULT 0")
            self.conn.commit()

        self._reconcile_files()

    def _reconcile_files(self):
        # Store portable paths. Resolve only the known filenames inside this checkout.
        for row in self.conn.execute("SELECT * FROM jobs").fetchall():
            output = f"data/{row['network']}_{row['id']}.csv"
            log = f"logs/{row['id']}.log"
            count = row["total_saved"]
            path = os.path.join(ROOT_DIR, output)
            if os.path.isfile(path):
                with open(path, "rb") as stream:
                    count = sum(1 for line in stream if line.strip())
            status = row["status"]
            if status == JobStatus.COMPLETED and self.get_progress(row["id"])["failed"]:
                status = JobStatus.PARTIAL
            values = (output, log, count, status)
            if values != tuple(row[k] for k in ("output_file", "log_file", "total_saved", "status")):
                self.conn.execute(
                    "UPDATE jobs SET output_file=?, log_file=?, total_saved=?, status=? WHERE id=?",
                    (*values, row["id"]),
                )
        self.conn.commit()

    @staticmethod
    def _resolve(row):
        job = dict(row)
        for key in ("output_file", "log_file"):
            job[key] = os.path.normpath(os.path.join(ROOT_DIR, job[key]))
        return job

    def create_job(self, network: str, pattern: str, meta: dict | None = None) -> str:
        job_id = str(uuid.uuid4())[:8]
        now = datetime.now().isoformat()
        output_file = f"data/{network}_{job_id}.csv"
        log_file = f"logs/{job_id}.log"

        with self._db_lock:
            self.conn.execute(
                """INSERT INTO jobs
                   (id, network, pattern, status, total_saved, output_file, log_file, created_at, updated_at, meta)
                   VALUES (?,?,?,?,0,?,?,?,?,?)""",
                (job_id, network, pattern, JobStatus.PENDING,
                 output_file, log_file, now, now, json.dumps(meta or {})),
            )
            self.conn.execute(
                "INSERT INTO queue (job_id, pattern) VALUES (?,?)",
                (job_id, pattern),
            )
            self.conn.commit()
        return job_id

    def set_status(self, job_id: str, status: JobStatus, reason: str = ""):
        with self._db_lock:
            self.conn.execute(
                "UPDATE jobs SET status=?, updated_at=?, fail_reason=? WHERE id=?",
                (status, datetime.now().isoformat(), reason, job_id),
            )
            self.conn.commit()

    def get_job(self, job_id: str) -> dict | None:
        with self._db_lock:
            row = self.conn.execute(
                "SELECT * FROM jobs WHERE id=?", (job_id,)
            ).fetchone()
        return self._resolve(row) if row else None

    def list_jobs(self) -> list[dict]:
        with self._db_lock:
            rows = self.conn.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC"
            ).fetchall()
        return [self._resolve(r) for r in rows]

    def delete_job(self, job_id: str):
        with self._db_lock:
            self.conn.execute("DELETE FROM queue WHERE job_id=?", (job_id,))
            self.conn.execute("DELETE FROM jobs WHERE id=?", (job_id,))
            self.conn.commit()

    # ── Queue operations ───────────────────────────────────────────────────────

    def pop_next(self, job_id: str) -> str | None:
        """Atomically fetch the next pending pattern and mark it processing."""
        with self._db_lock:
            row = self.conn.execute(
                "SELECT id, pattern FROM queue WHERE job_id=? AND status='pending' ORDER BY id LIMIT 1",
                (job_id,),
            ).fetchone()
            if not row:
                return None
            self.conn.execute(
                "UPDATE queue SET status='processing' WHERE id=?", (row["id"],)
            )
            self.conn.commit()
            return row["pattern"]

    def enqueue(self, job_id: str, patterns: list[str]):
        with self._db_lock:
            self.conn.executemany(
                "INSERT INTO queue (job_id, pattern) VALUES (?,?)",
                [(job_id, p) for p in patterns],
            )
            self.conn.commit()

    def finish_with_children(self, job_id: str, pattern: str, children: list[str]):
        """A restart sees either the parent in flight or its children, never both."""
        with self._db_lock, self.conn:
            changed = self.conn.execute(
                "UPDATE queue SET status='done' WHERE job_id=? AND pattern=? AND status='processing'",
                (job_id, pattern),
            ).rowcount
            if changed != 1:
                raise RuntimeError("Expected exactly one processing parent")
            self.conn.executemany("INSERT INTO queue (job_id, pattern) VALUES (?,?)",
                                  [(job_id, child) for child in children])

    def mark_done(self, job_id: str, pattern: str):
        with self._db_lock:
            self.conn.execute(
                "UPDATE queue SET status='done' WHERE job_id=? AND pattern=? AND status='processing'",
                (job_id, pattern),
            )
            self.conn.commit()

    def mark_failed(self, job_id: str, pattern: str, reason: str = "", *, retry=False) -> int:
        """Return the scheduled retry number, or zero for a terminal failure."""
        with self._db_lock, self.conn:
            row = self.conn.execute(
                "SELECT id, retry_count FROM queue WHERE job_id=? AND pattern=? AND status='processing' LIMIT 1",
                (job_id, pattern),
            ).fetchone()
            if not row:
                return 0
            scheduled = 0
            if retry and row["retry_count"] < self.MAX_RETRIES:
                scheduled = row["retry_count"] + 1
                # A new AUTOINCREMENT id places this item behind all current work.
                # Both writes commit together, so counts and crash recovery stay consistent.
                self.conn.execute(
                    "INSERT INTO queue(job_id, pattern, retry_count) VALUES (?,?,?)",
                    (job_id, pattern, scheduled),
                )
                self.conn.execute("DELETE FROM queue WHERE id=?", (row["id"],))
            else:
                self.conn.execute("UPDATE queue SET status='failed' WHERE id=?", (row["id"],))
            if reason:
                self.conn.execute("UPDATE jobs SET fail_reason=? WHERE id=? AND status='running'",
                                  (reason, job_id))
            return scheduled

    def requeue_failed(self, job_id: str):
        with self._db_lock:
            self.conn.execute(
                "UPDATE queue SET status='pending', retry_count=0 WHERE job_id=? AND status='failed'",
                (job_id,),
            )
            self.conn.commit()

    def requeue_processing(self, job_id: str):
        """Reset in-flight rows left over from a previous pause/crash."""
        with self._db_lock:
            self.conn.execute(
                "UPDATE queue SET status='pending' WHERE job_id=? AND status='processing'",
                (job_id,),
            )
            self.conn.commit()

    # ── Stats ──────────────────────────────────────────────────────────────────

    def increment_saved(self, job_id: str, count: int):
        with self._db_lock:
            self.conn.execute(
                "UPDATE jobs SET total_saved = total_saved + ? WHERE id=?",
                (count, job_id),
            )
            self.conn.commit()

    def get_progress(self, job_id: str) -> dict:
        with self._db_lock:
            row = self.conn.execute("""
                SELECT
                    SUM(CASE WHEN status='done'       THEN 1 ELSE 0 END) AS done,
                    SUM(CASE WHEN status='pending'
                           OR status='processing'     THEN 1 ELSE 0 END) AS pending,
                    SUM(CASE WHEN status='failed'     THEN 1 ELSE 0 END) AS failed
                FROM queue WHERE job_id=?
            """, (job_id,)).fetchone()
            cur = self.conn.execute(
                "SELECT pattern FROM queue WHERE job_id=? AND status='processing' LIMIT 1",
                (job_id,),
            ).fetchone()
        done    = row["done"]    or 0
        pending = row["pending"] or 0
        failed  = row["failed"]  or 0
        total   = done + pending + failed
        return {
            "done":            done,
            "pending":         pending,
            "failed":          failed,
            "total":           total,
            "percent":         round(done / total * 100, 1) if total > 0 else 0,
            "current_pattern": cur["pattern"] if cur else None,
        }

    def queue_count(self, job_id: str) -> int:
        with self._db_lock:
            return self.conn.execute(
                "SELECT COUNT(*) FROM queue WHERE job_id=?", (job_id,)
            ).fetchone()[0]

    def clear_queue(self, job_id: str):
        with self._db_lock:
            self.conn.execute("DELETE FROM queue WHERE job_id=?", (job_id,))
            self.conn.commit()

    def set_meta(self, job_id: str, meta: dict):
        with self._db_lock:
            self.conn.execute(
                "UPDATE jobs SET meta=? WHERE id=?",
                (json.dumps(meta), job_id),
            )
            self.conn.commit()

    def get_meta(self, job_id: str) -> dict:
        with self._db_lock:
            row = self.conn.execute(
                "SELECT meta FROM jobs WHERE id=?", (job_id,)
            ).fetchone()
        return json.loads(row["meta"] or "{}") if row else {}

    def get_output_file(self, job_id: str) -> str:
        return (self.get_job(job_id) or {}).get("output_file", "")

    def get_log_file(self, job_id: str) -> str:
        return (self.get_job(job_id) or {}).get("log_file", "")
