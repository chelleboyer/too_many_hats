"""Too Many Hats: one agent, swappable personas, one shared session state.

Each turn is one event: a hat tag was read, the hat was removed, or someone
asked a question. The graph updates session memory and writes `actions`, an
ordered list of ("say" | "move" | "pause", value) for an output adapter to play.
"""

import json
from pathlib import Path
from typing import TypedDict

from langchain_core.prompts import ChatPromptTemplate
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

HATS = json.loads((Path(__file__).parent / "hats.json").read_text())
FINALE = "Now I know what Todd feels like."

INTRO_PROMPT = ChatPromptTemplate.from_template(
    "You are currently acting as {active_persona}.\n"
    "Your role capabilities are {capabilities}.\n"
    "Your accumulated responsibilities are {responsibilities}.\n"
    "Your fatigue level is {fatigue_level} out of {threshold}.\n"
    "Introduce yourself and explain your role in one or two sentences.\n"
    "Acknowledge previous responsibilities as appropriate.\n"
    "Do not claim to have executed actions or deliver the finale."
)
QUESTION_PROMPT = ChatPromptTemplate.from_template(
    "You are currently acting as {active_persona}.\n"
    "Your role capabilities are {capabilities}.\n"
    "Answer this question in character, in one or two sentences, without "
    "claiming to have executed actions: {question}"
)


class HatState(TypedDict, total=False):
    # This turn's input
    tag: str  # hat tag just read; "" means the hat was removed
    question: str
    # Session memory
    active_hat: str
    active_persona: str
    capabilities: list[str]
    responsibilities: list[str]
    hat_history: list[str]
    switch_count: int
    fatigue_level: int
    finale_delivered: bool
    # This turn's output
    actions: list


def _phrase(items: list[str]) -> str:
    items = [item.lower() for item in items]
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def build_graph(threshold: int = 3, model=None, hats: dict = HATS):
    """Compile the graph. `model` is any LangChain chat model; None uses templates."""

    def route_event(state: HatState) -> str:
        if state.get("question"):
            return "answer_question"
        tag = state.get("tag")
        if not tag:
            return "remove_hat"
        if tag not in hats or tag == state.get("active_hat"):
            return END  # unknown tag or repeated read: state untouched
        return "load_persona"

    def load_persona(state: HatState) -> dict:
        hat = hats[state["tag"]]
        return {
            "active_hat": state["tag"],
            "active_persona": hat["persona"],
            "capabilities": hat["capabilities"],
        }

    def update_workload(state: HatState) -> dict:
        held = state.get("responsibilities", [])
        new = [c for c in state["capabilities"] if c not in held]
        return {
            "responsibilities": held + new,
            "hat_history": state.get("hat_history", []) + [state["active_hat"]],
            "switch_count": state.get("switch_count", 0) + 1,
        }

    def evaluate_fatigue(state: HatState) -> dict:
        fatigue = state["switch_count"]
        posture = "upright" if fatigue == 1 else "droop" if fatigue >= threshold else "head_tilt"
        return {"fatigue_level": fatigue, "actions": [("move", posture)]}

    def generate_response(state: HatState) -> dict:
        if model:
            text = (INTRO_PROMPT | model).invoke({**state, "threshold": threshold}).content
        else:
            text = f"I'm the {state['active_persona']}. I handle {_phrase(state['capabilities'])}."
            other = [r for r in state["responsibilities"] if r not in state["capabilities"]]
            if other and state["fatigue_level"] >= threshold:
                text += f" That's on top of {_phrase(other)}. Is there headcount for this?"
            elif other:
                text += f" Apparently, I'm still responsible for {_phrase(other)}."
            elif state["fatigue_level"] > 1:
                text += " Again."
        return {"actions": state["actions"] + [("say", text)]}

    def route_finale(state: HatState) -> str:
        due = state["fatigue_level"] >= threshold and not state.get("finale_delivered")
        return "deliver_finale" if due else END

    def deliver_finale(state: HatState) -> dict:
        finale = [("move", "lower_head"), ("pause", 3), ("say", FINALE)]
        return {"actions": state["actions"] + finale, "finale_delivered": True}

    def answer_question(state: HatState) -> dict:
        if not state.get("active_hat"):
            text = "I'm not wearing a hat. Give me a job first."
        elif model:
            text = (QUESTION_PROMPT | model).invoke(state).content
        else:
            text = (
                f"Speaking strictly as the {state['active_persona']}: "
                f"my remit is {_phrase(state['capabilities'])}."
            )
        return {"actions": [("say", text)]}

    def remove_hat(state: HatState) -> dict:
        return {"active_hat": "", "active_persona": "", "capabilities": []}

    graph = StateGraph(HatState)
    for node in (load_persona, update_workload, evaluate_fatigue, generate_response,
                 deliver_finale, answer_question, remove_hat):
        graph.add_node(node.__name__, node)

    graph.add_conditional_edges(START, route_event)
    graph.add_edge("load_persona", "update_workload")
    graph.add_edge("update_workload", "evaluate_fatigue")
    graph.add_edge("evaluate_fatigue", "generate_response")
    graph.add_conditional_edges("generate_response", route_finale)
    for node in ("deliver_finale", "answer_question", "remove_hat"):
        graph.add_edge(node, END)

    return graph.compile(checkpointer=InMemorySaver())


def step(graph, thread_id: str, tag: str = "", question: str = "") -> HatState:
    """Run one event through a session. No tag and no question means hat removed."""
    return graph.invoke(
        {"tag": tag, "question": question, "actions": []},
        {"configurable": {"thread_id": thread_id}},
    )
