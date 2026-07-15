import hashlib
import json
from typing import Any, Dict, List, Optional

from models import DQRule, DQRuleResult

SEVERITY_WEIGHTS = {"critical": 5, "high": 3, "medium": 2, "low": 1}
SCORE_BANDS = [
    (95, 100, "Excellent"),
    (85, 94, "Good"),
    (70, 84, "Needs Attention"),
    (50, 69, "Poor"),
    (0, 49, "Critical"),
]


class ResultAnalyzer:
    def compute_rule_score(self, failure_percentage: float) -> float:
        return max(0.0, 100.0 - (failure_percentage or 0.0))

    def compute_overall_score(self, results: List[DQRuleResult], rules_map: Dict[int, DQRule]) -> float:
        total_weight = 0.0
        weighted_sum = 0.0
        for result in results:
            if result.status == "error":
                continue
            rule = rules_map.get(result.rule_id)
            weight = SEVERITY_WEIGHTS.get(rule.severity if rule else "medium", 2)
            rule_score = self.compute_rule_score(float(result.failure_percentage or 0))
            weighted_sum += rule_score * weight
            total_weight += weight
        return round(weighted_sum / total_weight, 4) if total_weight else 100.0

    def get_score_band(self, score: float) -> str:
        for low, high, band in SCORE_BANDS:
            if low <= score <= high:
                return band
        return "Critical"

    def hash_findings(self, report: Dict[str, Any]) -> str:
        key_data = {
            "failed_rules": sorted(report.get("failed_rules", [])),
            "overall_score": report.get("overall_score"),
        }
        return hashlib.md5(json.dumps(key_data, sort_keys=True).encode()).hexdigest()

    def analyze_by_dimension(self, results: List[DQRuleResult], rules_map: Dict[int, DQRule]) -> Dict[str, Any]:
        dimensions: Dict[str, List[float]] = {}
        for result in results:
            rule = rules_map.get(result.rule_id)
            dim = rule.dimension if rule else "unknown"
            score = self.compute_rule_score(float(result.failure_percentage or 0))
            dimensions.setdefault(dim, []).append(score)
        return {
            dim: round(sum(scores) / len(scores), 2) if scores else 100.0
            for dim, scores in dimensions.items()
        }

    def get_critical_failures(self, results: List[DQRuleResult], rules_map: Dict[int, DQRule]) -> List[Dict]:
        failures = []
        for r in results:
            if r.status not in ("failed", "error"):
                continue
            rule = rules_map.get(r.rule_id)
            if rule and rule.severity in ("critical", "high"):
                failures.append({
                    "result_id": r.result_id,
                    "rule_name": rule.rule_name,
                    "table_name": rule.table_name,
                    "severity": rule.severity,
                    "failed_count": r.failed_count,
                    "failure_percentage": float(r.failure_percentage or 0),
                })
        return sorted(failures, key=lambda x: x["failure_percentage"], reverse=True)

    def get_top_failing_tables(self, results: List[DQRuleResult], rules_map: Dict[int, DQRule], limit: int = 5):
        table_failures: Dict[str, int] = {}
        for r in results:
            if r.status != "failed":
                continue
            rule = rules_map.get(r.rule_id)
            if rule and rule.table_name:
                table_failures[rule.table_name] = table_failures.get(rule.table_name, 0) + int(r.failed_count or 0)
        return [
            {"table_name": k, "failed_count": v}
            for k, v in sorted(table_failures.items(), key=lambda x: x[1], reverse=True)[:limit]
        ]

    def get_top_failing_rules(self, results: List[DQRuleResult], rules_map: Dict[int, DQRule], limit: int = 5):
        rule_failures = []
        for r in results:
            if r.status != "failed":
                continue
            rule = rules_map.get(r.rule_id)
            if rule:
                rule_failures.append({
                    "rule_name": rule.rule_name,
                    "table_name": rule.table_name,
                    "failure_percentage": float(r.failure_percentage or 0),
                })
        return sorted(rule_failures, key=lambda x: x["failure_percentage"], reverse=True)[:limit]
