import json
import pandas as pd
from fastapi import FastAPI, UploadFile, File, HTTPException   # core FastAPI pieces
from fastapi.middleware.cors import CORSMiddleware             # lets the React site call us
from pydantic import BaseModel                                 # defines JSON shapes

app = FastAPI(title="AutoDS API", version="0.1.0")   # the app; title/version appear in /docs

# CORS: browsers block a website from calling a different address unless the API allows it.
# React (Vite) will run on http://localhost:5173 and the API on http://localhost:8000.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],         # only our frontend may call the API
    allow_methods=["*"],                             # GET, POST, ...
    allow_headers=["*"],
)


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
