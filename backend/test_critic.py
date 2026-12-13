from app.graph.agents.modeler import modeler
from app.graph.agents.critic import critic, route_after_critic

state = {"run_id": "test", "features_path": "data/runs/test/features.joblib",
         "task_type": "classification", "target": "Survived", "retry_count": 0}
state.update(modeler(state))                       # merge Modeler output into state (like LangGraph does)
state.update(critic(state))
print(state["critique"])
print("Next node:", route_after_critic(state))     # expect: reporter (Titanic F1 ~0.8 is good)
