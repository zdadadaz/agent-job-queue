#!/bin/bash
# Installation script for Agent Job Queue
set -e

echo "=== Agent Job Queue Installer ==="

# Get the script's directory regardless of symlinks
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODULE_DIR="$(dirname "$SCRIPT_DIR")"
WORKSPACE_DIR="$(dirname "$MODULE_DIR")"

echo "Workspace directory: $WORKSPACE_DIR"
echo "Installing to: $MODULE_DIR"

# Ensure job_queue directory exists
mkdir -p "$WORKSPACE_DIR/job_queue"

# Symlink report_done.py to agent workspaces (so agents can call it easily)
for agent_dir in "$WORKSPACE_DIR"/*/; do
    if [ -f "$agent_dir/AGENTS.md" ]; then
        agent_name=$(basename "$agent_dir")
        ln -sf "$SCRIPT_DIR/report_done.py" "$agent_dir/report_done.py"
        echo "  Linked report_done.py -> $agent_name/"
    fi
done

# Initialize the database
echo ""
echo "Initializing database..."
python3 -c "from job_queue.db import init_db; init_db(); print('Database initialized at ~/.openclaw/workspace/job_queue/job_queue.db')"

# Add cron entry
CRON_LINE="*/5 * * * * cd $WORKSPACE_DIR && python3 -m job_queue dispatch --check-timeouts >> /tmp/job_queue_dispatch.log 2>&1"
CRON_FILE="/tmp/job_queue_cron_entry"

echo "$CRON_LINE" > "$CRON_FILE"

echo ""
echo "Crontab entry to add:"
echo "$CRON_LINE"
echo ""

read -p "Add cron entry now? (y/N) " -n 1 -r
echo ""
if [[ $REPLY =~ ^[Yy]$ ]]; then
    (crontab -l 2>/dev/null | grep -v "job_queue dispatch"; cat "$CRON_FILE") | crontab -
    echo "Cron entry added."
else
    echo "Skipped. You can add it manually:"
    echo "  crontab -e"
    echo "  Paste: $CRON_LINE"
fi

echo ""
echo "=== Installation complete! ==="
echo ""
echo "To get started:"
echo "  python3 -m job_queue add --agent code-dev --task 'Your task here' --priority 5"
echo "  python3 -m job_queue list"
echo "  python3 -m job_queue status"
echo ""
echo "The dispatcher will run every 5 minutes via cron."
