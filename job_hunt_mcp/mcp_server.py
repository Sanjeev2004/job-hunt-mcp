"""Hand-rolled MCP JSON-RPC 2.0 stdio server for job-hunt-mcp."""
from __future__ import annotations

import json
import sys
from typing import Any

from .service import JobHuntMemory, VALID_STAGES

SERVER_INFO = {"name": "job-hunt-mcp", "version": "1.0.0"}
PROTOCOL_VERSION = "2024-11-05"

_STR = {"type": "string"}
_INT = {"type": "integer"}
_NS = {"type": "string", "default": "job-hunt", "description": "Namespace isolating job-hunt data"}
_SRC = {"type": "string", "default": "claude", "description": "Provenance source: linkedin, gmail, google-calendar, claude, cursor"}

TOOLS = [
    {
        "name": "save_linkedin_job",
        "description": "Save a job listing from LinkedIn/Naukri/portal with automatic duplicate-application warning.",
        "inputSchema": {
            "type": "object",
            "required": ["company", "role"],
            "properties": {
                "company": _STR, "role": _STR, "job_id": _STR,
                "platform": _STR, "location": _STR, "ctc": _STR, "url": _STR,
                "status": {"type": "string", "enum": sorted(VALID_STAGES)},
                "notes": _STR, "namespace": _NS, "source": _SRC,
            },
        },
    },
    {
        "name": "log_referral",
        "description": "Log a LinkedIn referral request, reply, or submitted referral linked to a job and person.",
        "inputSchema": {
            "type": "object",
            "required": ["referrer", "company", "role"],
            "properties": {
                "referrer": _STR, "company": _STR, "role": _STR, "job_id": _STR,
                "status": {"type": "string", "enum": ["requested", "replied", "referred", "declined"]},
                "message_note": _STR, "followup_date": _STR,
                "namespace": _NS, "source": _SRC,
            },
        },
    },
    {
        "name": "ingest_gmail_update",
        "description": "Ingest a Gmail recruiter/application email; auto-detects stage (applied/OA/interview/offer/rejected), job ID, meeting link, and prompt-injection attempts.",
        "inputSchema": {
            "type": "object",
            "required": ["sender", "subject", "body", "company", "role"],
            "properties": {
                "sender": _STR, "subject": _STR, "body": _STR,
                "company": _STR, "role": _STR, "job_id": _STR, "thread_id": _STR,
                "stage_override": {"type": "string", "enum": sorted(VALID_STAGES)},
                "namespace": _NS, "source": _SRC,
            },
        },
    },
    {
        "name": "schedule_interview",
        "description": "Record a Google Calendar interview round with prep notes, interviewers, and RFC 5545 .ics invite output; supersedes job status to interview_scheduled.",
        "inputSchema": {
            "type": "object",
            "required": ["company", "role", "round_name", "start_iso"],
            "properties": {
                "company": _STR, "role": _STR, "round_name": _STR, "start_iso": _STR,
                "duration_minutes": _INT, "job_id": _STR, "meeting_link": _STR,
                "interviewers": {"type": "array", "items": _STR},
                "prep_notes": _STR, "calendar_event_id": _STR,
                "namespace": _NS, "source": _SRC,
            },
        },
    },
    {
        "name": "check_duplicate_application",
        "description": "Check if you already saved, referred, or applied to a role by company+role or job_id.",
        "inputSchema": {
            "type": "object",
            "properties": {"company": _STR, "role": _STR, "job_id": _STR, "namespace": _NS},
        },
    },
    {
        "name": "search_job_hunt",
        "description": "Hybrid search across jobs, referrals, Gmail updates, and interview prep notes.",
        "inputSchema": {
            "type": "object",
            "required": ["query"],
            "properties": {
                "query": _STR, "namespace": _NS,
                "limit": {"type": "integer", "minimum": 1, "maximum": 50},
                "include_history": {"type": "boolean"},
            },
        },
    },
    {
        "name": "get_job_timeline",
        "description": "Full temporal progression of a job ('Company :: Role') from LinkedIn -> referral -> Gmail -> Calendar.",
        "inputSchema": {
            "type": "object",
            "required": ["target"],
            "properties": {"target": _STR, "namespace": _NS},
        },
    },
    {
        "name": "list_pending_followups",
        "description": "List active jobs, scheduled interviews, and pending referral follow-ups.",
        "inputSchema": {
            "type": "object",
            "properties": {"namespace": _NS, "limit": {"type": "integer", "minimum": 1, "maximum": 100}},
        },
    },
    {
        "name": "forget_job_entry",
        "description": "Soft-delete (tombstone) a job fact, entity, or episode with audit log.",
        "inputSchema": {
            "type": "object",
            "required": ["target_id"],
            "properties": {
                "target_id": _STR,
                "kind": {"type": "string", "enum": ["fact", "entity", "episode"]},
                "source": _SRC,
            },
        },
    },
    {
        "name": "job_hunt_stats",
        "description": "Return counts and current stage breakdown for job-hunt memory.",
        "inputSchema": {"type": "object", "properties": {"namespace": _NS}},
    },
]

