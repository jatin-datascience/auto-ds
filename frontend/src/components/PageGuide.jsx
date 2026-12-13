// PageGuide.jsx — a small "what is this page for?" box shown at the top of each tab.
// <details open> = a box the user can collapse by clicking its title (no state needed).

// Props:
//   title   — one line: what the page does
//   useWhen — when to use this page
//   steps   — list of short steps
//   examples — optional list of example requests (shown as code)
//   notFor  — optional warning: when to use the OTHER tab instead
//   tip     — optional good-to-know note
export default function PageGuide({ title, useWhen, steps, examples = [], notFor, tip }) {
  return (
    <details className="page-guide" open>
      <summary>ℹ️ {title}</summary>
      <p>
        <strong>Use it when:</strong> {useWhen}
      </p>
      <ol className="guide-steps">
        {steps.map((step) => (
          <li key={step}>{step}</li>
        ))}
      </ol>
      {examples.length > 0 && (
        <p className="guide-examples">
          <strong>Try:</strong>{" "}
          {examples.map((ex) => (
            <code key={ex}>{ex}</code>
          ))}
        </p>
      )}
      {tip && <p className="guide-tip">💡 {tip}</p>}
      {notFor && <p className="guide-not-for">⚠️ {notFor}</p>}
    </details>
  );
}
