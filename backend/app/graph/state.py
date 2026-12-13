import operator
from typing import TypedDict, Annotated


class AutoDSState(TypedDict, total=False):       # total=False: every key is optional,
                                                  # because agents fill them in one by one
    # ---- inputs (set by the API when the user uploads) ----
    run_id: str                                   # unique id for this run
    csv_path: str                                 # where the uploaded CSV is saved
    target: str                                   # column the user wants to predict

    # ---- Planner ----
    task_type: str                                # "classification" or "regression"
    plan: str                                     # short plan written by the LLM

    # ---- Cleaner ----
    clean_path: str                               # path of the cleaned CSV
    cleaning_notes: str                           # what was cleaned and why

    # ---- EDA ----
    eda_insights: str                             # key findings in plain English

    # ---- Feature Engineer ----
    features_path: str                            # where the ready-to-train data is saved
    feature_notes: str                            # what encoding/scaling was done

    # ---- Modeler ----
    model_results: dict                           # e.g. {"RandomForest": 0.82, "LogisticRegression": 0.79}
    best_model: str                               # name of the winning model

    # ---- Critic ----
    critique: str                                 # the critic's verdict and reasoning
    critic_verdict: str                           # "accept" or "retry" -> read by the router
    retry_count: int                              # how many times we've retried modeling (max 1)

    # ---- Report Writer ----
    report: str                                   # final Markdown report

    # ---- progress (shown live in the UI) ----
    logs: Annotated[list[str], operator.add]      # every agent APPENDS messages here