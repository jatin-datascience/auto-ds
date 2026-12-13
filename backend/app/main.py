import json
import os                                                      # read settings from environment variables
import shutil                                                  # copy uploaded file to disk, delete folders
import uuid                                                    # unique run ids
from typing import Literal, Optional
import pandas as pd
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware             # lets the React site call us
from pydantic import BaseModel                                 # defines JSON shapes
from app import runs                                           # in-memory run store
from app.graph.utils import DATA_DIR                           # data/runs
from app.worker import run_pipeline                            # runs the LangGraph pipeline
from app.prep.api import router as prep_router                 # Data Prep endpoints (/prep/...)

app = FastAPI(title="AutoDS API", version="0.1.0")   # the app; title/version appear in /docs

# CORS: browsers block a website from calling a different address unless the API allows it.
# React (Vite) will run on http://localhost:5173 and the API on http://localhost:8000.
# In Docker/production the frontend address can differ, so it comes from an env variable:
#   CORS_ORIGINS="http://localhost:5173,http://localhost:3000"   (comma-separated)
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in CORS_ORIGINS], # only our frontend(s) may call the API
    allow_methods=["*"],                             # GET, POST, ...
    allow_headers=["*"],
)

app.include_router(prep_router)                    # adds /prep/inspect, /prep/runs, ...


# ---------------------------------------------------------------- health check
class HealthResponse(BaseModel):                     # the shape of the JSON we return
    status: str
    version: str


@app.get("/health", response_model=HealthResponse)   # GET request to /health
def health():
    """Is the server alive? Used by Docker and monitoring later."""
    return {"status": "ok", "version": app.version}  # dict -> FastAPI converts it to JSON


# ---------------------------------------------------------------- practice endpoint
@app.get("/hello/{name}")                            # {name} = PATH parameter (part of the URL)
def hello(name: str, excited: bool = False):         # excited = QUERY parameter (?excited=true)
    """Practice only. Try /hello/Puneet and /hello/Puneet?excited=true"""
    message = f"Hello {name}"
    if excited:
        message += "!!!"
    return {"message": message}


# ---------------------------------------------------------------- CSV preview
class PreviewResponse(BaseModel):
    filename: str
    rows: int
    columns: list[str]                               # React will show these in a dropdown
    sample: list[dict]                               # first 5 rows, as a list of {column: value}


@app.post("/preview", response_model=PreviewResponse)  # POST = client SENDS data (a file)
def preview(file: UploadFile = File(...)):           # File(...) = a file is REQUIRED
    """Upload a CSV, get its columns and first rows back."""
    if not file.filename.lower().endswith(".csv"):   # basic check on the file type
        raise HTTPException(status_code=400, detail="Please upload a .csv file")

    try:
        df = pd.read_csv(file.file)                  # file.file = the uploaded bytes, readable like a file
    except Exception as e:                           # broken / empty / not really CSV
        raise HTTPException(status_code=400, detail=f"Could not read CSV: {e}")

    head = df.head(5)
    sample = json.loads(head.to_json(orient="records"))  # to_json turns NaN into null (valid JSON)

    return {
        "filename": file.filename,
        "rows": len(df),
        "columns": df.columns.tolist(),
        "sample": sample,
    }


# ---------------------------------------------------------------- pipeline runs
class RunCreated(BaseModel):
    run_id: str
    status: str


class RunSummary(BaseModel):
    run_id: str
    kind: str = "ml"
    status: str
    filename: str
    target: str
    created_at: str


class RunStatus(BaseModel):
    run_id: str
    kind: str = "ml"                        # "ml" (AutoDS) or "prep" (Data Prep)
    status: Literal["queued", "running", "completed", "failed"]   # only these 4 values allowed
    filename: str
    target: str
    created_at: str
    current_agent: Optional[str] = None      # None when not running
    completed_agents: list[str]
    logs: list[str]
    result: Optional[dict] = None            # filled when completed
    report: Optional[str] = None             # filled when completed
    error: Optional[str] = None              # filled when failed


@app.post("/runs", response_model=RunCreated, status_code=202)   # 202 = "accepted, working on it"
def create_run(
    background_tasks: BackgroundTasks,       # FastAPI gives us this automatically
    file: UploadFile = File(...),            # the CSV (multipart form field "file")
    target: str = Form(...),                 # the target column (multipart form field "target")
):
    """Upload a CSV + target column, start the AutoDS pipeline in the background."""
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Please upload a .csv file")

    run_id = uuid.uuid4().hex[:12]           # e.g. "3f9a1c0b7d2e" - unique per run
    run_dir = DATA_DIR / run_id              # data/runs/<run_id>/ - same folder the agents use
    run_dir.mkdir(parents=True, exist_ok=True)
    csv_path = run_dir / "input.csv"

    with open(csv_path, "wb") as out:        # save the upload to disk ("wb" = write bytes)
        shutil.copyfileobj(file.file, out)   # copies in chunks -> fine for big files

    # validate BEFORE starting: a bad request should fail now, not 30 seconds later
    try:
        columns = pd.read_csv(csv_path, nrows=5).columns.tolist()   # header + 5 rows is enough
    except Exception as e:
        shutil.rmtree(run_dir)               # clean up the folder we just created
        raise HTTPException(status_code=400, detail=f"Could not read CSV: {e}")

    if target not in columns:
        shutil.rmtree(run_dir)
        raise HTTPException(status_code=400,
                            detail=f"Target column '{target}' not found. Available: {columns}")

    # A target where almost every row has a DIFFERENT text value (names, IDs, URLs) can't be predicted:
    # it would become a "classification" with thousands of classes. Say so now, not after a 30 s failure.
    y = pd.read_csv(csv_path, usecols=[target])[target].dropna()
    if not pd.api.types.is_numeric_dtype(y) and y.nunique() > 20 and y.nunique() > 0.5 * len(y):
        shutil.rmtree(run_dir)
        raise HTTPException(status_code=400, detail=(
            f"'{target}' has {y.nunique():,} different text values (looks like a name, ID or link), "
            "so it can't be predicted. Pick a category (e.g. Yes/No, type) or a number (e.g. rating) - "
            "or use the Data Prep tab to just extract columns."))

    runs.create_run(run_id, file.filename, target)                       # status = queued
    background_tasks.add_task(run_pipeline, run_id, str(csv_path), target)  # runs AFTER we respond

    return {"run_id": run_id, "status": "queued"}


@app.get("/runs", response_model=list[RunSummary])
def list_all_runs():
    """All runs, newest first."""
    return runs.list_runs()


@app.get("/runs/{run_id}", response_model=RunStatus)
def get_run_status(run_id: str):
    """Poll this every second to show live progress."""
    run = runs.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    return run
