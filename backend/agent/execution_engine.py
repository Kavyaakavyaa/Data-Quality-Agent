import time
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from agent.connection_manager import ConnectionManager
from agent.sql_validator import SQLValidator
from config import get_settings
from models import DQConnection, DQRule, DQRuleResult
from utils import json_safe_row


class ExecutionEngine:
    def __init__(self, db: Session, connection: DQConnection, validator: Optional[SQLValidator] = None):
        self.db = db
        self.connection = connection
        self.manager = ConnectionManager.from_dq_connection(connection)
        self.validator = validator or SQLValidator()
        self.settings = get_settings()

    def execute_rules(
        self,
        rules: List[DQRule],
        run_id: int,
        recursion_depth: int = 0,
    ) -> List[DQRuleResult]:
        results: List[DQRuleResult] = []
        for rule in rules:
            try:
                result = self._execute_single_rule(rule, run_id, recursion_depth)
                if result:
                    results.append(result)
                    self.db.commit()
            except Exception:
                self.db.rollback()
                result = DQRuleResult(
                    run_id=run_id,
                    rule_id=rule.rule_id,
                    recursion_depth=recursion_depth,
                    status="error",
                    error_message="Failed to save rule result",
                    executed_sql=rule.sql_check,
                )
                self.db.add(result)
                self.db.commit()
                results.append(result)

        return results

    def _execute_single_rule(
        self, rule: DQRule, run_id: int, recursion_depth: int
    ) -> Optional[DQRuleResult]:
        start = time.time()
        valid, msg = self.validator.validate(rule.sql_check)
        if not valid:
            result = DQRuleResult(
                run_id=run_id,
                rule_id=rule.rule_id,
                recursion_depth=recursion_depth,
                status="error",
                error_message=msg,
                executed_sql=rule.sql_check,
                execution_time_ms=int((time.time() - start) * 1000),
            )
            self.db.add(result)
            return result

        try:
            with self.manager.connection() as conn:
                conn.execute(text(f"SET SESSION MAX_EXECUTION_TIME={self.settings.query_timeout_seconds * 1000}"))
                row = conn.execute(text(rule.sql_check)).fetchone()

            failed_count = 0
            total_count = 0
            if row:
                mapping = dict(row._mapping)
                failed_count = int(mapping.get("failed_count", mapping.get("cnt", 0)) or 0)
                total_count = int(mapping.get("total_count", 0) or 0)

            if total_count == 0 and failed_count > 0:
                total_count = failed_count

            failure_pct = (failed_count / total_count * 100) if total_count else (100.0 if failed_count else 0.0)
            threshold = float(rule.threshold_value or 0)
            threshold_type = rule.threshold_type or "count"

            if threshold_type == "percentage":
                status = "failed" if failure_pct > threshold else "passed"
            elif threshold_type == "count":
                status = "failed" if failed_count > threshold else "passed"
            else:
                status = "failed" if failed_count > 0 else "passed"

            if status == "failed" and failure_pct < 5:
                status = "warning"

            sample_records = None
            if status in ("failed", "warning") and failed_count > 0:
                sample_records = self._fetch_failed_samples(rule)

            result = DQRuleResult(
                run_id=run_id,
                rule_id=rule.rule_id,
                recursion_depth=recursion_depth,
                status=status,
                failed_count=failed_count,
                total_count=total_count,
                failure_percentage=round(failure_pct, 4),
                execution_time_ms=int((time.time() - start) * 1000),
                sample_failed_records=sample_records,
                executed_sql=rule.sql_check,
            )
            self.db.add(result)
            return result

        except Exception as e:
            result = DQRuleResult(
                run_id=run_id,
                rule_id=rule.rule_id,
                recursion_depth=recursion_depth,
                status="error",
                error_message=str(e),
                executed_sql=rule.sql_check,
                execution_time_ms=int((time.time() - start) * 1000),
            )
            self.db.add(result)
            return result

    def _fetch_failed_samples(self, rule: DQRule) -> Optional[Dict]:
        try:
            sql = rule.sql_check
            if "failed_count" in sql.lower():
                sample_sql = sql.replace("COUNT(*) AS failed_count", "*")
                sample_sql = sample_sql.replace("COUNT(*) as failed_count", "*")
                if sample_sql == sql:
                    return None
                sample_sql += f" LIMIT {self.settings.max_failed_sample_rows}"
            else:
                sample_sql = f"{sql} LIMIT {self.settings.max_failed_sample_rows}"

            valid, _ = self.validator.validate(sample_sql)
            if not valid:
                return None

            with self.manager.connection() as conn:
                rows = conn.execute(text(sample_sql)).fetchmany(self.settings.max_failed_sample_rows)
                return {"records": [json_safe_row(dict(r._mapping)) for r in rows]}
        except Exception:
            return None
