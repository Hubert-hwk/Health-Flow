"""Tests for Chat API."""

import pytest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient


class MockLLMClient:
    """Mock LLM client."""

    def chat(self, messages, **kwargs):
        return "根据您的描述，空腹血糖6.5mmol/L超过正常上限6.1，建议咨询内分泌科医生。"

    def stream_chat(self, messages, **kwargs):
        yield "根据您的描述，"
        yield "空腹血糖6.5mmol/L超过正常上限6.1，"
        yield "建议咨询内分泌科医生。"

    def chat_with_json(self, messages, **kwargs):
        return {
            "内分泌科": 0.7,
            "心内科": 0.1,
            "消化科": 0.1,
            "呼吸科": 0.05,
            "全科": 0.05
        }


class MockRAGService:
    """Mock RAG service."""

    def build_context(self, query, department=None):
        return "## 参考信息:\n空腹血糖正常范围3.9-6.1mmol/L"


@pytest.fixture
def client():
    """Create test client with mocked dependencies."""
    with patch('app.model.llm.get_llm_client', return_value=MockLLMClient()), \
         patch('app.service.medical_rag.get_medical_rag_service', return_value=MockRAGService()), \
         patch('app.agent.dynamic_router.get_llm_client', return_value=MockLLMClient()), \
         patch('app.agent.recursive_feedback.get_llm_client', return_value=MockLLMClient()), \
         patch('app.data.get_db') as mock_db:
        # Mock database
        mock_session = MagicMock()
        mock_db.return_value = mock_session
        mock_db.query.return_value.filter.return_value.first.return_value = None

        from app.main import app
        yield TestClient(app)


def test_chat_endpoint_basic(client):
    """Test basic chat endpoint."""
    with patch('app.api.chat.router_route') as mock_route, \
         patch('app.data.get_db') as mock_db:

        mock_route.return_value = {
            "routed_department": "内分泌科",
            "intent_distribution": {"内分泌科": 0.7, "其他": 0.3},
            "confidence": 0.7,
            "reasoning": "根据您的症状"
        }

        mock_session = MagicMock()
        mock_db.return_value = mock_session

        response = client.post("/api/health/chat", json={
            "message": "我空腹血糖有点高"
        })

        assert response.status_code == 200
        data = response.json()
        assert "reply" in data
        assert "department" in data


def test_routing_endpoint(client):
    """Test routing endpoint."""
    with patch('app.api.chat.router_route') as mock_route:
        mock_route.return_value = {
            "routed_department": "内分泌科",
            "intent_distribution": {"内分泌科": 0.8, "其他": 0.2},
            "confidence": 0.8,
            "reasoning": "根据分析"
        }

        response = client.post("/api/health/routing", json={
            "query": "我空腹血糖有点高"
        })

        assert response.status_code == 200
        data = response.json()
        assert "routed_department" in data
        assert "intent_distribution" in data


def test_safety_check_endpoint(client):
    """Test safety check endpoint."""
    response = client.get("/api/health/safety/check?content=您的空腹血糖偏高，建议服用二甲双胍500mg")

    assert response.status_code == 200
    data = response.json()
    assert "passed" in data
    assert "warnings" in data
    assert data["red_flag"] is True  # Contains dosage recommendation


def test_safety_check_pass(client):
    """Test safety check passes for safe content."""
    response = client.get("/api/health/safety/check?content=您的空腹血糖偏高，建议咨询医生")

    assert response.status_code == 200
    data = response.json()
    assert data["passed"] is True


def test_chat_request_validation(client):
    """Test chat request validation."""
    # Empty message should fail with 422 (min_length=1)
    response = client.post("/api/health/chat", json={
        "message": ""
    })
    assert response.status_code == 422


