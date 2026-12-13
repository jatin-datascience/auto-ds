from app.graph.state import AutoDSState
from app.graph.llm import ask_json

MAX_RETRIES = 1                                    # at most ONE retry -> no infinite loops
GOOD_ENOUGH = {"f1": 0.70, "r2": 0.50}             # simple quality bar per metric

SYSTEM_PROMPT = """You are a strict but practical machine learning reviewer.
You receive model scores on a held-out test set, a dumb baseline, and the task.
Decide if the best model is good enough to report, or if we should retry with tuned models
(class weights + hyperparameter search). Only ask for a retry if tuning is likely to help noticeably.
STRICT RULE: if the best score already meets the quality bar, reply "accept" (do not retry just because the model is untuned).
Reply ONLY with JSON: {"verdict": "accept" or "retry", "reason": "1-2 short sentences citing the numbers"}"""


def critic(state: AutoDSState) -> dict:
    results = state["model_results"]               # written by the Modeler
    metric = results["metric"]                     # "f1" or "r2"
    best_name = state["best_model"]
    best_score = results["scores"][best_name][metric]
    baseline_score = results["baseline"][metric]
    retry_count = state.get("retry_count", 0)

    # rule-based suggestion: below the quality bar -> retry
    rule_verdict = "retry" if best_score < GOOD_ENOUGH[metric] else "accept"

    user_prompt = (
        f"Task: {state.get('task_type')}, target: {state.get('target')}\n"
        f"Metric used to pick the best model: {metric}\n"
        f"All model scores: {results['scores']}\n"
        f"Baseline (dummy) scores: {results['baseline']}\n"
        f"Best: {best_name} with {metric}={best_score} (baseline {baseline_score})\n"
        f"Already tuned: {results.get('tuned', False)}\n"
        f"A simple rule suggests: {rule_verdict} (quality bar: {metric} >= {GOOD_ENOUGH[metric]})"
    )
    fallback = {"verdict": rule_verdict, "reason": f"Rule-based decision: {metric}={best_score}."}
    answer = ask_json(SYSTEM_PROMPT, user_prompt, fallback)

    verdict = answer.get("verdict")
    if verdict not in ("accept", "retry"):         # validate: only 2 allowed values
        verdict = rule_verdict
    reason = str(answer.get("reason", ""))

    # GUARDRAIL: the retry limit wins over the LLM
    if verdict == "retry" and retry_count >= MAX_RETRIES:
        verdict = "accept"
        reason += f" (Retry limit of {MAX_RETRIES} reached, so we accept the best model so far.)"

    update = {
        "critic_verdict": verdict,
        "critique": f"{verdict.upper()}: {reason}",
        "logs": [f"Critic: {verdict} - {best_name} {metric}={best_score} vs baseline {baseline_score}"],
    }
    if verdict == "retry":
        update["retry_count"] = retry_count + 1    # Modeler will see this and use tuned models
    return update


def route_after_critic(state: AutoDSState) -> str:
    """Conditional edge: return the NAME of the next node."""
    if state.get("critic_verdict") == "retry":
        return "modeler"                           # go back and train tuned models
    return "reporter"                              # move on to write the report
