from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from agent.data_profiler import DataProfiler
from agent.metadata_scanner import MetadataScanner
from auth import require_roles
from database import get_db
from models import DQColumn, DQConnection, DQTable, DQUser
from schemas import ColumnResponse, DiscoverResponse, ProfileResponse, TableResponse

router = APIRouter(tags=["metadata"])


@router.post("/api/connections/{connection_id}/discover", response_model=DiscoverResponse)
def discover_metadata(
    connection_id: int,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst")),
):
    conn = db.query(DQConnection).filter(DQConnection.connection_id == connection_id).first()
    if not conn:
        raise HTTPException(status_code=404, detail="Connection not found")

    scanner = MetadataScanner(db, conn)
    result = scanner.scan()
    return DiscoverResponse(
        tables_discovered=result["tables_discovered"],
        columns_discovered=result["columns_discovered"],
    )


@router.get("/api/connections/{connection_id}/tables", response_model=List[TableResponse])
def list_tables(
    connection_id: int,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst", "viewer")),
):
    tables = (
        db.query(DQTable)
        .filter(DQTable.connection_id == connection_id)
        .order_by(DQTable.schema_name, DQTable.table_name)
        .all()
    )
    return tables


@router.get("/api/tables/{table_id}/columns", response_model=List[ColumnResponse])
def list_columns(
    table_id: int,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst", "viewer")),
):
    columns = db.query(DQColumn).filter(DQColumn.table_id == table_id).order_by(DQColumn.column_name).all()
    return columns


@router.post("/api/tables/{table_id}/profile", response_model=ProfileResponse)
def profile_table(
    table_id: int,
    db: Session = Depends(get_db),
    user: DQUser = Depends(require_roles("admin", "analyst")),
):
    table = db.query(DQTable).filter(DQTable.table_id == table_id).first()
    if not table:
        raise HTTPException(status_code=404, detail="Table not found")

    conn = db.query(DQConnection).filter(DQConnection.connection_id == table.connection_id).first()
    profiler = DataProfiler(db, conn)
    profile = profiler.profile_table(table_id)
    return ProfileResponse(table_id=table_id, profile=profile)
