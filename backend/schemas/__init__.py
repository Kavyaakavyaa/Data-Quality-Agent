from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


# Auth
class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str


class UserResponse(BaseModel):
    username: str
    role: str

    class Config:
        from_attributes = True


# Connections
class ConnectionCreate(BaseModel):
    connection_name: str
    host: str
    port: int = 3306
    database_name: str
    username: str
    password: str
    ssl_enabled: bool = False


class ConnectionUpdate(BaseModel):
    connection_name: Optional[str] = None
    host: Optional[str] = None
    port: Optional[int] = None
    database_name: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    ssl_enabled: Optional[bool] = None
    is_active: Optional[bool] = None


class ConnectionResponse(BaseModel):
    connection_id: int
    connection_name: str
    host: str
    port: int
    database_name: str
    username: str
    ssl_enabled: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ConnectionTestResponse(BaseModel):
    success: bool
    message: str
    latency_ms: Optional[float] = None


# Metadata
class ColumnResponse(BaseModel):
    column_id: int
    table_id: int
    column_name: str
    data_type: Optional[str]
    is_nullable: Optional[bool]
    column_key: Optional[str]
    column_default: Optional[str]
    max_length: Optional[int]
    discovered_at: datetime

    class Config:
        from_attributes = True


class TableResponse(BaseModel):
    table_id: int
    connection_id: int
    schema_name: str
    table_name: str
    row_count: Optional[int]
    table_size_mb: Optional[float]
    discovered_at: datetime
    columns: Optional[List[ColumnResponse]] = None

    class Config:
        from_attributes = True


class DiscoverResponse(BaseModel):
    tables_discovered: int
    columns_discovered: int


class ProfileResponse(BaseModel):
    table_id: int
    profile: Dict[str, Any]


# Rules
SeverityType = Literal["low", "medium", "high", "critical"]


class RuleCreate(BaseModel):
    connection_id: int
    schema_name: Optional[str] = None
    table_name: Optional[str] = None
    column_name: Optional[str] = None
    rule_name: str
    rule_type: Optional[str] = None
    dimension: Optional[str] = None
    severity: SeverityType = "medium"
    sql_check: str
    threshold_type: Optional[str] = None
    threshold_value: Optional[float] = None
    enabled: bool = True


class RuleUpdate(BaseModel):
    schema_name: Optional[str] = None
    table_name: Optional[str] = None
    column_name: Optional[str] = None
    rule_name: Optional[str] = None
    rule_type: Optional[str] = None
    dimension: Optional[str] = None
    severity: Optional[SeverityType] = None
    sql_check: Optional[str] = None
    threshold_type: Optional[str] = None
    threshold_value: Optional[float] = None
    enabled: Optional[bool] = None


class RuleResponse(BaseModel):
    rule_id: int
    connection_id: int
    schema_name: Optional[str]
    table_name: Optional[str]
    column_name: Optional[str]
    rule_name: str
    rule_type: Optional[str]
    dimension: Optional[str]
    severity: str
    sql_check: str
    threshold_type: Optional[str]
    threshold_value: Optional[float]
    is_generated: bool
    generated_by: Optional[str]
    confidence: Optional[float]
    enabled: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class RuleValidateRequest(BaseModel):
    connection_id: int
    sql_check: str
    schema_name: Optional[str] = None
    table_name: Optional[str] = None


class RuleValidateResponse(BaseModel):
    valid: bool
    message: str


class BaselineGenerateRequest(BaseModel):
    connection_id: int
    table_ids: Optional[List[int]] = None


class BaselineGenerateResponse(BaseModel):
    rules_created: int
    rules: List[RuleResponse]


# Agent
ScanMode = Literal["basic", "standard", "advanced", "recursive"]


class AgentRunRequest(BaseModel):
    connection_id: int
    tables: List[str] = Field(default_factory=list)
    scan_mode: ScanMode = "standard"
    recursion_enabled: bool = False
    max_recursion_depth: int = 3
    severity_threshold: Optional[SeverityType] = None
    llm_model: Optional[str] = None
    scheduled_at: Optional[datetime] = None


class AgentRunResponse(BaseModel):
    run_id: int
    run_status: str
    message: str


class RunResponse(BaseModel):
    run_id: int
    connection_id: int
    run_status: str
    scan_scope: Optional[dict]
    recursion_enabled: bool
    max_recursion_depth: int
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    triggered_by: Optional[str]
    error_message: Optional[str]

    class Config:
        from_attributes = True


class RunProgress(BaseModel):
    run_id: int
    run_status: str
    current_depth: int
    rules_executed: int
    failures_found: int
    progress_pct: float
    error_message: Optional[str] = None


class RuleResultResponse(BaseModel):
    result_id: int
    run_id: int
    rule_id: int
    recursion_depth: int
    status: str
    failed_count: int
    total_count: int
    failure_percentage: Optional[float]
    execution_time_ms: Optional[int]
    sample_failed_records: Optional[Any]
    error_message: Optional[str]
    executed_sql: Optional[str]
    executed_at: datetime
    rule_name: Optional[str] = None
    table_name: Optional[str] = None
    severity: Optional[str] = None

    class Config:
        from_attributes = True


class ReportResponse(BaseModel):
    report_id: int
    run_id: int
    recursion_depth: int
    overall_score: Optional[float]
    report_summary: Optional[str]
    report_json: Optional[dict]
    created_at: datetime

    class Config:
        from_attributes = True


# Recommendations
class RecommendationResponse(BaseModel):
    recommendation_id: int
    run_id: int
    recursion_depth: int
    recommendation_type: Optional[str]
    recommendation_json: Optional[dict]
    accepted: bool
    rejected: bool
    confidence: Optional[float]
    created_at: datetime

    class Config:
        from_attributes = True


class BulkAcceptRequest(BaseModel):
    confidence_threshold: float = 0.75


# Dashboard
class DashboardStats(BaseModel):
    overall_score: Optional[float]
    score_band: Optional[str]
    latest_runs: List[RunResponse]
    critical_failures: List[RuleResultResponse]
    score_trend: List[Dict[str, Any]]
    top_failing_tables: List[Dict[str, Any]]
    top_failing_rules: List[Dict[str, Any]]


# AI Workflow Agent
class WorkflowStartRequest(BaseModel):
    prompt: str
    score_threshold: Optional[float] = 70
    max_scans: Optional[int] = 3
    failure_rate_threshold: Optional[float] = 70


class WorkflowContinueRequest(BaseModel):
    message: Optional[str] = None
    deeper: bool = False


class WorkflowStep(BaseModel):
    message: str
    status: str = "done"
    at: Optional[str] = None
    meta: Optional[Dict[str, Any]] = None


class WorkflowSessionResponse(BaseModel):
    session_id: int
    prompt: str
    status: str
    parsed_intent: Optional[dict] = None
    steps: Optional[List[Dict[str, Any]]] = None
    connection_id: Optional[int] = None
    run_ids: Optional[List[int]] = None
    final_run_id: Optional[int] = None
    final_score: Optional[float] = None
    score_threshold: Optional[float] = None
    failure_rate_threshold: Optional[float] = None
    max_scans: Optional[int] = None
    scans_completed: Optional[int] = None
    alerts: Optional[List[Any]] = None
    error_message: Optional[str] = None
    triggered_by: Optional[str] = None
    created_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    navigate_to: Optional[str] = None

    class Config:
        from_attributes = True


class WorkflowStartResponse(BaseModel):
    session_id: int
    status: str
    message: str
