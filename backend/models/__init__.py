from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, Boolean, DateTime, Enum, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.mysql import JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import DECIMAL

from database import Base


class DQConnection(Base):
    __tablename__ = "dq_connections"

    connection_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    connection_name: Mapped[str] = mapped_column(String(255), nullable=False)
    host: Mapped[str] = mapped_column(String(255), nullable=False)
    port: Mapped[int] = mapped_column(Integer, nullable=False, default=3306)
    database_name: Mapped[str] = mapped_column(String(255), nullable=False)
    username: Mapped[str] = mapped_column(String(255), nullable=False)
    encrypted_password: Mapped[str] = mapped_column(Text, nullable=False)
    ssl_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    tables: Mapped[list["DQTable"]] = relationship(back_populates="connection")
    rules: Mapped[list["DQRule"]] = relationship(back_populates="connection")
    runs: Mapped[list["DQRun"]] = relationship(back_populates="connection")


class DQTable(Base):
    __tablename__ = "dq_tables"

    table_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    connection_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("dq_connections.connection_id"), nullable=False
    )
    schema_name: Mapped[str] = mapped_column(String(255), nullable=False)
    table_name: Mapped[str] = mapped_column(String(255), nullable=False)
    row_count: Mapped[Optional[int]] = mapped_column(BigInteger)
    table_size_mb: Mapped[Optional[float]] = mapped_column(DECIMAL(18, 2))
    discovered_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    connection: Mapped["DQConnection"] = relationship(back_populates="tables")
    columns: Mapped[list["DQColumn"]] = relationship(back_populates="table")


class DQColumn(Base):
    __tablename__ = "dq_columns"

    column_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    table_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("dq_tables.table_id"), nullable=False
    )
    column_name: Mapped[str] = mapped_column(String(255), nullable=False)
    data_type: Mapped[Optional[str]] = mapped_column(String(100))
    is_nullable: Mapped[Optional[bool]] = mapped_column(Boolean)
    column_key: Mapped[Optional[str]] = mapped_column(String(50))
    column_default: Mapped[Optional[str]] = mapped_column(Text)
    max_length: Mapped[Optional[int]] = mapped_column(Integer)
    discovered_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    table: Mapped["DQTable"] = relationship(back_populates="columns")


class DQRule(Base):
    __tablename__ = "dq_rules"

    rule_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    connection_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("dq_connections.connection_id"), nullable=False
    )
    schema_name: Mapped[Optional[str]] = mapped_column(String(255))
    table_name: Mapped[Optional[str]] = mapped_column(String(255))
    column_name: Mapped[Optional[str]] = mapped_column(String(255))
    rule_name: Mapped[str] = mapped_column(String(500), nullable=False)
    rule_type: Mapped[Optional[str]] = mapped_column(String(100))
    dimension: Mapped[Optional[str]] = mapped_column(String(100))
    severity: Mapped[str] = mapped_column(
        Enum("low", "medium", "high", "critical", name="rule_severity"),
        default="medium",
    )
    sql_check: Mapped[str] = mapped_column(Text, nullable=False)
    threshold_type: Mapped[Optional[str]] = mapped_column(String(100))
    threshold_value: Mapped[Optional[float]] = mapped_column(DECIMAL(18, 4))
    is_generated: Mapped[bool] = mapped_column(Boolean, default=False)
    generated_by: Mapped[Optional[str]] = mapped_column(String(100))
    confidence: Mapped[Optional[float]] = mapped_column(DECIMAL(5, 4))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    connection: Mapped["DQConnection"] = relationship(back_populates="rules")
    results: Mapped[list["DQRuleResult"]] = relationship(back_populates="rule")


class DQRun(Base):
    __tablename__ = "dq_runs"

    run_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    connection_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("dq_connections.connection_id"), nullable=False
    )
    run_status: Mapped[str] = mapped_column(
        Enum("pending", "running", "completed", "failed", "cancelled", name="run_status"),
        default="pending",
    )
    scan_scope: Mapped[Optional[dict]] = mapped_column(JSON)
    recursion_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    max_recursion_depth: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    triggered_by: Mapped[Optional[str]] = mapped_column(String(255))
    error_message: Mapped[Optional[str]] = mapped_column(Text)

    connection: Mapped["DQConnection"] = relationship(back_populates="runs")
    results: Mapped[list["DQRuleResult"]] = relationship(back_populates="run")
    reports: Mapped[list["DQReport"]] = relationship(back_populates="run")
    recommendations: Mapped[list["DQRecommendation"]] = relationship(back_populates="run")


