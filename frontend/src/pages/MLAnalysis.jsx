// MLAnalysis.jsx — the original AutoDS page: CSV + target -> 7 agents -> ML report.
import { useState } from "react";
import UploadForm from "../components/UploadForm";
import RunProgress from "../components/RunProgress";
import ReportView from "../components/ReportView";
import PageGuide from "../components/PageGuide";

export default function MLAnalysis() {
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

  return (
    <>
      <PageGuide
        title="ML Analysis: predict one column from the others, and get a report on what drives it"
        useWhen="you want to know HOW WELL a value can be predicted and WHAT influences it - e.g. who survived
          (Titanic 'Survived'), a school's rating, a customer's yes/no."
        steps={[
          "Upload a CSV file.",
          "Pick the target: the column to predict. It must be a category (Yes/No, type) or a number (rating, price).",
          "7 agents clean the data, explore it, train and compare models, and a Critic checks the result.",
          "Read the report: best model, score vs a dumb baseline, top drivers, recommendations.",
        ]}
        notFor="Not for names, IDs, phone numbers or links - every row is different, so they can't be predicted.
          To just pull out such columns, use the 🧹 Data Prep tab."
      />

      <section className="card">
        <h2>1. Upload your data</h2>
        {/* "Lifting state up": the child reports the run id back to this page */}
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
          <h2>3. Report</h2>
          {finishedRun.status === "completed" ? (
            <ReportView run={finishedRun} />
          ) : (
            <p className="muted">No report: the run failed. Check the error above.</p>
          )}
          <button type="button" onClick={startNewAnalysis}>
            New analysis
          </button>
        </section>
      )}
    </>
  );
}
