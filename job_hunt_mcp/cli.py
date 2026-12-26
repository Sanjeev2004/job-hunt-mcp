"""CLI for job-hunt-mcp."""
from __future__ import annotations

import argparse
import json
import sys

from .http_api import run_http
from .mcp_server import serve_stdio
from .service import JobHuntMemory


def _print(obj):
    print(json.dumps(obj, indent=2, default=str))


def run_demo(svc: JobHuntMemory) -> dict:
    ns = "demo-job-hunt"
    out = {}
    out["1_linkedin_saved"] = svc.save_linkedin_job(
        "Qualcomm", "Senior AI Engineer", job_id="QC-8841",
        platform="linkedin", location="Bengaluru", ctc="38-45 LPA",
        notes="Found on LinkedIn; focus on on-device LLM inference.", namespace=ns,
    )
    out["2_naukri_duplicate_check"] = svc.save_linkedin_job(
        "Qualcomm", "Senior AI Engineer", job_id="QC-8841",
        platform="naukri", status="applied", namespace=ns, source="naukri",
    )
    out["3_referral"] = svc.log_referral(
        "Rohan Mehta", "Qualcomm", "Senior AI Engineer", job_id="QC-8841",
        status="referred", message_note="Submitted referral in portal.",
        followup_date="2026-12-22", namespace=ns,
    )
    out["4_gmail_interview_mail"] = svc.ingest_gmail_update(
        sender="recruiting@qualcomm.com",
        subject="Interview invitation - Senior AI Engineer (Job ID: QC-8841)",
        body="Hi Sanjeev, we would like to schedule a technical round interview. Join via https://meet.google.com/abc-defg-hij",
        company="Qualcomm", role="Senior AI Engineer", namespace=ns,
    )
    out["5_calendar_event"] = svc.schedule_interview(
        "Qualcomm", "Senior AI Engineer", round_name="Technical Round 1",
        start_iso="2026-12-21T11:00:00Z", duration_minutes=60, job_id="QC-8841",
        meeting_link="https://meet.google.com/abc-defg-hij",
        interviewers=["Ananya Rao"],
        prep_notes="Review quantization, KV-cache optimization, and shared-memory-mcp design.",
        namespace=ns,
    )
    out["6_timeline"] = [
        {k: f[k] for k in ("subject", "predicate", "object", "source", "currently_valid", "valid_to")}
        for f in svc.get_job_timeline("Qualcomm :: Senior AI Engineer", namespace=ns)
    ]
    out["7_stats"] = svc.job_hunt_stats(namespace=ns)
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="job-hunt-mcp")
    parser.add_argument("--db", help="SQLite path (default: $JOB_HUNT_DB or ~/.job-hunt-mcp/memory.db)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve-mcp", help="MCP JSON-RPC over stdio (Claude/Cursor)")
    p = sub.add_parser("serve-http", help="REST API")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8767)
    p = sub.add_parser("search"); p.add_argument("query")
    p.add_argument("--namespace", default="job-hunt"); p.add_argument("--limit", type=int, default=8)
    p = sub.add_parser("timeline"); p.add_argument("target")
    p.add_argument("--namespace", default="job-hunt")
    p = sub.add_parser("followups")
    p.add_argument("--namespace", default="job-hunt")
    sub.add_parser("demo", help="LinkedIn -> Referral -> Gmail -> Calendar demo")
    args = parser.parse_args(argv)

    svc = JobHuntMemory(args.db)
    try:
        if args.cmd == "serve-mcp":
            serve_stdio(svc)
        elif args.cmd == "serve-http":
            run_http(args.host, args.port, svc=svc)
        elif args.cmd == "search":
            _print(svc.search_job_hunt(args.query, namespace=args.namespace, limit=args.limit))
        elif args.cmd == "timeline":
            _print(svc.get_job_timeline(args.target, namespace=args.namespace))
        elif args.cmd == "followups":
            _print(svc.list_pending_followups(namespace=args.namespace))
        elif args.cmd == "demo":
            _print(run_demo(svc))
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    finally:
        svc.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
