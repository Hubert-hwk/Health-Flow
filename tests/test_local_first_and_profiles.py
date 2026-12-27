"""Tests for Local-First KG/vector fallback, metric normalization, family profiles, demo seed, and visit brief."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import get_settings
from app.data.local_kg import get_local_kg
from app.data.local_vector import LocalVectorStore
from app.data.mysql_client import MySQLClient
from app.service.demo_seed import seed_demo_data
from app.service.metric_normalizer import (
    detect_subclinical_trends,
    get_metric_aliases,
    normalize_metric_name,
)
from app.service.visit_brief import (
    export_redacted_summary,
    generate_doctor_visit_brief,
    redact_pii,
)


def test_local_kg_zero_dependency_queries() -> None:
    kg = get_local_kg()
    assert kg.connect() is True
    assert kg.get_department("胸痛") == "心内科"
    assert kg.get_department("空腹血糖") == "内分泌科"
    hits = kg.query_by_entity("高血糖", limit=5)
    assert len(hits) > 0
    assert any("内分泌科" in str(h.get("related_entity", "")) for h in hits)
    diag = kg.find_diagnosis_path(["多饮", "多尿", "乏力"])
    assert diag and diag[0]["disease"] == "2型糖尿病"


def test_local_vector_store_index_and_search(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'vec.db'}")
    get_settings.cache_clear()
    db = MySQLClient()
    db.create_tables()
    try:
        from app.data.models import MedicalReport

        with db.get_session() as session:
            rep = MedicalReport(patient_id="P_VEC", report_type="体检", department="内分泌科")
            session.add(rep)
            session.flush()
            rep_id = rep.id

        store = LocalVectorStore(db_client=db)
        n = store.index_report(
            report_id=rep_id,
            patient_id="P_VEC",
            text="2026体检报告：空腹血糖 6.8 mmol/L 偏高，糖化血红蛋白 6.4%。",
            department="内分泌科",
        )
        assert n == 1

        results = store.search("空腹血糖偏高怎么办", top_k=3, department="内分泌科")
        assert len(results) == 1
        assert results[0]["report_id"] == rep_id
        assert results[0]["source_id"].startswith("V-R")

        store.delete_by_report_id(rep_id)
        assert store.search("空腹血糖", top_k=3) == []
    finally:
        db.close()
        get_settings.cache_clear()


def test_metric_normalizer_and_subclinical_drift() -> None:
    assert normalize_metric_name("GLU") == "空腹血糖"
    assert normalize_metric_name("空腹葡萄糖") == "空腹血糖"
    assert normalize_metric_name("ALT") == "谷丙转氨酶"
    assert "GLU" in [a.upper() for a in get_metric_aliases("空腹血糖")]

    alerts = detect_subclinical_trends(
        [
            {"metric_name": "GLU", "metric_value": "5.1", "exam_date": "2024-04-01", "unit": "mmol/L", "reference_range": "3.9-6.1", "abnormal_flag": "N"},
            {"metric_name": "空腹葡萄糖", "metric_value": "5.5", "exam_date": "2025-04-01", "unit": "mmol/L", "reference_range": "3.9-6.1", "abnormal_flag": "N"},
            {"metric_name": "空腹血糖", "metric_value": "5.9", "exam_date": "2026-04-01", "unit": "mmol/L", "reference_range": "3.9-6.1", "abnormal_flag": "N"},
        ]
    )
    assert len(alerts) == 1
    assert alerts[0]["metric_name"] == "空腹血糖"
    assert alerts[0]["direction"] == "rising"
    assert alerts[0]["alert_level"] == "watch"
    assert alerts[0]["currently_abnormal"] is False


def test_pii_redaction_and_demo_seed_workflow(tmp_path, monkeypatch) -> None:
    raw = "姓名：张三，手机号 13812345678，身份证 11010119900101123X，就诊于北京协和医院，邮箱 zhangsan@example.com"
    redacted = redact_pii(raw)
    assert "张三" not in redacted
    assert "13812345678" not in redacted
    assert "11010119900101123X" not in redacted
    assert "北京协和医院" not in redacted
    assert "zhangsan@example.com" not in redacted

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'demo.db'}")
    get_settings.cache_clear()
    db = MySQLClient()
    db.create_tables()
    try:
        res1 = seed_demo_data(db_client=db)
        assert res1["seeded"] is True
        assert res1["created_members"] == 2
        assert res1["created_reports"] == 6

        # Idempotent second call
        res2 = seed_demo_data(db_client=db)
        assert res2["seeded"] is False
        assert res2["created_reports"] == 0

        brief = generate_doctor_visit_brief("demo_self", chief_complaint="最近体检血糖和尿酸偏高", db_client=db)
        assert brief["suggested_department"] == "内分泌科"
        assert len(brief["subclinical_trends"]) >= 2
        assert len(brief["questions_for_doctor"]) == 5
        assert "仅供参考" in brief["markdown"] or "咨询专业医生" in brief["markdown"]

        exported = export_redacted_summary("demo_self", fmt="markdown", db_client=db)
        assert exported["redacted"] is True
        assert "空腹血糖" in exported["markdown"]
    finally:
        db.close()
        get_settings.cache_clear()


def test_profile_demo_and_subclinical_endpoints() -> None:
    from app.main import app

    client = TestClient(app)

    seed_resp = client.post("/api/health/demo/seed")
    assert seed_resp.status_code == 200
    assert "demo_self" in seed_resp.json()["demo_member_ids"]

    profiles_resp = client.get("/api/health/profiles")
    assert profiles_resp.status_code == 200
    profiles = profiles_resp.json()["profiles"]
    assert any(p["member_id"] == "demo_self" and p["report_count"] >= 3 for p in profiles)

    # Synonym-normalized longitudinal trend across GLU -> 空腹葡萄糖 -> 空腹血糖
    trend_resp = client.get("/api/health/metric/trend?patient_id=demo_self&metric_name=空腹血糖&days=1460")
    assert trend_resp.status_code == 200
    trend_data = trend_resp.json()
    assert trend_data["canonical_name"] == "空腹血糖"
    assert len(trend_data["data_points"]) >= 3
    assert len(trend_data["subclinical_alerts"]) >= 1

    sub_resp = client.get("/api/health/metric/subclinical?patient_id=demo_self")
    assert sub_resp.status_code == 200
    assert sub_resp.json()["count"] >= 2

    brief_resp = client.get("/api/health/profiles/demo_self/visit-brief")
    assert brief_resp.status_code == 200
    assert brief_resp.json()["suggested_department"] == "内分泌科"

    export_resp = client.get("/api/health/profiles/demo_self/export-redacted?fmt=markdown")
    assert export_resp.status_code == 200
    assert export_resp.json()["redacted"] is True

    # Upsert and delete custom family profile
    up_resp = client.post(
        "/api/health/profiles",
        json={"member_id": "test_mom", "name": "妈妈", "relation": "母亲", "sex": "女", "birth_year": 1968},
    )
    assert up_resp.status_code == 200
    assert up_resp.json()["member_id"] == "test_mom"

    del_resp = client.delete("/api/health/profiles/test_mom")
    assert del_resp.status_code == 200
