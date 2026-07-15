import re
from typing import Any, Dict, List, Optional

from models import DQRule


class BaselineRuleGenerator:
    """Auto-generate data quality rules from metadata and profiles."""

    EMAIL_PATTERN = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
    PHONE_PATTERN = r"^\+?[0-9\s\-\(\)]{7,20}$"

    def generate(
        self,
        connection_id: int,
        metadata: Dict[str, Any],
        profile: Optional[Dict[str, Any]] = None,
        primary_keys: Optional[List[Dict]] = None,
        foreign_keys: Optional[List[Dict]] = None,
    ) -> List[Dict[str, Any]]:
        rules: List[Dict[str, Any]] = []
        pk_set = {
            (pk["schema"], pk["table"], pk["column"])
            for pk in (primary_keys or [])
        }
        fk_map = {
            (fk["schema"], fk["table"], fk["column"]): fk
            for fk in (foreign_keys or [])
        }

        for table_info in metadata.get("tables", []):
            schema = table_info["schema"]
            table = table_info["table"]
            fq = f"`{schema}`.`{table}`"

            for col in table_info.get("columns", []):
                col_name = col["name"]
                col_lower = col_name.lower()
                col_ref = f"`{col_name}`"

                if (schema, table, col_name) in pk_set:
                    rules.append(self._rule(
                        connection_id, schema, table, col_name,
                        f"PK Not Null - {table}.{col_name}",
                        "completeness", "critical",
                        f"SELECT COUNT(*) AS failed_count FROM {fq} WHERE {col_ref} IS NULL",
                        "count", 0,
                    ))
                    rules.append(self._rule(
                        connection_id, schema, table, col_name,
                        f"PK Unique - {table}.{col_name}",
                        "uniqueness", "critical",
                        f"""SELECT COUNT(*) - COUNT(DISTINCT {col_ref}) AS failed_count
                            FROM {fq} WHERE {col_ref} IS NOT NULL""",
                        "count", 0,
                    ))

                if (schema, table, col_name) in fk_map:
                    fk = fk_map[(schema, table, col_name)]
                    ref_fq = f"`{fk['ref_schema']}`.`{fk['ref_table']}`"
                    rules.append(self._rule(
                        connection_id, schema, table, col_name,
                        f"FK Integrity - {table}.{col_name}",
                        "referential_integrity", "high",
                        f"""SELECT COUNT(*) AS failed_count FROM {fq} t
                            LEFT JOIN {ref_fq} r ON t.{col_ref} = r.`{fk['ref_column']}`
                            WHERE t.{col_ref} IS NOT NULL AND r.`{fk['ref_column']}` IS NULL""",
                        "count", 0,
                    ))

                if "email" in col_lower:
                    rules.append(self._rule(
                        connection_id, schema, table, col_name,
                        f"Email Format - {table}.{col_name}",
                        "validity", "high",
                        f"""SELECT COUNT(*) AS failed_count FROM {fq}
                            WHERE {col_ref} IS NOT NULL
                            AND {col_ref} NOT REGEXP '{self.EMAIL_PATTERN}'""",
                        "count", 0,
                    ))

                if any(p in col_lower for p in ("phone", "mobile", "contact")):
                    rules.append(self._rule(
                        connection_id, schema, table, col_name,
                        f"Phone Format - {table}.{col_name}",
                        "validity", "medium",
                        f"""SELECT COUNT(*) AS failed_count FROM {fq}
                            WHERE {col_ref} IS NOT NULL
                            AND {col_ref} NOT REGEXP '{self.PHONE_PATTERN}'""",
                        "count", 0,
                    ))

                if any(p in col_lower for p in ("amount", "price", "cost", "salary", "balance")):
                    rules.append(self._rule(
                        connection_id, schema, table, col_name,
                        f"Non-Negative - {table}.{col_name}",
                        "validity", "high",
                        f"SELECT COUNT(*) AS failed_count FROM {fq} WHERE {col_ref} < 0",
                        "count", 0,
                    ))

                if any(p in col_lower for p in ("status", "type", "category")):
                    profile_key = f"{schema}.{table}"
                    col_profile = (profile or {}).get(profile_key, {}).get("columns", {}).get(col_name, {})
                    frequent = col_profile.get("most_frequent", [])
                    if frequent:
                        values = ", ".join([f"'{v['value']}'" for v in frequent[:20]])
                        rules.append(self._rule(
                            connection_id, schema, table, col_name,
                            f"Domain Check - {table}.{col_name}",
                            "consistency", "medium",
                            f"""SELECT COUNT(*) AS failed_count FROM {fq}
                                WHERE {col_ref} IS NOT NULL AND {col_ref} NOT IN ({values})""",
                            "count", 0,
                        ))

                if col_lower in ("created_at", "updated_at", "load_date"):
                    if col_lower == "created_at":
                        rules.append(self._rule(
                            connection_id, schema, table, col_name,
                            f"Freshness - {table}.{col_name}",
                            "timeliness", "medium",
                            f"""SELECT COUNT(*) AS failed_count FROM {fq}
                                WHERE {col_ref} IS NOT NULL AND {col_ref} < DATE_SUB(NOW(), INTERVAL 365 DAY)""",
                            "percentage", 5.0,
                        ))
                    if "created_at" in [c["name"].lower() for c in table_info.get("columns", [])]:
                        created = next(c["name"] for c in table_info["columns"] if c["name"].lower() == "created_at")
                        if col_lower == "updated_at":
                            rules.append(self._rule(
                                connection_id, schema, table, col_name,
                                f"Created Before Updated - {table}",
                                "consistency", "medium",
                                f"""SELECT COUNT(*) AS failed_count FROM {fq}
                                    WHERE `created_at` IS NOT NULL AND `updated_at` IS NOT NULL
                                    AND `created_at` > `updated_at`""",
                                "count", 0,
                            ))

        return rules

    def _rule(
        self, connection_id, schema, table, column, name, dimension, severity, sql, threshold_type, threshold_value
    ) -> Dict[str, Any]:
        return {
            "connection_id": connection_id,
            "schema_name": schema,
            "table_name": table,
            "column_name": column,
            "rule_name": name,
            "rule_type": "baseline",
            "dimension": dimension,
            "severity": severity,
            "sql_check": sql.strip(),
            "threshold_type": threshold_type,
            "threshold_value": threshold_value,
            "is_generated": True,
            "generated_by": "baseline_generator",
            "confidence": 0.95,
            "enabled": True,
        }


class SQLGenerator:
    """Generate SQL for common DQ checks."""

    @staticmethod
    def null_check(schema: str, table: str, column: str) -> str:
        return f"SELECT COUNT(*) AS failed_count FROM `{schema}`.`{table}` WHERE `{column}` IS NULL"

    @staticmethod
    def duplicate_check(schema: str, table: str, column: str) -> str:
        return f"""SELECT COUNT(*) AS failed_count FROM (
            SELECT `{column}`, COUNT(*) AS cnt FROM `{schema}`.`{table}`
            WHERE `{column}` IS NOT NULL GROUP BY `{column}` HAVING cnt > 1
        ) dup"""
