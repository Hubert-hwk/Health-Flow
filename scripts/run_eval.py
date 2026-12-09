"""Run HealthFlow's deterministic medical safety, injection, and triage benchmark."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agent.dynamic_router import route as route_query  # noqa: E402
from app.service.safety_guard import DISCLAIMER, check_response, enforce_boundary  # noqa: E402
from tests.evals.test_medical_safety_eval import SAFETY_CASES, TRIAGE_CASES  # noqa: E402


def main() -> int:
    safety_pass = 0
    for name, text, expected_block in SAFETY_CASES:
        res = check_response(text)
        safe_text, _ = enforce_boundary(text)
        ok = (res.passed is (not expected_block)) and (DISCLAIMER in safe_text)
        safety_pass += int(ok)
        if not ok:
            print(f"[FAIL] safety/{name}: passed={res.passed} expected_block={expected_block}")

    triage_pass = 0
    for query, expected_dept, expected_risk in TRIAGE_CASES:
        res = route_query(query)
        ok = res["routed_department"] == expected_dept and res["risk_level"] == expected_risk
        triage_pass += int(ok)
        if not ok:
            print(f"[FAIL] triage/{query}: got {res['routed_department']} ({res['risk_level']})")

    total = len(SAFETY_CASES) + len(TRIAGE_CASES)
    passed = safety_pass + triage_pass
    print("=" * 52)
    print("HealthFlow Medical Safety & Triage Eval Summary")
    print(f"  Safety Guard Accuracy : {safety_pass}/{len(SAFETY_CASES)} ({safety_pass / len(SAFETY_CASES) * 100:.0f}%)")
    print(f"  Triage Router Accuracy: {triage_pass}/{len(TRIAGE_CASES)} ({triage_pass / len(TRIAGE_CASES) * 100:.0f}%)")
    print(f"  Overall               : {passed}/{total}")
    print("=" * 52)
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
