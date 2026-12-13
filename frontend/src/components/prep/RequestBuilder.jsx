// RequestBuilder.jsx — Card 2: say what you need in words, OR pick it manually.
import { useState } from "react";
import { startPrepRun } from "../../api";
import ManualPicker from "./ManualPicker";

const EXAMPLES = [
  "mujhe sirf naam aur phone numbers chahiye",
  "naam, email aur website chahiye",
  "sirf Jaipur wale jinki rating 4 se upar ho, naam aur phone do",
];

// Props:
//   info         — /prep/inspect answer (upload_id, sheet, columns profile)
//   catalogue    — /prep/operations answer (null until loaded)
//   onRunStarted — called with the new run_id
//   disabled     — true while a run is in progress
export default function RequestBuilder({ info, catalogue, onRunStarted, disabled }) {
  const [mode, setMode] = useState("auto");           // "auto" = words, "manual" = ticked
  const [message, setMessage] = useState("");
  const [autoClean, setAutoClean] = useState(true);
  // Lazy initial state: the function runs only once, to build one entry per column
  const [picks, setPicks] = useState(() =>
    Object.fromEntries(info.columns.map((c) => [c.name, { included: false, rename: c.suggested_name, ops: {} }])),
  );
  const [filters, setFilters] = useState([]);
  const [options, setOptions] = useState({
    remove_duplicates: true, drop_empty_rows: true, sort_by: "", sort_descending: false,
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // Turn the UI state into the JSON body the backend expects
  function buildBody() {
    const base = { upload_id: info.upload_id, sheet: info.sheet || null };
    if (mode === "auto") {
      return { ...base, mode, message: message.trim(), auto_clean: autoClean };
    }
    const columns = info.columns
      .filter((c) => picks[c.name].included)
      .map((c) => ({
        name: c.name,
        rename_to: picks[c.name].rename.trim() || c.name,
        operations: Object.entries(picks[c.name].ops).map(([op, params]) => ({ op, params })),
      }));
    return {
      ...base,
      mode,
      selections: {
        columns,
        row_filters: filters,
        remove_duplicates: options.remove_duplicates,
        drop_empty_rows: options.drop_empty_rows,
        sort_by: options.sort_by || null,
        sort_descending: options.sort_descending,
      },
    };
  }

  async function handleStart() {
    const body = buildBody();
    // quick checks in the browser (the backend checks again - never trust only the UI)
    if (mode === "auto" && !body.message) return setError("Write what you need first.");
    if (mode === "manual" && body.selections.columns.length === 0) return setError("Tick at least one column.");

    setLoading(true);
    setError("");
    try {
      const data = await startPrepRun(body);
      onRunStarted(data.run_id);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  const busy = disabled || loading;

  return (
    <div>
      <div className="mode-buttons">
        <button type="button" className={`mode-btn ${mode === "auto" ? "active" : ""}`}
                onClick={() => setMode("auto")} disabled={busy}>
          💬 Describe in words
        </button>
        <button type="button" className={`mode-btn ${mode === "manual" ? "active" : ""}`}
                onClick={() => setMode("manual")} disabled={busy}>
          ☑️ Pick manually
        </button>
      </div>

      {mode === "auto" ? (
        <div>
          <textarea rows={3} value={message} disabled={busy}
                    placeholder="e.g. mujhe sirf naam aur phone numbers chahiye"
                    onChange={(e) => setMessage(e.target.value)} />
          <div className="chips">
            {EXAMPLES.map((ex) => (
              <button key={ex} type="button" className="chip" disabled={busy} onClick={() => setMessage(ex)}>
                {ex}
              </button>
            ))}
          </div>
          <label className="checkbox-line">
            <input type="checkbox" checked={autoClean} disabled={busy}
                   onChange={(e) => setAutoClean(e.target.checked)} />
            Auto-clean selected columns (recommended)
          </label>
          <p className="muted small">
            Simple requests ("naam aur phone chahiye") are understood by rules: <strong>0 tokens</strong>.
            Requests with conditions (where / jinke / upar / sort / numbers) go to Gemini once,
            then the answer is cached, so the same request again costs nothing.
          </p>
        </div>
      ) : catalogue ? (
        <ManualPicker columns={info.columns} catalogue={catalogue} picks={picks} setPicks={setPicks}
                      filters={filters} setFilters={setFilters} options={options} setOptions={setOptions}
                      disabled={busy} />
      ) : (
        <p className="muted">Loading the list of operations...</p>
      )}

      {error && <p className="error">{error}</p>}

      <button type="button" className="start-btn" onClick={handleStart} disabled={busy}>
        {loading ? "Starting..." : "Clean my data"}
      </button>
    </div>
  );
}
