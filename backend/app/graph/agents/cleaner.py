import pandas as pd
from app.graph.state import AutoDSState
from app.graph.llm import ask_json
from app.graph.utils import get_run_dir

SYSTEM_PROMPT = """You are a data cleaning expert.
You receive columns that MIGHT be useless for predicting the target, each with a reason.
Decide which ones to drop. Keep a column if it could still help prediction.
Reply ONLY with JSON: {"drop": ["col1", "col2"], "reason": "one or two sentences"}"""



def is_id_name(col: str) -> bool:
    """True for names like 'id', 'user_id', 'PassengerId', 'CustomerID'."""
    name = col.lower()
    return name == "id" or name.endswith("_id") or col.endswith(("Id", "ID"))


def find_drop_candidates(df: pd.DataFrame, target: str) -> dict[str, str]:
    """Return {column: reason} for columns that look useless."""
    n_rows = len(df)
    candidates = {}
    for col in df.columns:
        if col == target:                          # NEVER suggest dropping the target
            continue
        s = df[col]
        unique = s.nunique()                       # number of distinct values
        missing_pct = s.isna().mean() * 100        # % of rows that are empty

        if unique <= 1:
            candidates[col] = "constant (only one value)"
        elif missing_pct > 60:
            candidates[col] = f"{missing_pct:.0f}% missing"
        elif is_id_name(col) or (unique == n_rows and not pd.api.types.is_float_dtype(s)):
            candidates[col] = "looks like an ID (unique per row)"   # floats excluded: prices can be all unique
        elif not pd.api.types.is_numeric_dtype(s) and unique > 0.5 * n_rows:
            candidates[col] = f"free text ({unique} unique values)" # e.g. names, ticket numbers
    return candidates


def fill_missing(df: pd.DataFrame, target: str) -> list[str]:
    """Fill gaps in place; return a note for each column filled."""
    notes = []
    for col in df.columns:
        n_missing = int(df[col].isna().sum())
        if col == target or n_missing == 0:        # skip target and complete columns
            continue
        if pd.api.types.is_numeric_dtype(df[col]):
            value = df[col].median()               # robust to outliers
        else:
            mode = df[col].mode()                  # most frequent value(s)
            value = mode.iloc[0] if not mode.empty else "Unknown"
        df[col] = df[col].fillna(value)            # replace NaN with the chosen value
        notes.append(f"Filled {n_missing} missing values in '{col}' with {value}")
    return notes




def cleaner(state: AutoDSState) -> dict:
    df = pd.read_csv(state["csv_path"])
    target = state["target"]
    notes = []                                     # human-readable record of every change

    # 1) rows with no target are useless for training
    before = len(df)
    df = df.dropna(subset=[target])
    if len(df) < before:
        notes.append(f"Dropped {before - len(df)} rows with missing target")

    # 2) exact duplicate rows
    before = len(df)
    df = df.drop_duplicates()
    if len(df) < before:
        notes.append(f"Dropped {before - len(df)} duplicate rows")

    # 3) suspicious columns -> LLM decides -> guardrail
    candidates = find_drop_candidates(df, target)
    to_drop = []
    if candidates:
        listing = "\n".join(f"- {col}: {reason}" for col, reason in candidates.items())
        user_prompt = (
            f"Target column: {target}\nTask: {state.get('task_type')}\n"
            f"Suspicious columns:\n{listing}"
        )
        fallback = {"drop": list(candidates), "reason": "Rule-based: dropped all suspicious columns."}
        answer = ask_json(SYSTEM_PROMPT, user_prompt, fallback)

        llm_drop = answer.get("drop", [])
        if not isinstance(llm_drop, list):         # bad shape -> use the rule-based list
            llm_drop = list(candidates)
        to_drop = [c for c in llm_drop if c in candidates]  # GUARDRAIL: only suspicious columns
        if to_drop:
            df = df.drop(columns=to_drop)
            notes.append(f"Dropped columns {to_drop}: {answer.get('reason', '')}")

    # 4) fill what's still missing
    notes += fill_missing(df, target)

    # 5) save the cleaned data for the next agents
    clean_path = get_run_dir(state) / "clean.csv"
    df.to_csv(clean_path, index=False)

    return {
        "clean_path": str(clean_path),             # store as string (paths aren't plain JSON)
        "cleaning_notes": "\n".join(notes) or "Data was already clean.",
        "logs": [f"Cleaner: {len(df)} rows, {df.shape[1]} columns left, dropped {len(to_drop)} columns"],
    }
