import json
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from agent.audit_logger import AuditLogger
from agent.metadata_scanner import MetadataScanner
from agent.rule_engine import RuleEngine
from agent.sql_validator import SQLValidator
from auth import require_roles
from database import get_db
from models import DQConnection, DQRule, DQUser
from schemas import (
    BaselineGenerateRequest,
    BaselineGenerateResponse,
    RuleCreate,
    RuleResponse,
    RuleUpdate,
    RuleValidateRequest,
    RuleValidateResponse,
)

router = APIRouter(prefix="/api/rules", tags=["rules"])


@router.post("", response_model=RuleResponse, status_code=201)
def create_rule(
    data: RuleCreate,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst")),
):
    validator = SQLValidator()
    ok, msg = validator.validate(data.sql_check)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)

    rule = DQRule(**data.model_dump())
    db.add(rule)
    db.commit()
    db.refresh(rule)
    AuditLogger(db).log(user.username, "rule_created", "rule", rule.rule_id)
    return rule


@router.get("", response_model=List[RuleResponse])
def list_rules(
    connection_id: Optional[int] = None,
    table_name: Optional[str] = None,
    severity: Optional[str] = None,
    dimension: Optional[str] = None,
    enabled: Optional[bool] = None,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst", "viewer")),
):
    query = db.query(DQRule)
    if connection_id:
        query = query.filter(DQRule.connection_id == connection_id)
    if table_name:
        query = query.filter(DQRule.table_name == table_name)
    if severity:
        query = query.filter(DQRule.severity == severity)
    if dimension:
        query = query.filter(DQRule.dimension == dimension)
    if enabled is not None:
        query = query.filter(DQRule.enabled == enabled)
    return query.order_by(DQRule.created_at.desc()).all()


@router.get("/{rule_id}", response_model=RuleResponse)
def get_rule(
    rule_id: int,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst", "viewer")),
):
    rule = db.query(DQRule).filter(DQRule.rule_id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    return rule


@router.put("/{rule_id}", response_model=RuleResponse)
def update_rule(
    rule_id: int,
    data: RuleUpdate,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst")),
):
    rule = db.query(DQRule).filter(DQRule.rule_id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")

    update_data = data.model_dump(exclude_unset=True)
    if "sql_check" in update_data:
        validator = SQLValidator()
        ok, msg = validator.validate(update_data["sql_check"])
        if not ok:
            raise HTTPException(status_code=400, detail=msg)

    for key, value in update_data.items():
        setattr(rule, key, value)

    db.commit()
    db.refresh(rule)
    AuditLogger(db).log(user.username, "rule_updated", "rule", rule.rule_id)
    return rule


@router.delete("/{rule_id}", status_code=204)
def delete_rule(
    rule_id: int,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst")),
):
    rule = db.query(DQRule).filter(DQRule.rule_id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    db.delete(rule)
    db.commit()
    AuditLogger(db).log(user.username, "rule_deleted", "rule", rule_id)


@router.post("/validate", response_model=RuleValidateResponse)
def validate_rule(
    data: RuleValidateRequest,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst", "viewer")),
):
    conn = db.query(DQConnection).filter(DQConnection.connection_id == data.connection_id).first()
    if not conn:
        raise HTTPException(status_code=404, detail="Connection not found")

    scanner = MetadataScanner(db, conn)
    metadata = scanner.get_metadata_dict()
    validator = SQLValidator.from_metadata(metadata)
    ok, msg = validator.validate(data.sql_check)
    return RuleValidateResponse(valid=ok, message=msg)


@router.post("/generate-baseline", response_model=BaselineGenerateResponse)
def generate_baseline(
    data: BaselineGenerateRequest,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst")),
):
    conn = db.query(DQConnection).filter(DQConnection.connection_id == data.connection_id).first()
    if not conn:
        raise HTTPException(status_code=404, detail="Connection not found")

    scanner = MetadataScanner(db, conn)
    scan_result = scanner.scan()
    metadata = scanner.get_metadata_dict()
    validator = SQLValidator.from_metadata(metadata)
    engine = RuleEngine(db)
    rules = engine.generate_baseline_rules(
        data.connection_id, metadata, None,
        scan_result.get("primary_keys"), scan_result.get("foreign_keys"),
        validator,
    )
    AuditLogger(db).log(user.username, "baseline_generated", "connection", data.connection_id, {"count": len(rules)})
    return BaselineGenerateResponse(rules_created=len(rules), rules=rules)


@router.get("/export/json")
def export_rules(
    connection_id: int = Query(...),
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst")),
):
    rules = db.query(DQRule).filter(DQRule.connection_id == connection_id).all()
    export_data = [
        {
            "rule_name": r.rule_name,
            "schema_name": r.schema_name,
            "table_name": r.table_name,
            "column_name": r.column_name,
            "dimension": r.dimension,
            "severity": r.severity,
            "sql_check": r.sql_check,
            "threshold_type": r.threshold_type,
            "threshold_value": float(r.threshold_value) if r.threshold_value else None,
            "enabled": r.enabled,
        }
        for r in rules
    ]
    return JSONResponse(content=export_data)


@router.post("/import/json")
def import_rules(
    connection_id: int,
    rules_data: List[dict],
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst")),
):
    created = 0
    for item in rules_data:
        rule = DQRule(connection_id=connection_id, **{
            k: v for k, v in item.items()
            if k in ("rule_name", "schema_name", "table_name", "column_name", "dimension",
                     "severity", "sql_check", "threshold_type", "threshold_value", "enabled")
        })
        db.add(rule)
        created += 1
    db.commit()
    return {"imported": created}
