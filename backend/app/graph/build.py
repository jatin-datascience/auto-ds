from langgraph.graph import StateGraph, START, END
from app.graph.state import AutoDSState
from app.graph.agents.planner import planner
from app.graph.agents.cleaner import cleaner
from app.graph.agents.eda import eda
from app.graph.agents.features import feature_engineer
from app.graph.agents.modeler import modeler
from app.graph.agents.critic import critic, route_after_critic
from app.graph.agents.reporter import reporter


def build_graph():
    """Wire the 7 agents into one LangGraph pipeline."""
    builder = StateGraph(AutoDSState)                # every node reads/writes AutoDSState

    # nodes: (name used in edges, function)
    builder.add_node("planner", planner)
    builder.add_node("cleaner", cleaner)
    builder.add_node("eda", eda)
    builder.add_node("feature_engineer", feature_engineer)
    builder.add_node("modeler", modeler)
    builder.add_node("critic", critic)
    builder.add_node("reporter", reporter)

    # straight line: Planner -> Cleaner -> EDA -> Feature Engineer -> Modeler -> Critic
    builder.add_edge(START, "planner")
    builder.add_edge("planner", "cleaner")
    builder.add_edge("cleaner", "eda")
    builder.add_edge("eda", "feature_engineer")
    builder.add_edge("feature_engineer", "modeler")
    builder.add_edge("modeler", "critic")

    # decision point: Critic -> back to Modeler (retry) or on to Report Writer
    builder.add_conditional_edges(
        "critic",
        route_after_critic,
        {"modeler": "modeler", "reporter": "reporter"},
    )
    builder.add_edge("reporter", END)

    return builder.compile()


graph = build_graph()                                # built once when the module is imported
