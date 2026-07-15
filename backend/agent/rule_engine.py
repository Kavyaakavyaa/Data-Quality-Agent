from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from agent.sql_generator import BaselineRuleGenerator
from agent.sql_validator import SQLValidator
from models import DQRule


class RuleEngine:
    def __init__(self, db: Session):
        self.db = db
        self.generator = BaselineRuleGenerator()

    def load_rules(
        self,
        connection_id: int,
        table_names: Optional[List[str]] = None,
        severity_threshold: Optional[str] = None,
        enabled_only: bool = True,
    ) -> List[DQRule]:
        query = self.db.query(DQRule).filter(DQRule.connection_id == connection_id)
        if enabled_only:
            query = query.filter(DQRule.enabled == True)
        if table_names:
            query = query.filter(DQRule.table_name.in_(table_names))
        if severity_threshold:
            severity_order = {"low": 1, "medium": 2, "high": 3, "critical": 4}
            min_level = severity_order.get(severity_threshold, 2)
            allowed = [s for s, l in severity_order.items() if l >= min_level]
            query = query.filter(DQRule.severity.in_(allowed))
        return query.all()

    def save_generated_rules(self, rules_data: List[Dict[str, Any]]) -> List[DQRule]:
        saved = []
        for data in rules_data:
            rule = DQRule(**data)
            self.db.add(rule)
            saved.append(rule)
        self.db.commit()
        for r in saved:
            self.db.refresh(r)
        return saved

    def generate_baseline_rules(
        self,
        connection_id: int,
        metadata: Dict[str, Any],
        profile: Optional[Dict[str, Any]] = None,
        primary_keys: Optional[List[Dict]] = None,
        foreign_keys: Optional[List[Dict]] = None,
        validator: Optional[SQLValidator] = None,
    ) -> List[DQRule]:
        raw_rules = self.generator.generate(
            connection_id, metadata, profile, primary_keys, foreign_keys
        )
        valid_rules = []
        for r in raw_rules:
            if validator:
                ok, _ = validator.validate(r["sql_check"])
                if not ok:
                    continue
            valid_rules.append(r)
        return self.save_generated_rules(valid_rules)

    def validate_llm_rules(
        self,
        recommendations: List[Dict[str, Any]],
        connection_id: int,
        validator: SQLValidator,
        min_confidence: float = 0.75,
        max_rules: int = 10,
    ) -> List[Dict[str, Any]]:
        valid = []
        for rec in recommendations[:max_rules]:
            confidence = float(rec.get("confidence", 0))
            if confidence < min_confidence:
                continue
            sql = rec.get("sql_check", "")
            ok, msg = validator.validate(sql)
            if not ok:
                continue
            valid.append({
                "connection_id": connection_id,
                "schema_name": rec.get("schema_name"),
                "table_name": rec.get("table_name"),
                "column_name": rec.get("column_name"),
                "rule_name": rec.get("rule_name", "LLM Generated Rule"),
                "rule_type": "llm_generated",
                "dimension": rec.get("dimension", "validity"),
                "severity": rec.get("severity", "medium"),
                "sql_check": sql,
                "threshold_type": rec.get("threshold_type", "count"),
                "threshold_value": rec.get("threshold_value", 0),
                "is_generated": True,
                "generated_by": "llm",
                "confidence": confidence,
                "enabled": True,
            })
        return valid
