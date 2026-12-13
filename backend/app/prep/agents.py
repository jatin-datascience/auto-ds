r"""The Data Prep agents (LangGraph nodes). Each one does ONE job and returns only what it changed.

loader -> profiler -> request_reader -(simple)-----------> plan_checker -> column_fixer -> row_filter -> exporter
                                     \-(complex)-> llm_planner -/

Only llm_planner can call Gemini, and only when the request_reader can't handle the request.
"""
import operator
import re
from typing import Annotated, TypedDict
import pandas as pd

from app.graph.llm import ask_llm_cached, parse_json
from app.graph.utils import get_run_dir
from app.prep.intent import (SYSTEM_PROMPT, build_llm_prompt, plan_from_rules,
                             plan_from_selections, validate_plan)
from app.prep.loader import load_table
from app.prep.operations import OPERATIONS, apply_operation, apply_row_filter, to_number
from app.prep.profiler import profile_table

NUMERIC_TYPES = {"number", "currency", "percent", "rating"}
EXCEL_MAX_ROWS = 1_048_575                                 # Excel's sheet limit (minus the header)
ILLEGAL_EXCEL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")   # openpyxl refuses these
PHONE_OR_NUMBER = re.compile(r"^[+-][\d\s().\-]+$")


def _safe_cell(v):
    """Stop 'formula injection': a scraped cell like =HYPERLINK(...) must stay TEXT in Excel.
    '+91 98290...' and '-5' are real values, so only formula-looking text gets a leading quote."""
    if not isinstance(v, str):
        return v
    v = ILLEGAL_EXCEL_CHARS.sub("", v)
    if v[:1] in ("=", "@") or (v[:1] in ("+", "-") and not PHONE_OR_NUMBER.match(v)):
        return "'" + v
    return v


class PrepState(TypedDict, total=False):
    run_id: str
    file_path: str
    sheet: str | None
    mode: str                     # "auto" (message) | "manual" (ticked in the UI)
    message: str
    selections: dict | None
    auto_clean: bool
    raw_path: str                 # data after loading (pickle)
    work_path: str                # data being cleaned (pickle)
    rows_in: int
    profile: list[dict]
    plan: dict
    plan_source: str              # manual | rules | llm | llm-cache | fallback
    needs_llm: bool
    changes: list[dict]           # what every operation changed
    removed: list[dict]           # how many rows each row step removed
    result: dict
    report: str
    logs: Annotated[list[str], operator.add]


def _load(path):
    return pd.read_pickle(path)  # our own file from the previous agent (never user uploads)


# ---------------------------------------------------------------- 1. Loader
def loader(state: PrepState) -> dict:
    df, info = load_table(state["file_path"], state.get("sheet"))
    path = get_run_dir(state) / "raw.pkl"
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_pickle(path)                                     # pickle keeps text exactly as read
    notes = [f"Loader: read {len(df):,} rows x {df.shape[1]} columns from a {info['format'].upper()} file"
             + (f" (sheet '{info['sheet']}')" if info["sheet"] else "")]
    if info["header_row"]:
        notes.append(f"Loader: skipped {info['header_row']} junk line(s) above the real header")
    if info["missing_words"]:
        notes.append(f"Loader: turned {info['missing_words']:,} 'NA / - / null' style cells into empty cells")
    return {"raw_path": str(path), "rows_in": len(df), "logs": notes}


# ---------------------------------------------------------------- 2. Profiler
def profiler(state: PrepState) -> dict:
    profile = profile_table(_load(state["raw_path"]))
    useful = [c for c in profile if not c["useless"]]
    found = ", ".join(f"{c['name']}={c['type']}" for c in useful[:12])
    useless = [c["name"] for c in profile if c["useless"]]
    logs = [f"Profiler: detected types from the values -> {found}" + (" ..." if len(useful) > 12 else "")]
    if useless:
        logs.append(f"Profiler: {len(useless)} column(s) look useless (icons, empty, constant or duplicate): "
                    + ", ".join(useless[:10]))
    return {"profile": profile, "logs": logs}


# ---------------------------------------------------------------- 3. Request Reader (no LLM)
def request_reader(state: PrepState) -> dict:
    if state["mode"] == "manual":
        return {"plan": plan_from_selections(state["selections"]), "plan_source": "manual", "needs_llm": False,
                "logs": ["Request Reader: using your manual selection -> Gemini not needed (0 tokens)"]}

    plan, reason = plan_from_rules(state.get("message", ""), state["profile"])
    if plan:
        return {"plan": plan, "plan_source": "rules", "needs_llm": False,
                "logs": [f"Request Reader: understood with keyword rules ({reason}) -> Gemini not needed (0 tokens)"]}
    return {"needs_llm": True, "logs": [f"Request Reader: {reason} -> asking Gemini to plan"]}


