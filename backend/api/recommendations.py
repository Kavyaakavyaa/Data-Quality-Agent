from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from agent.audit_logger import AuditLogger
from agent.rule_engine import RuleEngine
from agent.sql_validator import SQLValidator
from agent.metadata_scanner import MetadataScanner
from auth import require_roles
from database import get_db
from models import DQConnection, DQRecommendation, DQRule, DQRun, DQUser
from schemas import BulkAcceptRequest, RecommendationResponse, RuleResponse

router = APIRouter(tags=["recommendations"])


@router.get("/api/runs/{run_id}/recommendations", response_model=List[RecommendationResponse])
def list_recommendations(
    run_id: int,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst", "viewer")),
):
    return (
        db.query(DQRecommendation)
        .filter(DQRecommendation.run_id == run_id)
        .order_by(DQRecommendation.confidence.desc())
        .all()
    )


@router.post("/api/recommendations/{recommendation_id}/accept")
def accept_recommendation(
    recommendation_id: int,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst")),
):
    rec = db.query(DQRecommendation).filter(DQRecommendation.recommendation_id == recommendation_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found")

    rec.accepted = True
    rec.rejected = False
    db.commit()
    AuditLogger(db).log(user.username, "recommendation_accepted", "recommendation", recommendation_id)
    return {"message": "Recommendation accepted"}


@router.post("/api/recommendations/{recommendation_id}/reject")
def reject_recommendation(
    recommendation_id: int,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst")),
):
    rec = db.query(DQRecommendation).filter(DQRecommendation.recommendation_id == recommendation_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found")

    rec.rejected = True
    rec.accepted = False
    db.commit()
    AuditLogger(db).log(user.username, "recommendation_rejected", "recommendation", recommendation_id)
    return {"message": "Recommendation rejected"}


@router.post("/api/recommendations/{recommendation_id}/execute", response_model=RuleResponse)
def execute_recommendation(
    recommendation_id: int,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst")),
):
    rec = db.query(DQRecommendation).filter(DQRecommendation.recommendation_id == recommendation_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found")

    run = db.query(DQRun).filter(DQRun.run_id == rec.run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    rec_data = rec.recommendation_json or {}
    conn = db.query(DQConnection).filter(DQConnection.connection_id == run.connection_id).first()
    scanner = MetadataScanner(db, conn)
    metadata = scanner.get_metadata_dict()
    validator = SQLValidator.from_metadata(metadata)

    engine = RuleEngine(db)
    valid_rules = engine.validate_llm_rules([rec_data], run.connection_id, validator)
    if not valid_rules:
        raise HTTPException(status_code=400, detail="Recommendation SQL failed validation")

    rules = engine.save_generated_rules(valid_rules)
    rec.accepted = True
    db.commit()
    AuditLogger(db).log(user.username, "recommendation_executed", "recommendation", recommendation_id)
    return rules[0]


@router.post("/api/runs/{run_id}/recommendations/bulk-accept")
def bulk_accept_recommendations(
    run_id: int,
    data: BulkAcceptRequest,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst")),
):
    recs = (
        db.query(DQRecommendation)
        .filter(
            DQRecommendation.run_id == run_id,
            DQRecommendation.accepted == False,
            DQRecommendation.rejected == False,
            DQRecommendation.confidence >= data.confidence_threshold,
        )
        .all()
    )
    count = 0
    for rec in recs:
        rec.accepted = True
        count += 1
    db.commit()
    AuditLogger(db).log(user.username, "bulk_recommendations_accepted", "run", run_id, {"count": count})
    return {"accepted": count}
