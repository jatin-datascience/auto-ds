from app.graph.state import AutoDSState
from app.graph.llm import ask_llm
from app.graph.utils import get_run_dir

SYSTEM_PROMPT = """You are a senior data scientist writing for a business audience.
Using ONLY the facts provided, write exactly two Markdown sections:
## Executive Summary
(2-3 short sentences: the task, the best model and its score vs the baseline, the main drivers)
## Recommendations
(2 short bullet points, max 15 words each: practical next steps)
Do NOT invent numbers. Do NOT add any other sections. Be brief: the whole reply must be under 100 words."""


def as_bullets(text: str) -> str:
    """Turn 'line1\\nline2' into a Markdown bullet list (single newlines don't render as breaks)."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return "\n".join(line if line.startswith("- ") else f"- {line}" for line in lines) or "- (none)"


def results_table(results: dict) -> str:
    """Markdown table: one row per model + the dummy baseline."""
    metric_names = list(results["baseline"].keys())          # e.g. ["accuracy", "f1"]
    header = "| Model | " + " | ".join(metric_names) + " |"
    divider = "|" + "---|" * (len(metric_names) + 1)
    rows = [
        f"| {name} | " + " | ".join(str(scores[m]) for m in metric_names) + " |"
        for name, scores in results["scores"].items()
    ]
    rows.append("| Baseline (dummy) | " + " | ".join(str(results["baseline"][m]) for m in metric_names) + " |")
    return "\n".join([header, divider, *rows])


def features_table(top: dict) -> str:
    """Markdown table of the most important features."""
    if not top:
        return "_Not available for this model._"
    lines = ["| Feature | Importance |", "|---|---|"]
    lines += [f"| {name} | {value} |" for name, value in top.items()]
    return "\n".join(lines)


def reporter(state: AutoDSState) -> dict:
    results = state["model_results"]
    best = state["best_model"]
    metric = results["metric"]
    target, task_type = state["target"], state["task_type"]

    # 1) facts for the LLM (grounding: it may only use these)
    facts = (
        f"Task: {task_type}, predicting '{target}'.\n"
        f"Plan: {state.get('plan')}\n"
        f"Cleaning: {state.get('cleaning_notes')}\n"
        f"EDA insights: {state.get('eda_insights')}\n"
        f"Best model: {best} with {metric}={results['scores'][best][metric]} "
        f"(baseline {metric}={results['baseline'][metric]})\n"
        f"All scores: {results['scores']}\n"
        f"Top features: {results['top_features']}\n"
        f"Critic review: {state.get('critique')}"
    )
    summary = ask_llm(SYSTEM_PROMPT, facts).strip()      # LLM writes only summary + recommendations

    # 2) Python builds everything else (tables never go through the LLM -> numbers stay exact)
    tuned_note = " · tuned after Critic retry" if results.get("tuned") else ""
    report = f"""# AutoDS Report: predicting `{target}`

{summary}

## 1. Plan
{state.get('plan', '')}

## 2. Data Cleaning
{as_bullets(state.get('cleaning_notes', ''))}

## 3. Exploratory Data Analysis
{state.get('eda_insights', '')}

## 4. Feature Engineering
{as_bullets(state.get('feature_notes', ''))}

## 5. Model Results
Task: **{task_type}** · Best model: **{best}** · Selected by **{metric}**{tuned_note}

{results_table(results)}

### Top features ({best})
{features_table(results.get('top_features', {}))}

## 6. Critic Review
{state.get('critique', '')}
"""

    report_path = get_run_dir(state) / "report.md"
    report_path.write_text(report, encoding="utf-8")      # open it in VS Code with Markdown preview

    return {
        "report": report,
        "logs": [f"Report Writer: report ready ({len(report.split())} words)"],
    }