def route_after_reader(state: PrepState) -> str:
    """The conditional edge: only complex requests go to the LLM."""
    return "llm_planner" if state.get("needs_llm") else "plan_checker"


# ---------------------------------------------------------------- 4. LLM Planner (Gemini, cached)
def llm_planner(state: PrepState) -> dict:
    prompt = build_llm_prompt(state.get("message", ""), state["profile"])
    try:
        reply, cache_hit = ask_llm_cached(SYSTEM_PROMPT, prompt,
                                          cache_if=lambda text: parse_json(text, None) is not None)
        plan = parse_json(reply, None)
    except Exception as e:                                 # no key, no internet, quota... -> don't crash
        plan, cache_hit, error = None, False, f"{type(e).__name__}: {e}"
    else:
        error = "reply was not valid JSON" if plan is None else None

    if plan is None:                                       # fallback: best-effort rules, ignoring conditions
        plan, _ = plan_from_rules(state.get("message", ""), state["profile"], allow_complex=True)
        plan = plan or {"columns": [], "explanation": "Could not understand the request"}
        return {"plan": plan, "plan_source": "fallback",
                "logs": [f"LLM Planner: Gemini failed ({error[:120]}) -> used keyword rules instead"]}

    tokens = len(SYSTEM_PROMPT + prompt) // 4              # rough: 1 token ~ 4 characters
    how = "answer reused from cache (0 tokens)" if cache_hit else f"Gemini called (~{tokens:,} input tokens)"
    return {"plan": plan, "plan_source": "llm-cache" if cache_hit else "llm",
            "logs": [f"LLM Planner: {how}. Plan: {str(plan.get('explanation', ''))[:150]}"]}


# ---------------------------------------------------------------- 5. Plan Checker (guardrails)
def plan_checker(state: PrepState) -> dict:
    auto_clean = state.get("auto_clean", True) and state["mode"] == "auto"
    try:
        plan, warnings = validate_plan(state["plan"], state["profile"], auto_clean)
    except Exception as e:                                 # last line of defence against a weird plan
        plan, warnings = validate_plan({}, state["profile"], auto_clean)
        warnings.insert(0, f"plan was unusable ({type(e).__name__}) -> keeping all useful columns")
    logs = [f"Plan Checker: {len(plan['columns'])} output column(s), {len(plan['column_operations'])} operation(s), "
            f"{len(plan['row_filters'])} filter(s) - all checked against the real columns"]
    logs += [f"Plan Checker: {w}" for w in warnings]
    return {"plan": plan, "logs": logs}


# ---------------------------------------------------------------- 6. Column Fixer (pure pandas)
def column_fixer(state: PrepState) -> dict:
    df = _load(state["raw_path"])
    changes, logs = [], []
    for step in state["plan"]["column_operations"]:
        new, stats = apply_operation(df[step["column"]], step["op"], step["params"])
        df[step["column"]] = new
        stats["column"] = step["column"]
        changes.append(stats)
        if stats["changed"]:
            label = OPERATIONS[step["op"]]["label"]
            invalid = f", {stats['emptied']:,} invalid -> emptied" if stats["emptied"] else ""
            logs.append(f"Column Fixer: {label} on '{step['column']}' -> {stats['changed']:,} cells fixed{invalid}")
    path = get_run_dir(state) / "work.pkl"
    df.to_pickle(path)
    if not logs:
        logs.append("Column Fixer: nothing needed fixing")
    return {"work_path": str(path), "changes": changes, "logs": logs}


# ---------------------------------------------------------------- 7. Row Filter (pure pandas)
def row_filter(state: PrepState) -> dict:
    df = _load(state["work_path"])
    plan = state["plan"]
    outputs = [c["source"] for c in plan["columns"]]
    removed, logs = [], []

    def step(label, new_df):
        nonlocal df
        gone = len(df) - len(new_df)
        removed.append({"step": label, "rows": gone})
        if gone:
            logs.append(f"Row Filter: {label} -> removed {gone:,} rows")
        df = new_df

    for f in plan["row_filters"]:
        step(f"keep rows where {f['column']} {f['operator']} {f['value']}".strip(),
             apply_row_filter(df, f["column"], f["operator"], f["value"]))
    for col in plan["required_columns"]:
        step(f"rows with no {col}", df[df[col].notna()])
    if plan["drop_empty_rows"]:
        step("completely empty rows", df.dropna(how="all", subset=outputs))
    if plan["remove_duplicates"]:
        step("duplicate rows", df.drop_duplicates(subset=outputs))
    if plan["sort_by"]:
        ctype = next(c["type"] for c in state["profile"] if c["name"] == plan["sort_by"]["column"])
        df = df.sort_values(plan["sort_by"]["column"], ascending=not plan["sort_by"]["descending"],
                            na_position="last", key=lambda col: _sort_key(col, ctype))
        logs.append(f"Row Filter: sorted by {plan['sort_by']['column']}")

    df.to_pickle(state["work_path"])
    logs.append(f"Row Filter: {len(df):,} rows left")
    return {"removed": removed, "logs": logs}


