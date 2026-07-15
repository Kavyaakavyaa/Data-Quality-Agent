from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from agent.audit_logger import AuditLogger
from agent.workflow_planner import WorkflowPlanner
from auth import require_roles
from database import get_db
from models import DQUser, DQWorkflowSession
from schemas import (
    WorkflowContinueRequest,
    WorkflowSessionResponse,
    WorkflowStartRequest,
    WorkflowStartResponse,
)
from tasks.scan_tasks import run_workflow_task

router = APIRouter(prefix="/api/workflow", tags=["workflow-agent"])


def _to_response(session: DQWorkflowSession) -> WorkflowSessionResponse:
    navigate = None
    if session.status == "completed" and session.final_run_id:
        navigate = f"/results/{session.final_run_id}?workflow={session.session_id}"
    # Also surface from last navigate step if present
    for step in reversed(session.steps or []):
        meta = step.get("meta") or {}
        if meta.get("navigate_to"):
            navigate = meta["navigate_to"]
            break

    return WorkflowSessionResponse(
        session_id=session.session_id,
        prompt=session.prompt,
        status=session.status,
        parsed_intent=session.parsed_intent,
        steps=session.steps or [],
        connection_id=session.connection_id,
        run_ids=session.run_ids or [],
        final_run_id=session.final_run_id,
        final_score=float(session.final_score) if session.final_score is not None else None,
        score_threshold=float(session.score_threshold) if session.score_threshold is not None else None,
        failure_rate_threshold=(
            float(session.failure_rate_threshold)
            if session.failure_rate_threshold is not None
            else None
        ),
        max_scans=session.max_scans,
        scans_completed=session.scans_completed,
        alerts=session.alerts or [],
        error_message=session.error_message,
        triggered_by=session.triggered_by,
        created_at=session.created_at,
        completed_at=session.completed_at,
        navigate_to=navigate,
    )


@router.post("/start", response_model=WorkflowStartResponse)
def start_workflow(
    data: WorkflowStartRequest,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst")),
):
    if not data.prompt or not data.prompt.strip():
        raise HTTPException(status_code=400, detail="Prompt is required")

    planner = WorkflowPlanner(db)
    session = planner.start_session(
        prompt=data.prompt.strip(),
        triggered_by=user.username,
        score_threshold=data.score_threshold,
        max_scans=data.max_scans,
        failure_rate_threshold=data.failure_rate_threshold,
    )

    run_workflow_task.delay(session.session_id)
    return WorkflowStartResponse(
        session_id=session.session_id,
        status=session.status,
        message="Workflow agent started",
    )


@router.get("/sessions", response_model=List[WorkflowSessionResponse])
def list_sessions(
    limit: int = 20,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst", "viewer")),
):
    sessions = (
        db.query(DQWorkflowSession)
        .order_by(DQWorkflowSession.session_id.desc())
        .limit(limit)
        .all()
    )
    return [_to_response(s) for s in sessions]


@router.get("/sessions/{session_id}", response_model=WorkflowSessionResponse)
def get_session(
    session_id: int,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst", "viewer")),
):
    session = (
        db.query(DQWorkflowSession)
        .filter(DQWorkflowSession.session_id == session_id)
        .first()
    )
    if not session:
        raise HTTPException(status_code=404, detail="Workflow session not found")
    return _to_response(session)


@router.post("/sessions/{session_id}/continue", response_model=WorkflowStartResponse)
def continue_workflow(
    session_id: int,
    data: WorkflowContinueRequest,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst")),
):
    prior = (
        db.query(DQWorkflowSession)
        .filter(DQWorkflowSession.session_id == session_id)
        .first()
    )
    if not prior:
        raise HTTPException(status_code=404, detail="Workflow session not found")

    message = (data.message or "").lower()
    deeper = data.deeper or any(
        w in message for w in ("deeper", "thorough", "more analysis", "recursive")
    )

    AuditLogger(db).log(
        user.username,
        "workflow_continue",
        "workflow_session",
        session_id,
        {"deeper": deeper, "message": data.message},
    )

    planner = WorkflowPlanner(db)
    prompt = data.message or (
        "Perform a deeper analysis." if deeper else "Run another scan."
    )
    new_session = planner.start_session(
        prompt=prompt,
        triggered_by=user.username,
        score_threshold=float(prior.score_threshold or 70),
        max_scans=int(prior.max_scans or 3),
        failure_rate_threshold=float(prior.failure_rate_threshold or 70),
    )
    new_session.parsed_intent = {
        **(prior.parsed_intent or {}),
        "follow_up": not deeper,
        "deeper_analysis": deeper,
        "continue_from": session_id,
    }
    new_session.connection_id = prior.connection_id
    new_session.run_ids = list(prior.run_ids or [])
    new_session.scans_completed = prior.scans_completed
    db.commit()

    from tasks.scan_tasks import execute_workflow_continue_task

    execute_workflow_continue_task.delay(
        new_session.session_id, session_id, deeper, user.username
    )

    return WorkflowStartResponse(
        session_id=new_session.session_id,
        status=new_session.status,
        message="Continue workflow started",
    )
