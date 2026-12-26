# job-hunt-mcp — LinkedIn ↔ Gmail ↔ Google Calendar Shared Memory

Standalone MCP server (zero runtime dependencies, Python 3.10+ stdlib only) that tracks your job hunt in one temporal knowledge graph across LinkedIn, Gmail, and Google Calendar using its own SQLite WAL database (`~/.job-hunt-mcp/memory.db`, override with `JOB_HUNT_DB`).

## Tools (10)
- `save_linkedin_job` — Save job listings (LinkedIn/Naukri/etc.) with automatic duplicate-application warnings.
- `log_referral` — Track referrals (`requested`, `replied`, `referred`, `declined`) and follow-up dates.
- `ingest_gmail_update` — Auto-detect stage (`applied`, `oa_sent`, `interview_scheduled`, `offer`, `rejected`), job ID, meeting link, and prompt-injection attempts.
- `schedule_interview` — Log interview rounds with prep notes, interviewers, and RFC 5545 `.ics` calendar invite output.
- `check_duplicate_application` — Prevent applying twice across platforms.
- `search_job_hunt` — Hybrid search across jobs, referrals, emails, and prep notes.
- `get_job_timeline` — Temporal history of `"Company :: Role"`.
- `list_pending_followups` — Active jobs, scheduled interviews, and referral follow-ups.
- `forget_job_entry` — Tombstone soft-delete with audit trail.
- `job_hunt_stats` — Stats + stage breakdown.

## Quick start
```bash
cd job-hunt-mcp
python3 scripts/demo.py
python3 -m unittest discover -s tests -v
python3 eval/run_eval.py
python3 -m job_hunt_mcp serve-http --port 8767
```