def _sort_key(col: pd.Series, ctype: str) -> pd.Series:
    """Sort numbers as numbers ("9" before "10") and dates as dates, even if they are still text."""
    if ctype in NUMERIC_TYPES:
        return to_number(col)
    if ctype == "date":
        return pd.to_datetime(col.astype("string"), errors="coerce", format="mixed", dayfirst=True)
    return col.astype("string").str.lower()


# ---------------------------------------------------------------- 8. Exporter (QA + files + report)
def exporter(state: PrepState) -> dict:
    df = _load(state["work_path"])
    plan, profile = state["plan"], {c["name"]: c for c in state["profile"]}
    mapping = {c["source"]: c["rename_to"] for c in plan["columns"]}
    out = df[list(mapping)].rename(columns=mapping).reset_index(drop=True)

    for c in plan["columns"]:                              # numeric columns -> real numbers in Excel
        name = c["rename_to"]
        if profile[c["source"]]["type"] in NUMERIC_TYPES and out[name].dtype == "string":
            if out[name].str.match(r"^0\d").any():         # "007", PIN/ID codes: keep the leading zeros
                continue
            numbers = pd.to_numeric(out[name], errors="coerce")
            if numbers.notna().sum() == out[name].notna().sum():
                out[name] = numbers

    safe = out.astype(object).map(_safe_cell)              # text-safe copy for the files
    run_dir = get_run_dir(state)
    safe.to_csv(run_dir / "output.csv", index=False, encoding="utf-8-sig")  # -sig: Excel shows ₹/Hindi fine
    logs = [f"Exporter: wrote {len(out):,} rows x {out.shape[1]} columns to CSV"]
    if len(out) <= EXCEL_MAX_ROWS:
        safe.to_excel(run_dir / "output.xlsx", index=False, sheet_name="Clean data")
        logs[0] += " and Excel"
    else:
        logs.append("Exporter: too many rows for one Excel sheet -> CSV only")

    quality = [{"source": c["source"], "name": c["rename_to"], "type": profile[c["source"]]["type"],
                "filled_pct": float(round(100 * out[c["rename_to"]].notna().mean(), 1)) if len(out) else 0.0}
               for c in plan["columns"]]
    llm_used = {"manual": "No (manual)", "rules": "No (rules)", "llm": "Yes",
                "llm-cache": "Cache hit (0 tokens)", "fallback": "Failed -> rules"}[state["plan_source"]]
    result = {
        "rows_in": state["rows_in"],
        "rows_out": len(out),
        "columns": quality,
        "plan": plan,
        "plan_source": state["plan_source"],
        "llm_used": llm_used,
        "changes": [c for c in state["changes"] if c["changed"]],
        "removed": [r for r in state["removed"] if r["rows"]],
        "excel": len(out) <= EXCEL_MAX_ROWS,
        "preview": out.head(20).astype(object).where(out.head(20).notna(), None).to_dict(orient="records"),
    }
    report = _report(result)
    (run_dir / "report.md").write_text(report, encoding="utf-8")
    return {"result": result, "report": report, "logs": logs}


def _report(r: dict) -> str:
    """A short Markdown summary, built by Python (no LLM)."""
    lines = [f"# Data Prep summary", "",
             f"**{r['rows_in']:,} rows in -> {r['rows_out']:,} rows out**, {len(r['columns'])} columns. "
             f"Gemini used: **{r['llm_used']}**.", "",
             f"Plan: {r['plan']['explanation'] or '-'}", "", "## Columns", "",
             "| Output column | From | Type | Filled |", "|---|---|---|---|"]
    lines += [f"| {c['name']} | {c['source']} | {c['type']} | {c['filled_pct']}% |" for c in r["columns"]]
    if r["changes"]:
        lines += ["", "## Corrections", "", "| Column | Operation | Cells changed | Invalid (emptied) |",
                  "|---|---|---|---|"]
        lines += [f"| {c['column']} | {OPERATIONS[c['op']]['label']} | {c['changed']:,} | {c['emptied']:,} |"
                  for c in r["changes"]]
    if r["removed"]:
        lines += ["", "## Rows removed", ""] + [f"- {x['step']}: {x['rows']:,}" for x in r["removed"]]
    return "\n".join(lines) + "\n"
