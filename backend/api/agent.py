from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from agent.audit_logger import AuditLogger
from agent.recursive_planner import AgentConfig, RecursivePlanner
from auth import require_roles
from database import get_db
from models import DQReport, DQRule, DQRuleResult, DQRun, DQUser
from schemas import (
    AgentRunRequest,
    AgentRunResponse,
    ReportResponse,
    RuleResultResponse,
    RunProgress,
    RunResponse,
)
from tasks.scan_tasks import run_agent_task

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/run", response_model=AgentRunResponse)
def start_agent_run(
    data: AgentRunRequest,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst")),
):
    recursion = data.scan_mode == "recursive" or data.recursion_enabled
    config = AgentConfig(
        max_recursion_depth=data.max_recursion_depth,
        recursion_enabled=recursion,
        scan_mode=data.scan_mode,
        severity_threshold=data.severity_threshold,
        llm_model=data.llm_model,
    )

    run = DQRun(
        connection_id=data.connection_id,
        run_status="pending",
        scan_scope={"tables": data.tables, "scan_mode": data.scan_mode},
        recursion_enabled=recursion,
        max_recursion_depth=data.max_recursion_depth if recursion else 0,
        triggered_by=user.username,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    AuditLogger(db).log(user.username, "run_triggered", "run", run.run_id, data.model_dump())

    if data.scheduled_at and data.scheduled_at > datetime.now(timezone.utc):
        run_agent_task.apply_async(
            args=[run.run_id, data.connection_id, data.tables, config.__dict__],
            eta=data.scheduled_at,
        )
        return AgentRunResponse(run_id=run.run_id, run_status="pending", message="Run scheduled")
    else:
        run_agent_task.delay(run.run_id, data.connection_id, data.tables, config.__dict__)
        return AgentRunResponse(run_id=run.run_id, run_status="pending", message="Run started")


@router.get("/runs", response_model=List[RunResponse])
def list_runs(
    connection_id: Optional[int] = None,
    limit: int = 50,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst", "viewer")),
):
    query = db.query(DQRun).order_by(DQRun.run_id.desc())
    if connection_id:
        query = query.filter(DQRun.connection_id == connection_id)
    return query.limit(limit).all()


@router.get("/runs/{run_id}", response_model=RunResponse)
def get_run(
    run_id: int,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst", "viewer")),
):
    run = db.query(DQRun).filter(DQRun.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


@router.get("/runs/{run_id}/progress", response_model=RunProgress)
def get_run_progress(
    run_id: int,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst", "viewer")),
):
    run = db.query(DQRun).filter(DQRun.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    results = db.query(DQRuleResult).filter(DQRuleResult.run_id == run_id).all()
    max_depth = max((r.recursion_depth for r in results), default=0)
    failures = sum(1 for r in results if r.status == "failed")

    progress = 100.0 if run.run_status in ("completed", "failed", "cancelled") else 50.0

    return RunProgress(
        run_id=run_id,
        run_status=run.run_status,
        current_depth=max_depth,
        rules_executed=len(results),
        failures_found=failures,
        progress_pct=progress,
        error_message=run.error_message,
    )


@router.post("/runs/{run_id}/cancel")
def cancel_run(
    run_id: int,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst")),
):
    run = db.query(DQRun).filter(DQRun.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    if run.run_status in ("completed", "failed", "cancelled"):
        raise HTTPException(status_code=400, detail="Run already finished")

    run.run_status = "cancelled"
    run.completed_at = datetime.now(timezone.utc)
    db.commit()
    AuditLogger(db).log(user.username, "run_cancelled", "run", run_id)
    return {"message": "Run cancelled"}


@router.get("/runs/{run_id}/results", response_model=List[RuleResultResponse])
def get_run_results(
    run_id: int,
    status_filter: Optional[str] = None,
    severity: Optional[str] = None,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst", "viewer")),
):
    query = db.query(DQRuleResult).filter(DQRuleResult.run_id == run_id)
    if status_filter:
        query = query.filter(DQRuleResult.status == status_filter)
    results = query.all()

    response = []
    for r in results:
        rule = db.query(DQRule).filter(DQRule.rule_id == r.rule_id).first()
        if severity and rule and rule.severity != severity:
            continue
        item = RuleResultResponse.model_validate(r)
        if rule:
            item.rule_name = rule.rule_name
            item.table_name = rule.table_name
            item.severity = rule.severity
        response.append(item)
    return response


@router.get("/runs/{run_id}/report", response_model=List[ReportResponse])
def get_run_report(
    run_id: int,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst", "viewer")),
):
    reports = (
        db.query(DQReport)
        .filter(DQReport.run_id == run_id)
        .order_by(DQReport.recursion_depth)
        .all()
    )
    if not reports:
        raise HTTPException(status_code=404, detail="Report not found")
    return reports


@router.post("/runs/{run_id}/recursive", response_model=AgentRunResponse)
def trigger_recursive_run(
    run_id: int,
    max_depth: int = 3,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst")),
):
    original = db.query(DQRun).filter(DQRun.run_id == run_id).first()
    if not original:
        raise HTTPException(status_code=404, detail="Run not found")

    tables = (original.scan_scope or {}).get("tables", [])
    config = AgentConfig(max_recursion_depth=max_depth, recursion_enabled=True, scan_mode="recursive")

    run = DQRun(
        connection_id=original.connection_id,
        run_status="pending",
        scan_scope={"tables": tables, "scan_mode": "recursive", "parent_run_id": run_id},
        recursion_enabled=True,
        max_recursion_depth=max_depth,
        triggered_by=user.username,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    run_agent_task.delay(run.run_id, original.connection_id, tables, config.__dict__)
    return AgentRunResponse(run_id=run.run_id, run_status="pending", message="Recursive run started")
