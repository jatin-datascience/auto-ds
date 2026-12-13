"""End-to-end API test: start the server first (uvicorn app.main:app --port 8000), then run this.

It behaves like the React frontend will: upload -> get run_id -> poll every second.
"""
import time
import httpx                                          # HTTP client (installed with langchain-openai)

API = "http://localhost:8000"

# 1) start a run (multipart upload: a file + a text field)
with open("../sample_data/titanic.csv", "rb") as f:
    response = httpx.post(
        f"{API}/runs",
        files={"file": ("titanic.csv", f, "text/csv")},
        data={"target": "Survived"},
    )
print("POST /runs ->", response.status_code, response.json())
run_id = response.json()["run_id"]

# 2) poll until finished, printing only NEW log lines and agent changes
seen_logs, last_agent = 0, None
while True:
    run = httpx.get(f"{API}/runs/{run_id}").json()
    for line in run["logs"][seen_logs:]:
        print("   log:", line)
    seen_logs = len(run["logs"])
    if run["current_agent"] != last_agent and run["current_agent"]:
        print(f"   >> now working: {run['current_agent']}")
        last_agent = run["current_agent"]
    if run["status"] in ("completed", "failed"):
        break
    time.sleep(1)                                     # poll once per second

# 3) final result
print("\nStatus:", run["status"], run["error"] or "")
if run["result"]:
    print("Best model:", run["result"]["best_model"])
    print("Agents in order:", " -> ".join(run["completed_agents"]))
    print("\nReport preview:\n", run["report"][:400])

# 4) error cases
bad = httpx.post(f"{API}/runs", files={"file": ("titanic.csv", open("../sample_data/titanic.csv", "rb"), "text/csv")},
                 data={"target": "Bogus"})
print("\nBad target ->", bad.status_code, bad.json()["detail"][:60], "...")
print("Unknown run ->", httpx.get(f"{API}/runs/nope").status_code)
print("All runs ->", len(httpx.get(f"{API}/runs").json()), "run(s)")
