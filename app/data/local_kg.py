"""Local-First embedded medical knowledge graph (zero external Neo4j dependency).

Provides a curated, deterministic ontology covering common physical-exam
biomarkers, chronic conditions, symptoms, examinations, and departments.
Used automatically as a seamless fallback whenever Neo4j is unconfigured or offline.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


_DISEASES: Dict[str, Dict[str, Any]] = {
    "2型糖尿病": {
        "aliases": ["糖尿病", "高血糖", "空腹血糖", "糖化血红蛋白"],
        "department": "内分泌科",
        "description": "以慢性高血糖为特征的代谢性疾病，体检常表现为控糖指标或空腹血糖升高。",
        "symptoms": [
            {"name": "多饮", "description": "口渴感明显、饮水量增多"},
            {"name": "多尿", "description": "排尿次数或夜尿明显增多"},
            {"name": "乏力", "description": "持续疲倦、精力下降"},
            {"name": "体重下降", "description": "无明显节食情况下体重减轻"},
        ],
        "examinations": [
            {"name": "空腹血糖", "description": "评估基础血糖水平（常规参考 3.9-6.1 mmol/L）"},
            {"name": "糖化血红蛋白", "description": "反映近 2-3 个月平均血糖控制水平"},
            {"name": "口服葡萄糖耐量试验(OGTT)", "description": "评估糖耐量受损与餐后血糖反应"},
        ],
        "drugs": [
            {"name": "二甲双胍", "description": "常用一线降糖药（具体用药须遵医嘱）"},
            {"name": "SGLT2抑制剂", "description": "兼具降糖与心肾获益的处方药物（须医生评估）"},
        ],
    },
    "高血压": {
        "aliases": ["血压", "血压升高", "收缩压", "舒张压"],
        "department": "心内科",
        "description": "以体循环动脉血压持续升高为主要特征的心血管风险因素。",
        "symptoms": [
            {"name": "头晕", "description": "头部昏沉或阵发性眩晕"},
            {"name": "头痛", "description": "枕部或额部胀痛，晨起多见"},
            {"name": "胸痛", "description": "胸部压迫感或疼痛（伴随放射痛需立即急诊）"},
            {"name": "心悸", "description": "自觉心跳加快或心律不齐"},
        ],
        "examinations": [
            {"name": "24小时动态血压监测", "description": "评估全天及夜间血压波动节律"},
            {"name": "心电图", "description": "筛查左心室肥厚及心律失常"},
            {"name": "心脏彩超", "description": "评估心室结构与舒张/收缩功能"},
        ],
        "drugs": [
            {"name": "钙通道阻滞剂(CCB)", "description": "常见降压药类别（具体方案须医生制定）"},
            {"name": "ARB/ACEI类降压药", "description": "肾素-血管紧张素系统抑制剂（须医生评估）"},
        ],
    },
    "高脂血症": {
        "aliases": ["血脂", "血脂异常", "低密度脂蛋白", "甘油三酯", "总胆固醇"],
        "department": "心内科",
        "description": "血浆中胆固醇或甘油三酯水平升高，是动脉粥样硬化的重要危险因素。",
        "symptoms": [
            {"name": "乏力", "description": "多数无明显早期症状，部分伴易疲劳"},
            {"name": "头晕", "description": "合并血管硬化时可出现阵发性头晕"},
        ],
        "examinations": [
            {"name": "血脂四项", "description": "包含总胆固醇、甘油三酯、LDL-C、HDL-C"},
            {"name": "颈动脉彩超", "description": "评估颈动脉内膜厚度及斑块情况"},
        ],
        "drugs": [
            {"name": "他汀类药物", "description": "降低低密度脂蛋白胆固醇的主力药物（须医生评估）"},
        ],
    },
    "高尿酸血症": {
        "aliases": ["尿酸", "痛风", "血尿酸"],
        "department": "内分泌科",
        "description": "嘌呤代谢紊乱导致血尿酸升高，长期升高可诱发痛风性关节炎或尿路结石。",
        "symptoms": [
            {"name": "关节痛", "description": "多累及第一跖趾关节或踝膝关节，夜间突发剧痛"},
            {"name": "关节红肿", "description": "痛风急性发作期局部红肿热痛"},
        ],
        "examinations": [
            {"name": "血尿酸检测", "description": "评估血尿酸浓度与复查趋势"},
            {"name": "泌尿系超声", "description": "排查尿酸盐肾结石"},
            {"name": "肾功能", "description": "评估肌酐与肾小球滤过率"},
        ],
        "drugs": [
            {"name": "降尿酸药物", "description": "如非布司他、别嘌醇等（须由专科医生评估启用指征）"},
        ],
    },
    "非酒精性脂肪肝": {
        "aliases": ["脂肪肝", "肝功", "谷丙转氨酶", "转氨酶", "肝"],
        "department": "消化科",
        "description": "肝细胞内脂肪过度蓄积，常与代谢综合征、超重或转氨酶轻度升高相伴。",
        "symptoms": [
            {"name": "乏力", "description": "早期多无症状，部分伴倦怠感"},
            {"name": "右上腹不适", "description": "右上腹隐胀或饱胀感"},
            {"name": "腹痛", "description": "上腹部隐痛或餐后不适"},
        ],
        "examinations": [
            {"name": "肝功能全套", "description": "检测 ALT、AST、GGT 及胆红素水平"},
            {"name": "肝脏超声/弹性成像", "description": "评估脂肪变性程度及纤维化风险"},
        ],
        "drugs": [
            {"name": "生活方式干预", "description": "减重、控糖控油与规律运动为首要基础措施"},
        ],
    },
    "胃食管反流病": {
        "aliases": ["胃", "反酸", "烧心", "胃炎"],
        "department": "消化科",
        "description": "胃内容物反流至食管引起的烧心、反酸或上腹不适。",
        "symptoms": [
            {"name": "反酸", "description": "酸性液体反流至咽部或口腔"},
            {"name": "烧心", "description": "胸骨后烧灼感，餐后或平卧加重"},
            {"name": "腹痛", "description": "上腹隐痛或饱胀"},
        ],
        "examinations": [
            {"name": "胃镜检查", "description": "直视食管黏膜与胃黏膜病变"},
            {"name": "幽门螺杆菌呼气试验", "description": "排查常见胃部感染因素"},
        ],
        "drugs": [
            {"name": "质子泵抑制剂(PPI)", "description": "抑酸护胃常用类别（具体疗程须遵医嘱）"},
        ],
    },
    "甲状腺功能异常": {
        "aliases": ["甲状腺", "甲功", "TSH", "甲状腺结节"],
        "department": "内分泌科",
        "description": "包括甲亢、甲减及体检常见的甲状腺结节，需结合甲功和超声综合评估。",
        "symptoms": [
            {"name": "心悸", "description": "甲亢时常见心率加快、怕热出汗"},
            {"name": "乏力", "description": "甲减时常见畏寒、嗜睡与乏力"},
            {"name": "体重波动", "description": "短期内非意愿性体重明显变化"},
        ],
        "examinations": [
            {"name": "甲状腺功能五项", "description": "检测 TSH、FT3、FT4 及相关抗体"},
            {"name": "甲状腺彩超", "description": "评估结节大小与 TI-RADS 分级"},
        ],
        "drugs": [
            {"name": "甲状腺专科随访", "description": "良性小结节通常定期复查，功能异常须专科用药"},
        ],
    },
    "支气管哮喘": {
        "aliases": ["哮喘", "咳嗽", "呼吸", "气短"],
        "department": "呼吸科",
        "description": "慢性气道炎症性疾病，典型表现为反复发作的喘息、气急或夜间咳嗽。",
        "symptoms": [
            {"name": "咳嗽", "description": "夜间或清晨加重的刺激性干咳"},
            {"name": "胸闷", "description": "胸部发紧感或呼吸不畅"},
            {"name": "气短", "description": "活动后或接触过敏原后呼吸急促"},
            {"name": "发热", "description": "合并呼吸道感染时可出现体温升高"},
        ],
        "examinations": [
            {"name": "肺功能检查", "description": "评估通气功能与支气管舒张试验"},
            {"name": "胸部CT/X线", "description": "排查肺部感染或结节"},
        ],
        "drugs": [
            {"name": "吸入性糖皮质激素/支气管舒张剂", "description": "规范吸入治疗须由呼吸科医生评估"},
        ],
    },
}

_SYMPTOM_TO_DEPARTMENT: Dict[str, str] = {
    "胸痛": "心内科",
    "心悸": "心内科",
    "头晕": "心内科",
    "头痛": "心内科",
    "血压高": "心内科",
    "多饮": "内分泌科",
    "多尿": "内分泌科",
    "乏力": "内分泌科",
    "体重下降": "内分泌科",
    "关节痛": "内分泌科",
    "关节红肿": "内分泌科",
    "腹痛": "消化科",
    "反酸": "消化科",
    "烧心": "消化科",
    "右上腹不适": "消化科",
    "便秘": "消化科",
    "恶心": "消化科",
    "咳嗽": "呼吸科",
    "胸闷": "呼吸科",
    "气短": "呼吸科",
    "发热": "呼吸科",
    "呼吸困难": "呼吸科",
}


class LocalKnowledgeGraph:
    """Zero-dependency local medical knowledge graph with Neo4jClient-compatible API."""

    def __init__(self) -> None:
        self.uri = "local://embedded-medical-kg"

    def connect(self) -> bool:
        return True

    def _match_diseases(self, text: str) -> List[tuple[str, Dict[str, Any]]]:
        q = text.strip()
        if not q:
            return []
        matched: List[tuple[str, Dict[str, Any]]] = []
        for name, info in _DISEASES.items():
            aliases = info.get("aliases", [])
            if q in name or name in q or any(q in a or a in q for a in aliases):
                matched.append((name, info))
        return matched

    def query_by_entity(self, entity: str, limit: int = 10) -> List[Dict[str, Any]]:
        q = entity.strip()
        if not q:
            return []
        rows: List[Dict[str, Any]] = []

        for disease_name, info in self._match_diseases(q):
            dept = info["department"]
            rows.append(
                {
                    "entity": disease_name,
                    "entity_type": ["Disease"],
                    "relation": "BELONGS_TO",
                    "related_entity": dept,
                    "description": f"{disease_name}建议关注{dept}：{info['description']}",
                    "path": [disease_name, "BELONGS_TO", dept],
                    "source_id": f"G-local-{disease_name}",
                }
            )
            for exam in info.get("examinations", [])[:2]:
                rows.append(
                    {
                        "entity": disease_name,
                        "entity_type": ["Disease"],
                        "relation": "RECOMMENDED_EXAM",
                        "related_entity": exam["name"],
                        "description": f"{disease_name}相关检查：{exam['name']}（{exam['description']}）",
                        "path": [disease_name, "RECOMMENDED_EXAM", exam["name"]],
                        "source_id": f"G-local-{disease_name}-{exam['name']}",
                    }
                )

        dept_from_symptom = self.get_department(q)
        if dept_from_symptom:
            rows.append(
                {
                    "entity": q,
                    "entity_type": ["Symptom"],
                    "relation": "BELONGS_TO",
                    "related_entity": dept_from_symptom,
                    "description": f"症状「{q}」在本地医学本体中通常优先关联{dept_from_symptom}。",
                    "path": [q, "BELONGS_TO", dept_from_symptom],
                    "source_id": f"G-local-symptom-{q}",
                }
            )
            for disease_name, info in _DISEASES.items():
                if any(q in s["name"] or s["name"] in q for s in info.get("symptoms", [])):
                    rows.append(
                        {
                            "entity": disease_name,
                            "entity_type": ["Disease"],
                            "relation": "HAS_SYMPTOM",
                            "related_entity": q,
                            "description": f"{disease_name}常见表现包含{q}（关联科室：{info['department']}）",
                            "path": [disease_name, "HAS_SYMPTOM", q],
                            "source_id": f"G-local-{disease_name}-{q}",
                        }
                    )

        return rows[:limit]

    def get_related_symptoms(self, disease: str) -> List[Dict[str, str]]:
        seen: set[str] = set()
        results: List[Dict[str, str]] = []
        for _, info in self._match_diseases(disease):
            for item in info.get("symptoms", []):
                if item["name"] not in seen:
                    seen.add(item["name"])
                    results.append(dict(item))
        return results

    def get_related_drugs(self, disease: str) -> List[Dict[str, str]]:
        seen: set[str] = set()
        results: List[Dict[str, str]] = []
        for _, info in self._match_diseases(disease):
            for item in info.get("drugs", []):
                if item["name"] not in seen:
                    seen.add(item["name"])
                    results.append(dict(item))
        return results

    def get_related_examinations(self, disease: str) -> List[Dict[str, str]]:
        seen: set[str] = set()
        results: List[Dict[str, str]] = []
        for _, info in self._match_diseases(disease):
            for item in info.get("examinations", []):
                if item["name"] not in seen:
                    seen.add(item["name"])
                    results.append(dict(item))
        return results

    def get_department(self, symptom: str) -> Optional[str]:
        q = symptom.strip()
        if not q:
            return None
        if q in _SYMPTOM_TO_DEPARTMENT:
            return _SYMPTOM_TO_DEPARTMENT[q]
        for key, dept in _SYMPTOM_TO_DEPARTMENT.items():
            if key in q or q in key:
                return dept
        matched = self._match_diseases(q)
        if matched:
            return matched[0][1]["department"]
        return None

    def find_diagnosis_path(self, symptoms: List[str]) -> List[Dict[str, Any]]:
        cleaned = [s.strip() for s in symptoms if s and s.strip()]
        if not cleaned:
            return []
        candidates: List[Dict[str, Any]] = []
        for disease_name, info in _DISEASES.items():
            disease_symptoms = [s["name"] for s in info.get("symptoms", [])]
            matched = [
                s for s in cleaned if any(s in ds or ds in s for ds in disease_symptoms)
            ]
            if matched:
                candidates.append(
                    {
                        "disease": disease_name,
                        "department": info["department"],
                        "description": info["description"],
                        "matched_symptoms": matched,
                        "symptom_count": len(matched),
                    }
                )
        candidates.sort(key=lambda item: item["symptom_count"], reverse=True)
        return candidates


_local_kg: Optional[LocalKnowledgeGraph] = None


def get_local_kg() -> LocalKnowledgeGraph:
    global _local_kg
    if _local_kg is None:
        _local_kg = LocalKnowledgeGraph()
    return _local_kg
