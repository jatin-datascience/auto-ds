// App.jsx — the root component: the whole page is built from here.
import { useEffect, useState } from "react";
import { getHealth } from "./api";
import UploadForm from "./components/UploadForm";
import RunProgress from "./components/RunProgress";
import "./App.css";

// A small reusable component. It receives data through "props".
function HealthBadge({ status }) {
  // status is one of: "checking", "ok", "down"
  const text = {
    checking: "Checking backend...",
    ok: "Backend connected",
    down: "Backend not reachable (is uvicorn running on port 8000?)",
  }[status];

  // className changes the colour (see App.css: .badge.ok / .badge.down)
  return <span className={`badge ${status}`}>{text}</span>;
}

function App() {
  // useState = a variable that, when changed, makes React redraw the page.
  // [current value, function to change it] = useState(starting value)
  const [backend, setBackend] = useState("checking");

  // The id of the run the backend is working on (null = no run yet).
  // UploadForm sets it; RunProgress uses it to poll the backend.
  const [runId, setRunId] = useState(null);

  // The final run data once it is completed or failed (null while running).
  const [finishedRun, setFinishedRun] = useState(null);

  // Changing a component's "key" makes React throw it away and build a fresh one.
  // We bump this number to reset the UploadForm (empty file input, no preview).
  const [formKey, setFormKey] = useState(0);

  function startNewAnalysis() {
    setRunId(null);
    setFinishedRun(null);
    setFormKey((k) => k + 1); // functional update: new value from the old one
  }

  // useEffect = "run this code after the page is drawn".
  // The empty [] means: run it only once, when the page first opens.
  useEffect(() => {
    getHealth()
      .then(() => setBackend("ok"))      // request worked -> green badge
      .catch(() => setBackend("down"));  // network error or bad status -> red badge
  }, []);

  // JSX: HTML-like syntax inside JavaScript. {} inserts a JS value.
  return (
    <main className="container">
      <header>
        <h1>AutoDS</h1>
        <p className="subtitle">
          Upload a CSV, pick a target column, and let AI agents clean, explore,
          model and report on your data.
        </p>
        <HealthBadge status={backend} />
      </header>

      <section className="card">
        <h2>1. Upload your data</h2>
        {/* "Lifting state up": the child reports the run id back to App */}
        <UploadForm key={formKey} onRunStarted={setRunId} disabled={runId !== null} />
      </section>

      {/* && = "only render this if runId is set" */}
      {runId && (
        <section className="card">
          <h2>2. Agents at work</h2>
          <RunProgress runId={runId} onFinished={setFinishedRun} />
        </section>
      )}

      {/* Shown only after the run has ended (completed or failed) */}
      {finishedRun && (
        <section className="card">
          <h2>3. Result</h2>
          {finishedRun.status === "completed" ? (
            <p>
              Best model: <strong>{finishedRun.result.best_model}</strong> (
              {finishedRun.result.task_type}).{" "}
              <span className="muted">The full report is coming in Step 14.</span>
            </p>
          ) : (
            <p className="muted">No report: the run failed. Check the error above.</p>
          )}
          <button type="button" onClick={startNewAnalysis}>
            New analysis
          </button>
        </section>
      )}
    </main>
  );
}

export default App; // main.jsx imports this and mounts it into <div id="root">
