import joblib
import numpy as np
from sklearn.dummy import DummyClassifier, DummyRegressor           # "dumb" baselines
from sklearn.linear_model import LogisticRegression, LinearRegression, Ridge
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.model_selection import GridSearchCV                    # try settings with cross-validation
from sklearn.metrics import (accuracy_score, f1_score,
                             r2_score, mean_absolute_error, mean_squared_error)
from app.graph.state import AutoDSState
from app.graph.utils import get_run_dir


def get_models(task_type: str, tuned: bool) -> dict:
    """Return {name: model}. 'tuned' = second attempt after the Critic asks for a retry."""
    if task_type == "classification":
        if not tuned:
            return {
                "LogisticRegression": LogisticRegression(max_iter=1000),   # max_iter: enough steps to converge
                "RandomForest": RandomForestClassifier(n_estimators=200, random_state=42, n_jobs=-1),  # n_jobs=-1: all CPU cores
            }
        return {
            "LogisticRegression": LogisticRegression(max_iter=1000, class_weight="balanced"),  # rare classes count more
            "RandomForest": GridSearchCV(
                RandomForestClassifier(random_state=42, class_weight="balanced", n_jobs=-1),
                param_grid={"n_estimators": [200, 400],          # number of trees
                            "max_depth": [None, 5, 10],          # how deep each tree can grow
                            "min_samples_leaf": [1, 3]},         # min rows in a leaf (bigger = less overfitting)
                cv=3, scoring="f1_weighted",                     # 3-fold CV on TRAIN data only
            ),
        }

    # regression
    if not tuned:
        return {
            "LinearRegression": LinearRegression(),
            "RandomForest": RandomForestRegressor(n_estimators=200, random_state=42, n_jobs=-1),
        }
    return {
        "Ridge": Ridge(alpha=1.0),                               # linear model with a penalty against overfitting
        "RandomForest": GridSearchCV(
            RandomForestRegressor(random_state=42, n_jobs=-1),
            param_grid={"n_estimators": [200, 400], "max_depth": [None, 5, 10], "min_samples_leaf": [1, 3]},
            cv=3, scoring="r2",
        ),
    }


def evaluate(task_type: str, y_true, y_pred) -> dict:
    """Score predictions against the real answers."""
    if task_type == "classification":
        return {
            "accuracy": round(accuracy_score(y_true, y_pred), 4),                 # % correct
            "f1": round(f1_score(y_true, y_pred, average="weighted"), 4),         # balances precision & recall
        }
    return {
        "r2": round(r2_score(y_true, y_pred), 4),                                 # 1.0 = perfect
        "mae": round(mean_absolute_error(y_true, y_pred), 4),                     # average absolute error
        "rmse": round(float(np.sqrt(mean_squared_error(y_true, y_pred))), 4),     # punishes big errors more
    }


def top_features(model, columns, n: int = 8) -> dict:
    """Which features mattered most to the model."""
    if hasattr(model, "feature_importances_"):                  # tree models
        values = model.feature_importances_
    elif hasattr(model, "coef_"):                               # linear models
        values = np.abs(np.atleast_2d(model.coef_)).mean(axis=0)  # size of each weight (avg over classes)
    else:
        return {}
    ranked = sorted(zip(columns, values), key=lambda pair: pair[1], reverse=True)[:n]  # biggest first
    return {name: round(float(value), 4) for name, value in ranked}



def modeler(state: AutoDSState) -> dict:
    data = joblib.load(state["features_path"])                  # output of the Feature Engineer
    X_train, X_test = data["X_train"], data["X_test"]
    y_train, y_test = data["y_train"], data["y_test"]

    task_type = state["task_type"]
    tuned = state.get("retry_count", 0) > 0                     # Critic asked for a retry?
    metric = "f1" if task_type == "classification" else "r2"    # how we pick the winner

    # 1) baseline: the score to beat
    baseline = DummyClassifier(strategy="most_frequent") if task_type == "classification" \
        else DummyRegressor(strategy="mean")
    baseline.fit(X_train, y_train)
    baseline_scores = evaluate(task_type, y_test, baseline.predict(X_test))

    # 2) train and score every candidate on the SAME test set
    scores, fitted = {}, {}
    for name, model in get_models(task_type, tuned).items():
        model.fit(X_train, y_train)
        scores[name] = evaluate(task_type, y_test, model.predict(X_test))
        fitted[name] = model

    # 3) pick the winner
    best_name = max(scores, key=lambda name: scores[name][metric])
    best = fitted[best_name]
    best_params = {}
    if isinstance(best, GridSearchCV):                          # unwrap the grid search
        best_params = best.best_params_                         # the winning settings
        best = best.best_estimator_                             # the actual trained model

    joblib.dump(best, get_run_dir(state) / "best_model.joblib") # save for future predictions

    results = {
        "metric": metric,
        "scores": scores,                                       # {model_name: {metric: value}}
        "baseline": baseline_scores,
        "top_features": top_features(best, X_train.columns),
        "tuned": tuned,
        "best_params": best_params,
    }
    label = " (tuned retry)" if tuned else ""
    return {
        "model_results": results,
        "best_model": best_name,
        "logs": [f"Modeler{label}: best = {best_name} with {metric} = {scores[best_name][metric]}"],
    }