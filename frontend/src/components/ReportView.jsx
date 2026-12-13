// ReportView.jsx — shows the finished run: headline numbers + the full Markdown report.
import Markdown from "react-markdown"; // turns a Markdown string into React elements
import remarkGfm from "remark-gfm";    // plugin: GitHub-style tables, lists, etc.

// Props:
//   run — the completed run from GET /runs/{id} (has .result and .report)
export default function ReportView({ run }) {
  const { result, report } = run;                 // destructuring: pull out 2 fields
  const modelResults = result.model_results || {};
  const metric = modelResults.metric;             // "f1" or "r2"
  const scores = modelResults.scores || {};       // {model_name: {metric: value}}
  const best = result.best_model;

  // ?. = "optional chaining": if anything on the left is missing, give undefined
  // instead of crashing with "cannot read properties of undefined".
  const bestScore = scores[best]?.[metric];
  const baselineScore = modelResults.baseline?.[metric];
  const tuned = modelResults.tuned;               // true if the Critic asked for a retry

  // Make a .md file in the browser and download it — no extra backend endpoint needed
  function downloadReport() {
    const blob = new Blob([report], { type: "text/markdown" }); // file in memory
    const url = URL.createObjectURL(blob);         // temporary link to that file
    const a = document.createElement("a");         // invisible <a download>
    a.href = url;
    a.download = `autods-report-${run.run_id}.md`; // suggested file name
    a.click();                                     // start the download
    URL.revokeObjectURL(url);                      // free the memory
  }

  return (
    <div>
      {/* Headline cards: the 3 numbers a busy reader wants first */}
      <div className="stats">
        <Stat label="Task" value={result.task_type} />
        <Stat label="Best model" value={best} note={tuned ? "after Critic retry" : null} />
        <Stat label={`Score (${metric})`} value={formatScore(bestScore)} />
        <Stat label="Baseline to beat" value={formatScore(baselineScore)} note="dummy model" />
      </div>

      <div className="report-actions">
        <button type="button" onClick={downloadReport}>
          Download report (.md)
        </button>
      </div>

      {/* The report itself. react-markdown does NOT render raw HTML by default,
          so text written by the LLM can't inject <script> tags into our page. */}
      <article className="report">
        <Markdown remarkPlugins={[remarkGfm]}>{report}</Markdown>
      </article>
    </div>
  );
}

// One small number card
function Stat({ label, value, note }) {
  return (
    <div className="stat">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value ?? "—"}</div>
      {note && <div className="stat-note">{note}</div>}
    </div>
  );
}

// 0.824912 -> "0.825"; missing -> "—"
function formatScore(value) {
  return typeof value === "number" ? value.toFixed(3) : "—";
}