_ALLOWED = {t["name"]: set(t["inputSchema"]["properties"]) for t in TOOLS}
_REQUIRED = {t["name"]: t["inputSchema"].get("required", []) for t in TOOLS}


def call_tool(svc: JobHuntMemory, name: str, args: dict[str, Any]):
    if name not in _ALLOWED:
        raise ValueError(f"unknown tool: {name}")
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    unknown = set(args) - _ALLOWED[name]
    if unknown:
        raise ValueError(f"unknown arguments for {name}: {sorted(unknown)}")
    for req in _REQUIRED[name]:
        if req not in args:
            raise ValueError(f"missing required argument: {req}")

    ns = args.get("namespace", "job-hunt")
    if name == "save_linkedin_job":
        return svc.save_linkedin_job(
            args["company"], args["role"], job_id=args.get("job_id"),
            platform=args.get("platform", "linkedin"), location=args.get("location"),
            ctc=args.get("ctc"), url=args.get("url"), status=args.get("status", "saved"),
            notes=args.get("notes", ""), namespace=ns, source=args.get("source", "linkedin"),
        )
    if name == "log_referral":
        return svc.log_referral(
            args["referrer"], args["company"], args["role"], job_id=args.get("job_id"),
            status=args.get("status", "requested"), message_note=args.get("message_note", ""),
            followup_date=args.get("followup_date"), namespace=ns,
            source=args.get("source", "linkedin"),
        )
    if name == "ingest_gmail_update":
        return svc.ingest_gmail_update(
            args["sender"], args["subject"], args["body"], args["company"], args["role"],
            job_id=args.get("job_id"), thread_id=args.get("thread_id"),
            stage_override=args.get("stage_override"), namespace=ns,
            source=args.get("source", "gmail"),
        )
    if name == "schedule_interview":
        return svc.schedule_interview(
            args["company"], args["role"], args["round_name"], args["start_iso"],
            duration_minutes=args.get("duration_minutes", 45), job_id=args.get("job_id"),
            meeting_link=args.get("meeting_link"), interviewers=args.get("interviewers"),
            prep_notes=args.get("prep_notes", ""), calendar_event_id=args.get("calendar_event_id"),
            namespace=ns, source=args.get("source", "google-calendar"),
        )
    if name == "check_duplicate_application":
        return svc.check_duplicate_application(
            company=args.get("company"), role=args.get("role"),
            job_id=args.get("job_id"), namespace=ns,
        )
    if name == "search_job_hunt":
        return svc.search_job_hunt(
            args["query"], namespace=ns, limit=args.get("limit", 8),
            include_history=args.get("include_history", False),
        )
    if name == "get_job_timeline":
        return svc.get_job_timeline(args["target"], namespace=ns)
    if name == "list_pending_followups":
        return svc.list_pending_followups(namespace=ns, limit=args.get("limit", 20))
    if name == "forget_job_entry":
        return svc.forget_job_entry(
            args["target_id"], kind=args.get("kind", "fact"), source=args.get("source", "cli")
        )
    if name == "job_hunt_stats":
        return svc.job_hunt_stats(namespace=ns)
    raise ValueError(f"unknown tool: {name}")


def handle_message(svc: JobHuntMemory, msg: dict[str, Any]) -> dict[str, Any] | None:
    method = msg.get("method", "")
    msg_id = msg.get("id")
    params = msg.get("params") or {}

    def ok(result):
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    def err(code, message):
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}

    if method.startswith("notifications/"):
        return None
    if method == "initialize":
        return ok({
            "protocolVersion": params.get("protocolVersion", PROTOCOL_VERSION),
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
        })
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        try:
            res = call_tool(svc, params.get("name", ""), params.get("arguments") or {})
        except (ValueError, TypeError) as exc:
            return ok({"content": [{"type": "text", "text": f"Error: {exc}"}], "isError": True})
        return ok({
            "content": [{"type": "text", "text": json.dumps(res, indent=2, default=str)}],
            "isError": False,
        })
    if msg_id is None:
        return None
    return err(-32601, f"method not found: {method}")


def serve_stdio(svc: JobHuntMemory | None = None, stdin=None, stdout=None) -> None:
    svc = svc or JobHuntMemory()
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout
    while True:
        line = stdin.readline()
        if not line:
            break
        if isinstance(line, bytes):
            line = line.decode("utf-8", "replace")
        line = line.strip()
        if not line:
            continue
        if line.lower().startswith("content-length:"):
            length = int(line.split(":", 1)[1].strip())
            stdin.readline()
            body = stdin.read(length)
            if isinstance(body, bytes):
                body = body.decode("utf-8", "replace")
            line = body
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        response = handle_message(svc, msg)
        if response is not None:
            stdout.write(json.dumps(response) + "\n")
            stdout.flush()
