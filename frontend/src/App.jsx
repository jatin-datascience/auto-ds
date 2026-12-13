// App.jsx — the root component: header, health badge, and two tabs (pages).
import { useEffect, useState } from "react";
import { getHealth } from "./api";
import MLAnalysis from "./pages/MLAnalysis";
import DataPrep from "./pages/DataPrep";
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

const TABS = [
  { id: "prep", label: "🧹 Data Prep", hint: "Clean a messy file & pick the columns you need" },
  { id: "ml", label: "🤖 ML Analysis", hint: "Predict a column & get an ML report" },
];

function App() {
  const [backend, setBackend] = useState("checking");
  const [tab, setTab] = useState("prep"); // which page is visible

  // Run once when the page opens: is the backend alive?
  useEffect(() => {
    getHealth()
      .then(() => setBackend("ok"))      // request worked -> green badge
      .catch(() => setBackend("down"));  // network error or bad status -> red badge
  }, []);

  return (
    <main className="container">
      {/* Hero: gradient banner with logo + title on the left, health badge on the right */}
      <header className="hero">
        <div className="brand">
          <div className="logo" aria-hidden="true">⚡</div>
          <div>
            <h1>AutoDS</h1>
            <p className="subtitle">
              Clean any messy file by just saying what you need, or upload a CSV and let AI
              agents explore, model and report on it.
            </p>
          </div>
        </div>
        <HealthBadge status={backend} />
      </header>

      <nav className="tabs">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`tab ${tab === t.id ? "active" : ""}`}
            onClick={() => setTab(t.id)}
          >
            <span className="tab-label">{t.label}</span>
            <span className="tab-hint">{t.hint}</span>
          </button>
        ))}
      </nav>

      {/* Both pages stay mounted; `hidden` only hides one. So switching tabs
          does NOT lose your uploaded file or stop a running job's polling. */}
      <div hidden={tab !== "prep"}>
        <DataPrep />
      </div>
      <div hidden={tab !== "ml"}>
        <MLAnalysis />
      </div>
    </main>
  );
}

export default App; // main.jsx imports this and mounts it into <div id="root">
