from datetime import datetime, timezone

from agent.recursive_planner import AgentConfig, RecursivePlanner
from agent.workflow_planner import WorkflowPlanner
from database import SessionLocal
from models import DQRun, DQWorkflowSession
from tasks import celery_app


@celery_app.task(bind=True, name="tasks.run_agent_task")
def run_agent_task(self, run_id: int, connection_id: int, tables: list, config_dict: dict):
    db = SessionLocal()
    try:
        run = db.query(DQRun).filter(DQRun.run_id == run_id).first()
        if run:
            run.run_status = "running"
            run.started_at = datetime.now(timezone.utc)
            db.commit()

        config = AgentConfig(
            max_recursion_depth=config_dict.get("max_recursion_depth", 3),
            max_generated_rules_per_iteration=config_dict.get("max_generated_rules_per_iteration", 10),
            minimum_confidence=config_dict.get("minimum_confidence", 0.75),
            max_runtime_minutes=config_dict.get("max_runtime_minutes", 30),
            recursion_enabled=config_dict.get("recursion_enabled", False),
            scan_mode=config_dict.get("scan_mode", "standard"),
            severity_threshold=config_dict.get("severity_threshold"),
            llm_model=config_dict.get("llm_model"),
        )

        planner = RecursivePlanner(db)
        result_run_id = planner.run_quality_agent(
            connection_id=connection_id,
            tables=tables,
            config=config,
            triggered_by=run.triggered_by if run else "system",
            run_id=run_id,
        )
        run = db.query(DQRun).filter(DQRun.run_id == result_run_id).first()
        status = run.run_status if run else "unknown"
        return {"run_id": result_run_id, "status": status}
    except Exception as e:
        db.rollback()
        run = db.query(DQRun).filter(DQRun.run_id == run_id).first()
        if run:
            run.run_status = "failed"
            run.error_message = str(e)
            run.completed_at = datetime.now(timezone.utc)
            db.commit()
        raise
    finally:
        db.close()


@celery_app.task(bind=True, name="tasks.run_workflow_task")
def run_workflow_task(self, session_id: int):
    db = SessionLocal()
    try:
        planner = WorkflowPlanner(db)
        session = planner.execute(session_id)
        return {
            "session_id": session.session_id,
            "status": session.status,
            "final_run_id": session.final_run_id,
            "final_score": float(session.final_score) if session.final_score is not None else None,
        }
    except Exception as e:
        db.rollback()
        session = (
            db.query(DQWorkflowSession)
            .filter(DQWorkflowSession.session_id == session_id)
            .first()
        )
        if session and session.status != "failed":
            steps = list(session.steps or [])
            steps.append(
                {
                    "message": f"Error: {e}",
                    "status": "error",
                    "at": datetime.now(timezone.utc).isoformat(),
                    "meta": {},
                }
            )
            session.steps = steps
            session.status = "failed"
            session.error_message = str(e)
            session.completed_at = datetime.now(timezone.utc)
            db.commit()
        raise
    finally:
        db.close()


@celery_app.task(bind=True, name="tasks.execute_workflow_continue_task")
def execute_workflow_continue_task(
    self, new_session_id: int, prior_session_id: int, deeper: bool = False, triggered_by: str = "system"
):
    db = SessionLocal()
    try:
        planner = WorkflowPlanner(db)
        session = planner.continue_session(
            prior_session_id,
            deeper=deeper,
            triggered_by=triggered_by,
            new_session=db.query(DQWorkflowSession)
            .filter(DQWorkflowSession.session_id == new_session_id)
            .first(),
        )
        return {
            "session_id": session.session_id,
            "status": session.status,
            "final_run_id": session.final_run_id,
        }
    except Exception as e:
        db.rollback()
        session = (
            db.query(DQWorkflowSession)
            .filter(DQWorkflowSession.session_id == new_session_id)
            .first()
        )
        if session:
            steps = list(session.steps or [])
            steps.append(
                {
                    "message": f"Error: {e}",
                    "status": "error",
                    "at": datetime.now(timezone.utc).isoformat(),
                    "meta": {},
                }
            )
            session.steps = steps
            session.status = "failed"
            session.error_message = str(e)
            session.completed_at = datetime.now(timezone.utc)
            db.commit()
        raise
    finally:
        db.close()


# Back-compat alias
continue_workflow_task = execute_workflow_continue_task
