import json
from app.graph.agents.modeler import modeler

state = {
    "run_id": "test",
    "features_path": "data/runs/test/features.joblib",   # output of Step 5
    "task_type": "classification",
    "retry_count": 0,                                    # first attempt: normal models
}
result = modeler(state)
print(result["logs"])
print(json.dumps(result["model_results"], indent=2))     # pretty-print the dict

print("\n--- tuned retry ---")
state["retry_count"] = 1                                 # pretend the Critic asked for a retry
result = modeler(state)
print(result["logs"])
print("Best params:", result["model_results"]["best_params"])