from app.graph.agents.planner import planner

# classification: Survived is 0/1
result = planner({"csv_path": "../sample_data/titanic.csv", "target": "Survived"})
print(result["task_type"])       # expect: classification
print(result["plan"])            # 4-6 numbered steps
print(result["logs"])            # ['Planner: classification task on 891 rows x 12 columns']

# regression: Fare has many distinct numbers
result = planner({"csv_path": "../sample_data/titanic.csv", "target": "Fare"})
print(result["task_type"])       # expect: regression