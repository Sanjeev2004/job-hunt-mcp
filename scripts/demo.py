#!/usr/bin/env python3
"""Demo: LinkedIn -> Duplicate Check -> Referral -> Gmail -> Google Calendar."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from job_hunt_mcp.cli import run_demo
from job_hunt_mcp.service import JobHuntMemory

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        svc = JobHuntMemory(Path(tmp) / "job_hunt_demo.db")
        try:
            print(json.dumps(run_demo(svc), indent=2, default=str))
        finally:
            svc.close()
