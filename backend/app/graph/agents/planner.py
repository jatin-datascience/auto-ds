import pandas as pd
from app.graph.state import AutoDSState           # our State type (for readability/hints)
from app.graph.llm import ask_json                # the safe JSON helper

SYSTEM_PROMPT = """You are a senior data scientist planning an analysis.
You receive a dataset profile and the target column to predict.
Reply ONLY with JSON in exactly this shape:
{"task_type": "classification" or "regression",
 "plan": "3 short numbered steps, one per line, max 12 words each"}"""



def guess_task_type(target: pd.Series) -> str:
    """Simple rule as a safety net if the LLM fails."""
    if not pd.api.types.is_numeric_dtype(target):   # text labels like "yes"/"no"
        return "classification"
    if target.nunique() <= 15:                      # few distinct numbers, e.g. 0/1 or ratings 1-5
        return "classification"
    return "regression"                             # many distinct numbers, e.g. price, age


def build_profile(df: pd.DataFrame, target: str) -> str:
    """Summarize the dataset as short text the LLM can read."""
    missing = (df.isna().mean() * 100).round(1)     # % missing per column
    lines = [
        f"Rows: {len(df)}, Columns: {df.shape[1]}",
        f"Target column: {target}",
        "Columns (dtype, % missing, unique values):",
    ]
    for col in df.columns[:30]:                     # cap at 30 columns so the prompt stays small (free tier!)
        lines.append(f"- {col}: {df[col].dtype}, {missing[col]}% missing, {df[col].nunique()} unique")
    lines.append("First 2 rows (first 15 columns, values cut to 25 chars):")
    peek = df.head(2).iloc[:, :15].astype(str).apply(lambda c: c.str.slice(0, 25))
    lines.append(peek.to_string())                  # a short peek at real values
    return "\n".join(lines)                         # one big string


def planner(state: AutoDSState) -> dict:
    df = pd.read_csv(state["csv_path"])             # load the uploaded CSV
    target = state["target"]

    if target not in df.columns:                    # fail early with a clear message
        raise ValueError(f"Target column '{target}' not found. Available: {list(df.columns)}")

    guess = guess_task_type(df[target].dropna())    # rule-based guess (ignore missing targets)
    profile = build_profile(df, target)

    user_prompt = (
        f"{profile}\n\n"
        f"A simple rule suggests this is a {guess} task.\n"
        "Decide the task_type and write the plan."
    )
    fallback = {                                    # used if the LLM reply is unusable
        "task_type": guess,
        "plan": "1. Clean data\n2. Explore data\n3. Engineer features\n4. Train and compare models\n5. Write report",
    }
    answer = ask_json(SYSTEM_PROMPT, user_prompt, fallback)

    task_type = answer.get("task_type")
    if task_type not in ("classification", "regression"):  # validate: only 2 allowed values
        task_type = guess

    plan = answer.get("plan") or fallback["plan"]   # empty plan -> fallback
    if isinstance(plan, list):                      # LLM sometimes returns a list of steps
        plan = "\n".join(str(step) for step in plan)

    return {                                        # only the keys the Planner owns
        "task_type": task_type,
        "plan": plan,
        "logs": [f"Planner: {task_type} task on {len(df)} rows x {df.shape[1]} columns"],
    }