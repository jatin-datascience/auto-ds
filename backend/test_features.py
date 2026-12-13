import joblib
from app.graph.agents.features import feature_engineer

state = {
    "run_id": "test",
    "clean_path": "data/runs/test/clean.csv",
    "target": "Survived",
    "task_type": "classification",
}
result = feature_engineer(state)
print(result["feature_notes"])
print(result["logs"])

data = joblib.load(result["features_path"])          # open what the Modeler will receive
print("X_train:", data["X_train"].shape, "X_test:", data["X_test"].shape)
print("Columns:", data["X_train"].columns.tolist())
print("Class labels:", data["class_labels"])
print("Train class ratio:", data["y_train"].value_counts(normalize=True).round(3).to_dict())
print("Test class ratio: ", data["y_test"].value_counts(normalize=True).round(3).to_dict())
print("Scaled Age (train) mean/std:", round(data["X_train"]["Age"].mean(), 3), round(data["X_train"]["Age"].std(), 3))
print("Scaled Age (test)  mean/std:", round(data["X_test"]["Age"].mean(), 3), round(data["X_test"]["Age"].std(), 3))