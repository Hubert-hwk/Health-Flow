"""End-to-end medical consultation graph."""

from __future__ import annotations

import asyncio
import threading
import time
from typing import Any, AsyncIterator, Dict, List, Optional, TypedDict

from langgraph.graph import END, StateGraph

from app.agent.dynamic_router import route as router_route
from app.agent.recursive_feedback import validate_and_refine
from app.agent.specialist_agents import run_specialist_agent, stream_specialist_agent
from app.config import get_settings


class MedicalGraphState(TypedDict):
    user_query: str
    patient_id: Optional[str]
    session_id: Optional[str]
    conversation_history: List[Dict[str, str]]
    pre_routed: Optional[Dict[str, Any]]
    routed_department: str
    intent_distribution: Dict[str, float]
    reasoning: str
    confidence: float
    low_confidence: bool
    human_review_required: bool
    risk_level: str
    retrieved_docs: List[Dict[str, Any]]
    rag_context: str
    response: str
    refined_response: str
    feedback_applied: bool
    recursion_depth: int
    evidence_score: Optional[float]
    contradictions: List[str]
    agent_used: str
    stage_timings_ms: Dict[str, float]
    error: Optional[str]


def create_medical_graph():
    graph = StateGraph(MedicalGraphState)
    graph.add_node("route", routing_node)
    graph.add_node("retrieve", retrieval_node)
    graph.add_node("generate", generation_node)
    graph.add_node("validate", validation_node)
    graph.add_edge("route", "retrieve")
    graph.add_edge("retrieve", "generate")
    graph.add_edge("generate", "validate")
    graph.add_edge("validate", END)
    graph.set_entry_point("route")
    return graph.compile()


_medical_graph = None


def get_medical_graph():
    global _medical_graph
    if _medical_graph is None:
        _medical_graph = create_medical_graph()
    return _medical_graph


def _record_timing(state: MedicalGraphState, stage: str, start: float) -> None:
    timings = dict(state.get("stage_timings_ms") or {})
    timings[stage] = round((time.perf_counter() - start) * 1000.0, 2)
    state["stage_timings_ms"] = timings


def routing_node(state: MedicalGraphState) -> MedicalGraphState:
    t0 = time.perf_counter()
    pre_routed = state.get("pre_routed")
    if pre_routed:
        # chat 端点已先算过路由，直接复用，避免同一请求打两次 LLM 分类
        for key in (
            "routed_department", "intent_distribution", "reasoning", "confidence",
            "low_confidence", "human_review_required", "risk_level",
        ):
            state[key] = pre_routed.get(key, state.get(key))
        state["error"] = None
        _record_timing(state, "route", t0)
        return state
    try:
        result = router_route(state["user_query"], state.get("patient_id"))
        for key in (
            "routed_department", "intent_distribution", "reasoning", "confidence",
            "low_confidence", "human_review_required", "risk_level",
        ):
            state[key] = result.get(key, state.get(key))
        state["error"] = None
    except Exception as exc:
        state.update(
            {
                "routed_department": "全科",
                "intent_distribution": {"全科": 1.0},
                "reasoning": "路由服务不可用，已降级到全科辅助模式",
                "confidence": 0.0,
                "low_confidence": True,
                "human_review_required": True,
                "risk_level": "unknown",
                "error": str(exc),
            }
        )
    _record_timing(state, "route", t0)
    return state


def retrieval_node(state: MedicalGraphState) -> MedicalGraphState:
    t0 = time.perf_counter()
    try:
        from app.service.medical_rag import get_medical_rag_service

        results, context = get_medical_rag_service().retrieve_and_build_context(
            state["user_query"], state.get("routed_department")
        )
        state["retrieved_docs"] = results
        state["rag_context"] = context
        state["error"] = None
    except Exception as exc:
        state["retrieved_docs"] = []
        state["rag_context"] = ""
        state["error"] = str(exc)
    _record_timing(state, "retrieve", t0)
    return state


def generation_node(state: MedicalGraphState) -> MedicalGraphState:
    t0 = time.perf_counter()
    try:
        response = run_specialist_agent(
            state["user_query"],
            state.get("routed_department", "全科"),
            state.get("rag_context", ""),
            state.get("conversation_history", []),
            human_review_required=state.get("human_review_required", False),
        )
        state["response"] = response
        state["refined_response"] = response
        state["agent_used"] = f"{state.get('routed_department', '全科')}SpecialistAgent"
        state["error"] = None
    except Exception as exc:
        state["response"] = "当前模型服务不可用，暂时无法生成回答。请稍后重试。"
        state["refined_response"] = state["response"]
        state["agent_used"] = "FallbackSafetyAgent"
        state["error"] = str(exc)
    _record_timing(state, "generate", t0)
    return state


def validation_node(state: MedicalGraphState) -> MedicalGraphState:
    t0 = time.perf_counter()
    result = validate_and_refine(
        response=state.get("response", ""),
        conversation_history=state.get("conversation_history", []),
        max_recursion=get_settings().MAX_RECURSION,
        evidence=state.get("retrieved_docs", []),
    )
    state["refined_response"] = result["refined_response"]
    state["feedback_applied"] = result["feedback_applied"]
    state["recursion_depth"] = result["recursion_depth"]
    state["evidence_score"] = result.get("evidence_score")
    state["contradictions"] = result.get("contradictions", [])
    _record_timing(state, "validate", t0)
    return state


