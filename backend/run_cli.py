"""Run the full AutoDS pipeline from the terminal (no API, no UI).

Usage (from backend/):
    python run_cli.py                                    # Titanic, target Survived
    python run_cli.py ../sample_data/titanic.csv Fare    # any CSV + target column
"""
import sys
import time
from app.graph.build import graph

csv_path = sys.argv[1] if len(sys.argv) > 1 else "../sample_data/titanic.csv"
target = sys.argv[2] if len(sys.argv) > 2 else "Survived"

start = {
    "run_id": "cli",                 # outputs go to data/runs/cli/
    "csv_path": csv_path,
    "target": target,
    "retry_count": 0,
    "logs": [],
}

t0 = time.time()
path = []                            # which nodes ran, in order
for update in graph.stream(start, stream_mode="updates"):   # one update per finished node
    for node, output in update.items():
        path.append(node)
        for line in output.get("logs", []):
            print(f"[{time.time() - t0:5.1f}s] {line}")     # live progress, like the UI will show

print("\nPath:", " -> ".join(path))
print("Report saved to: data/runs/cli/report.md")
