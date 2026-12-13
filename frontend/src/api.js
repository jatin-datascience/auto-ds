// api.js — every call to the FastAPI backend lives in this one file.
// Components never write fetch() themselves; they import these functions.

// Where the backend runs. import.meta.env reads variables that start with VITE_
// (from a .env file or Docker). If none is set, use the local dev server.
export const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

// Shared helper: check the response and turn the JSON body into a JS object.
// FastAPI sends errors as {"detail": "..."} — we show that message to the user.
async function handleResponse(response) {
  const data = await response.json().catch(() => ({})); // body might not be JSON
  if (!response.ok) {
    // fetch does NOT throw on 4xx/5xx, so we throw ourselves.
    // detail is a string for our HTTPException(400/404), a list for 422 errors.
    const detail =
      typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
    const error = new Error(detail || `Backend answered ${response.status}`);
    error.status = response.status; // keep the HTTP code (e.g. 404) for the caller
    throw error;
  }
  return data;
}

// GET /health -> {"status": "ok"}
export async function getHealth() {
  const response = await fetch(`${API_URL}/health`); // send the HTTP request
  return handleResponse(response);
}

// POST /preview (multipart: file) -> {filename, rows, columns, sample}
export async function previewCsv(file) {
  const form = new FormData();   // FormData = a multipart form, like an HTML <form>
  form.append("file", file);     // field name "file" must match file: UploadFile in FastAPI
  // No Content-Type header: the browser sets "multipart/form-data; boundary=..." itself
  const response = await fetch(`${API_URL}/preview`, { method: "POST", body: form });
  return handleResponse(response);
}

// POST /runs (multipart: file + target) -> {run_id, status: "queued"}
export async function startRun(file, target) {
  const form = new FormData();
  form.append("file", file);     // matches file: UploadFile = File(...)
  form.append("target", target); // matches target: str = Form(...)
  const response = await fetch(`${API_URL}/runs`, { method: "POST", body: form });
  return handleResponse(response);
}

// GET /runs/{run_id} -> {status, current_agent, completed_agents, logs, result, report, error, ...}
export async function getRun(runId) {
  const response = await fetch(`${API_URL}/runs/${runId}`);
  return handleResponse(response);
}

// ---------------------------------------------------------------- Data Prep

// GET /prep/operations -> {operations: [...], filter_operators: [...]} (for the dropdowns)
export async function getPrepOperations() {
  const response = await fetch(`${API_URL}/prep/operations`);
  return handleResponse(response);
}

// POST /prep/inspect with a NEW file -> {upload_id, sheets, rows, columns (profile), sample, ...}
export async function inspectPrepFile(file, sheet) {
  const form = new FormData();
  form.append("file", file);
  if (sheet) form.append("sheet", sheet);
  const response = await fetch(`${API_URL}/prep/inspect`, { method: "POST", body: form });
  return handleResponse(response);
}

// POST /prep/inspect for an ALREADY uploaded file (e.g. to switch Excel sheet - no re-upload)
export async function inspectPrepUpload(uploadId, sheet) {
  const form = new FormData();
  form.append("upload_id", uploadId);
  if (sheet) form.append("sheet", sheet);
  const response = await fetch(`${API_URL}/prep/inspect`, { method: "POST", body: form });
  return handleResponse(response);
}

// POST /prep/runs (JSON body, not a form) -> {run_id, status: "queued"}
export async function startPrepRun(body) {
  const response = await fetch(`${API_URL}/prep/runs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" }, // JSON this time, so we DO set the header
    body: JSON.stringify(body),                      // JS object -> JSON text
  });
  return handleResponse(response);
}

// A plain link: the browser downloads the file itself (no fetch needed)
export function prepDownloadUrl(runId, format) {
  return `${API_URL}/prep/runs/${runId}/download?format=${format}`;
}
