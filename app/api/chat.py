"""Chat, routing and safety endpoints."""

from __future__ import annotations

import asyncio
import json
import time
from typing import AsyncIterator, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.agent.dynamic_router import route as router_route
from app.agent.graph.medical_graph import run_medical_query, stream_medical_query
from app.api.deps import db_dependency
from app.data.models import AuditTrace, ChatMessage, ChatSession, RoutingLog
from app.schema.chat import (
    AuditTraceListResponse,
    AuditTraceResponse,
    ChatRequest,
    ChatResponse,
    FeedbackInfo,
    ReferenceItem,
    RoutingRequest,
    RoutingResponse,
    SafetyCheckResult,
)
from app.service.safety_guard import check_response, enforce_boundary


router = APIRouter()


def check_safety(content: str) -> SafetyCheckResult:
    """Backward-compatible public wrapper used by the safety endpoint."""
    return check_response(content)


def _session_from_request(db: Session, request: ChatRequest, department: str) -> ChatSession:
    if request.session_id:
        raw_id = request.session_id.removeprefix("sess_")
        try:
            session_id = int(raw_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="session_id 格式错误") from exc
        session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
        if not session:
            raise HTTPException(status_code=404, detail="会话不存在")
        session.current_department = department
        return session

    session = ChatSession(
        patient_id=request.patient_id or "anonymous",
        current_department=department,
    )
    db.add(session)
    db.flush()
    return session


def _history(db: Session, session_id: int, include_history: bool) -> list[dict[str, str]]:
    if not include_history:
        return []
    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at)
        .all()
    )
    return [{"role": item.role, "content": item.content} for item in messages]


def _references(results: list[dict]) -> list[ReferenceItem]:
    values: list[ReferenceItem] = []
    for item in results:
        values.append(
            ReferenceItem(
                type=str(item.get("source", "unknown")),
                source_id=str(item.get("source_id", "")) or None,
                content=str(item.get("content") or item.get("description") or item.get("name") or "")[:800],
                score=float(item["score"]) if item.get("score") is not None else None,
                path=list(item.get("path") or []),
            )
        )
    return values


def _build_audit_trace(
    *,
    trace_id: str,
    session_id: Optional[int],
    patient_id: Optional[str],
    user_query: str,
    routing: dict,
    result: dict,
    references: list[ReferenceItem],
    safety: SafetyCheckResult,
    stage_timings_ms: dict[str, float],
    stream_mode: bool,
) -> AuditTrace:
    raw_conf = routing.get("confidence")
    confidence = float(raw_conf) if isinstance(raw_conf, (int, float)) else None
    return AuditTrace(
        trace_id=trace_id,
        session_id=session_id if isinstance(session_id, int) else None,
        patient_id=patient_id or "anonymous",
        user_query=user_query,
        routed_department=result.get("department") or routing.get("routed_department"),
        agent_used=result.get("agent_used"),
        confidence=confidence,
        human_review_required=bool(result.get("human_review_required", False)),
        risk_level=result.get("risk_level"),
        stage_timings_ms=stage_timings_ms,
        evidence_snapshot=[r.model_dump() for r in references],
        recursion_depth=int(result.get("recursion_depth", 0)),
        evidence_score=result.get("evidence_score"),
        contradictions=list(result.get("contradictions", [])),
        safety_passed=bool(safety.passed),
        safety_red_flag=bool(safety.red_flag),
        safety_warnings=list(safety.warnings),
        stream_mode=stream_mode,
    )


