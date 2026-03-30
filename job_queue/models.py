"""Dataclass models for the job queue system."""
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Optional
from enum import Enum


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


class AgentStatus(str, Enum):
    IDLE = "idle"
    BUSY = "busy"
    RATE_LIMITED = "rate_limited"
    OFFLINE = "offline"


class LogAction(str, Enum):
    DISPATCHED = "dispatched"
    COMPLETED = "completed"
    FAILED = "failed"
    RETRIED = "retried"
    CANCELLED = "cancelled"


@dataclass
class Job:
    id: str
    agent_id: str
    task: str
    status: str = "queued"
    priority: int = 0
    result: Optional[str] = None
    error: Optional[str] = None
    retry_count: int = 0
    max_retries: int = 2
    created_at: str = ""
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    created_by: str = "user"
    metadata: Optional[str] = None

    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.utcnow().isoformat()

    def to_dict(self):
        return asdict(self)

    @staticmethod
    def new(agent_id: str, task: str, priority: int = 0, created_by: str = "user", metadata: str = None):
        return Job(
            id=str(uuid.uuid4()),
            agent_id=agent_id,
            task=task,
            priority=priority,
            created_by=created_by,
            metadata=metadata,
        )


@dataclass
class AgentStatusRecord:
    agent_id: str
    status: str = "idle"
    last_dispatched: Optional[str] = None
    last_completed: Optional[str] = None
    cooldown_until: Optional[str] = None
    current_job_id: Optional[str] = None
    consecutive_failures: int = 0


@dataclass
class ExecutionLog:
    id: Optional[int] = None
    job_id: str = ""
    agent_id: str = ""
    action: str = ""
    detail: Optional[str] = None
    timestamp: str = ""

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.utcnow().isoformat()
