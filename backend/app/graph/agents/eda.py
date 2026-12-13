import pandas as pd
from app.graph.state import AutoDSState
from app.graph.llm import ask_llm                  # plain text this time, not JSON
from app.graph.utils import get_run_dir

SYSTEM_PROMPT = """You are a data analyst explaining findings to a non-technical manager.
You receive statistics about a cleaned dataset.
Write 2-3 bullet points (start each with "- ", max 20 words each) with the most useful insights about what drives the target.
Use the actual numbers. Do NOT invent anything that is not in the statistics. No intro or outro."""

def target_summary(df: pd.DataFrame, target: str, task_type: str) -> str:
    if task_type == "classification":
        dist = df[target].value_counts(normalize=True).mul(100).round(1)  # % of rows in each class
        text = "Target distribution (%):\n" + dist.to_string()
        if dist.min() < 20:                        # smallest class under 20% -> imbalanced
            text += "\nWARNING: classes are imbalanced (smallest class < 20%)."
        return text

    s = df[target]                                 # regression: describe the numbers
    return (
        f"Target stats: mean={s.mean():.2f}, median={s.median():.2f}, std={s.std():.2f}, "
        f"min={s.min():.2f}, max={s.max():.2f}, skew={s.skew():.2f}"  # skew > 1 = long right tail
    )


def numeric_correlations(df: pd.DataFrame, target: str) -> str:
    y = df[target]
    if not pd.api.types.is_numeric_dtype(y):       # text labels like "yes"/"no"
        y = pd.Series(pd.factorize(y)[0], index=df.index)  # -> 0, 1, 2... (rough signal only)

    numeric = df.select_dtypes("number").drop(columns=[target], errors="ignore")  # numeric features only
    if numeric.empty:
        return "No numeric features."

    corr = (
        numeric.corrwith(y)                        # Pearson correlation of each column with target
        .dropna()                                  # constant columns give NaN
        .sort_values(key=abs, ascending=False)     # strongest first, positive OR negative
        .round(3)
    )
    return "Correlation of numeric features with target (strongest first):\n" + corr.head(10).to_string()


def category_breakdown(df: pd.DataFrame, target: str, task_type: str) -> str:
    cat_cols = [
        c for c in df.select_dtypes(exclude="number").columns   # text/category columns
        if c != target and df[c].nunique() <= 10                # only small ones (readable tables)
    ]
    parts = []
    for col in cat_cols[:5]:                       # max 5 tables to keep the prompt short
        if task_type == "classification":
            table = pd.crosstab(df[col], df[target], normalize="index").mul(100).round(1)
            parts.append(f"% of each target class by {col}:\n{table.to_string()}")  # row % per category
        else:
            means = df.groupby(col)[target].mean().round(2)
            parts.append(f"Average target by {col}:\n{means.to_string()}")
    return "\n\n".join(parts) or "No low-cardinality categorical features."


def eda(state: AutoDSState) -> dict:
    df = pd.read_csv(state["clean_path"])          # use the CLEANED data from the Cleaner
    target, task_type = state["target"], state["task_type"]

    facts = "\n\n".join([                          # one text block with all the numbers
        f"Dataset: {len(df)} rows, {df.shape[1]} columns. Task: {task_type}. Target: {target}.",
        target_summary(df, target, task_type),
        numeric_correlations(df, target),
        category_breakdown(df, target, task_type),
    ])

    facts_path = get_run_dir(state) / "eda_facts.txt"
    facts_path.write_text(facts, encoding="utf-8")  # saved for debugging / checking the LLM

    insights = ask_llm(SYSTEM_PROMPT, facts)        # LLM turns numbers into plain English

    return {
        "eda_insights": insights.strip(),
        "logs": ["EDA: analyzed target balance, correlations and categories"],
    }