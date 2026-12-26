"""REST API (stdlib http.server) for job-hunt-mcp."""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .service import JobHuntMemory

MAX_BODY = 64 * 1024


def make_handler(svc: JobHuntMemory, token: str | None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code: int, payload: object):
            body = json.dumps(payload, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _authed(self) -> bool:
            if not token:
                return True
            return self.headers.get("Authorization", "") == f"Bearer {token}"

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                raise ValueError("request body too large")
            raw = self.rfile.read(length) if length else b"{}"
            return json.loads(raw or b"{}")

        def do_GET(self):
            parsed = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            ns = q.get("namespace", "job-hunt")
            try:
                if parsed.path == "/health":
                    return self._send(200, {"status": "ok", "server": "job-hunt-mcp"})
                if not self._authed():
                    return self._send(401, {"error": "unauthorized"})
                if parsed.path == "/stats":
                    return self._send(200, svc.job_hunt_stats(ns))
                if parsed.path == "/search":
                    return self._send(200, svc.search_job_hunt(
                        q.get("q", ""), namespace=ns, limit=int(q.get("limit", 8)),
                        include_history=q.get("include_history") == "true",
                    ))
                if parsed.path == "/timeline":
                    return self._send(200, svc.get_job_timeline(q.get("target", ""), namespace=ns))
                if parsed.path == "/followups":
                    return self._send(200, svc.list_pending_followups(ns, int(q.get("limit", 20))))
                if parsed.path == "/duplicates":
                    return self._send(200, svc.check_duplicate_application(
                        company=q.get("company"), role=q.get("role"), job_id=q.get("job_id"), namespace=ns,
                    ))
                return self._send(404, {"error": "not found"})
            except (ValueError, TypeError) as exc:
                return self._send(400, {"error": str(exc)})

        def do_POST(self):
            parsed = urlparse(self.path)
            if not self._authed():
                return self._send(401, {"error": "unauthorized"})
            try:
                body = self._body()
                ns = body.get("namespace", "job-hunt")
                if parsed.path == "/jobs":
                    return self._send(201, svc.save_linkedin_job(
                        body["company"], body["role"], job_id=body.get("job_id"),
                        platform=body.get("platform", "linkedin"), location=body.get("location"),
                        ctc=body.get("ctc"), url=body.get("url"), status=body.get("status", "saved"),
                        notes=body.get("notes", ""), namespace=ns, source=body.get("source", "linkedin"),
                    ))
                if parsed.path == "/referrals":
                    return self._send(201, svc.log_referral(
                        body["referrer"], body["company"], body["role"], job_id=body.get("job_id"),
                        status=body.get("status", "requested"), message_note=body.get("message_note", ""),
                        followup_date=body.get("followup_date"), namespace=ns,
                    ))
                if parsed.path == "/emails":
                    return self._send(201, svc.ingest_gmail_update(
                        body["sender"], body["subject"], body["body"], body["company"], body["role"],
                        job_id=body.get("job_id"), thread_id=body.get("thread_id"),
                        stage_override=body.get("stage_override"), namespace=ns,
                    ))
                if parsed.path == "/interviews":
                    return self._send(201, svc.schedule_interview(
                        body["company"], body["role"], body["round_name"], body["start_iso"],
                        duration_minutes=body.get("duration_minutes", 45), job_id=body.get("job_id"),
                        meeting_link=body.get("meeting_link"), interviewers=body.get("interviewers"),
                        prep_notes=body.get("prep_notes", ""), namespace=ns,
                    ))
                return self._send(404, {"error": "not found"})
            except KeyError as exc:
                return self._send(400, {"error": f"missing field: {exc}"})
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                return self._send(400, {"error": str(exc)})

    return Handler


def serve_http(
    svc: JobHuntMemory | None = None,
    host: str = "127.0.0.1",
    port: int = 8767,
    token: str | None = None,
) -> ThreadingHTTPServer:
    svc = svc or JobHuntMemory()
    token = token if token is not None else os.environ.get("SHARED_MEMORY_TOKEN")
    return ThreadingHTTPServer((host, port), make_handler(svc, token))


def run_http(host: str = "127.0.0.1", port: int = 8767, svc: JobHuntMemory | None = None) -> None:
    server = serve_http(svc=svc, host=host, port=port)
    print(f"job-hunt-mcp HTTP API on http://{host}:{port} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
