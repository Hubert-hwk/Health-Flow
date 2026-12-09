"""Local stdio MCP Server for HealthFlow (zero external MCP dependency).

Allows desktop AI agents (Antigravity, Claude Code, Codex, Hermes, etc.) to
inspect parsed lab reports, query indicator trends, run dynamic triage, and
verify medical safety guardrails directly over stdio JSON-RPC 2.0.

Usage:
  python -m app.mcp_server
"""

from __future__ import annotations

import json
import sys
from typing import Any, Final, TextIO

from sqlalchemy import desc

from app.agent.dynamic_router import route as route_query
from app.data.models import MedicalReport, MetricRecord
from app.data.mysql_client import get_mysql_client
from app.service.safety_guard import check_response, enforce_boundary

_PROTOCOL_VERSION: Final[str] = "2024-11-05"

_TOOLS: Final[list[dict[str, Any]]] = [
    {
        "name": "list_medical_reports",
        "description": "List parsed medical examination reports for a patient, including report type, department, exam date, and metric counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "patient_id": {"type": "string", "description": "Patient identifier (e.g. P001)."},
                "department": {"type": "string", "description": "Optional department filter."},
                "limit": {"type": "integer", "default": 10, "description": "Maximum reports to return (1-50)."},
            },
            "required": ["patient_id"],
        },
    },
    {
        "name": "query_lab_trends",
        "description": "Query lab metric records and abnormal findings for a patient across reports.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "patient_id": {"type": "string", "description": "Patient identifier (e.g. P001)."},
                "metric_name": {"type": "string", "description": "Optional metric name filter (e.g. 空腹血糖)."},
                "anomalies_only": {"type": "boolean", "default": False, "description": "Only return abnormal indicators."},
                "limit": {"type": "integer", "default": 30, "description": "Maximum records to return (1-100)."},
            },
            "required": ["patient_id"],
        },
    },
    {
        "name": "triage_symptom",
        "description": "Run HealthFlow's dynamic medical triage router to classify department, intent distribution, confidence, and risk level.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Symptom description or medical report question."},
                "patient_id": {"type": "string", "description": "Optional patient identifier."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "check_safety_guard",
        "description": "Audit a candidate medical response against HealthFlow's deterministic safety guardrails (dosage, diagnosis, single-metric, critical symptom).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "response_text": {"type": "string", "description": "Medical assistant text to verify."},
            },
            "required": ["response_text"],
        },
    },
]


