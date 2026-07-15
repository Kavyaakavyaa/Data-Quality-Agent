import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from agent.audit_logger import AuditLogger
from agent.data_profiler import DataProfiler
from agent.execution_engine import ExecutionEngine
from agent.llm_interface import LLMInterface
from agent.metadata_scanner import MetadataScanner
from agent.report_generator import ReportGenerator
from agent.result_analyzer import ResultAnalyzer
from agent.rule_engine import RuleEngine
from agent.sql_validator import SQLValidator
from config import get_settings
from models import DQConnection, DQRecommendation, DQRun


class AgentConfig:
    def __init__(
        self,
        max_recursion_depth: int = 3,
        max_generated_rules_per_iteration: int = 10,
        minimum_confidence: float = 0.75,
        max_runtime_minutes: int = 30,
        recursion_enabled: bool = False,
        scan_mode: str = "standard",
        severity_threshold: Optional[str] = None,
        llm_model: Optional[str] = None,
    ):
        settings = get_settings()
        self.max_recursion_depth = max_recursion_depth
        self.max_generated_rules_per_iteration = max_generated_rules_per_iteration or settings.max_generated_rules_per_iteration
        self.minimum_confidence = minimum_confidence or settings.minimum_confidence
        self.max_runtime_minutes = max_runtime_minutes or settings.max_runtime_minutes
        self.recursion_enabled = recursion_enabled
        self.scan_mode = scan_mode
        self.severity_threshold = severity_threshold
        self.llm_model = llm_model


class RecursivePlanner:
    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self.rule_engine = RuleEngine(db)
        self.analyzer = ResultAnalyzer()
        self.report_gen = ReportGenerator()
        self.audit = AuditLogger(db)

    def run_quality_agent(
        self,
        connection_id: int,
        tables: List[str],
        config: AgentConfig,
        triggered_by: str = "system",
        run_id: Optional[int] = None,
    ) -> int:
        connection = self.db.query(DQConnection).filter(DQConnection.connection_id == connection_id).first()
        if not connection:
            raise ValueError(f"Connection {connection_id} not found")

        if run_id:
            run = self.db.query(DQRun).filter(DQRun.run_id == run_id).first()
        else:
            run = DQRun(
                connection_id=connection_id,
                run_status="running",
                scan_scope={"tables": tables, "scan_mode": config.scan_mode},
                recursion_enabled=config.recursion_enabled,
                max_recursion_depth=config.max_recursion_depth if config.recursion_enabled else 0,
                started_at=datetime.now(timezone.utc),
                triggered_by=triggered_by,
            )
            self.db.add(run)
            self.db.commit()
            self.db.refresh(run)

        run.run_status = "running"
        run.started_at = run.started_at or datetime.now(timezone.utc)
        self.db.commit()

        start_time = datetime.now(timezone.utc)
        previous_hashes = set()
        depth = 0
        max_depth = config.max_recursion_depth if config.recursion_enabled else 0
        previous_failed_count = -1

        try:
            scanner = MetadataScanner(self.db, connection)
            scan_result = scanner.scan()
            metadata = scanner.get_metadata_dict()
            profiler = DataProfiler(self.db, connection)
            profile = profiler.profile_tables(tables if tables else None)

            validator = SQLValidator.from_metadata(metadata)
            rules = self.rule_engine.load_rules(connection_id, tables or None, config.severity_threshold)

            if config.scan_mode in ("standard", "advanced", "recursive"):
                baseline = self.rule_engine.generate_baseline_rules(
                    connection_id, metadata, profile,
                    scan_result.get("primary_keys"), scan_result.get("foreign_keys"),
                    validator,
                )
                existing_ids = {r.rule_id for r in rules}
                rules = rules + [r for r in baseline if r.rule_id not in existing_ids]

            llm = LLMInterface(model=config.llm_model)

            while depth <= max_depth:
                if self._is_cancelled(run.run_id):
                    run.run_status = "cancelled"
                    break

                if self._runtime_exceeded(start_time, config.max_runtime_minutes):
                    break

                executor = ExecutionEngine(self.db, connection, validator)
                results = executor.execute_rules(rules, run.run_id, depth)

                rules_map = {r.rule_id: r for r in rules}
                report = self.report_gen.generate(results, rules_map, profile, depth)
                self.report_gen.save_report(self.db, run.run_id, depth, report)

                total_failed = sum(1 for r in results if r.status == "failed")
                if total_failed == previous_failed_count and depth > 0:
                    break
                previous_failed_count = total_failed

                h = self.analyzer.hash_findings(report)
                if h in previous_hashes:
                    break
                previous_hashes.add(h)

                if depth == max_depth:
                    break

                if not config.recursion_enabled:
                    break

                existing_rules_json = [
                    {"rule_name": r.rule_name, "sql_check": r.sql_check}
                    for r in rules
                ]
                llm_recs = llm.generate_recommendations_sync(metadata, profile, report, existing_rules_json)

                for rec in llm_recs:
                    self.db.add(DQRecommendation(
                        run_id=run.run_id,
                        recursion_depth=depth,
                        recommendation_type="follow_up_rule",
                        recommendation_json=rec,
                        confidence=rec.get("confidence"),
                    ))
                self.db.commit()

                new_rules_data = self.rule_engine.validate_llm_rules(
                    llm_recs, connection_id, validator,
                    config.minimum_confidence, config.max_generated_rules_per_iteration,
                )
                if not new_rules_data:
                    break

                new_rules = self.rule_engine.save_generated_rules(new_rules_data)
                rules = new_rules
                depth += 1

            from models import DQReport
            latest_reports = (
                self.db.query(DQReport)
                .filter(DQReport.run_id == run.run_id)
                .all()
            )
            if latest_reports:
                latest = max(latest_reports, key=lambda r: r.recursion_depth)
                llm = LLMInterface(model=config.llm_model)
                summary = llm.generate_summary_sync(latest.report_json or {})
                latest.report_summary = summary
                self.db.commit()

            run.run_status = "completed"
            run.completed_at = datetime.now(timezone.utc)
            self.audit.log(triggered_by, "run_completed", "run", run.run_id, {"depth": depth})

        except Exception as e:
            run.run_status = "failed"
            run.error_message = str(e)
            run.completed_at = datetime.now(timezone.utc)
            self.audit.log(triggered_by, "run_failed", "run", run.run_id, {"error": str(e)})

        self.db.commit()
        return run.run_id

    def _is_cancelled(self, run_id: int) -> bool:
        run = self.db.query(DQRun).filter(DQRun.run_id == run_id).first()
        return run and run.run_status == "cancelled"

    def _runtime_exceeded(self, start: datetime, max_minutes: int) -> bool:
        elapsed = (datetime.now(timezone.utc) - start.replace(tzinfo=timezone.utc)).total_seconds()
        return elapsed > max_minutes * 60
