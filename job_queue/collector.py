"""Result collector for job completion."""
from datetime import datetime
from . import db
from .models import JobStatus, AgentStatus


def complete_job(job_id: str, result: str, error: str = None) -> bool:
    """Mark a job as completed with result or failed with error."""
    job = db.get_job(job_id)
    if not job:
        print(f"Job {job_id} not found.")
        return False

    now = datetime.utcnow().isoformat()

    if error:
        job.status = "failed"
        job.error = error
        job.completed_at = now
        db.log_action(job_id, job.agent_id, "failed", error)
        # Update agent consecutive failures
        agent_record = db.get_agent_status(job.agent_id)
        agent_record.consecutive_failures += 1
        agent_record.status = "idle"
        agent_record.current_job_id = None
        if agent_record.cooldown_until:
            # Apply backoff
            from . import config
            backoff_idx = min(agent_record.consecutive_failures, len(config.BACKOFF_SCHEDULE) - 1)
            agent_record.cooldown_until = datetime.fromtimestamp(
                datetime.utcnow().timestamp() + config.BACKOFF_SCHEDULE[backoff_idx]
            ).isoformat()
        db.update_agent_status(agent_record)
    else:
        job.status = "done"
        job.result = result
        job.completed_at = now
        db.log_action(job_id, job.agent_id, "completed", result)
        # Reset agent to idle
        agent_record = db.get_agent_status(job.agent_id)
        agent_record.status = "idle"
        agent_record.current_job_id = None
        agent_record.consecutive_failures = 0
        agent_record.last_completed = now
        agent_record.cooldown_until = None
        db.update_agent_status(agent_record)

    db.update_job(job)
    return True
