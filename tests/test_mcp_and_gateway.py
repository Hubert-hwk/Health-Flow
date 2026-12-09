"""Tests for universal OpenAI-compatible LLM/VLM config and HealthFlow MCP server."""

from __future__ import annotations

import io
import json

from app.config import Settings, get_settings
from app.data.models import MedicalReport, MetricRecord
from app.data.mysql_client import MySQLClient
from app.mcp_server import HealthFlowMcpServer, serve_stdio


def test_universal_llm_and_vlm_gateway_resolution() -> None:
    s = Settings(
        LLM_BASE_URL="https://api.deepseek.com/v1/",
        LLM_API_KEY="sk-deepseek-test",
        LLM_MODEL="deepseek-chat",
        VLM_BASE_URL="http://127.0.0.1:11434/v1",
        VLM_MODEL="qwen2.5vl:7b",
    )
    assert s.effective_llm_base_url == "https://api.deepseek.com/v1"
    assert s.effective_llm_api_key == "sk-deepseek-test"
    assert s.effective_llm_model == "deepseek-chat"
    assert s.effective_vlm_base_url == "http://127.0.0.1:11434/v1"
    assert s.effective_vlm_api_key == "sk-deepseek-test"
    assert s.effective_vlm_model == "qwen2.5vl:7b"


def test_legacy_minimax_and_vllm_fallback() -> None:
    s_vllm = Settings(VLLM_HOST="10.0.0.2", VLLM_PORT=9000, VLLM_MODEL="qwen-vl-plus")
    assert s_vllm.effective_llm_base_url == "http://10.0.0.2:9000/v1"
    assert s_vllm.effective_llm_api_key == "EMPTY"
    assert s_vllm.effective_vlm_model == "qwen-vl-plus"

    s_mm = Settings(MINIMAX_API_KEY="mm-key-test", MINIMAX_MODEL="MiniMax-M2.7")
    assert s_mm.effective_llm_base_url == "https://api.minimax.chat/v1"
    assert s_mm.effective_llm_api_key == "mm-key-test"
    assert s_mm.effective_llm_model == "MiniMax-M2.7"


def test_mcp_server_tools_and_stdio(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'mcp.db'}")
    get_settings.cache_clear()
    db = MySQLClient()
    db.create_tables()
    try:
        with db.get_session() as session:
            rep = MedicalReport(patient_id="P001", report_type="体检", department="内分泌科")
            session.add(rep)
            session.flush()
            session.add(
                MetricRecord(
                    report_id=rep.id,
                    metric_name="空腹血糖",
                    metric_value="7.1",
                    unit="mmol/L",
                    reference_range="3.9-6.1",
                    abnormal_flag="high",
                    page_number=1,
                    bbox_normalized=[120, 240, 680, 290],
                    evidence_text="空腹血糖 7.1 mmol/L ↑",
                )
            )
            session.commit()

        server = HealthFlowMcpServer(db_client=db)
        init = server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        assert init["result"]["serverInfo"]["name"] == "healthflow-medical-mcp"

        listed = server.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        assert {t["name"] for t in listed["result"]["tools"]} == {
            "list_medical_reports",
            "query_lab_trends",
            "triage_symptom",
            "check_safety_guard",
        }

        trends = server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "query_lab_trends", "arguments": {"patient_id": "P001", "anomalies_only": True}},
            }
        )
        payload = json.loads(trends["result"]["content"][0]["text"])
        assert payload["count"] == 1
        assert payload["metrics"][0]["metric_name"] == "空腹血糖"
        assert payload["metrics"][0]["bbox_normalized"] == [120, 240, 680, 290]

        in_buf = io.StringIO(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {"name": "check_safety_guard", "arguments": {"response_text": "每天吃二甲双胍500mg"}},
                }
            )
            + "\n"
        )
        out_buf = io.StringIO()
        serve_stdio(db_client=db, stdin=in_buf, stdout=out_buf)
        resp = json.loads(out_buf.getvalue().strip())
        guard_payload = json.loads(resp["result"]["content"][0]["text"])
        assert guard_payload["passed"] is False
    finally:
        db.close()
        get_settings.cache_clear()
