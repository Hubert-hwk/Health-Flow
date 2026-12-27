"""Built-in anonymized 3-year demo medical profiles for 10-second onboarding.

Seeds two synthetic family profiles (`demo_self`, `demo_father`) spanning
2024–2026 with realistic normalized [0, 0, 1000, 1000] BBox coordinates,
hospital synonym variations (GLU / 空腹葡萄糖 / 空腹血糖), subclinical
monotonic drift, and immediate LocalVectorStore indexing.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List

from app.data.local_vector import LocalVectorStore
from app.data.models import FamilyMember, MedicalReport, MetricRecord
from app.data.mysql_client import get_mysql_client


_DEMO_PROFILES: List[Dict[str, Any]] = [
    {
        "member_id": "demo_self",
        "name": "示范-本人",
        "relation": "本人",
        "sex": "男",
        "birth_year": 1994,
        "notes": "内置脱敏示例档案（含 2024-2026 三年体检数据，可体验同义词归一化、亚健康趋势预警与 BBox 高亮）",
        "reports": [
            {
                "exam_date": datetime(2024, 4, 18, 9, 0),
                "report_type": "体检",
                "department": "全科",
                "raw_text": "2024年度体检报告：GLU 5.3 mmol/L，总胆固醇 4.5 mmol/L，血尿酸 385 umol/L，ALT 24 U/L。",
                "metrics": [
                    {
                        "metric_name": "GLU",
                        "metric_value": "5.3",
                        "unit": "mmol/L",
                        "reference_range": "3.9-6.1",
                        "abnormal_flag": "N",
                        "page_number": 1,
                        "bbox": [90, 210, 560, 255],
                        "bbox_normalized": [95, 220, 560, 265],
                        "evidence_text": "GLU（空腹） 5.3 mmol/L  参考范围 3.9-6.1",
                        "source_id": "DEMO-SELF-2024-GLU",
                    },
                    {
                        "metric_name": "总胆固醇",
                        "metric_value": "4.5",
                        "unit": "mmol/L",
                        "reference_range": "2.8-5.2",
                        "abnormal_flag": "N",
                        "page_number": 1,
                        "bbox": [90, 290, 560, 335],
                        "bbox_normalized": [95, 310, 560, 355],
                        "evidence_text": "总胆固醇(TC) 4.5 mmol/L  参考范围 2.8-5.2",
                        "source_id": "DEMO-SELF-2024-TC",
                    },
                    {
                        "metric_name": "血尿酸",
                        "metric_value": "385",
                        "unit": "umol/L",
                        "reference_range": "208-428",
                        "abnormal_flag": "N",
                        "page_number": 1,
                        "bbox": [90, 370, 560, 415],
                        "bbox_normalized": [95, 405, 560, 450],
                        "evidence_text": "血尿酸(UA) 385 umol/L  参考范围 208-428",
                        "source_id": "DEMO-SELF-2024-UA",
                    },
                    {
                        "metric_name": "ALT",
                        "metric_value": "24",
                        "unit": "U/L",
                        "reference_range": "9-50",
                        "abnormal_flag": "N",
                        "page_number": 1,
                        "bbox": [90, 450, 560, 495],
                        "bbox_normalized": [95, 500, 560, 545],
                        "evidence_text": "ALT 24 U/L  参考范围 9-50",
                        "source_id": "DEMO-SELF-2024-ALT",
                    },
                ],
            },
            {
                "exam_date": datetime(2025, 4, 22, 9, 15),
                "report_type": "体检",
                "department": "内分泌科",
                "raw_text": "2025年度体检报告：空腹葡萄糖 5.8 mmol/L，TC 4.9 mmol/L，尿酸 415 umol/L，谷丙转氨酶 36 U/L。",
                "metrics": [
                    {
                        "metric_name": "空腹葡萄糖",
                        "metric_value": "5.8",
                        "unit": "mmol/L",
                        "reference_range": "3.9-6.1",
                        "abnormal_flag": "N",
                        "trend": "↑",
                        "page_number": 1,
                        "bbox": [90, 210, 560, 255],
                        "bbox_normalized": [95, 220, 560, 265],
                        "evidence_text": "空腹葡萄糖 5.8 mmol/L  参考范围 3.9-6.1",
                        "source_id": "DEMO-SELF-2025-GLU",
                    },
                    {
                        "metric_name": "TC",
                        "metric_value": "4.9",
                        "unit": "mmol/L",
                        "reference_range": "2.8-5.2",
                        "abnormal_flag": "N",
                        "trend": "↑",
                        "page_number": 1,
                        "bbox": [90, 290, 560, 335],
                        "bbox_normalized": [95, 310, 560, 355],
                        "evidence_text": "TC 4.9 mmol/L  参考范围 2.8-5.2",
                        "source_id": "DEMO-SELF-2025-TC",
                    },
                    {
                        "metric_name": "尿酸",
                        "metric_value": "415",
                        "unit": "umol/L",
                        "reference_range": "208-428",
                        "abnormal_flag": "N",
                        "trend": "↑",
                        "page_number": 1,
                        "bbox": [90, 370, 560, 415],
                        "bbox_normalized": [95, 405, 560, 450],
                        "evidence_text": "尿酸 415 umol/L  参考范围 208-428",
                        "source_id": "DEMO-SELF-2025-UA",
                    },
                    {
                        "metric_name": "谷丙转氨酶",
                        "metric_value": "36",
                        "unit": "U/L",
                        "reference_range": "9-50",
                        "abnormal_flag": "N",
                        "trend": "↑",
                        "page_number": 1,
                        "bbox": [90, 450, 560, 495],
                        "bbox_normalized": [95, 500, 560, 545],
                        "evidence_text": "谷丙转氨酶 36 U/L  参考范围 9-50",
                        "source_id": "DEMO-SELF-2025-ALT",
                    },
                ],
            },
            {
                "exam_date": datetime(2026, 4, 15, 8, 50),
                "report_type": "体检",
                "department": "内分泌科",
                "raw_text": "2026年度体检报告：空腹血糖 6.5 mmol/L 偏高，总胆固醇 5.1 mmol/L（接近上限），血尿酸 452 umol/L 偏高，谷丙转氨酶 56 U/L 偏高。",
                "metrics": [
                    {
                        "metric_name": "空腹血糖",
                        "metric_value": "6.5",
                        "unit": "mmol/L",
                        "reference_range": "3.9-6.1",
                        "abnormal_flag": "H",
                        "trend": "↑",
                        "page_number": 1,
                        "bbox": [90, 210, 560, 255],
                        "bbox_normalized": [95, 220, 560, 265],
                        "evidence_text": "空腹血糖 6.5 mmol/L ↑  参考范围 3.9-6.1",
                        "source_id": "DEMO-SELF-2026-GLU",
                    },
                    {
                        "metric_name": "总胆固醇",
                        "metric_value": "5.1",
                        "unit": "mmol/L",
                        "reference_range": "2.8-5.2",
                        "abnormal_flag": "N",
                        "trend": "↑",
                        "page_number": 1,
                        "bbox": [90, 290, 560, 335],
                        "bbox_normalized": [95, 310, 560, 355],
                        "evidence_text": "总胆固醇 5.1 mmol/L  参考范围 2.8-5.2",
                        "source_id": "DEMO-SELF-2026-TC",
                    },
                    {
                        "metric_name": "血尿酸",
                        "metric_value": "452",
                        "unit": "umol/L",
                        "reference_range": "208-428",
                        "abnormal_flag": "H",
                        "trend": "↑",
                        "page_number": 1,
                        "bbox": [90, 370, 560, 415],
                        "bbox_normalized": [95, 405, 560, 450],
                        "evidence_text": "血尿酸 452 umol/L ↑  参考范围 208-428",
                        "source_id": "DEMO-SELF-2026-UA",
                    },
                    {
                        "metric_name": "谷丙转氨酶",
                        "metric_value": "56",
                        "unit": "U/L",
                        "reference_range": "9-50",
                        "abnormal_flag": "H",
                        "trend": "↑",
                        "page_number": 1,
                        "bbox": [90, 450, 560, 495],
                        "bbox_normalized": [95, 500, 560, 545],
                        "evidence_text": "谷丙转氨酶 56 U/L ↑  参考范围 9-50",
                        "source_id": "DEMO-SELF-2026-ALT",
                    },
                ],
            },
        ],
    },
    {
        "member_id": "demo_father",
        "name": "示范-父亲",
        "relation": "父亲",
        "sex": "男",
        "birth_year": 1966,
        "notes": "内置脱敏示例档案（心血管与血压血脂追踪演示）",
        "reports": [
            {
                "exam_date": datetime(2024, 5, 10, 9, 30),
                "report_type": "体检",
                "department": "心内科",
                "raw_text": "2024体检：收缩压 132 mmHg，LDL-C 3.1 mmol/L，甘油三酯 1.6 mmol/L。",
                "metrics": [
                    {
                        "metric_name": "收缩压",
                        "metric_value": "132",
                        "unit": "mmHg",
                        "reference_range": "90-139",
                        "abnormal_flag": "N",
                        "page_number": 1,
                        "bbox": [100, 200, 540, 245],
                        "bbox_normalized": [110, 210, 550, 255],
                        "evidence_text": "收缩压 132 mmHg  参考范围 90-139",
                        "source_id": "DEMO-FATHER-2024-SBP",
                    },
                    {
                        "metric_name": "LDL-C",
                        "metric_value": "3.1",
                        "unit": "mmol/L",
                        "reference_range": "0-3.4",
                        "abnormal_flag": "N",
                        "page_number": 1,
                        "bbox": [100, 300, 540, 345],
                        "bbox_normalized": [110, 320, 550, 365],
                        "evidence_text": "LDL-C 3.1 mmol/L  参考范围 0-3.4",
                        "source_id": "DEMO-FATHER-2024-LDL",
                    },
                ],
            },
            {
                "exam_date": datetime(2025, 5, 14, 9, 20),
                "report_type": "体检",
                "department": "心内科",
                "raw_text": "2025体检：收缩压 141 mmHg 偏高，低密度脂蛋白 3.5 mmol/L 偏高。",
                "metrics": [
                    {
                        "metric_name": "收缩压",
                        "metric_value": "141",
                        "unit": "mmHg",
                        "reference_range": "90-139",
                        "abnormal_flag": "H",
                        "trend": "↑",
                        "page_number": 1,
                        "bbox": [100, 200, 540, 245],
                        "bbox_normalized": [110, 210, 550, 255],
                        "evidence_text": "收缩压 141 mmHg ↑  参考范围 90-139",
                        "source_id": "DEMO-FATHER-2025-SBP",
                    },
                    {
                        "metric_name": "低密度脂蛋白",
                        "metric_value": "3.5",
                        "unit": "mmol/L",
                        "reference_range": "0-3.4",
                        "abnormal_flag": "H",
                        "trend": "↑",
                        "page_number": 1,
                        "bbox": [100, 300, 540, 345],
                        "bbox_normalized": [110, 320, 550, 365],
                        "evidence_text": "低密度脂蛋白 3.5 mmol/L ↑  参考范围 0-3.4",
                        "source_id": "DEMO-FATHER-2025-LDL",
                    },
                ],
            },
            {
                "exam_date": datetime(2026, 5, 12, 8, 45),
                "report_type": "体检",
                "department": "心内科",
                "raw_text": "2026体检：收缩压 148 mmHg 偏高，低密度脂蛋白胆固醇 3.9 mmol/L 偏高，甘油三酯 2.2 mmol/L 偏高。",
                "metrics": [
                    {
                        "metric_name": "收缩压",
                        "metric_value": "148",
                        "unit": "mmHg",
                        "reference_range": "90-139",
                        "abnormal_flag": "H",
                        "trend": "↑",
                        "page_number": 1,
                        "bbox": [100, 200, 540, 245],
                        "bbox_normalized": [110, 210, 550, 255],
                        "evidence_text": "收缩压 148 mmHg ↑  参考范围 90-139",
                        "source_id": "DEMO-FATHER-2026-SBP",
                    },
                    {
                        "metric_name": "低密度脂蛋白胆固醇",
                        "metric_value": "3.9",
                        "unit": "mmol/L",
                        "reference_range": "0-3.4",
                        "abnormal_flag": "H",
                        "trend": "↑",
                        "page_number": 1,
                        "bbox": [100, 300, 540, 345],
                        "bbox_normalized": [110, 320, 550, 365],
                        "evidence_text": "低密度脂蛋白胆固醇 3.9 mmol/L ↑  参考范围 0-3.4",
                        "source_id": "DEMO-FATHER-2026-LDL",
                    },
                    {
                        "metric_name": "甘油三酯",
                        "metric_value": "2.2",
                        "unit": "mmol/L",
                        "reference_range": "0.4-1.7",
                        "abnormal_flag": "H",
                        "trend": "↑",
                        "page_number": 1,
                        "bbox": [100, 400, 540, 445],
                        "bbox_normalized": [110, 425, 550, 470],
                        "evidence_text": "甘油三酯 2.2 mmol/L ↑  参考范围 0.4-1.7",
                        "source_id": "DEMO-FATHER-2026-TG",
                    },
                ],
            },
        ],
    },
]


def seed_demo_data(db_client=None) -> Dict[str, Any]:
    """Idempotently seed anonymized 3-year family demo profiles and reports."""
    db = db_client or get_mysql_client()
    if not db._tables_initialized:
        db.create_tables()

    local_store = LocalVectorStore(db_client=db)
    created_members = 0
    created_reports = 0
    to_index: List[Dict[str, Any]] = []

    with db.get_session() as session:
        for profile in _DEMO_PROFILES:
            mid = profile["member_id"]
            existing_member = session.query(FamilyMember).filter(FamilyMember.member_id == mid).first()
            if existing_member is None:
                session.add(
                    FamilyMember(
                        member_id=mid,
                        name=profile["name"],
                        relation=profile["relation"],
                        sex=profile["sex"],
                        birth_year=profile["birth_year"],
                        notes=profile["notes"],
                        is_demo=True,
                    )
                )
                created_members += 1

            existing_report_count = (
                session.query(MedicalReport).filter(MedicalReport.patient_id == mid).count()
            )
            if existing_report_count > 0:
                continue

            for rep_spec in profile["reports"]:
                rep = MedicalReport(
                    patient_id=mid,
                    report_type=rep_spec["report_type"],
                    department=rep_spec["department"],
                    exam_date=rep_spec["exam_date"],
                    created_at=rep_spec["exam_date"],
                    parsed_content={
                        "report_type": rep_spec["report_type"],
                        "raw_text": rep_spec["raw_text"],
                        "page_count": 1,
                        "metric_count": len(rep_spec["metrics"]),
                        "is_demo": True,
                    },
                )
                session.add(rep)
                session.flush()
                created_reports += 1

                for m in rep_spec["metrics"]:
                    session.add(
                        MetricRecord(
                            report_id=rep.id,
                            metric_name=m["metric_name"],
                            metric_value=m["metric_value"],
                            unit=m.get("unit"),
                            reference_range=m.get("reference_range"),
                            trend=m.get("trend"),
                            abnormal_flag=m.get("abnormal_flag"),
                            bbox=m.get("bbox"),
                            bbox_normalized=m.get("bbox_normalized"),
                            page_number=m.get("page_number"),
                            evidence_text=m.get("evidence_text"),
                            source_id=m.get("source_id"),
                        )
                    )

                to_index.append(
                    {
                        "report_id": rep.id,
                        "patient_id": mid,
                        "text": rep_spec["raw_text"],
                        "department": rep_spec["department"],
                    }
                )

    for item in to_index:
        local_store.index_report(**item)

    return {
        "seeded": created_members > 0 or created_reports > 0,
        "created_members": created_members,
        "created_reports": created_reports,
        "demo_member_ids": [p["member_id"] for p in _DEMO_PROFILES],
        "message": (
            f"已导入 {created_members} 位示例成员、{created_reports} 份跨年脱敏体检报告"
            if (created_members or created_reports)
            else "内置示例档案已存在，无需重复导入"
        ),
    }
