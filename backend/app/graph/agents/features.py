import joblib                                       # save/load Python objects to a file
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler    # (x - mean) / std
from app.graph.state import AutoDSState
from app.graph.llm import ask_llm
from app.graph.utils import get_run_dir

MAX_CATEGORIES = 10                                 # keep at most 10 categories per text column

SYSTEM_PROMPT = """You are a machine learning engineer.
Explain the feature engineering steps below to a junior data scientist in 2 short sentences (under 50 words).
Say why each step helps the model. Do not invent steps that are not listed."""

def limit_categories(X: pd.DataFrame, cat_cols: list[str], notes: list[str]) -> None:
    """Replace rare values with 'Other' so one-hot encoding stays small. Changes X in place."""
    for col in cat_cols:
        if X[col].nunique() > MAX_CATEGORIES:
            top = X[col].value_counts().index[:MAX_CATEGORIES]   # the 10 most common values
            X[col] = X[col].where(X[col].isin(top), "Other")     # keep if in top, else "Other"
            notes.append(f"Grouped rare values of '{col}' into 'Other' (kept top {MAX_CATEGORIES})")


def feature_engineer(state: AutoDSState) -> dict:
    df = pd.read_csv(state["clean_path"])
    target, task_type = state["target"], state["task_type"]
    notes = []                                       # record of every step

    y = df[target]                                   # what we predict
    X = df.drop(columns=[target])                    # everything else = features

    # Guardrail: the Cleaner may drop every other column (IDs, free text, mostly-empty).
    # With 0 features a model has nothing to learn from, and sklearn would crash with a
    # confusing error. Stop here with a message the user can actually act on.
    if X.shape[1] == 0:
        raise ValueError(
            f"No usable feature columns left to predict '{target}': the Cleaner dropped "
            "all other columns (IDs, free text or mostly empty - see the log). "
            "Upload a dataset with more informative columns, or pick a different target."
        )

    class_labels = None                              # stays None for regression
    if task_type == "classification":
        codes, uniques = pd.factorize(y, sort=True)  # e.g. ["no","yes"] -> 0, 1
        y = pd.Series(codes, index=df.index)
        class_labels = [str(u) for u in uniques]     # remember the real names for the report
        notes.append(f"Encoded target classes {class_labels} as 0..{len(class_labels) - 1}")

    cat_cols = X.select_dtypes(exclude="number").columns.tolist()  # text/bool columns
    num_cols = X.select_dtypes("number").columns.tolist()          # numeric columns
    X[num_cols] = X[num_cols].astype(float)          # floats, so scaled values fit without dtype warnings

    limit_categories(X, cat_cols, notes)
    if cat_cols:
        X = pd.get_dummies(X, columns=cat_cols, dtype=int)  # Sex -> Sex_female, Sex_male (0/1)
        notes.append(f"One-hot encoded {cat_cols} -> {X.shape[1]} total features")




    # stratify keeps class ratios equal in train/test; needs at least 2 rows per class
    stratify = y if task_type == "classification" and y.value_counts().min() >= 2 else None
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=stratify  # random_state = same split every run
    )
    X_train, X_test = X_train.copy(), X_test.copy()  # real copies -> no SettingWithCopy warnings
    notes.append(
        f"Split into {len(X_train)} train / {len(X_test)} test rows (80/20"
        f"{', stratified' if stratify is not None else ''})"
    )

    if num_cols:
        scaler = StandardScaler()
        X_train[num_cols] = scaler.fit_transform(X_train[num_cols])  # LEARN mean/std from train only
        X_test[num_cols] = scaler.transform(X_test[num_cols])        # APPLY train's mean/std to test
        notes.append(f"Scaled numeric columns {num_cols} (fit on train only to avoid leakage)")

    features_path = get_run_dir(state) / "features.joblib"
    joblib.dump(                                     # all pieces in one file for the Modeler
        {"X_train": X_train, "X_test": X_test,
         "y_train": y_train, "y_test": y_test,
         "class_labels": class_labels},
        features_path,
    )

    explanation = ask_llm(SYSTEM_PROMPT, "\n".join(notes))  # plain-English summary for the report

    return {
        "features_path": str(features_path),
        "feature_notes": "\n".join(notes) + "\n\n" + explanation.strip(),
        "logs": [f"Feature Engineer: {X_train.shape[1]} features, "
                 f"{len(X_train)} train / {len(X_test)} test rows"],
    }