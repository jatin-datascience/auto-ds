// UploadForm.jsx — pick a CSV, preview it, choose the target column, start a run.
import { useState } from "react";
import { previewCsv, startRun } from "../api";

// Props:
//   onRunStarted(runId) — called by us when the backend accepted the run
//   disabled            — true while a run is in progress (no double submits)
export default function UploadForm({ onRunStarted, disabled }) {
  const [file, setFile] = useState(null);         // the File object the user chose
  const [preview, setPreview] = useState(null);   // {filename, rows, columns, sample}
  const [target, setTarget] = useState("");       // chosen target column name
  const [loading, setLoading] = useState(false);  // true while waiting for the backend
  const [error, setError] = useState("");         // message to show in red

  // Step A: the user chose a file -> ask the backend for a preview
  async function handleFileChange(event) {
    const chosen = event.target.files[0];         // <input type="file"> gives a list
    setFile(chosen);
    setPreview(null);                             // forget the old file's data
    setTarget("");
    setError("");
    if (!chosen) return;                          // user cancelled the dialog

    setLoading(true);
    try {
      const data = await previewCsv(chosen);      // POST /preview
      setPreview(data);
      // Small convenience: pre-select the LAST column (often the label in CSVs)
      setTarget(data.columns[data.columns.length - 1]);
    } catch (err) {
      setError(err.message);                      // e.g. "Could not read CSV: ..."
    } finally {
      setLoading(false);                          // runs on success AND on error
    }
  }

  // Step B: the user pressed "Start analysis" -> create the run
  async function handleSubmit(event) {
    event.preventDefault();                       // stop the browser reloading the page
    if (!file || !target) return;

    setLoading(true);
    setError("");
    try {
      const data = await startRun(file, target);  // POST /runs -> {run_id, status}
      onRunStarted(data.run_id);                  // tell the parent (App) about it
    } catch (err) {
      setError(err.message);                      // e.g. "Target column 'x' not found"
    } finally {
      setLoading(false);
    }
  }

  return (
    <form onSubmit={handleSubmit}>
      {/* accept=".csv" only filters the file dialog; the backend still validates */}
      <input type="file" accept=".csv" onChange={handleFileChange} disabled={disabled || loading} />

      {loading && <p className="muted">Talking to the backend...</p>}
      {error && <p className="error">{error}</p>}

      {/* Everything below only appears once we have a preview */}
      {preview && (
        <>
          <p>
            <strong>{preview.filename}</strong>: {preview.rows} rows,{" "}
            {preview.columns.length} columns
          </p>

          <PreviewTable columns={preview.columns} rows={preview.sample} />

          <label className="field">
            Target column (what should the model predict?)
            <select value={target} onChange={(e) => setTarget(e.target.value)} disabled={disabled}>
              {/* One <option> per column. key helps React track list items. */}
              {preview.columns.map((col) => (
                <option key={col} value={col}>
                  {col}
                </option>
              ))}
            </select>
          </label>

          <button type="submit" disabled={disabled || loading || !target}>
            Start analysis
          </button>
        </>
      )}
    </form>
  );
}

// Shows the first 5 rows so the user can check they uploaded the right file
function PreviewTable({ columns, rows }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            {columns.map((col) => (
              <th key={col}>{col}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {columns.map((col) => (
                // null (missing value in pandas) -> show a dash
                <td key={col}>{row[col] === null ? "—" : String(row[col])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
