# Agent Job Queue

A lightweight task queue system for OpenClaw agents, similar to Jenkins. Allows users or cron jobs to enqueue tasks that are automatically dispatched to specified OpenClaw agents.

## Architecture

- **Dispatcher**: Pure Python script (zero LLM cost)
- **Execution**: OpenClaw Agent (LLM used only when needed)
- **Storage**: SQLite (reliable, queryable, handles race conditions)
- **Trigger**: cron or fswatch (not dependent on heartbeat)

## Quick Start

```bash
# Add a job
python3 -m job_queue add --agent code-dev --task "Build a new feature" --priority 5

# List all jobs
python3 -m job_queue list

# List queued jobs only
python3 -m job_queue list --status queued

# Check agent and queue status
python3 -m job_queue status

# Cancel a job
python3 -m job_queue cancel <job_id>

# View job history
python3 -m job_queue history <job_id>

# Clean up old jobs
python3 -m job_queue cleanup --days 30

# Dispatch queued jobs (run via cron)
python3 -m job_queue dispatch

# Report job completion (called by agent)
python3 -m job_queue report_done --job-id <id> --result "Done!"
```

## Cron Setup

```cron
# Every 5 minutes, check and dispatch queued jobs
*/5 * * * * cd ~/.openclaw/workspace && python3 -m job_queue dispatch >> /tmp/job_queue_dispatch.log 2>&1
```

## Environment Variables

- `OPENCLAW_GATEWAY_URL`: Gateway URL (default: http://127.0.0.1:18789)
- `OPENCLAW_GATEWAY_TOKEN`: Gateway authentication token

## Project Structure

```
agent-job-queue/
├── job_queue/
│   ├── __init__.py       # Package init
│   ├── __main__.py       # CLI entry point
│   ├── config.py         # Configuration
│   ├── models.py         # Dataclass models
│   ├── db.py             # SQLite operations
│   ├── cli.py            # CLI interface
│   ├── gateway.py        # OpenClaw Gateway HTTP client
│   ├── dispatcher.py     # Core dispatch logic
│   ├── collector.py      # Result collection
│   ├── report_done.py    # Agent completion reporter
│   └── install.sh        # Installation script
└── requirements.txt
```
