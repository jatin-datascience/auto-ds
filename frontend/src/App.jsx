// App.jsx — the root component: the whole page is built from here.
import { useEffect, useState } from "react";
import { getHealth } from "./api";
import UploadForm from "./components/UploadForm";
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
  // UploadForm sets it; Step 13 will use it to show live progress.
  const [runId, setRunId] = useState(null);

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
        <UploadForm onRunStarted={setRunId} disabled={runId !== null} />
      </section>

      {/* && = "only render this if runId is set" */}
      {runId && (
        <section className="card">
          <h2>2. Agents at work</h2>
          <p>
            Run started: <code>{runId}</code>
          </p>
          <p className="muted">Live progress is coming in Step 13.</p>
        </section>
      )}
    </main>
  );
}

export default App; // main.jsx imports this and mounts it into <div id="root">