def test_health_endpoint(client):
    """Test health check endpoint."""
    response = client.get("/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"


def test_root_endpoint(client):
    """Test root endpoint."""
    response = client.get("/")

    assert response.status_code == 200
    data = response.json()
    assert "HealthFlow" in data["message"]


def test_chat_stream_true_streaming_and_history(client):
    """Test SSE endpoint streams token deltas, includes history, and emits full done payload."""
    import json

    captured_history = {}

    async def fake_stream_query(
        user_query,
        patient_id=None,
        session_id=None,
        conversation_history=None,
        pre_routed=None,
    ):
        captured_history["value"] = list(conversation_history or [])
        yield {"type": "retrieval", "count": 1, "retrieved_docs": [{"source": "vector", "source_id": "V-1", "content": "参考证据"}]}
        yield {"type": "delta", "content": "第一段"}
        yield {"type": "delta", "content": "第二段"}
        yield {
            "type": "result",
            "raw_streamed": "第一段第二段",
            "result": {
                "response": "第一段第二段",
                "department": "内分泌科",
                "agent_used": "内分泌科SpecialistAgent",
                "intent_distribution": {"内分泌科": 0.9},
                "reasoning": "关键词命中",
                "confidence": 0.9,
                "low_confidence": False,
                "human_review_required": False,
                "risk_level": "normal",
                "retrieved_docs": [{"source": "vector", "source_id": "V-1", "content": "参考证据"}],
                "feedback_applied": False,
                "recursion_depth": 0,
                "evidence_score": 1.0,
                "contradictions": [],
                "error": None,
            },
        }

    with patch("app.api.chat.router_route") as mock_route, \
         patch("app.api.chat.stream_medical_query", side_effect=fake_stream_query), \
         patch("app.api.chat._history", return_value=[{"role": "user", "content": "上一轮问题"}]) as mock_hist:
        mock_route.return_value = {
            "routed_department": "内分泌科",
            "intent_distribution": {"内分泌科": 0.9},
            "confidence": 0.9,
            "reasoning": "关键词命中",
        }

        response = client.post(
            "/api/health/chat/stream",
            json={"message": "继续问血糖", "include_history": True},
        )
        assert response.status_code == 200
        events = [
            json.loads(line.removeprefix("data: ").strip())
            for line in response.text.splitlines()
            if line.startswith("data: ")
        ]
        event_types = [e["type"] for e in events]
        assert "route" in event_types
        assert "retrieval" in event_types
        assert event_types.count("delta") == 2
        assert "done" in event_types
        # 免责声明会由 enforce_boundary 追加，触发 replace 事件确保客户端文本一致
        assert "replace" in event_types
        assert mock_hist.called
        assert captured_history["value"] == [{"role": "user", "content": "上一轮问题"}]
        done_evt = next(e for e in events if e["type"] == "done")
        assert done_evt["references"][0]["source_id"] == "V-1"
        assert done_evt["intent_distribution"] == {"内分泌科": 0.9}
        assert done_evt["feedback_info"]["consistency_check"] == "PASS"
        assert done_evt["trace_id"].startswith("tr_")
        assert "total" in done_evt["stage_timings_ms"]


def test_audit_trace_persistence_and_query():
    """Test real SQLite persistence of AuditTrace via /chat and /traces endpoints."""
    from fastapi.testclient import TestClient
    from app.main import app

    with patch("app.model.llm.get_llm_client", return_value=MockLLMClient()), \
         patch("app.service.medical_rag.get_medical_rag_service", return_value=MockRAGService()), \
         patch("app.agent.dynamic_router.get_llm_client", return_value=MockLLMClient()), \
         patch("app.agent.recursive_feedback.get_llm_client", return_value=MockLLMClient()), \
         patch("app.api.chat.router_route", return_value={
             "routed_department": "内分泌科",
             "intent_distribution": {"内分泌科": 0.85, "全科": 0.15},
             "confidence": 0.85,
             "reasoning": "血糖关键词命中",
         }):
        test_client = TestClient(app)
        resp = test_client.post(
            "/api/health/chat",
            json={"message": "空腹血糖 6.8 需要怎么看", "patient_id": "P_TRACE_TEST"},
        )
        assert resp.status_code == 200
        body = resp.json()
        trace_id = body["trace_id"]
        assert trace_id and trace_id.startswith("tr_")
        assert "route" in body["stage_timings_ms"]
        assert "total" in body["stage_timings_ms"]

        detail = test_client.get(f"/api/health/traces/{trace_id}")
        assert detail.status_code == 200
        detail_data = detail.json()
        assert detail_data["trace_id"] == trace_id
        assert detail_data["patient_id"] == "P_TRACE_TEST"
        assert detail_data["routed_department"] == "内分泌科"

        listing = test_client.get("/api/health/traces?patient_id=P_TRACE_TEST")
        assert listing.status_code == 200
        assert any(t["trace_id"] == trace_id for t in listing.json()["traces"])
