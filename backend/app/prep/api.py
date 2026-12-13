"""Data Prep endpoints. Mounted in main.py with app.include_router(router)."""
import json
import re
import shutil
import uuid
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app import runs
from app.graph.utils import DATA_DIR
from app.prep.loader import SUPPORTED_FORMATS, list_sheets, load_table
from app.prep.operations import catalogue
from app.prep.profiler import profile_table
from app.prep.worker import run_prep

router = APIRouter(prefix="/prep", tags=["Data Prep"])  # every path below starts with /prep

UPLOAD_DIR = Path("data/uploads")
MAX_UPLOAD_MB = 50
ID_PATTERN = re.compile(r"^[0-9a-f]{12}$")               # our ids are 12 hex chars - nothing else allowed


# ---------------------------------------------------------------- helpers
def _upload_file(upload_id: str) -> tuple[Path, str]:
    """Find a saved upload. The strict id check blocks path tricks like '../../etc'."""
    if not ID_PATTERN.match(upload_id):
        raise HTTPException(400, "Invalid upload_id")
    folder = UPLOAD_DIR / upload_id
    meta = folder / "meta.json"
    if not meta.exists():
        raise HTTPException(404, "Upload not found - please upload the file again")
    info = json.loads(meta.read_text(encoding="utf-8"))
    return folder / info["stored_as"], info["filename"]


def _save_upload(file: UploadFile) -> str:
    ext = Path(file.filename or "").suffix.lower()
    if ext not in SUPPORTED_FORMATS:
        raise HTTPException(400, f"Unsupported file type '{ext}'. Use one of: {', '.join(sorted(SUPPORTED_FORMATS))}")
    upload_id = uuid.uuid4().hex[:12]
    folder = UPLOAD_DIR / upload_id
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"input{ext}"                       # never use the user's filename as a path
    size, limit = 0, MAX_UPLOAD_MB * 1024 * 1024
    with open(target, "wb") as out:
        while chunk := file.file.read(1024 * 1024):         # copy 1 MB at a time, stop if too big
            size += len(chunk)
            if size > limit:
                out.close()
                shutil.rmtree(folder)
                raise HTTPException(413, f"File is larger than {MAX_UPLOAD_MB} MB")
            out.write(chunk)
    (folder / "meta.json").write_text(json.dumps({"filename": file.filename, "stored_as": target.name}),
                                      encoding="utf-8")
    return upload_id


# ---------------------------------------------------------------- models
class OperationSpec(BaseModel):
    op: str
    params: dict = {}


class ColumnSelection(BaseModel):
    name: str
    rename_to: Optional[str] = None
    operations: list[OperationSpec] = []


class RowFilter(BaseModel):
    column: str
    operator: str
    value: str = ""


class Selections(BaseModel):
    columns: list[ColumnSelection] = []
    row_filters: list[RowFilter] = []
    remove_duplicates: bool = True
    drop_empty_rows: bool = True
    sort_by: Optional[str] = None
    sort_descending: bool = False


class PrepRunRequest(BaseModel):
    upload_id: str
    sheet: Optional[str] = None
    mode: Literal["auto", "manual"]                        # auto = message, manual = ticked in the UI
    message: str = Field("", max_length=1000)
    selections: Optional[Selections] = None
    auto_clean: bool = True


# ---------------------------------------------------------------- endpoints
@router.get("/operations")
def operations():
    """All operations + filter operators, for the UI dropdowns."""
    return catalogue()


@router.post("/inspect")
def inspect(file: Optional[UploadFile] = File(None), upload_id: Optional[str] = Form(None),
            sheet: Optional[str] = Form(None)):
    """Upload a file (or re-use an upload_id to switch sheet) -> column profile + sample rows. No LLM."""
    if file is not None:
        upload_id = _save_upload(file)
    elif not upload_id:
        raise HTTPException(400, "Send a file or an upload_id")
    path, filename = _upload_file(upload_id)

    try:
        sheets = list_sheets(path)
        if sheets and sheet not in sheets:
            sheet = sheets[0]                              # default: first sheet
        df, info = load_table(path, sheet)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, f"Could not read the file: {e}")

    head = df.head(5)
    return {
        "upload_id": upload_id,
        "filename": filename,
        "sheets": sheets,
        "sheet": sheet,
        "rows": len(df),
        "load_info": info,
        "columns": profile_table(df),
        "sample": head.astype(object).where(head.notna(), None).to_dict(orient="records"),
    }


@router.post("/runs", status_code=202)
def create_prep_run(req: PrepRunRequest, background_tasks: BackgroundTasks):
    path, filename = _upload_file(req.upload_id)
    if req.mode == "auto" and not req.message.strip():
        raise HTTPException(400, "Write what you need, e.g. 'mujhe sirf naam aur phone numbers chahiye'")
    if req.mode == "manual" and not (req.selections and req.selections.columns):
        raise HTTPException(400, "Tick at least one column")

    run_id = uuid.uuid4().hex[:12]
    label = req.message.strip()[:80] if req.mode == "auto" else "manual selection"
    runs.create_run(run_id, filename, label, kind="prep")
    background_tasks.add_task(run_prep, run_id, {
        "file_path": str(path), "sheet": req.sheet, "mode": req.mode, "message": req.message,
        "selections": req.selections.model_dump() if req.selections else None, "auto_clean": req.auto_clean,
    })
    return {"run_id": run_id, "status": "queued"}


@router.get("/runs/{run_id}/download")
def download(run_id: str, format: Literal["csv", "xlsx"] = "csv"):
    run = runs.get_run(run_id) if ID_PATTERN.match(run_id) else None
    if not run or run.get("kind") != "prep":
        raise HTTPException(404, "Run not found")
    if run["status"] != "completed":
        raise HTTPException(409, "Run is not finished yet")
    path = DATA_DIR / run_id / f"output.{format}"
    if not path.exists():
        raise HTTPException(404, "This file is not available (too many rows for Excel? use CSV)")
    stem = Path(run["filename"]).stem
    return FileResponse(path, filename=f"{stem}-clean.{format}")   # browser downloads it as a file
