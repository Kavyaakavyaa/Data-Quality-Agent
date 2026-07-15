from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from agent.llm_interface import LLMInterface
from agent.result_analyzer import ResultAnalyzer
from models import DQReport, DQRule, DQRuleResult


class ReportGenerator:
    def __init__(self):
        self.analyzer = ResultAnalyzer()

    def generate(
        self,
        results: List[DQRuleResult],
        rules_map: Dict[int, DQRule],
        profile: Optional[Dict[str, Any]] = None,
        recursion_depth: int = 0,
    ) -> Dict[str, Any]:
        overall_score = self.analyzer.compute_overall_score(results, rules_map)
        score_band = self.analyzer.get_score_band(overall_score)
        dimension_scores = self.analyzer.analyze_by_dimension(results, rules_map)

        passed = sum(1 for r in results if r.status == "passed")
        failed = sum(1 for r in results if r.status == "failed")
        warnings = sum(1 for r in results if r.status == "warning")
        errors = sum(1 for r in results if r.status == "error")

        failed_rules = [
            rules_map[r.rule_id].rule_name
            for r in results
            if r.status == "failed" and r.rule_id in rules_map
        ]

        root_causes = self._suggest_root_causes(results, rules_map)

        return {
            "recursion_depth": recursion_depth,
            "overall_score": overall_score,
            "score_band": score_band,
            "summary_counts": {
                "passed": passed,
                "failed": failed,
                "warnings": warnings,
                "errors": errors,
                "total": len(results),
            },
            "dimension_scores": dimension_scores,
            "failed_rules": failed_rules,
            "critical_failures": self.analyzer.get_critical_failures(results, rules_map),
            "top_failing_tables": self.analyzer.get_top_failing_tables(results, rules_map),
            "top_failing_rules": self.analyzer.get_top_failing_rules(results, rules_map),
            "root_cause_suggestions": root_causes,
            "profile_summary": profile,
        }

    def save_report(self, db: Session, run_id: int, depth: int, report: Dict[str, Any]) -> DQReport:
        dq_report = DQReport(
            run_id=run_id,
            recursion_depth=depth,
            overall_score=report.get("overall_score"),
            report_json=report,
        )
        db.add(dq_report)
        db.commit()
        db.refresh(dq_report)
        return dq_report

    def _suggest_root_causes(self, results: List[DQRuleResult], rules_map: Dict[int, DQRule]) -> List[str]:
        suggestions = []
        for r in results:
            if r.status != "failed":
                continue
            rule = rules_map.get(r.rule_id)
            if not rule:
                continue
            dim = rule.dimension or "validity"
            if dim == "completeness":
                suggestions.append(f"Missing values in {rule.table_name}.{rule.column_name} — check ETL ingestion or source system.")
            elif dim == "referential_integrity":
                suggestions.append(f"Orphan records in {rule.table_name}.{rule.column_name} — verify FK relationships and load order.")
            elif dim == "validity":
                suggestions.append(f"Invalid format in {rule.table_name}.{rule.column_name} — review data entry rules and validation.")
            elif dim == "uniqueness":
                suggestions.append(f"Duplicate values in {rule.table_name}.{rule.column_name} — check for duplicate ingestion.")
            elif dim == "timeliness":
                suggestions.append(f"Stale data in {rule.table_name}.{rule.column_name} — verify pipeline schedule.")
        return list(dict.fromkeys(suggestions))[:10]
