import operator                                   # gives us operator.add (joins two lists)
from typing import TypedDict, Annotated           # TypedDict = dict with known keys; Annotated = attach extra info
from langgraph.graph import StateGraph, START, END  # graph builder + special start/end markers


class ToyState(TypedDict):                        # the shape of our "clipboard"
    number: int                                   # normal key: a new value REPLACES the old one
    logs: Annotated[list[str], operator.add]      # reducer key: new list is ADDED to the old list

def doubler(state: ToyState) -> dict:             # a node receives the full State
    new = state["number"] * 2                     # read from State, do some work
    return {                                      # return ONLY the keys you changed
        "number": new,                            # replaces number
        "logs": [f"doubler: {state['number']} -> {new}"],  # gets appended to logs
    }


def adder(state: ToyState) -> dict:
    new = state["number"] + 10
    return {
        "number": new,
        "logs": [f"adder: {state['number']} -> {new}"],
    }


builder = StateGraph(ToyState)                    # create a graph that carries ToyState
builder.add_node("doubler", doubler)              # register a node: (name, function)
builder.add_node("adder", adder)

builder.add_edge(START, "doubler")                # the run begins at doubler
builder.add_edge("doubler", "adder")              # after doubler, go to adder
builder.add_edge("adder", END)                    # after adder, stop

graph = builder.compile()                         # check the wiring and make it runnable

# 1) invoke = run everything, return only the FINAL state
result = graph.invoke({"number": 5, "logs": []})
print("FINAL:", result)

# 2) stream = get an update AFTER EACH NODE finishes (this is how we'll show live progress!)
for update in graph.stream({"number": 5, "logs": []}, stream_mode="updates"):
    print("STEP:", update)                        # {node_name: what_that_node_returned}