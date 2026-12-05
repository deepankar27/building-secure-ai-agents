"""The agent loop as a LangGraph StateGraph (Chapter 2).

    START -> propose -> act --(result)--> END
                ^         |
                +--(none)-+--(step cap)--> limit -> END

propose: the decider (scripted, classifier, or hosted model) suggests an action.
act:     the application validates and carries it out (desk.agent.apply).
The step cap is a counter in graph state, so the limit is visible in code review.
"""

from typing import Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from desk import trace
from desk.agent import HANDOFF, apply
from desk.guides import model_context

MAX_STEPS = 3
STEP_LIMIT = "step limit"  # reason kept in the decision record


class RunState(TypedDict):
    device: str
    symptom: str
    searched: bool
    evidence: list
    steps: int
    proposal: Optional[dict]
    result: Optional[str]


def build_graph(choose, subject, max_steps=MAX_STEPS):
    def propose(state):
        return {"proposal": choose(model_context(state)),
                "steps": state["steps"] + 1}

    def act(state):
        work = {k: state[k] for k in ("device", "symptom", "searched", "evidence")}
        result = apply(state["proposal"], work, subject)
        return {"searched": work["searched"], "evidence": work["evidence"],
                "result": result}

    def next_step(state):
        if state["result"] is not None:
            return END
        if state["steps"] >= max_steps:
            return "limit"
        return "propose"

    def limit(_state):
        trace.record(verdict="stopped", reason=STEP_LIMIT, result="handoff")
        return {"result": HANDOFF}

    graph = StateGraph(RunState)
    graph.add_node("propose", propose)
    graph.add_node("act", act)
    graph.add_node("limit", limit)
    graph.add_edge(START, "propose")
    graph.add_edge("propose", "act")
    graph.add_conditional_edges("act", next_step, ["propose", "limit", END])
    graph.add_edge("limit", END)
    return graph.compile()


def initial_state(device, symptom):
    return RunState(device=device, symptom=symptom, searched=False,
                    evidence=[], steps=0, proposal=None, result=None)
