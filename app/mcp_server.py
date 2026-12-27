"""Local-First stdio MCP Server for HealthFlow (zero external MCP dependency).

Turns HealthFlow into a personal health memory & doctor-visit copilot plugin
for desktop AI agents (Antigravity, Claude Desktop, Claude Code, Cursor, Codex)
over stdio JSON-RPC 2.0.

Capabilities:
  - 8 Tools: family profiles, report listing/import, normalized lab trends with
    subclinical drift alerts, dynamic triage, doctor-visit brief generation,
    PII-redacted export, and deterministic medical safety guardrails.
  - Resources: healthflow://profiles, healthflow://member/{id}/summary
  - Prompts: review_annual_checkup, prepare_doctor_visit

Usage:
  healthflow-mcp
  python -m app.mcp_server
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Final, TextIO

from sqlalchemy import desc, func

from app.agent.dynamic_router import route as route_query
from app.data.local_vector import LocalVectorStore
from app.data.models import FamilyMember, MedicalReport, MetricRecord
from app.data.mysql_client import get_mysql_client
from app.service.demo_seed import seed_demo_data
from app.service.metric_normalizer import (
    detect_subclinical_trends,
    get_metric_aliases,
    normalize_metric_name,
)
from app.service.safety_guard import check_response, enforce_boundary
from app.service.vision_encoder import get_vision_encoder_service
from app.service.visit_brief import export_redacted_summary, generate_doctor_visit_brief

_PROTOCOL_VERSION: Final[str] = "2024-11-05"
_ALLOWED_EXTENSIONS: Final[set[str]] = {".pdf", ".jpg", ".jpeg", ".png", ".gif", ".bmp"}

_TOOLS: Final[list[dict[str, Any]]] = [
    {
        "name": "list_family_profiles",
        "description": "List local family member health profiles with report counts and latest anomaly summaries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seed_demo_if_empty": {
                    "type": "boolean",
                    "default": False,
                    "description": "If true and no profiles exist yet, seed anonymized 3-year demo profiles.",
                },
            },
        },
    },
    {
        "name": "list_medical_reports",
        "description": "List parsed medical examination reports for a patient/family member, including report type, department, exam date, and metric counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "patient_id": {"type": "string", "description": "Patient or family member ID (e.g. demo_self, P001)."},
                "department": {"type": "string", "description": "Optional department filter."},
                "limit": {"type": "integer", "default": 10, "description": "Maximum reports to return (1-50)."},
            },
            "required": ["patient_id"],
        },
    },
    {
        "name": "import_medical_report",
        "description": "Parse a local PDF or image medical report file, store coordinate-aware metrics in SQLite, and index it for Local-First RAG retrieval.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "Absolute or relative local path to a PDF/image report."},
                "patient_id": {"type": "string", "description": "Target patient or family member ID."},
                "report_type": {"type": "string", "default": "体检", "description": "Report category (体检/门诊/住院/其他)."},
                "department": {"type": "string", "description": "Optional department tag."},
            },
            "required": ["file_path", "patient_id"],
        },
    },
    {
        "name": "query_lab_trends",
        "description": "Query lab metric records across reports with synonym normalization (e.g. GLU/FBG -> 空腹血糖) and longitudinal subclinical drift detection.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "patient_id": {"type": "string", "description": "Patient or family member ID (e.g. demo_self, P001)."},
                "metric_name": {"type": "string", "description": "Optional metric name or alias (e.g. 空腹血糖, GLU, ALT)."},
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
        "name": "generate_doctor_visit_brief",
        "description": "Generate a safety-checked 1-page doctor visit preparation brief (30-second clinical summary, longitudinal alerts, suggested department, and 5 questions for the doctor).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "patient_id": {"type": "string", "description": "Patient or family member ID."},
                "chief_complaint": {"type": "string", "description": "Optional chief complaint or main concern for the visit."},
            },
            "required": ["patient_id"],
        },
    },
    {
        "name": "export_redacted_summary",
        "description": "Export a PII-redacted longitudinal health summary (names, phones, ID numbers, and hospital names removed) safe to share with doctors or cloud LLMs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "patient_id": {"type": "string", "description": "Patient or family member ID."},
                "format": {"type": "string", "enum": ["markdown", "json"], "default": "markdown"},
            },
            "required": ["patient_id"],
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

_PROMPTS: Final[list[dict[str, Any]]] = [
    {
        "name": "review_annual_checkup",
        "description": "Analyze a family member's multi-year physical exam trends, highlight subclinical drift, and audit the final explanation with safety guardrails.",
        "arguments": [
            {"name": "patient_id", "description": "Family member or patient ID (e.g. demo_self)", "required": True},
        ],
    },
    {
        "name": "prepare_doctor_visit",
        "description": "Prepare a concise 1-page doctor consultation brief and 5 tailored questions from local health records.",
        "arguments": [
            {"name": "patient_id", "description": "Family member or patient ID (e.g. demo_father)", "required": True},
            {"name": "chief_complaint", "description": "Main symptom or reason for visit", "required": False},
        ],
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
                    "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
                    "serverInfo": {"name": "healthflow-medical-mcp", "version": "0.2.0"},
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

        if method == "resources/list":
            return self._ok(req_id, {"resources": self._list_resources()})

        if method == "resources/read":
            uri = str(params.get("uri", "")).strip()
            try:
                contents = self._read_resource(uri)
            except Exception as exc:  # noqa: BLE001
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": str(exc)}}
            return self._ok(req_id, {"contents": contents})

        if method == "prompts/list":
            return self._ok(req_id, {"prompts": _PROMPTS})

        if method == "prompts/get":
            prompt_name = str(params.get("name", "")).strip()
            prompt_args = params.get("arguments") or {}
            try:
                prompt_payload = self._get_prompt(prompt_name, prompt_args)
            except Exception as exc:  # noqa: BLE001
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": str(exc)}}
            return self._ok(req_id, prompt_payload)

        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}

    def _list_profiles_payload(self, *, seed_demo_if_empty: bool = False) -> dict[str, Any]:
        db = self._get_db()
        db.create_tables()
        with db.get_session() as session:
            members = session.query(FamilyMember).order_by(FamilyMember.created_at.asc()).all()
            report_pids = [pid for (pid,) in session.query(MedicalReport.patient_id).distinct().all() if pid]

        if seed_demo_if_empty and not members and not report_pids:
            seed_demo_data(db_client=db)

        with db.get_session() as session:
            members = session.query(FamilyMember).order_by(FamilyMember.created_at.asc()).all()
            known = {m.member_id for m in members}
            items: list[dict[str, Any]] = []
            for m in members:
                rep_count = session.query(MedicalReport).filter(MedicalReport.patient_id == m.member_id).count()
                items.append(
                    {
                        "member_id": m.member_id,
                        "name": m.name,
                        "relation": m.relation,
                        "sex": m.sex,
                        "birth_year": m.birth_year,
                        "is_demo": bool(m.is_demo),
                        "report_count": rep_count,
                    }
                )
            for (pid,) in session.query(MedicalReport.patient_id).distinct().all():
                if pid and pid not in known:
                    rep_count = session.query(MedicalReport).filter(MedicalReport.patient_id == pid).count()
                    items.append(
                        {
                            "member_id": pid,
                            "name": pid,
                            "relation": "未分组",
                            "is_demo": False,
                            "report_count": rep_count,
                        }
                    )
        return {"count": len(items), "profiles": items}

    def _list_resources(self) -> list[dict[str, Any]]:
        resources: list[dict[str, Any]] = [
            {
                "uri": "healthflow://profiles",
                "name": "Family Health Profiles",
                "description": "Overview of local family member profiles and report counts.",
                "mimeType": "application/json",
            }
        ]
        profiles_data = self._list_profiles_payload()
        for prof in profiles_data["profiles"]:
            mid = prof["member_id"]
            resources.append(
                {
                    "uri": f"healthflow://member/{mid}/summary",
                    "name": f"Redacted Summary: {prof['name']} ({mid})",
                    "description": f"PII-redacted longitudinal health summary for {prof['relation']}.",
                    "mimeType": "text/markdown",
                }
            )
        return resources

    def _read_resource(self, uri: str) -> list[dict[str, Any]]:
        if uri == "healthflow://profiles":
            payload = self._list_profiles_payload()
            return [
                {
                    "uri": uri,
                    "mimeType": "application/json",
                    "text": json.dumps(payload, ensure_ascii=False, indent=2),
                }
            ]
        if uri.startswith("healthflow://member/") and uri.endswith("/summary"):
            member_id = uri.removeprefix("healthflow://member/").removesuffix("/summary").strip()
            if not member_id:
                raise ValueError("Invalid member resource URI")
            exported = export_redacted_summary(member_id, fmt="markdown", db_client=self._get_db())
            return [
                {
                    "uri": uri,
                    "mimeType": "text/markdown",
                    "text": exported["markdown"],
                }
            ]
        raise ValueError(f"Resource not found: {uri}")

    def _get_prompt(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name == "review_annual_checkup":
            pid = str(args.get("patient_id", "demo_self")).strip() or "demo_self"
            return {
                "description": "Longitudinal annual checkup review with evidence and safety verification.",
                "messages": [
                    {
                        "role": "user",
                        "content": {
                            "type": "text",
                            "text": (
                                f"请使用 HealthFlow 工具对成员 `{pid}` 做跨年体检复盘：\n"
                                "1. 调用 `list_medical_reports` 和 `query_lab_trends` 获取历年指标与亚健康单调趋势预警；\n"
                                "2. 对发现的异常项调用 `triage_symptom` 给出优先挂号科室；\n"
                                "3. 最终回答前调用 `check_safety_guard` 确保不包含具体用药剂量或确诊结论，并保留免责声明。"
                            ),
                        },
                    }
                ],
            }
        if name == "prepare_doctor_visit":
            pid = str(args.get("patient_id", "demo_self")).strip() or "demo_self"
            complaint = str(args.get("chief_complaint", "")).strip()
            complaint_line = f"，本次主诉：{complaint}" if complaint else ""
            return {
                "description": "Generate a concise 1-page doctor visit preparation sheet.",
                "messages": [
                    {
                        "role": "user",
                        "content": {
                            "type": "text",
                            "text": (
                                f"请为成员 `{pid}` 准备一份线下就医沟通清单{complaint_line}：\n"
                                "1. 调用 `generate_doctor_visit_brief` 生成 30 秒医生摘要和 5 个建议提问；\n"
                                "2. 如需分享给外部医生或平台，调用 `export_redacted_summary` 获取脱敏摘要。"
                            ),
                        },
                    }
                ],
            }
        raise ValueError(f"Unknown prompt: {name}")

    def _call_tool(self, name: str, args: dict[str, Any]) -> Any:
        if name == "list_family_profiles":
            return self._list_profiles_payload(seed_demo_if_empty=bool(args.get("seed_demo_if_empty", False)))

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
                reports = q.order_by(desc(MedicalReport.exam_date), desc(MedicalReport.created_at)).limit(limit).all()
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

        if name == "import_medical_report":
            file_path_str = str(args.get("file_path", "")).strip()
            patient_id = str(args.get("patient_id", "")).strip()
            if not file_path_str or not patient_id:
                raise ValueError("file_path and patient_id are required")
            path = Path(file_path_str).expanduser().resolve()
            if not path.is_file():
                raise ValueError(f"File not found: {path}")
            if path.suffix.lower() not in _ALLOWED_EXTENSIONS:
                raise ValueError(f"Unsupported file extension: {path.suffix}")

            content = path.read_bytes()
            parsed = get_vision_encoder_service().parse(content, path.name)
            if not parsed.success:
                raise ValueError(f"Failed to parse report: {parsed.error}")

            report_type = str(args.get("report_type") or parsed.report_type or "体检").strip()
            department = str(args.get("department") or "").strip() or None
            db = self._get_db()
            db.create_tables()
            with db.get_session() as session:
                rep = MedicalReport(
                    patient_id=patient_id,
                    report_type=report_type,
                    department=department,
                    file_url=str(path),
                    exam_date=datetime.now(),
                    parsed_content={
                        "report_type": parsed.report_type,
                        "raw_text": parsed.raw_text,
                        "page_count": parsed.page_count,
                        "metric_count": len(parsed.metrics),
                    },
                )
                session.add(rep)
                session.flush()
                report_id = rep.id
                for m in parsed.metrics:
                    session.add(
                        MetricRecord(
                            report_id=report_id,
                            metric_name=m.metric_name,
                            metric_value=m.metric_value,
                            unit=m.unit,
                            reference_range=m.reference_range,
                            trend=m.trend,
                            abnormal_flag=m.abnormal_flag,
                            bbox=m.bbox,
                            bbox_normalized=m.bbox_normalized,
                            page_number=m.page_number,
                            evidence_text=m.evidence_text,
                            source_id=m.source_id,
                        )
                    )

            summary_lines = [
                f"{m.metric_name}: {m.metric_value} {m.unit or ''} (参考范围: {m.reference_range or '—'})"
                for m in parsed.metrics
            ]
            local_text = "\n".join(filter(None, [parsed.raw_text.strip(), "\n".join(summary_lines)])).strip()
            indexed_chunks = 0
            if local_text and report_id is not None:
                indexed_chunks = LocalVectorStore(db_client=db).index_report(
                    report_id=report_id,
                    patient_id=patient_id,
                    text=local_text,
                    department=department,
                )

            return {
                "report_id": report_id,
                "patient_id": patient_id,
                "report_type": report_type,
                "department": department,
                "metric_count": len(parsed.metrics),
                "indexed_chunks": indexed_chunks,
            }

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
                    aliases_lower = [a.lower() for a in get_metric_aliases(metric_name)]
                    q = q.filter(
                        func.lower(MetricRecord.metric_name).in_(aliases_lower)
                        | MetricRecord.metric_name.contains(metric_name)
                    )
                if anomalies_only:
                    q = q.filter(MetricRecord.abnormal_flag.isnot(None)).filter(
                        ~MetricRecord.abnormal_flag.in_(["N", "normal", "NORMAL", "正常"])
                    )
                rows = q.order_by(desc(MedicalReport.exam_date), MetricRecord.id).limit(limit).all()
                records = [
                    {
                        "report_id": m.report_id,
                        "exam_date": exam_dt.isoformat() if exam_dt else None,
                        "metric_name": m.metric_name,
                        "canonical_name": normalize_metric_name(m.metric_name or ""),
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
            subclinical_alerts = detect_subclinical_trends(records)
            return {
                "count": len(records),
                "metrics": records,
                "subclinical_alerts": subclinical_alerts,
            }

        if name == "triage_symptom":
            query = str(args.get("query", "")).strip()
            if not query:
                raise ValueError("query is required")
            patient_id = str(args.get("patient_id", "")).strip() or None
            return route_query(query, patient_id)

        if name == "generate_doctor_visit_brief":
            patient_id = str(args.get("patient_id", "")).strip()
            if not patient_id:
                raise ValueError("patient_id is required")
            chief_complaint = str(args.get("chief_complaint", "")).strip() or None
            return generate_doctor_visit_brief(
                patient_id,
                chief_complaint=chief_complaint,
                db_client=self._get_db(),
            )

        if name == "export_redacted_summary":
            patient_id = str(args.get("patient_id", "")).strip()
            if not patient_id:
                raise ValueError("patient_id is required")
            fmt = str(args.get("format", "markdown")).strip().lower()
            if fmt not in {"markdown", "json"}:
                fmt = "markdown"
            return export_redacted_summary(patient_id, fmt=fmt, db_client=self._get_db())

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