def _serialize_trace(row: AuditTrace) -> AuditTraceResponse:
    return AuditTraceResponse(
        trace_id=row.trace_id,
        session_id=f"sess_{row.session_id}" if row.session_id is not None else None,
        patient_id=row.patient_id,
        user_query=row.user_query,
        routed_department=row.routed_department,
        agent_used=row.agent_used,
        confidence=row.confidence,
        human_review_required=bool(row.human_review_required),
        risk_level=row.risk_level,
        stage_timings_ms=dict(row.stage_timings_ms or {}),
        evidence_snapshot=[ReferenceItem(**item) for item in (row.evidence_snapshot or [])],
        recursion_depth=int(row.recursion_depth or 0),
        evidence_score=row.evidence_score,
        contradictions=list(row.contradictions or []),
        safety_passed=bool(row.safety_passed),
        safety_red_flag=bool(row.safety_red_flag),
        safety_warnings=list(row.safety_warnings or []),
        stream_mode=bool(row.stream_mode),
        created_at=row.created_at,
    )


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, db: Session = Depends(db_dependency)):
    t_total = time.perf_counter()
    trace_id = f"tr_{uuid.uuid4().hex[:12]}"

    # 路由内部含同步 LLM/Neo4j 调用，放入线程池避免阻塞事件循环
    t_route = time.perf_counter()
    routing = await asyncio.to_thread(router_route, request.message, request.patient_id)
    route_ms = round((time.perf_counter() - t_route) * 1000.0, 2)
    department = routing["routed_department"]
    session = _session_from_request(db, request, department)
    history = _history(db, session.id, request.include_history)

    result = await run_medical_query(
        request.message,
        patient_id=request.patient_id,
        session_id=f"sess_{session.id}",
        conversation_history=history,
        pre_routed=routing,
    )
    t_safety = time.perf_counter()
    safe_reply, safety = enforce_boundary(result["response"])
    safety_ms = round((time.perf_counter() - t_safety) * 1000.0, 2)

    stage_timings_ms = dict(result.get("stage_timings_ms") or {})
    stage_timings_ms["route"] = route_ms
    stage_timings_ms["safety"] = safety_ms
    stage_timings_ms["total"] = round((time.perf_counter() - t_total) * 1000.0, 2)
    references = _references(result.get("retrieved_docs", []))

    db.add(ChatMessage(session_id=session.id, role="user", content=request.message))
    db.add(
        ChatMessage(
            session_id=session.id,
            role="assistant",
            content=safe_reply,
            safety_check_result="PASS" if safety.passed else "BLOCKED",
        )
    )
    db.add(
        RoutingLog(
            session_id=session.id,
            user_query=request.message,
            intent_distribution=routing["intent_distribution"],
            routed_department=department,
            confidence=str(routing["confidence"]),
        )
    )
    db.add(
        _build_audit_trace(
            trace_id=trace_id,
            session_id=session.id,
            patient_id=request.patient_id,
            user_query=request.message,
            routing=routing,
            result=result,
            references=references,
            safety=safety,
            stage_timings_ms=stage_timings_ms,
            stream_mode=False,
        )
    )
    db.commit()

    return ChatResponse(
        reply=safe_reply,
        department=result["department"],
        agent_used=result["agent_used"],
        session_id=f"sess_{session.id}",
        intent_distribution=result["intent_distribution"],
        references=references,
        safety_check=safety,
        feedback_info=FeedbackInfo(
            recursion_depth=result["recursion_depth"],
            consistency_check="PASS" if not result["contradictions"] else "REVIEW",
            evidence_score=result.get("evidence_score"),
            contradictions=result.get("contradictions", []),
        ),
        trace_id=trace_id,
        stage_timings_ms=stage_timings_ms,
    )


