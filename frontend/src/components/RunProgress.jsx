// RunProgress.jsx — asks the backend "how is my run going?" every 1.5 s
// and shows each agent's status plus the live log.
import { useEffect, useRef, useState } from "react";
import { getRun } from "../api";

// The 7 agents in pipeline order. "name" must match the node names in build.py.
const AGENTS = [
  { name: "planner", label: "Planner", job: "Understands the task" },
  { name: "cleaner", label: "Cleaner", job: "Fixes missing values, drops junk columns" },
  { name: "eda", label: "EDA", job: "Finds patterns in the data" },
  { name: "feature_engineer", label: "Feature Engineer", job: "Encodes, scales, splits" },
  { name: "modeler", label: "Modeler", job: "Trains and compares models" },
  { name: "critic", label: "Critic", job: "Accepts the result or asks for a retry" },
  { name: "reporter", label: "Report Writer", job: "Writes the final report" },
];

const POLL_MS = 1500; // how often we ask the backend

// Props:
//   runId      — which run to watch
//   onFinished — called once with the final run data (completed or failed)
export default function RunProgress({ runId, onFinished }) {
  const [run, setRun] = useState(null);   // latest answer from GET /runs/{id}
  const [error, setError] = useState(""); // network problem / unknown run
  const logRef = useRef(null);            // a handle to the log <div> (not state!)

  // --- Polling loop -------------------------------------------------------
  // Runs when runId changes. The function we return is the CLEANUP:
  // React calls it when the component disappears or runId changes.
  useEffect(() => {
    let cancelled = false; // set by cleanup so a late answer is ignored
    let timer = null;

    async function poll() {
      try {
        const data = await getRun(runId);
        if (cancelled) return;
        setRun(data);
        setError("");
        if (data.status === "completed" || data.status === "failed") {
          onFinished(data); // tell App; and do NOT schedule another poll
          return;
        }
      } catch (err) {
        if (cancelled) return;
        setError(err.message);
        // 404 = the backend doesn't know this run (e.g. uvicorn restarted and the
        // in-memory store was wiped). Asking again will never help, so stop.
        if (err.status === 404) return;
        // Any other error (backend briefly down): keep trying.
      }
      // Ask again only AFTER this answer arrived -> requests never pile up
      timer = setTimeout(poll, POLL_MS);
    }

    poll(); // first request immediately

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
    // onFinished is left out on purpose: App passes a new function each render,
    // and we don't want every redraw to restart the polling loop.
  }, [runId]); // eslint-disable-line react-hooks/exhaustive-deps

  // --- Auto-scroll the log box to the newest line ---------------------------
  const logCount = run ? run.logs.length : 0;
  useEffect(() => {
    if (logRef.current) {
      logRef.current.scrollTop = logRef.current.scrollHeight;
    }
  }, [logCount]); // only when a new log line arrives

  if (!run) {
    return error ? <p className="error">{error}</p> : <p className="muted">Connecting...</p>;
  }

  return (
    <div>
      <p>
        Status: <span className={`status ${run.status}`}>{run.status}</span>{" "}
        <span className="muted">
          ({run.filename}, target <strong>{run.target}</strong>)
        </span>
      </p>

      {error && <p className="error">{error}</p>}

      <ol className="agents">
        {AGENTS.map((agent) => {
          const state = agentState(agent.name, run);
          // The Critic can send the run back to the Modeler: count the visits
          const times = run.completed_agents.filter((a) => a === agent.name).length;
          return (
            <li key={agent.name} className={`agent ${state}`}>
              <span className="icon">{ICONS[state]}</span>
              <span className="agent-name">{agent.label}</span>
              {times > 1 && <span className="retry">ran {times}×</span>}
              <span className="muted agent-job">{agent.job}</span>
            </li>
          );
        })}
      </ol>

      {run.status === "failed" && <p className="error">Run failed: {run.error}</p>}

      <h3>Live log</h3>
      <div className="log" ref={logRef}>
        {run.logs.length === 0 && <span className="muted">Waiting for the first agent...</span>}
        {run.logs.map((line, i) => (
          <div key={i}>{line}</div>
        ))}
      </div>
    </div>
  );
}

const ICONS = { done: "✅", running: "⏳", waiting: "○", failed: "❌" };

// Work out one agent's status from the run data
function agentState(name, run) {
  if (run.current_agent === name) {
    return run.status === "failed" ? "failed" : "running"; // checked first: a retry
  }                                                         // re-runs a "done" agent
  if (run.completed_agents.includes(name)) return "done";
  return "waiting";
}
