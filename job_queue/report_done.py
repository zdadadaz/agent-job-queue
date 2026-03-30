#!/usr/bin/env python3
"""Script for agents to report job completion.
Usage:
    python3 report_done.py --job-id <id> --result "Completed successfully"
    python3 report_done.py --job-id <id> --error "Failed because..."
"""
import argparse
import sys
import os

# Add parent directory to path so this script works when symlinked
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from collector import complete_job
from db import init_db


def main():
    parser = argparse.ArgumentParser(description="Report job completion")
    parser.add_argument("--job-id", required=True, help="The job ID to mark as done")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--result", help="Success result message")
    group.add_argument("--error", help="Failure error message")
    args = parser.parse_args()

    if not args.result and not args.error:
        parser.error("Either --result or --error is required")

    init_db()
    success = complete_job(args.job_id, args.result or "", args.error)
    if success:
        if args.error:
            print(f"Job {args.job_id} marked as failed: {args.error}")
        else:
            print(f"Job {args.job_id} marked as done: {args.result}")
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
