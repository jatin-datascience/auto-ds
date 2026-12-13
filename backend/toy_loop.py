from langgraph.graph import StateGraph, START, END
from app.graph.state import AutoDSState
from app.graph.agents.critic import critic, route_after_critic


def fake_modeler(state: AutoDSState) -> dict:
    tuned = state.get("retry_count", 0) > 0        # same rule as the real Modeler
    f1 = 0.82 if tuned else 0.50                   # weak first, good after "tuning"
    return {
        "best_model": "RandomForest",
        "model_results": {
            "metric": "f1",
            "scores": {"RandomForest": {"accuracy": f1, "f1": f1}},
            "baseline": {"accuracy": 0.615, "f1": 0.47},
            "tuned": tuned,
        },
        "logs": [f"fake_modeler: tuned={tuned}, f1={f1}"],
    }


def fake_reporter(state: AutoDSState) -> dict:
    return {"report": "done", "logs": ["fake_reporter: writing report"]}


builder = StateGraph(AutoDSState)
builder.add_node("modeler", fake_modeler)
builder.add_node("critic", critic)                 # the REAL critic
builder.add_node("reporter", fake_reporter)

builder.add_edge(START, "modeler")
builder.add_edge("modeler", "critic")
builder.add_conditional_edges(                     # <-- the decision point
    "critic",                                      # after this node...
    route_after_critic,                            # ...call this router...
    {"modeler": "modeler", "reporter": "reporter"} # ...and map its answer to a node
)
builder.add_edge("reporter", END)
graph = builder.compile()

print(graph.get_graph().draw_mermaid())            # text diagram of the graph

start = {"task_type": "classification", "target": "Survived", "retry_count": 0}
for update in graph.stream(start, stream_mode="updates"):
    node = list(update)[0]                         # which node just finished
    print(f"{node:10} -> {update[node]['logs']}")
