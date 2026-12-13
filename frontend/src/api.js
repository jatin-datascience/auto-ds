// api.js — every call to the FastAPI backend lives in this one file.
// Components never write fetch() themselves; they import these functions.

// Where the backend runs. import.meta.env reads variables that start with VITE_
// (from a .env file or Docker). If none is set, use the local dev server.
export const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

// GET /health -> {"status": "ok"}
export async function getHealth() {
  const response = await fetch(`${API_URL}/health`); // send the HTTP request
  if (!response.ok) {
    // fetch does NOT throw on 4xx/5xx, so we check the status ourselves
    throw new Error(`Backend answered ${response.status}`);
  }
  return response.json(); // turn the JSON body into a JS object
}
