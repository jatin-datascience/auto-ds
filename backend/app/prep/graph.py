"""Wire the Data Prep agents into a LangGraph StateGraph."""
from langgraph.graph import StateGraph, START, END
from app.prep.agents import (PrepState, loader, profiler, request_reader, route_after_reader,
                             llm_planner, plan_checker, column_fixer, row_filter, exporter)


def build_prep_graph():
    g = StateGraph(PrepState)
    for name, fn in [("loader", loader), ("profiler", profiler), ("request_reader", request_reader),
                     ("llm_planner", llm_planner), ("plan_checker", plan_checker),
                     ("column_fixer", column_fixer), ("row_filter", row_filter), ("exporter", exporter)]:
        g.add_node(name, fn)

    g.add_edge(START, "loader")
    g.add_edge("loader", "profiler")
    g.add_edge("profiler", "request_reader")
    # the "filter" before Gemini: simple requests skip the LLM completely
    g.add_conditional_edges("request_reader", route_after_reader,
                            {"llm_planner": "llm_planner", "plan_checker": "plan_checker"})
    g.add_edge("llm_planner", "plan_checker")
    g.add_edge("plan_checker", "column_fixer")
    g.add_edge("column_fixer", "row_filter")
    g.add_edge("row_filter", "exporter")
    g.add_edge("exporter", END)
    return g.compile()


prep_graph = build_prep_graph()
