from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from agent.audit_logger import AuditLogger
from agent.connection_manager import ConnectionManager
from auth import require_roles
from database import get_db
from models import DQConnection, DQUser
from schemas import (
    ConnectionCreate,
    ConnectionResponse,
    ConnectionTestResponse,
    ConnectionUpdate,
)
from security import decrypt_password, encrypt_password

router = APIRouter(prefix="/api/connections", tags=["connections"])


@router.post("", response_model=ConnectionResponse, status_code=status.HTTP_201_CREATED)
def create_connection(
    data: ConnectionCreate,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst")),
):
    conn = DQConnection(
        connection_name=data.connection_name,
        host=data.host,
        port=data.port,
        database_name=data.database_name,
        username=data.username,
        encrypted_password=encrypt_password(data.password),
        ssl_enabled=data.ssl_enabled,
    )
    db.add(conn)
    db.commit()
    db.refresh(conn)
    AuditLogger(db).log(user.username, "connection_created", "connection", conn.connection_id)
    return conn


@router.get("", response_model=List[ConnectionResponse])
def list_connections(
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst", "viewer")),
):
    return db.query(DQConnection).filter(DQConnection.is_active == True).all()


@router.get("/{connection_id}", response_model=ConnectionResponse)
def get_connection(
    connection_id: int,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst", "viewer")),
):
    conn = db.query(DQConnection).filter(DQConnection.connection_id == connection_id).first()
    if not conn:
        raise HTTPException(status_code=404, detail="Connection not found")
    return conn


@router.put("/{connection_id}", response_model=ConnectionResponse)
def update_connection(
    connection_id: int,
    data: ConnectionUpdate,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst")),
):
    conn = db.query(DQConnection).filter(DQConnection.connection_id == connection_id).first()
    if not conn:
        raise HTTPException(status_code=404, detail="Connection not found")

    update_data = data.model_dump(exclude_unset=True)
    if "password" in update_data:
        conn.encrypted_password = encrypt_password(update_data.pop("password"))

    for key, value in update_data.items():
        setattr(conn, key, value)

    db.commit()
    db.refresh(conn)
    AuditLogger(db).log(user.username, "connection_updated", "connection", conn.connection_id)
    return conn


@router.delete("/{connection_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_connection(
    connection_id: int,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin")),
):
    conn = db.query(DQConnection).filter(DQConnection.connection_id == connection_id).first()
    if not conn:
        raise HTTPException(status_code=404, detail="Connection not found")
    conn.is_active = False
    db.commit()
    AuditLogger(db).log(user.username, "connection_deactivated", "connection", connection_id)


@router.post("/{connection_id}/test", response_model=ConnectionTestResponse)
def test_connection(
    connection_id: int,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst", "viewer")),
):
    conn = db.query(DQConnection).filter(DQConnection.connection_id == connection_id).first()
    if not conn:
        raise HTTPException(status_code=404, detail="Connection not found")

    manager = ConnectionManager.from_dq_connection(conn)
    success, message, latency = manager.test_connection()
    return ConnectionTestResponse(success=success, message=message, latency_ms=latency)
