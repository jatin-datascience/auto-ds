"""In-memory store for pipeline runs (MVP).

Every run is one dict inside RUNS, keyed by run_id.
The background worker WRITES to it while API requests READ from it at the same time,
so every access goes through a Lock. (AutoDS v2 would replace this with a database.)
"""
import copy
import threading
from datetime import datetime, timezone

_RUNS: dict[str, dict] = {}          # run_id -> run record
_LOCK = threading.Lock()             # only one thread may touch _RUNS at a time


def create_run(run_id: str, filename: str, target: str, kind: str = "ml") -> None:
    """Register a new run before the pipeline starts. kind = "ml" (AutoDS) or "prep" (Data Prep)."""
    with _LOCK:
        _RUNS[run_id] = {
            "run_id": run_id,
            "kind": kind,
            "status": "queued",                  # queued -> running -> completed / failed
            "filename": filename,
            "target": target,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "current_agent": None,               # agent working right now
            "completed_agents": [],              # agents finished so far, in order
            "logs": [],                          # every agent's log lines
            "result": None,                      # short summary when completed
            "report": None,                      # Markdown report when completed
            "error": None,                       # error message when failed
        }


def update_run(run_id: str, **changes) -> None:
    """Change any fields, e.g. update_run(id, status="running")."""
    with _LOCK:
        _RUNS[run_id].update(changes)


def record_progress(run_id: str, agent: str, logs: list[str], next_agent: str | None) -> None:
    """Called after each agent finishes."""
    with _LOCK:
        run = _RUNS[run_id]
        run["completed_agents"].append(agent)
        run["logs"].extend(logs)
        run["current_agent"] = next_agent


def get_run(run_id: str) -> dict | None:
    """Return a COPY of the run (safe to read while the worker keeps writing)."""
    with _LOCK:
        run = _RUNS.get(run_id)
        return copy.deepcopy(run) if run else None


def list_runs() -> list[dict]:
    """Short summary of all runs, newest first."""
    with _LOCK:
        summaries = [
            {key: run[key] for key in ("run_id", "kind", "status", "filename", "target", "created_at")}
            for run in _RUNS.values()
        ]
    return sorted(summaries, key=lambda r: r["created_at"], reverse=True)