class DQRuleResult(Base):
    __tablename__ = "dq_rule_results"

    result_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("dq_runs.run_id"), nullable=False)
    rule_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("dq_rules.rule_id"), nullable=False)
    recursion_depth: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(
        Enum("passed", "failed", "warning", "error", name="result_status"), nullable=False
    )
    failed_count: Mapped[int] = mapped_column(BigInteger, default=0)
    total_count: Mapped[int] = mapped_column(BigInteger, default=0)
    failure_percentage: Mapped[Optional[float]] = mapped_column(DECIMAL(10, 4))
    execution_time_ms: Mapped[Optional[int]] = mapped_column(BigInteger)
    sample_failed_records: Mapped[Optional[dict]] = mapped_column(JSON)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    executed_sql: Mapped[Optional[str]] = mapped_column(Text)
    executed_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    run: Mapped["DQRun"] = relationship(back_populates="results")
    rule: Mapped["DQRule"] = relationship(back_populates="results")


class DQReport(Base):
    __tablename__ = "dq_reports"

    report_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("dq_runs.run_id"), nullable=False)
    recursion_depth: Mapped[int] = mapped_column(Integer, default=0)
    overall_score: Mapped[Optional[float]] = mapped_column(DECIMAL(10, 4))
    report_summary: Mapped[Optional[str]] = mapped_column(Text)
    report_json: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    run: Mapped["DQRun"] = relationship(back_populates="reports")


class DQRecommendation(Base):
    __tablename__ = "dq_llm_recommendations"

    recommendation_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )
    run_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("dq_runs.run_id"), nullable=False)
    recursion_depth: Mapped[int] = mapped_column(Integer, default=0)
    recommendation_type: Mapped[Optional[str]] = mapped_column(String(100))
    recommendation_json: Mapped[Optional[dict]] = mapped_column(JSON)
    accepted: Mapped[bool] = mapped_column(Boolean, default=False)
    rejected: Mapped[bool] = mapped_column(Boolean, default=False)
    confidence: Mapped[Optional[float]] = mapped_column(DECIMAL(5, 4))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    run: Mapped["DQRun"] = relationship(back_populates="recommendations")


class DQAuditLog(Base):
    __tablename__ = "dq_audit_logs"

    audit_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[str]] = mapped_column(String(255))
    event_type: Mapped[Optional[str]] = mapped_column(String(100))
    entity_type: Mapped[Optional[str]] = mapped_column(String(100))
    entity_id: Mapped[Optional[int]] = mapped_column(BigInteger)
    event_details: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class DQUser(Base):
    __tablename__ = "dq_users"

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(
        Enum("admin", "analyst", "viewer", name="user_role"), default="viewer"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class DQWorkflowSession(Base):
    """AI workflow agent session — orchestrates the full DQ workflow from a prompt."""

    __tablename__ = "dq_workflow_sessions"

    session_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        Enum(
            "pending",
            "parsing",
            "running",
            "completed",
            "failed",
            "awaiting_input",
            name="workflow_status",
        ),
        default="pending",
    )
    parsed_intent: Mapped[Optional[dict]] = mapped_column(JSON)
    steps: Mapped[Optional[list]] = mapped_column(JSON)
    connection_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("dq_connections.connection_id")
    )
    run_ids: Mapped[Optional[list]] = mapped_column(JSON)
    final_run_id: Mapped[Optional[int]] = mapped_column(BigInteger)
    final_score: Mapped[Optional[float]] = mapped_column(DECIMAL(10, 4))
    score_threshold: Mapped[float] = mapped_column(DECIMAL(10, 4), default=70)
    failure_rate_threshold: Mapped[float] = mapped_column(DECIMAL(10, 4), default=70)
    max_scans: Mapped[int] = mapped_column(Integer, default=3)
    scans_completed: Mapped[int] = mapped_column(Integer, default=0)
    alerts: Mapped[Optional[list]] = mapped_column(JSON)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    triggered_by: Mapped[Optional[str]] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
