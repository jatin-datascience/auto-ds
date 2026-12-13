"""Runs the Data Prep graph in the background and reports progress (same pattern as app/worker.py)."""
import traceback
from app import runs
from app.prep.graph import prep_graph

NEXT_AGENT = {
    "loader": "profiler",
    "profiler": "request_reader",
    "llm_planner": "plan_checker",
    "plan_checker": "column_fixer",
    "column_fixer": "row_filter",
    "row_filter": "exporter",
    "exporter": None,
}


def run_prep(run_id: str, start: dict) -> None:
    runs.update_run(run_id, status="running", current_agent="loader")
    final = {}
    try:
        for update in prep_graph.stream({**start, "run_id": run_id, "logs": []}, stream_mode="updates"):
            for agent, output in update.items():
                final.update(output)
                if agent == "request_reader":              # the only branching point
                    next_agent = "llm_planner" if output.get("needs_llm") else "plan_checker"
                else:
                    next_agent = NEXT_AGENT.get(agent)
                runs.record_progress(run_id, agent, output.get("logs", []), next_agent)

        runs.update_run(run_id, status="completed", current_agent=None,
                        result=final.get("result"), report=final.get("report"))
    except Exception as e:
        traceback.print_exc()
        runs.update_run(run_id, status="failed", error=f"{type(e).__name__}: {e}")
