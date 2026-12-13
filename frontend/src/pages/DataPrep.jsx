// DataPrep.jsx — upload any file, say what you need, agents clean it, download the result.
import { useEffect, useState } from "react";
import { getPrepOperations } from "../api";
import FileInspector from "../components/prep/FileInspector";
import RequestBuilder from "../components/prep/RequestBuilder";
import RunProgress from "../components/RunProgress";
import { PREP_AGENTS } from "../agents";
import PrepResult from "../components/prep/PrepResult";
import PageGuide from "../components/PageGuide";

export default function DataPrep() {
  const [catalogue, setCatalogue] = useState(null);     // operations + filter operators
  const [info, setInfo] = useState(null);               // /prep/inspect answer
  const [runId, setRunId] = useState(null);
  const [finishedRun, setFinishedRun] = useState(null);
  const [resetKey, setResetKey] = useState(0);          // bump -> fresh FileInspector

  // Load the operations list once (for the manual dropdowns and friendly labels)
  useEffect(() => {
    getPrepOperations().then(setCatalogue).catch(() => setCatalogue(null));
  }, []);

  function startOver() {
    setInfo(null);
    setRunId(null);
    setFinishedRun(null);
    setResetKey((k) => k + 1);
  }

  const running = runId !== null && finishedRun === null;

  return (
    <>
      <PageGuide
        title="Data Prep: get only the columns you need from any messy file, cleaned and ready to download"
        useWhen="you have a CSV / Excel / JSON file (a Google Maps scrape, a CRM export, a contact list...) and you want
          only some columns - names, phone numbers, emails, ratings - in a clean format."
        steps={[
          "Upload the file. The agents detect what every column really is, even with names like 'xxVWCe'.",
          "Say what you need in a sentence (English or Hinglish), or tick the columns and operations yourself.",
          "8 agents pick, rename and fix the columns (phones → +91..., dates, amounts, junk icons), filter and sort.",
          "Download the clean CSV or Excel.",
        ]}
        examples={[
          "mujhe sirf naam aur phone numbers chahiye",
          "name, number and location based on rating",
          "sirf Jaipur wale jinki rating 4 se upar ho",
        ]}
        tip="Simple requests and manual ticks use 0 Gemini tokens. Requests with conditions (jinki, upar, where...) ask Gemini once, then the answer is cached."
      />

      <section className="card">
        <h2>1. Upload any file</h2>
        <FileInspector key={resetKey} info={info} onInspected={setInfo} disabled={runId !== null} />
      </section>

      {info && (
        <section className="card">
          <h2>2. What do you need?</h2>
          {/* key: a new file or sheet gives a fresh form (all ticks/renames reset) */}
          <RequestBuilder key={`${info.upload_id}-${info.sheet}`} info={info} catalogue={catalogue}
                          onRunStarted={setRunId} disabled={runId !== null} />
        </section>
      )}

      {runId && (
        <section className="card">
          <h2>3. Agents at work</h2>
          <RunProgress runId={runId} agents={PREP_AGENTS} onFinished={setFinishedRun} />
        </section>
      )}

      {finishedRun && (
        <section className="card">
          <h2>4. Clean data</h2>
          {finishedRun.status === "completed" ? (
            <PrepResult run={finishedRun} catalogue={catalogue} />
          ) : (
            <p className="error">Run failed: {finishedRun.error}</p>
          )}
          <button type="button" onClick={startOver}>
            Clean another file
          </button>
        </section>
      )}

      {running && <p className="muted small">Tip: you can switch tabs - the run keeps going.</p>}
    </>
  );
}
