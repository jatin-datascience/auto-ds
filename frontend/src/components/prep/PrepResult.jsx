// PrepResult.jsx — Card 4: what happened, the cleaned preview, and download buttons.
import { prepDownloadUrl } from "../../api";
import TypeBadge from "./TypeBadge";

// Props:
//   run       — the completed run (run.result is built by the Exporter agent)
//   catalogue — to show friendly operation labels (may be null)
export default function PrepResult({ run, catalogue }) {
  const r = run.result;
  // {"normalize_phone": "Normalize phone", ...} - fall back to the raw name
  const labels = Object.fromEntries((catalogue?.operations || []).map((o) => [o.name, o.label]));
  const columns = r.columns.map((c) => c.name);

  return (
    <div>
      <div className="stats">
        <Stat label="Rows in" value={r.rows_in.toLocaleString()} />
        <Stat label="Rows out" value={r.rows_out.toLocaleString()} />
        <Stat label="Columns" value={r.columns.length} />
        <Stat label="Gemini used" value={r.llm_used} />
      </div>

      {r.plan.explanation && <p className="plan-note">Plan: {r.plan.explanation}</p>}

      <div className="report-actions">
        {/* Plain links: the backend answers with "download this file" headers */}
        <a className="button-link" href={prepDownloadUrl(run.run_id, "csv")}>Download CSV</a>
        {r.excel !== false && (  // too many rows for Excel -> CSV only
          <a className="button-link" href={prepDownloadUrl(run.run_id, "xlsx")}>Download Excel</a>
        )}
      </div>

      <h3>Preview (first {r.preview.length} rows)</h3>
      {r.preview.length === 0 ? (
        <p className="muted">No rows left after filtering.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                {columns.map((c) => (
                  <th key={c}>{c}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {r.preview.map((row, i) => (
                <tr key={i}>
                  {columns.map((c) => (
                    <td key={c}>{row[c] === null || row[c] === undefined ? "—" : String(row[c])}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <h3>Output columns</h3>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>New name</th>
              <th>From column</th>
              <th>Type</th>
              <th>Filled</th>
            </tr>
          </thead>
          <tbody>
            {r.columns.map((c) => (
              <tr key={c.name}>
                <td><strong>{c.name}</strong></td>
                <td>{c.source}</td>
                <td><TypeBadge type={c.type} /></td>
                <td>{c.filled_pct}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {r.changes.length > 0 && (
        <>
          <h3>Corrections</h3>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Column</th>
                  <th>Operation</th>
                  <th>Cells changed</th>
                  <th>Invalid → emptied</th>
                  <th>Example</th>
                </tr>
              </thead>
              <tbody>
                {r.changes.map((c, i) => (
                  <tr key={i}>
                    <td>{c.column}</td>
                    <td>{labels[c.op] || c.op}</td>
                    <td>{c.changed.toLocaleString()}</td>
                    <td>{c.emptied.toLocaleString()}</td>
                    <td className="samples">
                      {c.examples[0] ? `${c.examples[0][0]} → ${c.examples[0][1] || "(empty)"}` : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {r.removed.length > 0 && (
        <>
          <h3>Rows removed</h3>
          <ul>
            {r.removed.map((x, i) => (
              <li key={i}>
                {x.step}: <strong>{x.rows.toLocaleString()}</strong>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

function Stat({ label, value }) {
  return (
    <div className="stat">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
    </div>
  );
}
