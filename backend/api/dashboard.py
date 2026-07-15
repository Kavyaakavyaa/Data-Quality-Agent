from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from auth import require_roles
from database import get_db
from models import DQReport, DQRule, DQRuleResult, DQRun, DQUser
from schemas import DashboardStats, RuleResultResponse, RunResponse
from agent.result_analyzer import ResultAnalyzer

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/stats", response_model=DashboardStats)
def get_dashboard_stats(
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst", "viewer")),
):
    analyzer = ResultAnalyzer()
    latest_runs = db.query(DQRun).order_by(DQRun.run_id.desc()).limit(10).all()

    overall_score = None
    score_band = None
    score_trend = []
    critical_failures = []
    top_failing_tables = []
    top_failing_rules = []

    reports = db.query(DQReport).order_by(DQReport.created_at.desc()).limit(20).all()
    for report in reversed(reports):
        score_trend.append({
            "run_id": report.run_id,
            "score": float(report.overall_score) if report.overall_score else 0,
            "date": report.created_at.isoformat(),
        })

    if reports:
        latest_report = reports[0]
        overall_score = float(latest_report.overall_score) if latest_report.overall_score else None
        score_band = analyzer.get_score_band(overall_score or 0)

    latest_completed = next((r for r in latest_runs if r.run_status == "completed"), None)
    if latest_completed:
        results = db.query(DQRuleResult).filter(DQRuleResult.run_id == latest_completed.run_id).all()
        rules_full = {}
        for r in results:
            rule = db.query(DQRule).filter(DQRule.rule_id == r.rule_id).first()
            if rule:
                rules_full[r.rule_id] = rule

        critical = analyzer.get_critical_failures(results, rules_full)
        critical_failures = [
            RuleResultResponse(
                result_id=0,
                run_id=latest_completed.run_id,
                rule_id=0,
                recursion_depth=0,
                status="failed",
                failed_count=c["failed_count"],
                total_count=0,
                failure_percentage=c["failure_percentage"],
                execution_time_ms=None,
                sample_failed_records=None,
                error_message=None,
                executed_sql=None,
                executed_at=latest_completed.completed_at or latest_completed.started_at,
                rule_name=c["rule_name"],
                table_name=c["table_name"],
                severity=c["severity"],
            )
            for c in critical[:10]
        ]
        top_failing_tables = analyzer.get_top_failing_tables(results, rules_full)
        top_failing_rules = analyzer.get_top_failing_rules(results, rules_full)

    return DashboardStats(
        overall_score=overall_score,
        score_band=score_band,
        latest_runs=[RunResponse.model_validate(r) for r in latest_runs],
        critical_failures=critical_failures,
        score_trend=score_trend,
        top_failing_tables=top_failing_tables,
        top_failing_rules=top_failing_rules,
    )
