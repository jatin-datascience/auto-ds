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
| GET | `/runs/{run_id}` | Status, current agent, completed agents, logs, result, report, error |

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
- Tabular CSV only, classification and regression only. The file is uploaded twice (preview and run).
