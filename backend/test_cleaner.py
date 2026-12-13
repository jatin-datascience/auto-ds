import pandas as pd
from app.graph.agents.cleaner import cleaner

state = {
    "run_id": "test",                               # files go to data/runs/test/
    "csv_path": "../sample_data/titanic.csv",
    "target": "Survived",
    "task_type": "classification",                  # normally set by the Planner
}
result = cleaner(state)

print(result["cleaning_notes"])                     # what was done and why
print(result["logs"])

df = pd.read_csv(result["clean_path"])              # open the saved file
print("Missing values left:", df.isna().sum().sum())  # expect 0
print("Columns:", df.columns.tolist())