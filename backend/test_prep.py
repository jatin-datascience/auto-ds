"""End-to-end test for Data Prep. Run from backend/:   python test_prep.py

TestClient calls the API in-process (no uvicorn needed). Background tasks run right after
each response, so a run is already finished when we ask for it.
The 'complex request' test calls Gemini ONCE; running this file again uses the cache (0 tokens).
"""
from pathlib import Path
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)
SAMPLE = Path("../sample_data")


def inspect(path, sheet=None):
    with open(path, "rb") as f:
        r = client.post("/prep/inspect", files={"file": (path.name, f)}, data={"sheet": sheet} if sheet else {})
    assert r.status_code == 200, r.text
    return r.json()


def run(body):
    r = client.post("/prep/runs", json=body)
    assert r.status_code == 202, r.text
    run = client.get(f"/runs/{r.json()['run_id']}").json()
    assert run["status"] == "completed", run.get("error")
    return run


def show(title, run):
    res = run["result"]
    print(f"\n=== {title}")
    for line in run["logs"]:
        print("   ", line)
    print(f"    -> {res['rows_in']} rows in, {res['rows_out']} out | Gemini: {res['llm_used']} | "
          f"columns: {[c['name'] for c in res['columns']]}")
    for row in res["preview"][:3]:
        print("      ", row)


# 1) operations catalogue for the UI
cat = client.get("/prep/operations").json()
print(f"operations: {len(cat['operations'])}, filter operators: {len(cat['filter_operators'])}")

# 2) messy CSV: junk lines on top, gibberish headers
info = inspect(SAMPLE / "messy_customers.csv")
print(f"CSV header row found at line {info['load_info']['header_row'] + 1}, rows={info['rows']}")
print("   types:", {c["name"]: c["type"] for c in info["columns"]})

# 3) Excel with 2 sheets
xinfo = inspect(SAMPLE / "messy_customers.xlsx")
print(f"Excel sheets: {xinfo['sheets']} -> using '{xinfo['sheet']}', rows={xinfo['rows']}")

# 4) simple request -> keyword rules, no Gemini
show("rules: name, phone, email", run({
    "upload_id": info["upload_id"], "mode": "auto",
    "message": "mujhe sirf customers ke naam, phone number aur email chahiye"}))

# 5) manual selection -> no Gemini
show("manual selection", run({
    "upload_id": xinfo["upload_id"], "sheet": "Customers", "mode": "manual",
    "selections": {
        "columns": [
            {"name": "Cust Name", "rename_to": "Customer", "operations": [{"op": "to_title"}]},
            {"name": "Amount Paid", "rename_to": "Amount (Rs)", "operations": [{"op": "to_number"}]},
            {"name": "City", "rename_to": "City", "operations": [{"op": "to_title"}]},
            {"name": "Joined On", "rename_to": "Joined", "operations": [{"op": "parse_date"}]},
        ],
        "row_filters": [{"column": "City", "operator": "equals", "value": "jaipur"}],
        "sort_by": "Amount Paid", "sort_descending": True,
    }}))

# 6) complex request -> Gemini (first time) / cache (next times)
complex_body = {"upload_id": info["upload_id"], "mode": "auto",
                "message": "sirf Jaipur wale customers jinka amount 20000 se upar hai, unka naam phone aur amount do, amount ke hisab se sort karo"}
show("Gemini: conditions", run(complex_body))
show("same request again (cache)", run(complex_body))

# 7) the real scraped file, if it is on this machine
scrape = Path("data/runs/f5090cd83562/input.csv")
if scrape.exists():
    sinfo = inspect(scrape)
    last = run({"upload_id": sinfo["upload_id"], "mode": "auto", "message": "mereko sirf unke numbers chahiye with name"})
    show("scraped schools file", last)
    csv = client.get(f"/prep/runs/{last['run_id']}/download?format=csv")
    xlsx = client.get(f"/prep/runs/{last['run_id']}/download?format=xlsx")
    print(f"    downloads: csv {csv.status_code} ({len(csv.content):,} bytes), xlsx {xlsx.status_code} "
          f"({len(xlsx.content):,} bytes)")

# 8) errors
print("\nerrors:")
print("  .exe upload        ->", client.post("/prep/inspect", files={"file": ("x.exe", b"MZ")}).status_code)
print("  path trick id      ->", client.post("/prep/runs", json={"upload_id": "../../etc", "mode": "auto", "message": "x"}).status_code)
print("  empty message      ->", client.post("/prep/runs", json={"upload_id": info["upload_id"], "mode": "auto", "message": " "}).status_code)
print("  manual, no columns ->", client.post("/prep/runs", json={"upload_id": info["upload_id"], "mode": "manual"}).status_code)
print("  download ML run id ->", client.get("/prep/runs/abcdefabcdef/download").status_code)
