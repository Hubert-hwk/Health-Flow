"""Family member profile space, demo seeding, visit brief, and redacted export APIs."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import db_dependency
from app.data.models import FamilyMember, MedicalReport, MetricRecord
from app.service.demo_seed import seed_demo_data
from app.service.metric_normalizer import detect_subclinical_trends
from app.service.visit_brief import export_redacted_summary, generate_doctor_visit_brief


router = APIRouter()


class FamilyMemberCreate(BaseModel):
    member_id: str = Field(..., min_length=1, max_length=64, description="成员唯一标识（兼容 patient_id）")
    name: str = Field(..., min_length=1, max_length=64, description="显示名称，如 本人 / 爸爸 / 妈妈")
    relation: str = Field("本人", max_length=32, description="家庭关系")
    sex: Optional[str] = Field(None, max_length=16)
    birth_year: Optional[int] = Field(None, ge=1900, le=2100)
    notes: Optional[str] = None


class FamilyMemberSummary(BaseModel):
    member_id: str
    name: str
    relation: str
    sex: Optional[str] = None
    birth_year: Optional[int] = None
    notes: Optional[str] = None
    is_demo: bool = False
    report_count: int = 0
    latest_exam_date: Optional[str] = None
    latest_anomaly_count: int = 0
    subclinical_alert_count: int = 0


class FamilyProfileListResponse(BaseModel):
    profiles: List[FamilyMemberSummary]
    count: int


def _summarize_member(
    db: Session,
    *,
    member_id: str,
    name: str,
    relation: str,
    sex: Optional[str] = None,
    birth_year: Optional[int] = None,
    notes: Optional[str] = None,
    is_demo: bool = False,
) -> FamilyMemberSummary:
    reports = (
        db.query(MedicalReport)
        .filter(MedicalReport.patient_id == member_id)
        .order_by(desc(MedicalReport.exam_date), desc(MedicalReport.created_at))
        .all()
    )
    report_ids = [r.id for r in reports]
    latest_id = reports[0].id if reports else None
    latest_dt = (reports[0].exam_date or reports[0].created_at) if reports else None

    latest_anomaly_count = 0
    subclinical_alert_count = 0
    if report_ids:
        report_dates = {
            r.id: (r.exam_date or r.created_at).isoformat() if (r.exam_date or r.created_at) else ""
            for r in reports
        }
        metrics = db.query(MetricRecord).filter(MetricRecord.report_id.in_(report_ids)).all()
        records = []
        for m in metrics:
            flag_u = str(m.abnormal_flag or "").upper()
            if m.report_id == latest_id and flag_u in {"H", "L", "HIGH", "LOW", "高", "低"}:
                latest_anomaly_count += 1
            records.append(
                {
                    "metric_name": m.metric_name or "",
                    "metric_value": m.metric_value or "",
                    "unit": m.unit,
                    "reference_range": m.reference_range,
                    "abnormal_flag": m.abnormal_flag,
                    "exam_date": report_dates.get(m.report_id, ""),
                }
            )
        subclinical_alert_count = len(detect_subclinical_trends(records))

    return FamilyMemberSummary(
        member_id=member_id,
        name=name,
        relation=relation,
        sex=sex,
        birth_year=birth_year,
        notes=notes,
        is_demo=is_demo,
        report_count=len(reports),
        latest_exam_date=latest_dt.isoformat()[:10] if latest_dt else None,
        latest_anomaly_count=latest_anomaly_count,
        subclinical_alert_count=subclinical_alert_count,
    )


@router.get("/profiles", response_model=FamilyProfileListResponse)
async def list_profiles(db: Session = Depends(db_dependency)):
    """列出所有家庭成员档案（同时兼容已有历史报告中未显式建档的 patient_id）。"""
    members = db.query(FamilyMember).order_by(FamilyMember.created_at.asc()).all()
    known_ids = {m.member_id for m in members}

    summaries = [
        _summarize_member(
            db,
            member_id=m.member_id,
            name=m.name,
            relation=m.relation or "本人",
            sex=m.sex,
            birth_year=m.birth_year,
            notes=m.notes,
            is_demo=bool(m.is_demo),
        )
        for m in members
    ]

    # Backward-compatible discovery of patient_ids from existing reports
    orphan_pids = (
        db.query(MedicalReport.patient_id)
        .distinct()
        .all()
    )
    for (pid,) in orphan_pids:
        if pid and pid not in known_ids:
            summaries.append(
                _summarize_member(
                    db,
                    member_id=pid,
                    name=pid,
                    relation="未分组",
                )
            )

    return FamilyProfileListResponse(profiles=summaries, count=len(summaries))


@router.post("/profiles", response_model=FamilyMemberSummary)
async def upsert_profile(payload: FamilyMemberCreate, db: Session = Depends(db_dependency)):
    """新建或更新家庭成员档案。"""
    mid = payload.member_id.strip()
    existing = db.query(FamilyMember).filter(FamilyMember.member_id == mid).first()
    if existing is None:
        existing = FamilyMember(
            member_id=mid,
            name=payload.name.strip(),
            relation=payload.relation.strip() or "本人",
            sex=payload.sex,
            birth_year=payload.birth_year,
            notes=payload.notes,
            is_demo=False,
        )
        db.add(existing)
    else:
        existing.name = payload.name.strip()
        existing.relation = payload.relation.strip() or existing.relation
        existing.sex = payload.sex
        existing.birth_year = payload.birth_year
        existing.notes = payload.notes
        existing.updated_at = datetime.now()
    db.commit()
    return _summarize_member(
        db,
        member_id=existing.member_id,
        name=existing.name,
        relation=existing.relation,
        sex=existing.sex,
        birth_year=existing.birth_year,
        notes=existing.notes,
        is_demo=bool(existing.is_demo),
    )


@router.delete("/profiles/{member_id}")
async def delete_profile(member_id: str, db: Session = Depends(db_dependency)):
    """删除家庭成员档案（保留底层历史报告记录，避免误删体检原件）。"""
    existing = db.query(FamilyMember).filter(FamilyMember.member_id == member_id).first()
    if existing is None:
        raise HTTPException(status_code=404, detail="家庭成员档案不存在")
    db.delete(existing)
    db.commit()
    return {"message": "成员档案已删除", "member_id": member_id}


@router.post("/demo/seed")
async def seed_demo_profiles():
    """一键导入内置 3 年脱敏示范档案（幂等）。"""
    return seed_demo_data()


@router.get("/profiles/{member_id}/visit-brief")
async def get_visit_brief(
    member_id: str,
    chief_complaint: Optional[str] = Query(None, description="可选：本次就诊主诉或关注点"),
) -> Dict[str, Any]:
    """一键生成 1 页纸就诊沟通简报（30 秒医生摘要 + 建议向医生提问的 5 个问题）。"""
    return generate_doctor_visit_brief(member_id, chief_complaint=chief_complaint)


@router.get("/profiles/{member_id}/export-redacted")
async def get_redacted_export(
    member_id: str,
    fmt: str = Query("markdown", pattern="^(markdown|json)$", description="导出格式：markdown 或 json"),
) -> Dict[str, Any]:
    """导出 PII 隐私脱敏后的个人健康档案摘要。"""
    return export_redacted_summary(member_id, fmt=fmt)