@router.post("/chat/stream")
async def chat_stream(request: ChatRequest, db: Session = Depends(db_dependency)):
    async def event_generator() -> AsyncIterator[str]:
        session_id = None
        session = None
        try:
            # 复用 POST /chat 的会话解析逻辑：sess_<int> 前缀 + 整数校验。
            # 首次对话不带 session_id，由服务端创建并随 done 事件返回。
            if request.session_id:
                raw_id = request.session_id.removeprefix("sess_")
                try:
                    int(raw_id)
                except ValueError:
                    yield f"data: {json.dumps({'type': 'error', 'message': 'session_id 格式错误'}, ensure_ascii=False)}\n\n"
                    return
            t_total = time.perf_counter()
            trace_id = f"tr_{uuid.uuid4().hex[:12]}"
            t_route = time.perf_counter()
            routing = await asyncio.to_thread(router_route, request.message, request.patient_id)
            route_ms = round((time.perf_counter() - t_route) * 1000.0, 2)
            department = routing["routed_department"]
            if request.session_id:
                session = _session_from_request(db, request, department)
            else:
                session = ChatSession(
                    patient_id=request.patient_id or "anonymous",
                    current_department=department,
                )
                db.add(session)
                db.flush()
            session_id = f"sess_{session.id}"
            history = _history(db, session.id, request.include_history)

            yield f"data: {json.dumps({'type': 'route', **routing}, ensure_ascii=False)}\n\n"

            result = None
            raw_streamed = ""
            async for event in stream_medical_query(
                request.message,
                patient_id=request.patient_id,
                session_id=session_id,
                conversation_history=history,
                pre_routed=routing,
            ):
                event_type = event.get("type")
                if event_type == "retrieval":
                    refs = _references(event.get("retrieved_docs", []))
                    yield f"data: {json.dumps({'type': 'retrieval', 'count': len(refs), 'references': [r.model_dump() for r in refs]}, ensure_ascii=False)}\n\n"
                elif event_type == "delta":
                    yield f"data: {json.dumps({'type': 'delta', 'content': event['content']}, ensure_ascii=False)}\n\n"
                elif event_type == "result":
                    raw_streamed = event.get("raw_streamed", "")
                    result = event["result"]

            if result is None:
                raise RuntimeError("流式问答未返回最终结果")

            t_safety = time.perf_counter()
            safe_reply, safety = enforce_boundary(result["response"])
            safety_ms = round((time.perf_counter() - t_safety) * 1000.0, 2)
            stage_timings_ms = dict(result.get("stage_timings_ms") or {})
            stage_timings_ms["route"] = route_ms
            stage_timings_ms["safety"] = safety_ms
            stage_timings_ms["total"] = round((time.perf_counter() - t_total) * 1000.0, 2)

            references = _references(result.get("retrieved_docs", []))
            feedback_info = FeedbackInfo(
                recursion_depth=result["recursion_depth"],
                consistency_check="PASS" if not result["contradictions"] else "REVIEW",
                evidence_score=result.get("evidence_score"),
                contradictions=result.get("contradictions", []),
            )

            # 与 POST /chat 保持一致：持久化消息、路由日志与审计 Trace
            db.add(ChatMessage(session_id=session.id, role="user", content=request.message))
            db.add(
                ChatMessage(
                    session_id=session.id,
                    role="assistant",
                    content=safe_reply,
                    safety_check_result="PASS" if safety.passed else "BLOCKED",
                )
            )
            db.add(
                RoutingLog(
                    session_id=session.id,
                    user_query=request.message,
                    intent_distribution=routing.get("intent_distribution", {}),
                    routed_department=department,
                    confidence=str(routing.get("confidence", "")),
                )
            )
            db.add(
                _build_audit_trace(
                    trace_id=trace_id,
                    session_id=session.id,
                    patient_id=request.patient_id,
                    user_query=request.message,
                    routing=routing,
                    result=result,
                    references=references,
                    safety=safety,
                    stage_timings_ms=stage_timings_ms,
                    stream_mode=True,
                )
            )
            db.commit()

            # 若 Self-Correction 或 SafetyGuard 改写了最终回答，通知前端整体替换
            if safe_reply != raw_streamed:
                yield f"data: {json.dumps({'type': 'replace', 'content': safe_reply}, ensure_ascii=False)}\n\n"

            done_payload = {
                "type": "done",
                "session_id": session_id,
                "trace_id": trace_id,
                "stage_timings_ms": stage_timings_ms,
                "reply": safe_reply,
                "department": result["department"],
                "agent_used": result["agent_used"],
                "intent_distribution": result.get("intent_distribution"),
                "references": [r.model_dump() for r in references],
                "safety_check": safety.model_dump(by_alias=True),
                "feedback_info": feedback_info.model_dump(),
            }
            yield f"data: {json.dumps(done_payload, ensure_ascii=False)}\n\n"
        except Exception as exc:
            # 中途异常必须显式发 error 事件，避免连接无声断开
            yield f"data: {json.dumps({'type': 'error', 'message': f'生成回答失败：{exc}'}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )


@router.post("/routing", response_model=RoutingResponse)
async def routing(request: RoutingRequest):
    result = await asyncio.to_thread(router_route, request.query, request.patient_id)
    return RoutingResponse(
        routed_department=result["routed_department"],
        intent_distribution=result["intent_distribution"],
        confidence=result["confidence"],
        reasoning=result["reasoning"],
        low_confidence=result.get("low_confidence", False),
        human_review_required=result.get("human_review_required", False),
    )


@router.get("/safety/check")
async def safety_check(content: str):
    result = check_safety(content)
    return {
        "passed": result.passed,
        "warnings": result.warnings,
        "red_flag": result.red_flag,
        "critical": result.critical,
    }


@router.get("/traces", response_model=AuditTraceListResponse)
async def list_audit_traces(
    patient_id: Optional[str] = Query(None, description="按患者编号过滤"),
    session_id: Optional[str] = Query(None, description="按会话 ID 过滤（如 sess_1）"),
    red_flag_only: bool = Query(False, description="仅返回安全红旗记录"),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(db_dependency),
):
    """查询医疗问答全链路审计 Trace 列表。"""
    query = db.query(AuditTrace)
    if patient_id:
        query = query.filter(AuditTrace.patient_id == patient_id)
    if session_id:
        raw_id = session_id.removeprefix("sess_")
        try:
            parsed_sid = int(raw_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="session_id 格式错误") from exc
        query = query.filter(AuditTrace.session_id == parsed_sid)
    if red_flag_only:
        query = query.filter(AuditTrace.safety_red_flag.is_(True))

    rows = query.order_by(AuditTrace.created_at.desc()).limit(limit).all()
    traces = [_serialize_trace(r) for r in rows]
    return AuditTraceListResponse(traces=traces, count=len(traces))


@router.get("/traces/{trace_id}", response_model=AuditTraceResponse)
async def get_audit_trace(trace_id: str, db: Session = Depends(db_dependency)):
    """按 trace_id 查询单次医疗问答的完整审计快照。"""
    row = db.query(AuditTrace).filter(AuditTrace.trace_id == trace_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="审计记录不存在")
    return _serialize_trace(row)
