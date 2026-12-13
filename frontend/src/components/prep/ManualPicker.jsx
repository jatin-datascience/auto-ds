// ManualPicker.jsx — tick columns, rename them, choose operations, add row filters.
// Everything picked here is sent as-is: the backend uses NO Gemini in manual mode.
import TypeBadge from "./TypeBadge";

// Default parameter values of one operation, e.g. normalize_phone -> {country_code: "91", ...}
function defaultParams(op) {
  return Object.fromEntries(Object.entries(op.params).map(([k, spec]) => [k, spec.default ?? ""]));
}

// Props (state lives in the parent so the Start button can read it):
//   columns   — profile from /prep/inspect
//   catalogue — {operations, filter_operators} from /prep/operations
//   picks / setPicks         — {colName: {included, rename, ops: {opName: params}}}
//   filters / setFilters     — [{column, operator, value}]
//   options / setOptions     — {remove_duplicates, drop_empty_rows, sort_by, sort_descending}
export default function ManualPicker({ columns, catalogue, picks, setPicks, filters, setFilters,
                                       options, setOptions, disabled }) {
  const opsByName = Object.fromEntries(catalogue.operations.map((o) => [o.name, o]));
  const groups = [...new Set(catalogue.operations.map((o) => o.group))]; // Text, Contact, Number...
  // useful columns first, useless (icons, empty, duplicates) at the bottom
  const ordered = [...columns.filter((c) => !c.useless), ...columns.filter((c) => c.useless)];

  // Update one column's pick. Spread (...) copies the old object, then we override fields:
  // React needs a NEW object to notice the change.
  function updatePick(name, changes) {
    setPicks((old) => ({ ...old, [name]: { ...old[name], ...changes } }));
  }

  function toggleInclude(col) {
    const pick = picks[col.name];
    const included = !pick.included;
    // first time a column is ticked: pre-tick the operations the Profiler suggested
    const ops = included && Object.keys(pick.ops).length === 0
      ? Object.fromEntries(col.suggested_ops.filter((n) => opsByName[n]).map((n) => [n, defaultParams(opsByName[n])]))
      : pick.ops;
    updatePick(col.name, { included, ops });
  }

  function toggleOp(colName, opName) {
    const ops = { ...picks[colName].ops };
    if (opName in ops) delete ops[opName];
    else ops[opName] = defaultParams(opsByName[opName]);
    updatePick(colName, { ops });
  }

  function setParam(colName, opName, key, value) {
    const ops = { ...picks[colName].ops, [opName]: { ...picks[colName].ops[opName], [key]: value } };
    updatePick(colName, { ops });
  }

  function updateFilter(i, changes) {
    setFilters((old) => old.map((f, j) => (j === i ? { ...f, ...changes } : f)));
  }

  const includedNames = ordered.filter((c) => picks[c.name].included).map((c) => c.name);

  return (
    <div>
      <div className="table-wrap manual-wrap">
        <table className="manual-table">
          <thead>
            <tr>
              <th>Keep</th>
              <th>Column</th>
              <th>Type</th>
              <th>New name</th>
              <th>Operations</th>
            </tr>
          </thead>
          <tbody>
            {ordered.map((col) => {
              const pick = picks[col.name];
              const ticked = Object.keys(pick.ops);
              return (
                <tr key={col.name} className={col.useless ? "row-useless" : ""}>
                  <td>
                    <input type="checkbox" checked={pick.included} onChange={() => toggleInclude(col)}
                           disabled={disabled} />
                  </td>
                  <td>
                    {col.name}
                    <div className="muted small samples">{col.samples.slice(0, 2).join(" · ")}</div>
                  </td>
                  <td>
                    <TypeBadge type={col.type} />
                  </td>
                  <td>
                    <input type="text" value={pick.rename} disabled={disabled || !pick.included}
                           onChange={(e) => updatePick(col.name, { rename: e.target.value })} />
                  </td>
                  <td>
                    {/* <details> = a native open/close box: our dropdown with checkboxes */}
                    <details className="op-dropdown">
                      <summary className={!pick.included ? "disabled" : ""}>
                        {ticked.length} operation{ticked.length === 1 ? "" : "s"} ▾
                      </summary>
                      {pick.included && (
                        <div className="op-panel">
                          {groups.map((g) => (
                            <div key={g} className="op-group">
                              <div className="op-group-title">{g}</div>
                              {catalogue.operations.filter((o) => o.group === g).map((o) => (
                                <label key={o.name} className="op-item" title={o.description}>
                                  <input type="checkbox" checked={o.name in pick.ops} disabled={disabled}
                                         onChange={() => toggleOp(col.name, o.name)} />
                                  {o.label}
                                </label>
                              ))}
                            </div>
                          ))}
                        </div>
                      )}
                    </details>

                    {/* parameter inputs for the ticked operations that have parameters */}
                    {pick.included && ticked.filter((n) => Object.keys(opsByName[n].params).length).map((n) => (
                      <div key={n} className="op-params">
                        <span className="op-params-title">{opsByName[n].label}:</span>
                        {Object.entries(opsByName[n].params).map(([key, spec]) => (
                          <ParamInput key={key} name={key} spec={spec} value={pick.ops[n][key]} disabled={disabled}
                                      onChange={(v) => setParam(col.name, n, key, v)} />
                        ))}
                      </div>
                    ))}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <h3>Row filters (optional)</h3>
      {filters.map((f, i) => (
        <div key={i} className="filter-row">
          <select value={f.column} disabled={disabled} onChange={(e) => updateFilter(i, { column: e.target.value })}>
            {ordered.map((c) => (
              <option key={c.name} value={c.name}>{c.name}</option>
            ))}
          </select>
          <select value={f.operator} disabled={disabled} onChange={(e) => updateFilter(i, { operator: e.target.value })}>
            {catalogue.filter_operators.map((o) => (
              <option key={o.name} value={o.name}>{o.label}</option>
            ))}
          </select>
          {/* "is empty" / "is not empty" need no value */}
          {!["is_empty", "not_empty"].includes(f.operator) && (
            <input type="text" placeholder="value" value={f.value} disabled={disabled}
                   onChange={(e) => updateFilter(i, { value: e.target.value })} />
          )}
          <button type="button" className="small-btn secondary" disabled={disabled}
                  onClick={() => setFilters((old) => old.filter((_, j) => j !== i))}>
            Remove
          </button>
        </div>
      ))}
      <button type="button" className="small-btn secondary" disabled={disabled}
              onClick={() => setFilters((old) => [...old, { column: ordered[0].name, operator: "equals", value: "" }])}>
        + Add filter
      </button>

      <h3>Rows</h3>
      <div className="options-row">
        <label>
          <input type="checkbox" checked={options.remove_duplicates} disabled={disabled}
                 onChange={(e) => setOptions({ ...options, remove_duplicates: e.target.checked })} />
          Remove duplicate rows
        </label>
        <label>
          <input type="checkbox" checked={options.drop_empty_rows} disabled={disabled}
                 onChange={(e) => setOptions({ ...options, drop_empty_rows: e.target.checked })} />
          Drop empty rows
        </label>
        <label>
          Sort by{" "}
          <select value={options.sort_by} disabled={disabled}
                  onChange={(e) => setOptions({ ...options, sort_by: e.target.value })}>
            <option value="">(no sorting)</option>
            {includedNames.map((n) => (
              <option key={n} value={n}>{n}</option>
            ))}
          </select>
        </label>
        {options.sort_by && (
          <label>
            <input type="checkbox" checked={options.sort_descending} disabled={disabled}
                   onChange={(e) => setOptions({ ...options, sort_descending: e.target.checked })} />
            Descending
          </label>
        )}
      </div>
    </div>
  );
}

// One small input for one operation parameter, chosen by its type
function ParamInput({ name, spec, value, onChange, disabled }) {
  const label = <span className="param-name" title={spec.help || ""}>{name}</span>;
  if (spec.type === "bool") {
    return (
      <label className="param">
        <input type="checkbox" checked={!!value} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
        {label}
      </label>
    );
  }
  if (spec.type === "choice") {
    return (
      <label className="param">
        {label}
        <select value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)}>
          {spec.choices.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
      </label>
    );
  }
  return (
    <label className="param">
      {label}
      <input type={spec.type === "str" ? "text" : "number"} value={value ?? ""} placeholder={spec.help || ""}
             disabled={disabled} onChange={(e) => onChange(e.target.value)} />
    </label>
  );
}
