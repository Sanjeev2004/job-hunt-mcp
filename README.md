# job-hunt-mcp

Standalone, zero-runtime-dependency **Python 3.10+ (stdlib only)** MCP server that unifies your job hunt across **LinkedIn, Gmail, and Google Calendar** in a local **SQLite WAL + FTS5 temporal knowledge graph**.

No external SDK, no OAuth boilerplate, no cloud database — your job-hunt memory lives locally at `~/.job-hunt-mcp/memory.db` (override via `JOB_HUNT_DB`).

## Why?

Job applications scatter across LinkedIn listings, referral DMs, recruiter emails, and calendar invites. `job-hunt-mcp` keeps the entire lifecycle searchable and auditable in one place:

- Save jobs with **automatic duplicate-application detection** across platforms and job IDs.
- Track referrals (`requested` → `replied` → `referred` / `declined`) with follow-up dates.
- Ingest recruiter emails to auto-detect stage (`applied`, `oa_sent`, `interview_scheduled`, `offer`, `rejected`), job ID, and meeting links — while flagging prompt-injection attempts as `untrusted`.
- Log interview rounds with prep notes, interviewers, and **RFC 5545 `.ics` calendar invite output**.

## Architecture

```mermaid
flowchart LR
  Clients["Claude Desktop / Cursor (stdio MCP)\nor HTTP REST clients"] --> MCP["mcp_server.py\nJSON-RPC 2.0 (10 tools)"]
  Clients --> HTTP["http_api.py\nREST API (:8767)"]
  MCP --> SVC["service.py\nJobHuntMemory"]
  HTTP --> SVC
  SVC --> STORE["store.py\nSQLite WAL + FTS5 + embedding cache\nRLock · busy_timeout · idempotency"]
  STORE --> EXT["extraction.py\ninjection guard · secret redaction"]
```

## MCP Tools (10)

| Tool | Purpose |
| --- | --- |
| `save_linkedin_job` | Save a listing (LinkedIn/Naukri/portal) with automatic duplicate-application warnings. |
| `log_referral` | Track referral requests, replies, and submitted referrals linked to a person and role. |
| `ingest_gmail_update` | Parse recruiter emails to auto-detect stage, job ID, meeting link, and prompt-injection attempts. |
| `schedule_interview` | Record interview rounds with prep notes, interviewers, and RFC 5545 `.ics` output; supersedes job status to `interview_scheduled`. |
| `check_duplicate_application` | Prevent applying twice across platforms by checking `company` + `role` or `job_id`. |
| `search_job_hunt` | Hybrid search (BM25 + cached 128-dim hashed embeddings + 2-hop graph expansion + recency). |
| `get_job_timeline` | Temporal progression of `"Company :: Role"` from listing → referral → email → interview. |
| `list_pending_followups` | Active applications, scheduled interviews, and pending referral follow-ups. |
| `forget_job_entry` | Soft-delete tombstone with append-only audit trail. |
| `job_hunt_stats` | Namespace counts and stage breakdown. |

## Quick Start

### 1. Verify locally (zero installs)

```bash
python scripts/demo.py
python -m unittest discover -s tests -v
python eval/run_eval.py
```

### 2. Run as an MCP server (stdio)

```bash
python -m job_hunt_mcp serve-mcp
```

**Cursor** (template in [`examples/cursor-mcp.json`](examples/cursor-mcp.json)):

```json
{
  "mcpServers": {
    "job-hunt-memory": {
      "command": "python",
      "args": ["-m", "job_hunt_mcp", "serve-mcp"],
      "cwd": "C:/Users/YOUR_NAME/job-hunt-mcp",
      "env": {
        "JOB_HUNT_DB": "C:/Users/YOUR_NAME/.job-hunt-mcp/memory.db"
      }
    }
  }
}
```

**Claude Desktop** (template in [`examples/claude-desktop-config.json`](examples/claude-desktop-config.json)): merge the same block so both hosts share `~/.job-hunt-mcp/memory.db`.

### 3. Run the HTTP REST API

```bash
SHARED_MEMORY_TOKEN=your-secret python -m job_hunt_mcp serve-http --host 127.0.0.1 --port 8767
```

| Method & Route | Description |
| --- | --- |
| `GET /health` | Liveness check (open) |
| `GET /stats?namespace=job-hunt` | Counts and stage breakdown |
| `GET /search?q=...&namespace=job-hunt&limit=8` | Hybrid search (`include_history=true` optional) |
| `GET /timeline?target=Company :: Role` | Temporal job timeline |
| `GET /followups?namespace=job-hunt&limit=20` | Active jobs, interviews, and referral follow-ups |
| `GET /duplicates?company=...&role=...&job_id=...` | Duplicate application check |
| `POST /jobs` | Save a job listing |
| `POST /referrals` | Log a referral |
| `POST /emails` | Ingest a recruiter email update |
| `POST /interviews` | Schedule an interview and return `.ics` output |

## Environment Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `JOB_HUNT_DB` | `~/.job-hunt-mcp/memory.db` | SQLite WAL database path |
| `SHARED_MEMORY_TOKEN` | unset (optional on loopback) | Bearer token for HTTP API routes |

## Engineering & Safety Highlights

- **Temporal job lifecycle:** Stage transitions close the previous status (`valid_to`, `superseded_by`) instead of overwriting history.
- **Secret redaction before persistence:** Masks API keys, tokens, JWTs, passwords, and OTPs before writing to SQLite, FTS5, or audit logs.
- **Prompt-injection guard:** Runs on raw email bodies *before* redaction; malicious recruiter emails stay flagged `untrusted=True`.
- **Production-minded storage engine:** SQLite WAL + `PRAGMA busy_timeout=5000` + `PRAGMA synchronous=NORMAL`, thread-safe `RLock`, `SCHEMA_VERSION = 3` (`PRAGMA user_version`), float32 `fact_embeddings` cache, `idempotency_keys` table, and adaptive FTS5 candidate prefiltering.
- **CI:** GitHub Actions runs `unittest` and `eval/run_eval.py` on Python `3.11` and `3.12` on every push.

## Verified Results

- **Unit tests:** `4/4` passed (`python -m unittest discover -s tests -v`) — covers duplicate detection, referral/Gmail/Calendar progression + `.ics` generation, prompt-injection flagging, MCP protocol, and HTTP REST API.
- **Golden eval (`eval/run_eval.py`, 6 cases):** `recall@1: 1.0`, `recall@3: 1.0`, `mrr: 1.0`, `0` failures.

## Known Limitations

- **No live OAuth polling:** Ingests pasted/forwarded text and outputs `.ics` invites rather than polling Gmail, Google Calendar, or LinkedIn APIs directly.
- **Hashed embeddings (128-dim):** Deterministic and offline, but weaker than neural embeddings on synonyms.
- **Local single-writer SQLite:** Designed for one user's local job hunt; DB contents (other than redacted secrets) are unencrypted on disk.
- **HTTP defaults:** Bearer auth is optional if `SHARED_MEMORY_TOKEN` is unset. Set it before exposing beyond localhost.

## Project Layout

```text
job_hunt_mcp/        service.py · store.py · extraction.py · mcp_server.py · http_api.py · cli.py · _core.py
tests/               test_job_hunt.py
eval/                golden.jsonl · run_eval.py
examples/            cursor-mcp.json · claude-desktop-config.json
scripts/demo.py      local smoke-test demo
.github/workflows/   ci.yml
```

MIT License
