# AutoDS: an AI data scientist built from agents

Upload a CSV, pick the column you want to predict, and seven **LangGraph agents** clean the data, explore it, engineer features, train and compare models, critique the result (retrying if needed), and write a Markdown report. You watch each agent work live in a React UI.

```
CSV + target ─► Planner ─► Cleaner ─► EDA ─► Feature Engineer ─► Modeler ─► Critic ─┬─► Report Writer ─► report.md
                                                                     ▲              │
                                                                     └── retry ─────┘ (max 1)
```

**Stack:** LangGraph · LangChain · Gemini (any OpenAI-compatible LLM) · pandas · scikit-learn · FastAPI · React (Vite) · Docker Compose

---

## Key idea: Python computes, the LLM decides and explains

LLMs are good at judgement and writing, and bad at arithmetic. So in AutoDS:

| Python (pandas / scikit-learn) does | The LLM does |
|---|---|
| Profiling, missing-value imputation, encoding, scaling | Confirms the task type (classification / regression) |
| Train/test split, training, metrics, feature importance | Chooses which suspicious columns to drop |
| Every number in the report | Decides whether to **accept** the model or **retry** with tuning |
| | Writes the plan, insights, executive summary and recommendations |

Every LLM decision has guardrails: JSON output is parsed and validated, choices are limited to a list Python built, a rule-based fallback is used if the reply is unusable, and the retry loop has a hard cap.

## The agents

| Agent | Job | Uses LLM for |
|---|---|---|
| **Planner** | Profiles the data, detects the task type | Task type + 5-step plan |
| **Cleaner** | Fills missing values (median/mode), drops ID / free-text / mostly-empty columns | Picking which candidate columns to drop |
| **EDA** | Target distribution, correlations, category breakdowns | Turning facts into plain-English insights |
| **Feature Engineer** | Top-10 category grouping, one-hot encoding, stratified 80/20 split, scaling fit on train only | Explaining the steps |
| **Modeler** | Dummy baseline vs Logistic/Linear Regression vs Random Forest; tuned (GridSearchCV + class weights) on retry | Nothing (pure scikit-learn) |
| **Critic** | Compares the best score to a quality bar (F1 ≥ 0.70 / R² ≥ 0.50) | Accept or retry, with reasons |
| **Report Writer** | Builds the Markdown report and tables | Executive summary and recommendations |

---

## Data Prep mode: "just tell it what you need"

A second tab turns **any messy table** into exactly the columns you want. Upload a CSV, TSV, Excel (any sheet) or JSON file, then either **write a sentence**, for example *"mujhe sirf naam aur phone numbers chahiye"*, or **tick columns and operations** in the UI. The agents find the right columns even when the headers are gibberish (e.g. a Google Maps scrape with columns like `xxVWCe` and `UsdlK`), rename them, fix the values, and give you a clean CSV + Excel file.

```
file ─► Loader ─► Profiler ─► Request Reader ─┬─(simple / manual)────────────► Plan Checker ─► Column Fixer ─► Row Filter ─► Exporter
                                               └─(has conditions)─► LLM Planner ─┘            (pure pandas)   (pure pandas)   CSV + Excel
                                                                     (Gemini, cached)
```

| Agent | Job | LLM? |
|---|---|---|
| **Loader** | Reads CSV/TSV/Excel/JSON, guesses encoding and delimiter, skips junk lines above the real header, unifies "NA / - / null" | No |
| **Profiler** | Detects each column's real type **from its values**: phone, email, URL, maps link, date, number, currency, rating, yes/no, category, address, name, junk icons, duplicates | No |
| **Request Reader** | Understands simple requests with English + Hinglish keyword rules ("numbers" → the phone column, "naam" → the name column) | No |
| **LLM Planner** | Only for requests with conditions ("jinki rating 4 se upar ho", "sort by amount"). Picks from the real columns and the operations list | Yes, cached |
| **Plan Checker** | Removes anything that doesn't exist, fixes parameter types, adds the usual cleaning for each column type | No |
| **Column Fixer** | Runs the operations: 31 of them (phones → `+91XXXXXXXXXX`, emails, URLs, dates, `₹1,200` / `2.5 lakh` → numbers, text cleanup, find & replace, regex, split, Yes/No, fill missing...) | No |
| **Row Filter** | 14 filter operators, drop rows missing what you asked for, empty rows, duplicates, sort | No |
| **Exporter** | Selects and renames columns, writes CSV + Excel and a change report | No |

**Keeping Gemini usage (and cost) low:**
1. **Manual selection and simple requests never call the LLM** (0 tokens).
2. **Only metadata is sent**: column names, detected types and 2 short samples, never the rows. A 10-row file and a million-row file cost the same (~800 tokens).
3. **Disk cache**: every answer is stored under `data/llm_cache/` keyed by a SHA-256 of model + prompt. The same request on the same kind of file costs 0 tokens the next time (this also applies to the ML pipeline). Disable with `LLM_CACHE=off`.
4. **Fallback**: if Gemini is unavailable, the keyword rules are used instead of failing.

Try it with `sample_data/messy_customers.csv` (junk line on top, mixed phone/date/amount formats, gibberish headers) or the 2-sheet `messy_customers.xlsx`. Backend test: `cd backend && python test_prep.py`.

---

## Quick start (Docker, recommended)

