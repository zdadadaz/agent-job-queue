"""CLI interface for the job queue system."""
import argparse
import sys
import json
from datetime import datetime

from .models import Job
from . import db
from .dispatcher import Dispatcher


def cmd_add(args):
    """Add a new job to the queue."""
    job = Job.new(
        agent_id=args.agent,
        task=args.task,
        priority=args.priority,
        created_by=args.created_by or "cli",
        metadata=json.dumps({"tags": args.tag}) if args.tag else None,
    )
    db.add_job(job)
    print(f"Job added: {job.id}")
    print(f"  agent: {job.agent_id}")
    print(f"  task: {job.task}")
    print(f"  priority: {job.priority}")
    print(f"  status: {job.status}")
    print(f"  created_at: {job.created_at}")


def cmd_list(args):
    """List jobs, optionally filtered."""
    if args.status == "all":
        jobs = db.list_jobs()
    elif args.status == "queued":
        jobs = db.list_jobs(status="queued")
    elif args.status == "running":
        jobs = db.list_jobs(status="running")
    elif args.status == "done":
        jobs = db.list_jobs(status="done")
    elif args.status == "failed":
        jobs = db.list_jobs(status="failed")
    else:
        jobs = db.list_jobs()

    if not jobs:
        print("No jobs found.")
        return

    print(f"{'ID':<38} {'AGENT':<20} {'STATUS':<10} {'PRIO':<5} {'CREATED_AT'}")
    print("-" * 100)
    for job in jobs:
        print(f"{job.id:<38} {job.agent_id:<20} {job.status:<10} {job.priority:<5} {job.created_at}")


def cmd_cancel(args):
    """Cancel a job."""
    if db.cancel_job(args.job_id):
        print(f"Job {args.job_id} cancelled.")
    else:
        print(f"Job {args.job_id} not found.", file=sys.stderr)
        sys.exit(1)


def cmd_status(args):
    """Show agent and queue status."""
    summary = db.get_queue_summary()
    print("=== Queue Summary ===")
    for status, count in summary["jobs"].items():
        print(f"  {status}: {count}")

    print("\n=== Agent Status ===")
    for agent_id, status in summary["agents"].items():
        record = db.get_agent_status(agent_id)
        print(f"  {agent_id}: {status}")
        if record.current_job_id:
            print(f"    current_job: {record.current_job_id}")
        if record.cooldown_until:
            print(f"    cooldown_until: {record.cooldown_until}")
        if record.consecutive_failures:
            print(f"    consecutive_failures: {record.consecutive_failures}")


def cmd_history(args):
    """Show execution history for a job."""
    logs = db.get_job_history(args.job_id)
    if not logs:
        print(f"No history found for job {args.job_id}.")
        return

    print(f"=== History for {args.job_id} ===")
    for log in logs:
        print(f"[{log.timestamp}] {log.action} | {log.detail or ''}")


def cmd_cleanup(args):
    """Clean up old jobs."""
    count = db.cleanup_old_jobs(args.days)
    print(f"Cleaned up {count} old jobs.")


def cmd_complete(args):
    """Manually mark a job as complete (for MVP)."""
    job = db.get_job(args.job_id)
    if not job:
        print(f"Job {args.job_id} not found.", file=sys.stderr)
        sys.exit(1)
    job.status = "done"
    job.result = args.result or "Manually completed"
    job.completed_at = datetime.utcnow().isoformat()
    db.update_job(job)
    db.log_action(args.job_id, job.agent_id, "completed", job.result)
    print(f"Job {args.job_id} marked as done.")


def cmd_dispatch(args):
    """Dispatch queued jobs to agents."""
    disp = Dispatcher(dry_run=args.dry_run)
    if args.check_timeouts:
        timed_out = disp.check_timeouts()
        print(f"Checked timeouts: {timed_out} jobs marked failed")
    count = disp.dispatch()
    print(f"Dispatched {count} job(s).")


def cmd_report_done(args):
    """Report job completion (agent callback)."""
    from .collector import complete_job
    success = complete_job(args.job_id, args.result or "", args.error or None)
    if success:
        if args.error:
            print(f"Job {args.job_id} marked as failed: {args.error}")
        else:
            print(f"Job {args.job_id} marked as done: {args.result}")
    sys.exit(0 if success else 1)


def build_parser():
    parser = argparse.ArgumentParser(prog="job_queue")
    sub = parser.add_subparsers(dest="command")

    # add
    p_add = sub.add_parser("add", help="Add a new job")
    p_add.add_argument("--agent", required=True, help="Target agent ID")
    p_add.add_argument("--task", required=True, help="Task description")
    p_add.add_argument("--priority", type=int, default=0, help="Job priority (higher = more priority)")
    p_add.add_argument("--created-by", help="Who created this job")
    p_add.add_argument("--tag", action="append", help="Tags for the job")
    p_add.set_defaults(func=cmd_add)

    # list
    p_list = sub.add_parser("list", help="List jobs")
    p_list.add_argument("--status", default="all",
                        choices=["all", "queued", "running", "done", "failed"],
                        help="Filter by status")
    p_list.set_defaults(func=cmd_list)

    # cancel
    p_cancel = sub.add_parser("cancel", help="Cancel a job")
    p_cancel.add_argument("job_id", help="Job ID to cancel")
    p_cancel.set_defaults(func=cmd_cancel)

    # status
    p_status = sub.add_parser("status", help="Show agent and queue status")
    p_status.set_defaults(func=cmd_status)

    # history
    p_hist = sub.add_parser("history", help="Show job execution history")
    p_hist.add_argument("job_id", help="Job ID")
    p_hist.set_defaults(func=cmd_history)

    # cleanup
    p_clean = sub.add_parser("cleanup", help="Clean up old jobs")
    p_clean.add_argument("--days", type=int, default=30, help="Delete jobs older than N days")
    p_clean.set_defaults(func=cmd_cleanup)

    # complete (MVP helper)
    p_complete = sub.add_parser("complete", help="Manually mark job as complete")
    p_complete.add_argument("job_id", help="Job ID")
    p_complete.add_argument("--result", help="Result message")
    p_complete.set_defaults(func=cmd_complete)

    # dispatch
    p_dispatch = sub.add_parser("dispatch", help="Dispatch queued jobs to agents")
    p_dispatch.add_argument("--dry-run", action="store_true", help="Simulate without sending")
    p_dispatch.add_argument("--check-timeouts", action="store_true", help="Check timed-out jobs")
    p_dispatch.set_defaults(func=cmd_dispatch)

    # report_done
    p_rd = sub.add_parser("report_done", help="Agent reports job completion")
    p_rd.add_argument("--job-id", required=True, help="Job ID")
    p_rd.add_argument("--result", help="Success result message")
    p_rd.add_argument("--error", help="Failure error message")
    p_rd.set_defaults(func=cmd_report_done)

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    db.init_db()
    args.func(args)