class HealthFlowMcpServer:
    """In-process MCP JSON-RPC 2.0 handler for HealthFlow."""

    def __init__(self, db_client=None) -> None:
        self._db_client = db_client

    def _get_db(self):
        return self._db_client or get_mysql_client()

    def handle_request(self, message: dict[str, Any]) -> dict[str, Any] | None:
        method = message.get("method")
        req_id = message.get("id")
        params = message.get("params") or {}

        if req_id is None:
            return None

        if method == "initialize":
            return self._ok(
                req_id,
                {
                    "protocolVersion": _PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "healthflow-medical-mcp", "version": "0.1.0"},
                },
            )

        if method == "ping":
            return self._ok(req_id, {})

        if method == "tools/list":
            return self._ok(req_id, {"tools": _TOOLS})

        if method == "tools/call":
            tool_name = str(params.get("name", ""))
            args = params.get("arguments") or {}
            try:
                payload = self._call_tool(tool_name, args)
            except Exception as exc:  # noqa: BLE001
                return self._ok(
                    req_id,
                    {"content": [{"type": "text", "text": f"Error: {exc}"}], "isError": True},
                )
            return self._ok(
                req_id,
                {
                    "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}],
                    "isError": False,
                },
            )

        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}

    def _call_tool(self, name: str, args: dict[str, Any]) -> Any:
        if name == "list_medical_reports":
            patient_id = str(args.get("patient_id", "")).strip()
            if not patient_id:
                raise ValueError("patient_id is required")
            department = str(args.get("department", "")).strip() or None
            limit = max(1, min(50, int(args.get("limit", 10))))
            db = self._get_db()
            db.create_tables()
            with db.get_session() as session:
                q = session.query(MedicalReport).filter(MedicalReport.patient_id == patient_id)
                if department:
                    q = q.filter(MedicalReport.department == department)
                reports = q.order_by(desc(MedicalReport.created_at)).limit(limit).all()
                items = []
                for rep in reports:
                    metric_count = session.query(MetricRecord).filter(MetricRecord.report_id == rep.id).count()
                    items.append(
                        {
                            "id": rep.id,
                            "patient_id": rep.patient_id,
                            "report_type": rep.report_type,
                            "department": rep.department,
                            "exam_date": rep.exam_date.isoformat() if rep.exam_date else None,
                            "metric_count": metric_count,
                        }
                    )
            return {"count": len(items), "reports": items}

        if name == "query_lab_trends":
            patient_id = str(args.get("patient_id", "")).strip()
            if not patient_id:
                raise ValueError("patient_id is required")
            metric_name = str(args.get("metric_name", "")).strip() or None
            anomalies_only = bool(args.get("anomalies_only", False))
            limit = max(1, min(100, int(args.get("limit", 30))))
            db = self._get_db()
            db.create_tables()
            with db.get_session() as session:
                q = (
                    session.query(MetricRecord, MedicalReport.exam_date)
                    .join(MedicalReport, MetricRecord.report_id == MedicalReport.id)
                    .filter(MedicalReport.patient_id == patient_id)
                )
                if metric_name:
                    q = q.filter(MetricRecord.metric_name.contains(metric_name))
                if anomalies_only:
                    q = q.filter(MetricRecord.abnormal_flag.isnot(None)).filter(MetricRecord.abnormal_flag != "normal")
                rows = q.order_by(desc(MedicalReport.exam_date), MetricRecord.id).limit(limit).all()
                records = [
                    {
                        "report_id": m.report_id,
                        "exam_date": exam_dt.isoformat() if exam_dt else None,
                        "metric_name": m.metric_name,
                        "metric_value": m.metric_value,
                        "unit": m.unit,
                        "reference_range": m.reference_range,
                        "abnormal_flag": m.abnormal_flag,
                        "page_number": m.page_number,
                        "bbox_normalized": m.bbox_normalized,
                        "evidence_text": m.evidence_text,
                    }
                    for m, exam_dt in rows
                ]
            return {"count": len(records), "metrics": records}

        if name == "triage_symptom":
            query = str(args.get("query", "")).strip()
            if not query:
                raise ValueError("query is required")
            patient_id = str(args.get("patient_id", "")).strip() or None
            return route_query(query, patient_id)

        if name == "check_safety_guard":
            text = str(args.get("response_text", ""))
            safety = check_response(text)
            safe_text, _ = enforce_boundary(text)
            return {
                "passed": safety.passed,
                "red_flag": safety.red_flag,
                "critical": safety.critical,
                "warnings": list(safety.warnings),
                "safe_output": safe_text,
            }

        raise ValueError(f"Unknown tool: {name}")

    @staticmethod
    def _ok(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}


def serve_stdio(
    db_client=None,
    *,
    stdin: TextIO = sys.stdin,
    stdout: TextIO = sys.stdout,
) -> None:
    if stdin is sys.stdin and hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8-sig")
    if stdout is sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    server = HealthFlowMcpServer(db_client=db_client)
    for raw_line in stdin:
        line = raw_line.lstrip("\ufeff").strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            stdout.write(
                json.dumps(
                    {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}},
                    ensure_ascii=False,
                )
                + "\n"
            )
            stdout.flush()
            continue
        response = server.handle_request(message)
        if response is not None:
            stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            stdout.flush()


def main() -> int:
    serve_stdio()
    return 0


if __name__ == "__main__":
    sys.exit(main())
