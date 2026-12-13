"""Runs the LangGraph pipeline for one run and reports progress into the run store."""
import traceback
from app import runs
from app.graph.build import graph

# which agent comes after which (the Critic is decided by its verdict)
NEXT_AGENT = {
    "planner": "cleaner",
    "cleaner": "eda",
    "eda": "feature_engineer",
    "feature_engineer": "modeler",
    "modeler": "critic",
    "reporter": None,                    # last agent
}


def run_pipeline(run_id: str, csv_path: str, target: str) -> None:
    """Executed in the background after POST /runs has already answered."""
    runs.update_run(run_id, status="running", current_agent="planner")

    start = {"run_id": run_id, "csv_path": csv_path, "target": target, "retry_count": 0, "logs": []}
    final = {}                           # we collect every agent's output here

    try:
        for update in graph.stream(start, stream_mode="updates"):   # one update per finished agent
            for agent, output in update.items():
                final.update(output)

                if agent == "critic":    # the only branching point
                    next_agent = "modeler" if output.get("critic_verdict") == "retry" else "reporter"
                else:
                    next_agent = NEXT_AGENT.get(agent)

                runs.record_progress(run_id, agent, output.get("logs", []), next_agent)

        result = {                       # small summary for the UI
            "task_type": final.get("task_type"),
            "best_model": final.get("best_model"),
            "model_results": final.get("model_results"),
            "critique": final.get("critique"),
        }
        runs.update_run(run_id, status="completed", current_agent=None,
                        report=final.get("report"), result=result)

    except Exception as e:               # ANY failure -> mark the run failed instead of losing it
        traceback.print_exc()            # full error in the server terminal for debugging
        runs.update_run(run_id, status="failed", error=f"{type(e).__name__}: {e}")