Requires [Docker Desktop](https://www.docker.com/products/docker-desktop/) and a free [Gemini API key](https://aistudio.google.com/apikey).

```bash
git clone https://github.com/jatin-datascience/auto-ds.git
cd auto-ds
cp backend/.env.example backend/.env      # then paste your key into backend/.env
docker compose up --build
```

Open **http://localhost:3000**, upload `sample_data/titanic.csv`, choose **Survived**, and click **Start analysis**.
API docs: **http://localhost:8000/docs**. Stop with `Ctrl+C` or `docker compose down`.

## Run locally without Docker

**Backend** (Python 3.13):
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate                    # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                      # add your key
uvicorn app.main:app --reload --port 8000
```

**Frontend** (Node 20.19+ or 22.12+), in a second terminal:
```bash
cd frontend
npm install
npm run dev                               # http://localhost:5173
```

**Command line only** (no API, no UI):
```bash
cd backend
python run_cli.py                                   # Titanic, target Survived
python run_cli.py ../sample_data/titanic.csv Fare   # regression example
```

---

## How it works

```
Browser (React)                     FastAPI                              LangGraph
 UploadForm ── POST /preview ──►  columns + 5 sample rows
            ── POST /runs ─────►  save CSV, 202 {run_id} ──BackgroundTask──► run_pipeline()
 RunProgress ─ GET /runs/{id} ─►  status, current agent,  ◄── record_progress() after each agent
   (every 1.5 s)                   logs, report             (graph.stream, mode="updates")
 ReportView  ◄─ completed ──────  report + metrics
```

- **Async job pattern:** a run takes 10–60 s, so `POST /runs` returns `202 Accepted` with a `run_id` at once, and the UI polls for progress.
- **Shared state:** agents communicate through one typed LangGraph state; `logs` uses an `operator.add` reducer so every agent appends.
- **Critic loop:** a conditional edge sends the run back to the Modeler (tuned) or on to the Report Writer.
- **Artifacts** per run in `backend/data/runs/<run_id>/`: `input.csv`, `clean.csv`, `eda_facts.txt`, `features.joblib`, `best_model.joblib`, `report.md`.

### API

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Liveness check (used by the Docker healthcheck) |
| POST | `/preview` | Multipart `file` → rows, columns, sample |
| POST | `/runs` | Multipart `file` + `target` → `202 {run_id, status}` |
| GET | `/runs` | All runs, newest first |
| GET | `/runs/{run_id}` | Status, current agent, completed agents, logs, result, report, error (ML and Data Prep runs) |
| GET | `/prep/operations` | All Data Prep operations and filter operators (for the UI) |
| POST | `/prep/inspect` | Multipart `file` (or `upload_id` + `sheet`) → sheets, column types, suggested names/operations, sample |
| POST | `/prep/runs` | JSON `{upload_id, sheet, mode: auto\|manual, message, selections, auto_clean}` → `202 {run_id}` |
| GET | `/prep/runs/{run_id}/download?format=csv\|xlsx` | The cleaned file |

### Example result (Titanic, target `Survived`)

| Model | Accuracy | F1 (weighted) |
|---|---|---|
| Baseline (most frequent) | 0.615 | 0.468 |
| Logistic Regression | 0.805 | 0.802 |
| **Random Forest** | **0.827** | **0.825** |

Critic: *accept*. The best F1 clears the 0.70 bar and beats the baseline by a wide margin.

---

## Project structure

```
autods/
├── docker-compose.yml           # backend + frontend + data volume
├── sample_data/titanic.csv
├── backend/
│   ├── Dockerfile               # python:3.13-slim, non-root user, healthcheck
│   ├── requirements.txt         # pinned versions
│   ├── .env.example
│   ├── run_cli.py               # run the pipeline from the terminal
│   └── app/
│       ├── main.py              # FastAPI endpoints
│       ├── runs.py              # thread-safe in-memory run store
│       ├── worker.py            # runs the graph, records progress
│       ├── prep/                # Data Prep: loader, profiler, operations, intent (rules + LLM), agents, graph, api
│       └── graph/
│           ├── state.py         # AutoDSState (shared state)
│           ├── llm.py           # LLM client, ask_llm / ask_json with fallback
│           ├── build.py         # the StateGraph wiring
│           └── agents/          # planner, cleaner, eda, features, modeler, critic, reporter
└── frontend/
    ├── Dockerfile               # multi-stage: Node build → Nginx
    └── src/
        ├── api.js
        ├── App.jsx
        └── components/          # UploadForm, RunProgress, ReportView
```

## Limitations and roadmap (v2)

This is an MVP. It deliberately keeps infrastructure simple:

- **Runs are stored in memory**, so they are lost when the API restarts. → Postgres for run state, MinIO (S3-compatible) for files.
- **Pipelines run in an API background thread.** → Celery + Redis workers that scale separately from the API.
- **Polling** for progress. → Server-Sent Events.
- **No authentication or upload limits.** → JWT auth, file-size limits, rate limiting, PII detection before data reaches the LLM.
- **Single machine.** → Kubernetes deployment.
- ML mode: tabular CSV only, classification and regression only. The file is uploaded twice (preview and run).
- Data Prep: one file at a time, 50 MB limit, Indian phone defaults (`country_code` is configurable). → v2: multi-file upload queue with Redis.