async def run_medical_query(
    user_query: str,
    patient_id: Optional[str] = None,
    session_id: Optional[str] = None,
    conversation_history: Optional[List[Dict[str, str]]] = None,
    pre_routed: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    initial_state: MedicalGraphState = {
        "user_query": user_query,
        "patient_id": patient_id,
        "session_id": session_id,
        "conversation_history": conversation_history or [],
        "pre_routed": pre_routed,
        "routed_department": "全科",
        "intent_distribution": {},
        "reasoning": "",
        "confidence": 0.0,
        "low_confidence": False,
        "human_review_required": False,
        "risk_level": "normal",
        "retrieved_docs": [],
        "rag_context": "",
        "response": "",
        "refined_response": "",
        "feedback_applied": False,
        "recursion_depth": 0,
        "evidence_score": None,
        "contradictions": [],
        "agent_used": "",
        "stage_timings_ms": {},
        "error": None,
    }
    result = await asyncio.to_thread(get_medical_graph().invoke, initial_state)
    return {
        "response": result["refined_response"],
        "department": result["routed_department"],
        "agent_used": result["agent_used"],
        "intent_distribution": result["intent_distribution"],
        "reasoning": result["reasoning"],
        "confidence": result["confidence"],
        "low_confidence": result["low_confidence"],
        "human_review_required": result["human_review_required"],
        "risk_level": result["risk_level"],
        "retrieved_docs": result["retrieved_docs"],
        "feedback_applied": result["feedback_applied"],
        "recursion_depth": result["recursion_depth"],
        "evidence_score": result["evidence_score"],
        "contradictions": result["contradictions"],
        "stage_timings_ms": result.get("stage_timings_ms", {}),
        "error": result["error"],
    }


async def stream_medical_query(
    user_query: str,
    patient_id: Optional[str] = None,
    session_id: Optional[str] = None,
    conversation_history: Optional[List[Dict[str, str]]] = None,
    pre_routed: Optional[Dict[str, Any]] = None,
) -> AsyncIterator[Dict[str, Any]]:
    """
    分阶段真流式执行医疗问答：
    route -> retrieval -> token 级 delta -> validate -> result。
    """
    state: MedicalGraphState = {
        "user_query": user_query,
        "patient_id": patient_id,
        "session_id": session_id,
        "conversation_history": conversation_history or [],
        "pre_routed": pre_routed,
        "routed_department": "全科",
        "intent_distribution": {},
        "reasoning": "",
        "confidence": 0.0,
        "low_confidence": False,
        "human_review_required": False,
        "risk_level": "normal",
        "retrieved_docs": [],
        "rag_context": "",
        "response": "",
        "refined_response": "",
        "feedback_applied": False,
        "recursion_depth": 0,
        "evidence_score": None,
        "contradictions": [],
        "agent_used": "",
        "stage_timings_ms": {},
        "error": None,
    }

    state = await asyncio.to_thread(routing_node, state)
    state = await asyncio.to_thread(retrieval_node, state)
    yield {
        "type": "retrieval",
        "count": len(state["retrieved_docs"]),
        "retrieved_docs": state["retrieved_docs"],
    }

    t_gen = time.perf_counter()
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()
    department = state.get("routed_department", "全科")

    def _produce_tokens() -> None:
        try:
            for chunk in stream_specialist_agent(
                state["user_query"],
                department,
                state.get("rag_context", ""),
                state.get("conversation_history", []),
                human_review_required=state.get("human_review_required", False),
            ):
                if chunk:
                    loop.call_soon_threadsafe(queue.put_nowait, ("delta", chunk))
            loop.call_soon_threadsafe(queue.put_nowait, ("end", None))
        except Exception as exc:
            loop.call_soon_threadsafe(queue.put_nowait, ("error", exc))

    worker = threading.Thread(target=_produce_tokens, daemon=True)
    worker.start()

    chunks: List[str] = []
    stream_failed = False
    while True:
        kind, payload = await queue.get()
        if kind == "delta":
            chunks.append(payload)
            yield {"type": "delta", "content": payload}
        elif kind == "error":
            stream_failed = True
            state["error"] = str(payload)
            break
        else:
            break

    if stream_failed and not chunks:
        fallback = "当前模型服务不可用，暂时无法生成回答。请稍后重试。"
        state["response"] = fallback
        state["refined_response"] = fallback
        state["agent_used"] = "FallbackSafetyAgent"
        yield {"type": "delta", "content": fallback}
    else:
        raw_reply = "".join(chunks)
        state["response"] = raw_reply
        state["refined_response"] = raw_reply
        state["agent_used"] = f"{department}SpecialistAgent"

    _record_timing(state, "generate", t_gen)
    state = await asyncio.to_thread(validation_node, state)
    yield {
        "type": "result",
        "raw_streamed": "".join(chunks),
        "result": {
            "response": state["refined_response"],
            "department": state["routed_department"],
            "agent_used": state["agent_used"],
            "intent_distribution": state["intent_distribution"],
            "reasoning": state["reasoning"],
            "confidence": state["confidence"],
            "low_confidence": state["low_confidence"],
            "human_review_required": state["human_review_required"],
            "risk_level": state["risk_level"],
            "retrieved_docs": state["retrieved_docs"],
            "feedback_applied": state["feedback_applied"],
            "recursion_depth": state["recursion_depth"],
            "evidence_score": state["evidence_score"],
            "contradictions": state["contradictions"],
            "stage_timings_ms": state.get("stage_timings_ms", {}),
            "error": state["error"],
        },
    }
