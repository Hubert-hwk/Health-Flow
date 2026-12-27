"""Metric synonym normalization and longitudinal subclinical trend detection.

Unifies inconsistent lab indicator names across hospitals (e.g. GLU / FBG -> 空腹血糖)
and flags subclinical monotonic drift even when values remain inside reference bounds.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple


CANONICAL_METRIC_ALIASES: Dict[str, Tuple[str, ...]] = {
    "空腹血糖": ("空腹血糖", "空腹葡萄糖", "血糖(空腹)", "血糖", "glu", "fbg", "fpg", "glucose"),
    "糖化血红蛋白": ("糖化血红蛋白", "hba1c", "a1c", "糖化"),
    "总胆固醇": ("总胆固醇", "tc", "chol", "cholesterol"),
    "甘油三酯": ("甘油三酯", "tg", "triglycerides"),
    "低密度脂蛋白胆固醇": ("低密度脂蛋白胆固醇", "低密度脂蛋白", "ldl-c", "ldlc", "ldl"),
    "高密度脂蛋白胆固醇": ("高密度脂蛋白胆固醇", "高密度脂蛋白", "hdl-c", "hdlc", "hdl"),
    "血尿酸": ("血尿酸", "尿酸", "ua", "uric acid"),
    "谷丙转氨酶": ("谷丙转氨酶", "丙氨酸氨基转移酶", "alt", "gpt"),
    "谷草转氨酶": ("谷草转氨酶", "天门冬氨酸氨基转移酶", "ast", "got"),
    "肌酐": ("肌酐", "血肌酐", "cr", "scr", "creatinine"),
    "促甲状腺激素": ("促甲状腺激素", "tsh"),
    "收缩压": ("收缩压", "高压", "sbp"),
    "舒张压": ("舒张压", "低压", "dbp"),
    "血红蛋白": ("血红蛋白", "hb", "hgb"),
    "白细胞计数": ("白细胞计数", "白细胞", "wbc"),
}

_ALIAS_TO_CANONICAL: Dict[str, str] = {}
for _canonical, _aliases in CANONICAL_METRIC_ALIASES.items():
    for _alias in _aliases:
        _ALIAS_TO_CANONICAL[_alias.lower()] = _canonical


def _clean_key(name: str) -> str:
    return re.sub(r"[\s（）()\[\]【】]+", "", (name or "").strip()).lower()


def normalize_metric_name(name: str) -> str:
    """Map hospital-specific lab metric aliases to a canonical Chinese indicator name."""
    raw = (name or "").strip()
    if not raw:
        return ""
    lowered = raw.lower()
    if lowered in _ALIAS_TO_CANONICAL:
        return _ALIAS_TO_CANONICAL[lowered]
    compact = _clean_key(raw)
    for alias, canonical in _ALIAS_TO_CANONICAL.items():
        if compact == _clean_key(alias):
            return canonical
    return raw


def get_metric_aliases(name: str) -> List[str]:
    """Return all known aliases (including the canonical name) for SQL matching."""
    canonical = normalize_metric_name(name)
    aliases = set(CANONICAL_METRIC_ALIASES.get(canonical, ()))
    aliases.add(canonical)
    if name.strip():
        aliases.add(name.strip())
    return sorted(aliases)


def parse_numeric_value(raw: Any) -> Optional[float]:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    match = re.search(r"-?\d+(?:\.\d+)?", str(raw))
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None


def parse_reference_bounds(reference_range: Optional[str]) -> Tuple[Optional[float], Optional[float]]:
    if not reference_range:
        return None, None
    cleaned = reference_range.replace("～", "-").replace("~", "-").replace(" ", "")
    match = re.search(r"(-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)", cleaned)
    if not match:
        return None, None
    try:
        return float(match.group(1)), float(match.group(2))
    except ValueError:
        return None, None


def detect_subclinical_trends(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Detect longitudinal monotonic drift across >= 3 chronological measurements.

    Each input record should provide:
    - metric_name, metric_value, exam_date (ISO str or comparable), unit, reference_range, abnormal_flag
    """
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for item in records:
        canonical = normalize_metric_name(str(item.get("metric_name", "")))
        val = parse_numeric_value(item.get("metric_value") if "metric_value" in item else item.get("value"))
        if not canonical or val is None:
            continue
        grouped.setdefault(canonical, []).append({**item, "_canonical": canonical, "_num": val})

    warnings: List[Dict[str, Any]] = []
    for canonical, series in grouped.items():
        if len(series) < 3:
            continue
        series.sort(key=lambda r: str(r.get("exam_date") or ""))
        nums = [r["_num"] for r in series]
        strictly_rising = all(nums[i] < nums[i + 1] for i in range(len(nums) - 1))
        strictly_falling = all(nums[i] > nums[i + 1] for i in range(len(nums) - 1))
        if not (strictly_rising or strictly_falling):
            continue

        first_val, last_val = nums[0], nums[-1]
        if first_val == 0:
            pct_change = 0.0
        else:
            pct_change = round(((last_val - first_val) / abs(first_val)) * 100.0, 1)

        latest = series[-1]
        ref_range = latest.get("reference_range")
        low, high = parse_reference_bounds(ref_range)
        abnormal_flag = str(latest.get("abnormal_flag") or "").upper()
        currently_abnormal = abnormal_flag in {"H", "L", "HIGH", "LOW", "高", "低"}
        if not currently_abnormal and low is not None and high is not None:
            currently_abnormal = last_val < low or last_val > high

        direction = "rising" if strictly_rising else "falling"
        dir_zh = "连续上升" if strictly_rising else "连续下降"
        status_zh = "已超出参考范围" if currently_abnormal else "虽仍在参考范围内，但呈单调趋势"
        warnings.append(
            {
                "metric_name": canonical,
                "direction": direction,
                "points": len(nums),
                "values": nums,
                "dates": [str(r.get("exam_date") or "")[:10] for r in series],
                "unit": latest.get("unit"),
                "reference_range": ref_range,
                "change_percent": pct_change,
                "currently_abnormal": currently_abnormal,
                "alert_level": "high" if currently_abnormal else "watch",
                "message": (
                    f"{canonical}连续 {len(nums)} 次检查{dir_zh}（"
                    f"{' → '.join(str(v) for v in nums)} {latest.get('unit') or ''}，"
                    f"累计变化 {pct_change:+.1f}%），{status_zh}，建议随访复查。"
                ).strip(),
            }
        )

    warnings.sort(key=lambda w: (0 if w["alert_level"] == "high" else 1, -abs(w["change_percent"])))
    return warnings
