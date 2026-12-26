#!/usr/bin/env python3
"""Golden-set retrieval evaluation for job-hunt-mcp."""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from job_hunt_mcp.service import JobHuntMemory


def seed(svc: JobHuntMemory, ns: str) -> None:
    svc.save_linkedin_job(
        "Qualcomm", "Senior AI Engineer", job_id="QC-8841",
        platform="linkedin", location="Bengaluru", ctc="38-45 LPA", namespace=ns,
    )
    svc.log_referral(
        "Rohan Mehta", "Qualcomm", "Senior AI Engineer", job_id="QC-8841",
        status="referred", followup_date="2026-12-22", namespace=ns,
    )
    svc.ingest_gmail_update(
        "recruiting@qualcomm.com",
        "Interview invitation (Job ID: QC-8841)",
        "Schedule technical round via https://meet.google.com/abc-defg-hij",
        "Qualcomm", "Senior AI Engineer", namespace=ns,
    )
    svc.schedule_interview(
        "Qualcomm", "Senior AI Engineer", "Technical Round 1",
        "2026-12-21T11:00:00Z", job_id="QC-8841",
        meeting_link="https://meet.google.com/abc-defg-hij",
        prep_notes="Review quantization and KV-cache optimization.", namespace=ns,
    )
    svc.ingest_gmail_update(
        "jobs@razorpay.com",
        "Online assessment link for Backend Engineer",
        "Please complete the HackerRank coding test within 48 hours.",
        "Razorpay", "Backend Engineer", job_id="RZP-202", namespace=ns,
    )
    svc.save_linkedin_job(
        "Atlassian", "Staff Engineer", job_id="ATL-90",
        platform="linkedin", location="Remote", ctc="55-65 LPA", namespace=ns,
    )


def main() -> int:
    cases = [json.loads(line) for line in (ROOT / "eval" / "golden.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    with tempfile.TemporaryDirectory() as tmp:
        svc = JobHuntMemory(Path(tmp) / "eval.db")
        try:
            ns = "eval"
            seed(svc, ns)
            r1 = r3 = 0
            rr_sum = 0.0
            failures = []
            for c in cases:
                hits = svc.search_job_hunt(c["query"], namespace=ns, limit=5)
                rank = None
                needle = c["expected_substr"].lower()
                for idx, h in enumerate(hits, 1):
                    blob = f"{h['subject']} {h['predicate']} {h['object']}".lower()
                    if needle in blob:
                        rank = idx
                        break
                if rank == 1:
                    r1 += 1
                if rank is not None and rank <= 3:
                    r3 += 1
                if rank is not None:
                    rr_sum += 1.0 / rank
                else:
                    failures.append(c["query"])
            total = len(cases)
            out = {
                "cases": total,
                "recall@1": round(r1 / total, 4),
                "recall@3": round(r3 / total, 4),
                "mrr": round(rr_sum / total, 4),
                "failures": failures,
            }
            print(json.dumps(out, indent=2))
            return 0 if not failures else 1
        finally:
            svc.close()


if __name__ == "__main__":
    raise SystemExit(main())
