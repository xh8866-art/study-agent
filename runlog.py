"""Structured run log: one JSON object per agent run, appended to a JSONL file.

Each record has what you need to reconstruct a run after the fact: the
question, every search and what it returned, verification problems, security
events (quarantined passages, blocked answers), token use and timing.

The log holds your questions and answers, so it lives in logs/ which is
git-ignored. Set STUDY_AGENT_LOG to another path, or to an empty string to
turn logging off.

    python runlog.py            # summarize logs/runs.jsonl
    python runlog.py other.jsonl
"""
import json
import os
import sys
from collections import Counter
from pathlib import Path

_configured = os.environ.get("STUDY_AGENT_LOG", "logs/runs.jsonl")
LOG_PATH: Path | None = Path(_configured) if _configured else None


def log_run(record: dict, path: Path | None) -> None:
    """Append one record. Does nothing if `path` is None (logging off)."""
    if path is None:
        return
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def read_log(path: str | Path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def summarize_log(records: list[dict]) -> dict:
    n = len(records) or 1
    flag_reasons = Counter(r for rec in records for q in rec.get("quarantined", [])
                           for r in q.get("reasons", []))
    return {
        "runs": len(records),
        "by_status": dict(Counter(rec["status"] for rec in records)),
        "total_tokens": sum(rec.get("tokens", 0) for rec in records),
        "avg_tokens": round(sum(rec.get("tokens", 0) for rec in records) / n),
        "avg_seconds": round(sum(rec.get("duration_s", 0) for rec in records) / n, 1),
        "needed_revision": sum(rec.get("revisions", 0) > 0 for rec in records),
        "searches": sum(len(rec.get("searches", [])) for rec in records),
        "gated_searches": sum(s.get("gated", False) for rec in records for s in rec.get("searches", [])),
        "runs_with_quarantine": sum(bool(rec.get("quarantined")) for rec in records),
        "quarantine_reasons": dict(flag_reasons),
        "blocked": sum(rec["status"] == "blocked" for rec in records),
    }


def format_summary(s: dict) -> str:
    lines = [f"runs: {s['runs']}", f"status: {s['by_status']}",
             f"tokens: {s['total_tokens']} total, {s['avg_tokens']} per run; {s['avg_seconds']}s per run",
             f"runs that needed a revision: {s['needed_revision']}",
             f"searches: {s['searches']} ({s['gated_searches']} refused by the relevance gate)",
             f"security: {s['runs_with_quarantine']} runs quarantined passages, {s['blocked']} answers blocked"]
    if s["quarantine_reasons"]:
        lines.append(f"quarantine reasons: {s['quarantine_reasons']}")
    return "\n".join(lines)


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else (LOG_PATH or "logs/runs.jsonl")
    records = read_log(target)
    print(format_summary(summarize_log(records)) if records else f"no runs logged in {target}")
