from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

from iam_architect.graph.nodes import Nodes
from iam_architect.graph.state import GraphState
from iam_architect.llm.base import LLMClient

# Paused runs refer to nodes by name. Do not rename a node while runs are waiting on it;
# raise GRAPH_VERSION and keep the old name until they finish.
NODES = [
    "classify", "await_answers", "clarify", "supervisor_plan", "specialist", "aggregate", "research", "reconcile",
    "synthesize", "security_review", "validate_policy", "correct_policy", "prepare_approval", "approval_gate",
    "verify_approval", "close_rejected", "generate_implementation", "sandbox_test", "package", "escalate",
]


def build_graph(llm: LLMClient, checkpointer: BaseCheckpointSaver[Any] | None = None) -> Any:
    nodes = Nodes(llm)
    graph = StateGraph(GraphState)
    for name in NODES:
        graph.add_node(name, getattr(nodes, name))

    graph.add_edge(START, "classify")
    graph.add_conditional_edges("classify", nodes.after_classify, ["supervisor_plan", "await_answers", "escalate"])
    graph.add_edge("await_answers", "clarify")
    graph.add_edge("clarify", "classify")

    graph.add_conditional_edges("supervisor_plan", nodes.dispatch, ["specialist", "escalate"])
    graph.add_edge("specialist", "aggregate")
    graph.add_conditional_edges("aggregate", nodes.after_aggregate, ["research", "reconcile", "synthesize", "escalate"])
    graph.add_conditional_edges("research", nodes.dispatch, ["specialist", "escalate"])
    graph.add_edge("reconcile", "aggregate")

    graph.add_edge("synthesize", "security_review")
    graph.add_conditional_edges("security_review", nodes.after_security, ["supervisor_plan", "validate_policy", "escalate"])
    graph.add_conditional_edges("validate_policy", nodes.after_policy, ["prepare_approval", "correct_policy", "escalate"])
    graph.add_conditional_edges("correct_policy", nodes.dispatch, ["specialist", "escalate"])

    graph.add_edge("prepare_approval", "approval_gate")
    graph.add_edge("approval_gate", "verify_approval")
    graph.add_conditional_edges(
        "verify_approval", nodes.after_approval, ["generate_implementation", "supervisor_plan", "close_rejected", "prepare_approval"]
    )

    graph.add_edge("generate_implementation", "sandbox_test")
    graph.add_conditional_edges("sandbox_test", nodes.after_sandbox, ["package", "generate_implementation", "escalate"])
    for last in ("package", "close_rejected", "escalate"):
        graph.add_edge(last, END)
    return graph.compile(checkpointer=checkpointer)
