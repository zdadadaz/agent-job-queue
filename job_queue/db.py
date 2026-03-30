"""SQLite database operations for the job queue."""
import sqlite3
import json
import os
from datetime import datetime
from typing import List, Optional
from contextlib import contextmanager

from .models import Job, AgentStatusRecord, ExecutionLog


def get_db_path():
    from . import config
    return config.DB_PATH


def ensure_db_dir():
    db_path = get_db_path()
    os.makedirs(os.path.dirname(db_path), exist_ok=True)


@contextmanager
def get_conn():
    db_path = get_db_path()
    ensure_db_dir()
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    """Initialize the database with required tables."""
    ensure_db_dir()
    with get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS jobs (
                id          TEXT PRIMARY KEY,
                agent_id    TEXT NOT NULL,
                task        TEXT NOT NULL,
                status      TEXT NOT NULL DEFAULT 'queued',
                priority    INTEGER DEFAULT 0,
                result      TEXT,
                error       TEXT,
                retry_count INTEGER DEFAULT 0,
                max_retries INTEGER DEFAULT 2,
                created_at  TEXT NOT NULL,
                started_at  TEXT,
                completed_at TEXT,
                created_by  TEXT DEFAULT 'user',
                metadata    TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
            CREATE INDEX IF NOT EXISTS idx_jobs_agent ON jobs(agent_id, status);

            CREATE TABLE IF NOT EXISTS agent_status (
                agent_id        TEXT PRIMARY KEY,
                status          TEXT DEFAULT 'idle',
                last_dispatched TEXT,
                last_completed  TEXT,
                cooldown_until  TEXT,
                current_job_id  TEXT,
                consecutive_failures INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS execution_log (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id      TEXT NOT NULL,
                agent_id    TEXT NOT NULL,
                action      TEXT NOT NULL,
                detail      TEXT,
                timestamp   TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_log_job ON execution_log(job_id);
        """)


def add_job(job: Job) -> Job:
    """Add a new job to the queue."""
    init_db()
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO jobs (id, agent_id, task, status, priority, result,
               error, retry_count, max_retries, created_at, started_at,
               completed_at, created_by, metadata)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (job.id, job.agent_id, job.task, job.status, job.priority,
             job.result, job.error, job.retry_count, job.max_retries,
             job.created_at, job.started_at, job.completed_at,
             job.created_by, job.metadata)
        )
    return job


def get_job(job_id: str) -> Optional[Job]:
    """Get a job by ID."""
    init_db()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row:
            return Job(**dict(row))
    return None


def update_job(job: Job):
    """Update an existing job."""
    with get_conn() as conn:
        conn.execute(
            """UPDATE jobs SET agent_id=?, task=?, status=?, priority=?,
               result=?, error=?, retry_count=?, max_retries=?,
               started_at=?, completed_at=?, created_by=?, metadata=?
               WHERE id=?""",
            (job.agent_id, job.task, job.status, job.priority,
             job.result, job.error, job.retry_count, job.max_retries,
             job.started_at, job.completed_at, job.created_by,
             job.metadata, job.id)
        )


def list_jobs(status: Optional[str] = None, agent_id: Optional[str] = None) -> List[Job]:
    """List jobs, optionally filtered by status and/or agent_id."""
    init_db()
    query = "SELECT * FROM jobs"
    params = []
    conditions = []
    if status:
        conditions.append("status = ?")
        params.append(status)
    if agent_id:
        conditions.append("agent_id = ?")
        params.append(agent_id)
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY priority DESC, created_at ASC"

    with get_conn() as conn:
        rows = conn.execute(query, params).fetchall()
        return [Job(**dict(row)) for row in rows]


def cancel_job(job_id: str) -> bool:
    """Cancel a job."""
    job = get_job(job_id)
    if not job:
        return False
    job.status = "cancelled"
    update_job(job)
    log_action(job_id, job.agent_id, "cancelled", "Job cancelled by user")
    return True


def cleanup_old_jobs(days: int) -> int:
    """Delete old done/failed/cancelled jobs older than specified days."""
    import time
    init_db()
    cutoff = datetime.utcnow().timestamp() - (days * 86400)
    cutoff_iso = datetime.fromtimestamp(cutoff).isoformat()
    with get_conn() as conn:
        cur = conn.execute(
            """DELETE FROM jobs WHERE status IN ('done','failed','cancelled')
               AND completed_at < ?""",
            (cutoff_iso,)
        )
        return cur.rowcount


def get_agent_status(agent_id: str) -> AgentStatusRecord:
    """Get or create an agent status record."""
    init_db()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM agent_status WHERE agent_id = ?", (agent_id,)).fetchone()
        if row:
            return AgentStatusRecord(**dict(row))
        record = AgentStatusRecord(agent_id=agent_id)
        conn.execute(
            """INSERT INTO agent_status (agent_id, status, last_dispatched,
               last_completed, cooldown_until, current_job_id, consecutive_failures)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (record.agent_id, record.status, record.last_dispatched,
             record.last_completed, record.cooldown_until,
             record.current_job_id, record.consecutive_failures)
        )
        return record


def update_agent_status(record: AgentStatusRecord):
    """Update agent status record."""
    with get_conn() as conn:
        conn.execute(
            """INSERT OR REPLACE INTO agent_status
               (agent_id, status, last_dispatched, last_completed,
                cooldown_until, current_job_id, consecutive_failures)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (record.agent_id, record.status, record.last_dispatched,
             record.last_completed, record.cooldown_until,
             record.current_job_id, record.consecutive_failures)
        )


def log_action(job_id: str, agent_id: str, action: str, detail: str = None):
    """Log an execution action."""
    log = ExecutionLog(job_id=job_id, agent_id=agent_id, action=action, detail=detail)
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO execution_log (job_id, agent_id, action, detail, timestamp)
               VALUES (?, ?, ?, ?, ?)""",
            (log.job_id, log.agent_id, log.action, log.detail, log.timestamp)
        )


def get_job_history(job_id: str) -> List[ExecutionLog]:
    """Get execution history for a job."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM execution_log WHERE job_id = ? ORDER BY timestamp ASC",
            (job_id,)
        ).fetchall()
        return [ExecutionLog(**dict(row)) for row in rows]


def get_queue_summary() -> dict:
    """Get a summary of jobs by status."""
    init_db()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT status, COUNT(*) as count FROM jobs GROUP BY status"
        ).fetchall()
        summary = {row["status"]: row["count"] for row in rows}
        rows2 = conn.execute("SELECT agent_id, status FROM agent_status").fetchall()
        agent_summary = {row["agent_id"]: row["status"] for row in rows2}
        return {"jobs": summary, "agents": agent_summary}
