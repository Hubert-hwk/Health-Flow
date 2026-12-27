"""Doctor visit preparation brief generator and PII-redacted export service.

Shared between REST API endpoints and the HealthFlow MCP Server so both Web UI
and external AI agents (Claude / Cursor / Antigravity) get identical,
safety-guarded, longitudinal health summaries.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import desc

from app.agent.dynamic_router import route as route_query
from app.data.models import FamilyMember, MedicalReport, MetricRecord
from app.data.mysql_client import get_mysql_client
from app.service.metric_normalizer import detect_subclinical_trends, normalize_metric_name
from app.service.safety_guard import enforce_boundary


_PHONE_RE = re.compile(r"(?<!\d)(1[3-9]\d{9})(?!\d)")
_IDCARD_RE = re.compile(r"(?<!\d)(\d{17}[\dXx])(?!\d)")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_LABELED_NAME_RE = re.compile(r"(姓名|患者姓名|受检者|联系人)\s*[:：]\s*([^\s,，;；\n]{1,12})")
_HOSPITAL_RE = re.compile(r"([\u4e00-\u9fff]{2,16}(?:人民医院|中心医院|附属医院|中医院|医院|体检中心))")


def redact_pii(text: str) -> str:
    """Strip common Chinese/personal PII (phone, ID card, email, name, hospital)."""
    if not text:
        return ""
    out = _IDCARD_RE.sub("[已脱敏-证件号]", text)
    out = _PHONE_RE.sub("[已脱敏-手机号]", out)
    out = _EMAIL_RE.sub("[已脱敏-邮箱]", out)
    out = _LABELED_NAME_RE.sub(r"\1：[已脱敏-姓名]", out)
    out = _HOSPITAL_RE.sub("[已脱敏-医疗机构]", out)
    return out


def _collect_patient_snapshot(patient_id: str, db_client=None) -> Dict[str, Any]:
    db = db_client or get_mysql_client()
    if not db._tables_initialized:
        db.create_tables()

    with db.get_session() as session:
        member = session.query(FamilyMember).filter(FamilyMember.member_id == patient_id).first()
        reports = (
            session.query(MedicalReport)
            .filter(MedicalReport.patient_id == patient_id)
            .order_by(desc(MedicalReport.exam_date), desc(MedicalReport.created_at))
            .all()
        )
        report_ids = [r.id for r in reports]
        metrics = (
            session.query(MetricRecord)
            .filter(MetricRecord.report_id.in_(report_ids))
            .all()
            if report_ids
            else []
        )
        report_dates = {
            r.id: (r.exam_date or r.created_at).isoformat() if (r.exam_date or r.created_at) else ""
            for r in reports
        }

        all_records: List[Dict[str, Any]] = []
        latest_report_id = reports[0].id if reports else None
        latest_anomalies: List[Dict[str, Any]] = []

        for m in metrics:
            rec = {
                "report_id": m.report_id,
                "exam_date": report_dates.get(m.report_id, ""),
                "metric_name": m.metric_name or "",
                "canonical_name": normalize_metric_name(m.metric_name or ""),
                "metric_value": m.metric_value or "",
                "unit": m.unit or "",
                "reference_range": m.reference_range or "",
                "abnormal_flag": m.abnormal_flag or "N",
                "evidence_text": m.evidence_text or "",
            }
            all_records.append(rec)
            flag_u = str(m.abnormal_flag or "").upper()
            is_abn = flag_u in {"H", "L", "HIGH", "LOW", "高", "低"}
            if is_abn and (latest_report_id is None or m.report_id == latest_report_id):
                latest_anomalies.append(rec)

        member_info = {
            "member_id": patient_id,
            "relation": member.relation if member else "本人",
            "sex": member.sex if member else None,
            "birth_year": member.birth_year if member else None,
            "report_count": len(reports),
            "latest_exam_date": report_dates.get(latest_report_id, "")[:10] if latest_report_id else None,
        }

    trends = detect_subclinical_trends(all_records)
    return {
        "member": member_info,
        "latest_anomalies": latest_anomalies,
        "all_records": all_records,
        "subclinical_trends": trends,
    }


def generate_doctor_visit_brief(
    patient_id: str,
    *,
    chief_complaint: Optional[str] = None,
    db_client=None,
) -> Dict[str, Any]:
    """Generate a 1-page doctor visit brief + 5 suggested questions for the patient."""
    snap = _collect_patient_snapshot(patient_id, db_client=db_client)
    member = snap["member"]
    anomalies = snap["latest_anomalies"]
    trends = snap["subclinical_trends"]

    # Determine suggested departments via deterministic triage router
    triage_seed_parts = [chief_complaint or ""]
    triage_seed_parts.extend(a["canonical_name"] for a in anomalies[:5])
    triage_seed_parts.extend(t["metric_name"] for t in trends[:3])
    triage_query = " ".join(p for p in triage_seed_parts if p).strip() or "体检报告综合解读"
    triage = route_query(triage_query, patient_id)
    primary_dept = triage.get("routed_department", "全科")

    # Build 30-second doctor summary lines
    age_hint = (
        f"约 {datetime.now().year - member['birth_year']} 岁"
        if member.get("birth_year")
        else "年龄未填写"
    )
    sex_hint = member.get("sex") or "性别未填写"
    summary_lines = [
        f"- **基础画像**：{member['relation']}（{sex_hint}，{age_hint}），累计归档 {member['report_count']} 份报告，最近一次体检日期：{member.get('latest_exam_date') or '暂无'}。",
        f"- **主诉/关注点**：{redact_pii(chief_complaint) if chief_complaint else '体检异常指标复查与跨年趋势评估'}。",
        f"- **建议优先就诊科室**：{primary_dept}（置信度 {round(float(triage.get('confidence', 0.0)) * 100)}%）。",
    ]
    if anomalies:
        abn_text = "；".join(
            f"{a['canonical_name']} {a['metric_value']}{a['unit']}（参考 {a['reference_range'] or '—'}，标记 {a['abnormal_flag']}）"
            for a in anomalies[:6]
        )
        summary_lines.append(f"- **最近一次关键异常**：{abn_text}。")
    else:
        summary_lines.append("- **最近一次关键异常**：最新报告暂无显性超标项。")

    if trends:
        trend_text = "；".join(t["message"] for t in trends[:4])
        summary_lines.append(f"- **跨年趋势预警**：{trend_text}")

    # Build 5 practical, safe patient questions for the doctor
    questions: List[str] = []
    if anomalies:
        top_names = "、".join(dict.fromkeys(a["canonical_name"] for a in anomalies[:3]))
        questions.append(f"针对本次偏离参考范围的 {top_names}，是否需要进一步做针对性复查或补充检查项目？")
    else:
        questions.append("目前指标整体在参考范围内，结合我的年龄与既往趋势，下一次常规复查间隔多久更合适？")

    if trends:
        trend_names = "、".join(t["metric_name"] for t in trends[:2])
        questions.append(f"历史体检显示 {trend_names} 呈连续变化趋势，这类变化在临床上应重点警惕哪些生活或代谢因素？")
    else:
        questions.append("是否有需要结合历年体检数据重点追踪的指标基线？")

    questions.extend(
        [
            "饮食、运动、睡眠或体重管理方面，针对我的情况最优先调整哪 1~2 项？",
            "如果后续出现哪些具体症状或指标阈值变化，我应该提前复诊而不是等到下次年度体检？",
            "结合当前检查结果，是否需要评估既往慢病史、家族史或正在服用的药物/保健品影响？",
        ]
    )

    raw_markdown = "\n".join(
        [
            f"# 就诊沟通简报（{member['relation']} · 脱敏版）",
            "",
            "## 1. 给医生看的 30 秒摘要",
            *summary_lines,
            "",
            "## 2. 建议向医生重点咨询的问题",
            *[f"{idx}. {q}" for idx, q in enumerate(questions[:5], start=1)],
        ]
    )
    safe_markdown, safety = enforce_boundary(raw_markdown)

    return {
        "patient_id": patient_id,
        "generated_at": datetime.now().isoformat(),
        "suggested_department": primary_dept,
        "triage": {
            "department": primary_dept,
            "confidence": triage.get("confidence", 0.0),
            "human_review_required": bool(triage.get("human_review_required", False)),
            "reasoning": triage.get("reasoning", ""),
        },
        "latest_anomalies": anomalies,
        "subclinical_trends": trends,
        "questions_for_doctor": questions[:5],
        "markdown": safe_markdown,
        "safety_passed": safety.passed,
    }


def export_redacted_summary(
    patient_id: str,
    *,
    fmt: str = "markdown",
    db_client=None,
) -> Dict[str, Any]:
    """Export a PII-redacted longitudinal summary safe to share with doctors or cloud LLMs."""
    snap = _collect_patient_snapshot(patient_id, db_client=db_client)
    member = snap["member"]
    anomalies = snap["latest_anomalies"]
    trends = snap["subclinical_trends"]
    all_records = snap["all_records"]

    sanitized_records = [
        {
            "exam_date": r["exam_date"][:10],
            "metric_name": r["canonical_name"],
            "original_name": r["metric_name"],
            "metric_value": r["metric_value"],
            "unit": r["unit"],
            "reference_range": r["reference_range"],
            "abnormal_flag": r["abnormal_flag"],
            "evidence_text": redact_pii(r["evidence_text"]),
        }
        for r in sorted(all_records, key=lambda x: x["exam_date"], reverse=True)
    ]

    structured = {
        "profile": {
            "anonymized_id": f"MEMBER_{abs(hash(patient_id)) % 10000:04d}",
            "relation": member["relation"],
            "sex": member["sex"],
            "birth_year": member["birth_year"],
            "report_count": member["report_count"],
            "latest_exam_date": member["latest_exam_date"],
        },
        "latest_anomalies": [
            {
                "metric_name": a["canonical_name"],
                "value": f"{a['metric_value']} {a['unit']}".strip(),
                "reference_range": a["reference_range"],
                "abnormal_flag": a["abnormal_flag"],
            }
            for a in anomalies
        ],
        "subclinical_trends": trends,
        "metrics_history": sanitized_records[:100],
        "privacy_notice": "姓名、证件号、手机号、邮箱与医疗机构名称已自动脱敏，不包含真实个人身份标识。",
    }

    md_lines = [
        f"# 个人健康档案摘要（已脱敏 · {member['relation']}）",
        "",
        f"- 脱敏编号：`{structured['profile']['anonymized_id']}`",
        f"- 性别/出生年份：{member['sex'] or '未填写'} / {member['birth_year'] or '未填写'}",
        f"- 已归档报告数：{member['report_count']}（最近检查：{member['latest_exam_date'] or '暂无'}）",
        "",
        "## 最新异常指标",
    ]
    if anomalies:
        for a in anomalies:
            md_lines.append(
                f"- **{a['canonical_name']}**：{a['metric_value']} {a['unit']}（参考范围：{a['reference_range'] or '—'}，状态：{a['abnormal_flag']}）"
            )
    else:
        md_lines.append("- 暂无显性异常指标")

    md_lines.extend(["", "## 跨年趋势预警"])
    if trends:
        for t in trends:
            md_lines.append(f"- {t['message']}")
    else:
        md_lines.append("- 暂无连续单调趋势预警（至少需要 3 次历史记录）")

    md_lines.extend(["", "## 脱敏历史指标记录（按日期倒序）"])
    if sanitized_records:
        md_lines.append("| 日期 | 标准指标名 | 数值 | 参考范围 | 状态 |")
        md_lines.append("|---|---|---|---|---|")
        for r in sanitized_records[:40]:
            md_lines.append(
                f"| {r['exam_date'] or '—'} | {r['metric_name']} | {r['metric_value']} {r['unit']} | {r['reference_range'] or '—'} | {r['abnormal_flag']} |"
            )
    else:
        md_lines.append("- 暂无指标记录")

    md_lines.extend(["", f"> {structured['privacy_notice']}"])
    markdown_text = "\n".join(md_lines)

    return {
        "patient_id": patient_id,
        "format": fmt,
        "redacted": True,
        "markdown": markdown_text,
        "data": structured,
    }
