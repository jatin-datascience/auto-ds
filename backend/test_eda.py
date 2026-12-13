from app.graph.agents.eda import eda

state = {
    "run_id": "test",
    "clean_path": "data/runs/test/clean.csv",      # output of the Cleaner (Step 3)
    "target": "Survived",
    "task_type": "classification",
}
result = eda(state)
print(result["eda_insights"])
print(result["logs"])