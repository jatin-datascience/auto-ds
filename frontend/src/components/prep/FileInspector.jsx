// FileInspector.jsx — Card 1: upload any file, pick an Excel sheet, see what each column is.
import { useState } from "react";
import { inspectPrepFile, inspectPrepUpload } from "../../api";
import TypeBadge from "./TypeBadge";

const ACCEPT = ".csv,.tsv,.txt,.xlsx,.xlsm,.xls,.json";

// Props:
//   info        — the latest /prep/inspect answer (null before upload); owned by the parent
//   onInspected — called with a new inspect answer
//   disabled    — true while a run is in progress
export default function FileInspector({ info, onInspected, disabled }) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // Shared wrapper: show "loading", catch errors, hand the answer to the parent
  async function run(request) {
    setLoading(true);
    setError("");
    try {
      onInspected(await request());
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  function handleFile(event) {
    const file = event.target.files[0];
    if (file) run(() => inspectPrepFile(file)); // upload once; the backend gives an upload_id
  }

  function handleSheet(event) {
    // switching sheet re-uses the saved upload: no need to send the file again
    run(() => inspectPrepUpload(info.upload_id, event.target.value));
  }

  return (
    <div>
      <input type="file" accept={ACCEPT} onChange={handleFile} disabled={disabled || loading} />
      <p className="muted small">CSV, TSV, TXT, Excel (any sheet) or JSON - up to 50 MB.</p>

      {loading && <p className="muted">Reading the file and detecting column types...</p>}
      {error && <p className="error">{error}</p>}

      {info && (
        <>
          <p>
            <strong>{info.filename}</strong>: {info.rows.toLocaleString()} rows, {info.columns.length} columns
            {info.load_info.header_row > 0 && (
              <span className="muted"> · skipped {info.load_info.header_row} junk line(s) above the header</span>
            )}
            {info.load_info.missing_words > 0 && (
              <span className="muted"> · {info.load_info.missing_words} "N/A"-style cells marked empty</span>
            )}
          </p>

          {/* Excel files can have many sheets: let the user choose one */}
          {info.sheets.length > 1 && (
            <label className="field inline">
              Sheet
              <select value={info.sheet} onChange={handleSheet} disabled={disabled || loading}>
                {info.sheets.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </label>
          )}

          <h3>What the Profiler found (no AI used)</h3>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Column</th>
                  <th>Detected type</th>
                  <th>Suggested name</th>
                  <th>Filled</th>
                  <th>Samples</th>
                </tr>
              </thead>
              <tbody>
                {info.columns.map((c) => (
                  <tr key={c.name} className={c.useless ? "row-useless" : ""}>
                    <td>{c.name}</td>
                    <td>
                      <TypeBadge type={c.type} />
                      {c.useless && <span className="useless-tag">useless</span>}
                      {c.duplicate_of && <span className="muted small"> copy of {c.duplicate_of}</span>}
                    </td>
                    <td>{c.suggested_name}</td>
                    <td>{c.filled_pct}%</td>
                    <td className="samples">{c.samples.join(" · ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
