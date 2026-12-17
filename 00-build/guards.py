"""Runtime guards for Cortex, enforced OUTSIDE the model (M5 bounds, M2 state).

- Daily spend ledger: a $ cap across every run of the calendar day.
- Story queue: stories persist to a file, tagged with the run that queued them,
  so a kill switch can roll back what a halted run queued.
- Kill switch: a flag file (or CORTEX_DISABLED=1). New runs don't start; a running
  one halts at its next iteration and its queued stories are removed.
- Per-project state (M2 §4): the last two reports, a task-status snapshot, and a
  project diary that only grows when the PM approves an update.
- Dedupe (M2 §1): the same request within an hour is a duplicate; after an hour it
  only runs again if task statuses changed. CORTEX_FORCE=1 is the PM's "run it anyway".

Nothing here is visible to the model or callable as a tool.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import time
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

BASE = Path(__file__).parent
OUTPUT_DIR = Path(os.environ.get("CORTEX_OUTPUT_DIR", BASE / "run-output"))
STATE_DIR = Path(os.environ.get("CORTEX_STATE_DIR", BASE / "state"))
# The ledger is shared by every run (evals included): real spend is real spend.
LEDGER = Path(os.environ.get("CORTEX_LEDGER", BASE / "run-output" / "spend-ledger.json"))
KILL_FLAG = Path(os.environ.get("CORTEX_KILL_FLAG", BASE / "CORTEX_DISABLED"))
QUEUE = STATE_DIR / "story-queue.json"

DAILY_CAP_USD = float(os.environ.get("CORTEX_DAILY_CAP_USD", "2.00"))
DEDUPE_WINDOW_S = float(os.environ.get("CORTEX_DEDUPE_WINDOW_S", "3600"))
REPORTS_KEPT = 2


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _read(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return default


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    tmp.replace(path)


@contextmanager
def _locked(path: Path):
    """Exclusive lock so parallel runs (e.g. the eval suite) don't clobber a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_suffix(path.suffix + ".lock"), "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


# --- Kill switch ---------------------------------------------------------------
def killed() -> bool:
    return KILL_FLAG.exists() or os.environ.get("CORTEX_DISABLED", "") == "1"


# --- Daily spend ledger (real calendar day) ------------------------------------
def spent_today() -> float:
    return float(_read(LEDGER, {}).get(date.today().isoformat(), 0.0))


def record_spend(cost: float) -> None:
    with _locked(LEDGER):
        data = _read(LEDGER, {})
        key = date.today().isoformat()
        data[key] = round(float(data.get(key, 0.0)) + cost, 6)
        _write(LEDGER, data)


# --- Story queue -----------------------------------------------------------------
def queue_stories(run_id: str, project_id: str, stories: list[str]) -> None:
    with _locked(QUEUE):
        queue = _read(QUEUE, [])
        queue += [{"run_id": run_id, "project_id": project_id, "story": s,
                   "queued_at": _now()} for s in stories]
        _write(QUEUE, queue)


def rollback_run(run_id: str) -> int:
    """Remove every story the given run queued. Returns how many were removed."""
    with _locked(QUEUE):
        queue = _read(QUEUE, [])
        keep = [e for e in queue if e.get("run_id") != run_id]
        _write(QUEUE, keep)
        return len(queue) - len(keep)


# --- Per-project state + dedupe --------------------------------------------------
def request_key(which: str, body: str) -> str:
    return hashlib.sha256(f"{which}\n{body}".encode()).hexdigest()[:16]


def task_statuses(activity: list[dict]) -> dict[str, str]:
    """Snapshot of every task/PR/issue: id -> type (+ severity). Metrics are left out."""
    snap = {}
    for item in activity:
        if item.get("id"):
            snap[item["id"]] = item.get("type", "") + (
                f":{item['severity']}" if item.get("severity") else "")
    return snap


def _project_dir(project_id: str) -> Path:
    safe = "".join(c for c in project_id if c.isalnum() or c in "-_") or "unknown"
    return STATE_DIR / safe


def previous_run(key: str) -> dict | None:
    """Most recent recorded run of this exact request, across all projects."""
    best = None
    for runs_file in STATE_DIR.glob("*/runs.json"):
        for rec in _read(runs_file, []):
            if rec.get("request_key") == key and (best is None or rec["ts"] > best["ts"]):
                best = rec
    return best


def save_run(*, project_id: str, key: str, which: str, outcome: str,
             statuses: dict[str, str], report: str, cost: float) -> None:
    """Keep the last two reports + run records per project, overwrite the status snapshot."""
    pdir = _project_dir(project_id)
    with _locked(pdir / "runs.json"):
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        report_path = pdir / "reports" / f"{stamp}-{which}.md"
        if report.strip():
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(report, encoding="utf-8")
        runs = _read(pdir / "runs.json", [])
        runs.append({"ts": time.time(), "at": _now(), "request_key": key, "which": which,
                     "project_id": project_id, "outcome": outcome, "statuses": statuses,
                     "report": report_path.name if report.strip() else None,
                     "cost": round(cost, 4)})
        runs = runs[-REPORTS_KEPT:]
        _write(pdir / "runs.json", runs)
        kept = {r["report"] for r in runs if r.get("report")}
        for old in (pdir / "reports").glob("*.md") if (pdir / "reports").exists() else []:
            if old.name not in kept:
                old.unlink()
        _write(pdir / "task-statuses.json", {"at": _now(), "statuses": statuses})


def approve_latest(project_id: str) -> str:
    """PM approval (M2 §4): append the latest ACCEPTED report to the project diary.
    A held/escalated draft never enters the history."""
    pdir = _project_dir(project_id)
    runs = [r for r in _read(pdir / "runs.json", []) if r.get("outcome") == "accepted"
            and r.get("report")]
    if not runs:
        return f"No accepted report for {project_id} to approve."
    rec = runs[-1]
    text = (pdir / "reports" / rec["report"]).read_text(encoding="utf-8")
    with _locked(pdir / "diary.md"):
        with open(pdir / "diary.md", "a", encoding="utf-8") as fh:
            fh.write(f"\n\n## Approved {_now()} (run {rec['at']})\n\n{text.strip()}\n")
    return f"Appended the {rec['at']} report to {pdir / 'diary.md'}."
