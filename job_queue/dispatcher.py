"""Core dispatcher logic for the job queue."""
import sys
import time
from datetime import datetime
from typing import List, Optional

from .models import Job, AgentStatusRecord, JobStatus, AgentStatus
from . import db
from . import config
from .gateway import GatewayClient, GatewayError


class Dispatcher:
    def __init__(self, dry_run: bool = False):
        self.dry_run = dry_run
        self.gateway = GatewayClient()
        self.agents = config.AGENTS

    def dispatch(self) -> int:
        """Main dispatch loop. Returns number of jobs dispatched."""
        # Ensure agent_status records exist for all configured agents
        self._ensure_agents()

        # Get queued jobs ordered by priority and creation time
        jobs = db.list_jobs(status="queued")
        if not jobs:
            print("No queued jobs found.")
            return 0

        dispatched_count = 0
        for job in jobs:
            if not self._can_dispatch_to(job.agent_id):
                print(f"[skip] Agent {job.agent_id} not available for job {job.id}")
                continue

            agent_record = db.get_agent_status(job.agent_id)
            if agent_record.status == "busy":
                print(f"[skip] Agent {job.agent_id} is busy with job {agent_record.current_job_id}")
                continue

            if agent_record.status == "rate_limited":
                if agent_record.cooldown_until:
                    cooldown = datetime.fromisoformat(agent_record.cooldown_until)
                    if datetime.utcnow() < cooldown:
                        print(f"[skip] Agent {job.agent_id} is rate-limited until {agent_record.cooldown_until}")
                        continue
                    else:
                        # Cooldown expired, reset to idle
                        agent_record.status = "idle"
                        agent_record.cooldown_until = None
                        db.update_agent_status(agent_record)

            if agent_record.status == "offline":
                print(f"[skip] Agent {job.agent_id} is offline")
                continue

            # Dispatch the job
            success = self._dispatch_job(job, agent_record)
            if success:
                dispatched_count += 1

        return dispatched_count

    def _ensure_agents(self):
        """Ensure agent_status records exist for all configured agents."""
        for agent_id in self.agents:
            db.get_agent_status(agent_id)

    def _can_dispatch_to(self, agent_id: str) -> bool:
        """Check if agent is configured."""
        return agent_id in self.agents

    def _dispatch_job(self, job: Job, agent_record: AgentStatusRecord) -> bool:
        """Dispatch a single job to an agent. Returns True on success."""
        agent_cfg = self.agents[job.agent_id]

        if self.dry_run:
            print(f"[dry-run] Would dispatch job {job.id} to {job.agent_id}")
            print(f"  task: {job.task[:80]}...")
            return True

        # Update job status to running
        job.status = "running"
        job.started_at = datetime.utcnow().isoformat()
        db.update_job(job)

        # Update agent status to busy
        agent_record.status = "busy"
        agent_record.last_dispatched = datetime.utcnow().isoformat()
        agent_record.current_job_id = job.id
        db.update_agent_status(agent_record)

        # Log the dispatch
        db.log_action(job.id, job.agent_id, "dispatched",
                      f"Dispatched to {job.agent_id} via {agent_cfg['dispatch_mode']}")

        # Build the message to send to the agent
        message = self._build_agent_message(job)

        # Send via configured mode
        try:
            if agent_cfg["dispatch_mode"] == "message":
                self.gateway.send_message(
                    channel=agent_cfg["slack_channel"],
                    message=message,
                    account_id=agent_cfg.get("session_key", "code-dev"),
                )
            elif agent_cfg["dispatch_mode"] == "sessions_send":
                self.gateway.sessions_send(
                    session_key=agent_cfg["session_key"],
                    message=message,
                )
            print(f"[ok] Dispatched job {job.id} to {job.agent_id}")
            return True

        except GatewayError as e:
            # Handle rate limit
            if e.status_code == 429:
                print(f"[rate-limited] {job.agent_id}, applying backoff")
                self._apply_backoff(agent_record)
                # Revert job status
                job.status = "queued"
                job.started_at = None
                db.update_job(job)
                agent_record.status = "rate_limited"
                agent_record.current_job_id = None
                db.update_agent_status(agent_record)
            elif e.status_code == 403:
                print(f"[error] sessions_send not allowed. Use message mode or enable in gateway config.")
                job.status = "failed"
                job.error = str(e)
                job.completed_at = datetime.utcnow().isoformat()
                db.update_job(job)
                agent_record.status = "idle"
                agent_record.current_job_id = None
                db.update_agent_status(agent_record)
            else:
                print(f"[error] {e}")
                self._handle_dispatch_failure(job, agent_record)
            return False

    def _build_agent_message(self, job: Job) -> str:
        """Build the message sent to the agent."""
        lines = [
            f"[Job Queue] New task assigned to you (via {job.agent_id} agent).",
            "",
            f"**Job ID:** `{job.id}`",
            f"**Priority:** {job.priority}",
            "",
            "**Task:**",
            job.task,
            "",
            "When completed, run:",
            f"`python3 -m job_queue report_done --job-id {job.id} --result \"Your result summary here\"`",
        ]
        return "\n".join(lines)

    def _apply_backoff(self, agent_record: AgentStatusRecord):
        """Apply exponential backoff for rate limiting."""
        failures = agent_record.consecutive_failures
        backoff_idx = min(failures, len(config.BACKOFF_SCHEDULE) - 1)
        backoff_seconds = config.BACKOFF_SCHEDULE[backoff_idx]
        cooldown = datetime.utcnow().timestamp() + backoff_seconds
        agent_record.cooldown_until = datetime.fromtimestamp(cooldown).isoformat()
        agent_record.consecutive_failures += 1

        if agent_record.consecutive_failures >= config.MAX_CONSECUTIVE_FAILURES:
            agent_record.status = "offline"
            print(f"[warn] Agent {agent_record.agent_id} marked offline after {failures} consecutive failures")

        db.update_agent_status(agent_record)

    def _handle_dispatch_failure(self, job: Job, agent_record: AgentStatusRecord):
        """Handle a dispatch failure."""
        job.retry_count += 1
        if job.retry_count >= job.max_retries:
            job.status = "failed"
            job.error = f"Max retries ({job.max_retries}) exceeded"
            job.completed_at = datetime.utcnow().isoformat()
            print(f"[failed] Job {job.id} failed after {job.retry_count} retries")
        else:
            job.status = "queued"
            job.started_at = None
            print(f"[retry] Job {job.id} re-queued (attempt {job.retry_count}/{job.max_retries})")

        db.update_job(job)
        db.log_action(job.id, job.agent_id, "retried" if job.status == "queued" else "failed",
                      f"Retry count: {job.retry_count}")

        agent_record.status = "idle"
        agent_record.current_job_id = None
        db.update_agent_status(agent_record)

    def check_timeouts(self) -> int:
        """Check for stuck running jobs and mark them as failed."""
        jobs = db.list_jobs(status="running")
        timed_out = 0
        now = datetime.utcnow().timestamp()
        for job in jobs:
            if not job.started_at:
                continue
            started = datetime.fromisoformat(job.started_at)
            elapsed = now - started.timestamp()
            if elapsed > config.JOB_TIMEOUT_SECONDS:
                print(f"[timeout] Job {job.id} timed out after {elapsed:.0f}s")
                job.status = "failed"
                job.error = f"Timeout after {config.JOB_TIMEOUT_SECONDS}s"
                job.completed_at = datetime.utcnow().isoformat()
                db.update_job(job)
                db.log_action(job.id, job.agent_id, "failed", "Job timed out")
                # Reset agent
                agent_record = db.get_agent_status(job.agent_id)
                agent_record.status = "idle"
                agent_record.current_job_id = None
                db.update_agent_status(agent_record)
                timed_out += 1
        return timed_out


def main():
    import argparse
    parser = argparse.ArgumentParser(prog="job_queue dispatch")
    parser.add_argument("--dry-run", action="store_true", help="Simulate dispatch without sending")
    parser.add_argument("--check-timeouts", action="store_true", help="Check and mark timed-out jobs")
    args = parser.parse_args()

    db.init_db()
    disp = Dispatcher(dry_run=args.dry_run)

    if args.check_timeouts:
        timed_out = disp.check_timeouts()
        print(f"Checked timeouts: {timed_out} jobs marked failed")

    count = disp.dispatch()
    print(f"Dispatched {count} job(s).")


if __name__ == "__main__":
    main()
