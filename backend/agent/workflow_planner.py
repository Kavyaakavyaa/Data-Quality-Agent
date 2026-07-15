"""AI workflow orchestrator — drives the full DQ pipeline from parsed intent.

Reuses MetadataScanner, RuleEngine, RecursivePlanner, and existing DB models.
Does not duplicate scan logic.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from agent.audit_logger import AuditLogger
from agent.connection_manager import ConnectionManager
from agent.intent_parser import IntentParser
from agent.metadata_scanner import MetadataScanner
from agent.recursive_planner import AgentConfig, RecursivePlanner
from agent.rule_engine import RuleEngine
from agent.sql_validator import SQLValidator
from models import DQConnection, DQReport, DQRuleResult, DQRun, DQTable, DQWorkflowSession


class WorkflowPlanner:
    def __init__(self, db: Session):
        self.db = db
        self.audit = AuditLogger(db)

    # ── progress helpers ──────────────────────────────────────────────

    def _append_step(
        self,
        session: DQWorkflowSession,
        message: str,
        *,
        status: str = "done",
        meta: Optional[Dict[str, Any]] = None,
    ) -> None:
        steps = list(session.steps or [])
        steps.append(
            {
                "message": message,
                "status": status,  # pending | running | done | error | alert
                "at": datetime.now(timezone.utc).isoformat(),
                "meta": meta or {},
            }
        )
        session.steps = steps
        flag_modified(session, "steps")
        session.updated_at = datetime.now(timezone.utc)
        self.db.commit()

    def _set_status(self, session: DQWorkflowSession, status: str) -> None:
        session.status = status
        session.updated_at = datetime.now(timezone.utc)
        if status in ("completed", "failed"):
            session.completed_at = datetime.now(timezone.utc)
        self.db.commit()

    def _add_alert(self, session: DQWorkflowSession, alert: Dict[str, Any]) -> None:
        alerts = list(session.alerts or [])
        alerts.append(alert)
        session.alerts = alerts
        flag_modified(session, "alerts")
        self.db.commit()

    # ── public entry points ───────────────────────────────────────────

    def start_session(
        self,
        prompt: str,
        triggered_by: str,
        score_threshold: Optional[float] = None,
        max_scans: Optional[int] = None,
        failure_rate_threshold: Optional[float] = None,
    ) -> DQWorkflowSession:
        session = DQWorkflowSession(
            prompt=prompt,
            status="pending",
            steps=[],
            run_ids=[],
            alerts=[],
            scans_completed=0,
            score_threshold=score_threshold if score_threshold is not None else 70,
            max_scans=max_scans if max_scans is not None else 3,
            failure_rate_threshold=(
                failure_rate_threshold if failure_rate_threshold is not None else 70
            ),
            triggered_by=triggered_by,
        )
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)
        self.audit.log(
            triggered_by,
            "workflow_started",
            "workflow_session",
            session.session_id,
            {"prompt": prompt[:500]},
        )
        return session

    def execute(self, session_id: int) -> DQWorkflowSession:
        session = (
            self.db.query(DQWorkflowSession)
            .filter(DQWorkflowSession.session_id == session_id)
            .first()
        )
        if not session:
            raise ValueError(f"Workflow session {session_id} not found")

        try:
            self._set_status(session, "parsing")
            self._append_step(session, "Understanding your request…", status="running")

            parser = IntentParser(self.db)
            intent = parser.parse(
                session.prompt,
                score_threshold=float(session.score_threshold),
                max_scans=int(session.max_scans),
                failure_rate_threshold=float(session.failure_rate_threshold),
            )
            session.parsed_intent = intent
            session.score_threshold = float(intent.get("score_threshold", session.score_threshold))
            session.max_scans = int(intent.get("max_scans", session.max_scans))
            session.failure_rate_threshold = float(
                intent.get("failure_rate_threshold", session.failure_rate_threshold)
            )
            self.db.commit()

            # Follow-up on latest completed session for same user
            if intent.get("follow_up") or intent.get("deeper_analysis"):
                prior = self._find_prior_session(session.triggered_by)
                if prior:
                    return self.continue_session(
                        prior.session_id,
                        deeper=bool(intent.get("deeper_analysis")),
                        triggered_by=session.triggered_by or "system",
                        new_session=session,
                    )

            self._append_step(
                session,
                f"Parsed intent — mode={intent.get('scan_mode')}, "
                f"tables={intent.get('tables') or 'all'}, "
                f"threshold={session.score_threshold}, max_scans={session.max_scans}",
                meta={"intent": intent},
            )

            connection = self._resolve_connection(session, intent)
            self._discover(session, connection)
            tables = self._select_tables(session, connection, intent)
            self._ensure_rules(session, connection, tables, intent)

            score = self._run_scan_loop(session, connection, tables, intent)

            self._finalize(session, score)
            return session

        except Exception as e:
            self.db.rollback()
            session = (
                self.db.query(DQWorkflowSession)
                .filter(DQWorkflowSession.session_id == session_id)
                .first()
            )
            if session:
                self._append_step(session, f"Error: {e}", status="error")
                session.error_message = str(e)
                self._set_status(session, "failed")
            raise

    def continue_session(
        self,
        session_id: int,
        *,
        deeper: bool = False,
        triggered_by: str = "system",
        new_session: Optional[DQWorkflowSession] = None,
    ) -> DQWorkflowSession:
        """Run another / deeper scan on an existing completed session context."""
        prior = (
            self.db.query(DQWorkflowSession)
            .filter(DQWorkflowSession.session_id == session_id)
            .first()
        )
        if not prior or not prior.connection_id:
            raise ValueError("No prior workflow session with a connection to continue")

        if new_session:
            session = new_session
            self.db.refresh(session)
        else:
            session = DQWorkflowSession(
                prompt=prior.prompt + (" [continue: deeper]" if deeper else " [continue]"),
                status="running",
                steps=[],
                run_ids=list(prior.run_ids or []),
                alerts=list(prior.alerts or []),
                connection_id=prior.connection_id,
                parsed_intent=dict(prior.parsed_intent or {}),
                score_threshold=prior.score_threshold,
                max_scans=prior.max_scans,
                failure_rate_threshold=prior.failure_rate_threshold,
                scans_completed=prior.scans_completed,
                triggered_by=triggered_by,
            )
            self.db.add(session)
            self.db.commit()
            self.db.refresh(session)

        intent = dict(session.parsed_intent or prior.parsed_intent or {})
        if deeper:
            intent["scan_mode"] = "recursive"
            intent["recursive"] = True
            intent["deeper_analysis"] = True

        session.parsed_intent = intent
        session.connection_id = prior.connection_id
        if not session.run_ids:
            session.run_ids = list(prior.run_ids or [])
        if session.scans_completed is None:
            session.scans_completed = prior.scans_completed
        self.db.commit()

        self._set_status(session, "running")
        self._append_step(
            session,
            "Running another scan…" if not deeper else "Performing deeper analysis…",
            status="running",
        )

        connection = (
            self.db.query(DQConnection)
            .filter(DQConnection.connection_id == prior.connection_id)
            .first()
        )
        self._test_connection(session, connection)
        tables = intent.get("tables") or []
        if not tables:
            tables = [
                t.table_name
                for t in self.db.query(DQTable)
                .filter(DQTable.connection_id == prior.connection_id)
                .all()
            ]

        remaining = max(1, int(session.max_scans) - int(session.scans_completed or 0))
        score = self._execute_one_scan(
            session,
            connection,
            tables,
            scan_mode="recursive" if deeper else (intent.get("scan_mode") or "standard"),
            severity=intent.get("severity_threshold"),
            recursion_enabled=True if deeper else bool(intent.get("recursive")),
            max_depth=min(3, remaining) if deeper else 0,
        )

        if score is not None and score < float(session.score_threshold) and deeper:
            if int(session.scans_completed or 0) < int(session.max_scans):
                self._append_step(
                    session,
                    f"Score {score:.1f} still below threshold {session.score_threshold}. "
                    "Running additional recursive pass…",
                )
                score = self._execute_one_scan(
                    session,
                    connection,
                    tables,
                    scan_mode="recursive",
                    severity=intent.get("severity_threshold"),
                    recursion_enabled=True,
                    max_depth=2,
                )

        self._finalize(session, score)
        return session

    # ── workflow steps ────────────────────────────────────────────────

    def _resolve_connection(
        self, session: DQWorkflowSession, intent: Dict[str, Any]
    ) -> DQConnection:
        conn_id = intent.get("connection_id")
        if not conn_id:
            raise ValueError(
                "Could not identify a database connection from your prompt. "
                "Please name the connection (e.g. 'HR database') or set one up under Database Setup."
            )
        connection = (
            self.db.query(DQConnection)
            .filter(DQConnection.connection_id == conn_id, DQConnection.is_active == True)
            .first()
        )
        if not connection:
            raise ValueError(f"Connection id {conn_id} not found or inactive")

        session.connection_id = connection.connection_id
        self.db.commit()
        self._append_step(
            session,
            f"Connected to {connection.connection_name} ({connection.database_name})",
            meta={"connection_id": connection.connection_id},
        )
        return connection

    def _test_connection(self, session: DQWorkflowSession, connection: DQConnection) -> None:
        self._append_step(session, "Testing database connection…", status="running")
        manager = ConnectionManager.from_dq_connection(connection)
        ok, message, latency = manager.test_connection()
        if not ok:
            raise ValueError(f"Connection test failed: {message}")
        self._append_step(
            session,
            f"Connection verified ({latency:.0f} ms)" if latency else "Connection verified",
            meta={"latency_ms": latency},
        )

    def _discover(self, session: DQWorkflowSession, connection: DQConnection) -> None:
        self._append_step(session, "Discovering tables and columns…", status="running")
        scanner = MetadataScanner(self.db, connection)
        result = scanner.scan()
        self._append_step(
            session,
            f"Discovered {result.get('tables_discovered', 0)} tables, "
            f"{result.get('columns_discovered', 0)} columns",
            meta=result,
        )

    def _select_tables(
        self,
        session: DQWorkflowSession,
        connection: DQConnection,
        intent: Dict[str, Any],
    ) -> List[str]:
        requested = intent.get("tables") or []
        known = (
            self.db.query(DQTable)
            .filter(DQTable.connection_id == connection.connection_id)
            .all()
        )
        known_names = {t.table_name.lower(): t.table_name for t in known}

        if requested:
            missing = [t for t in requested if t.lower() not in known_names]
            if missing:
                raise ValueError(
                    f"Table(s) not found for this connection: {', '.join(missing)}. "
                    "Check Browse Data to confirm names."
                )
            tables = [known_names[t.lower()] for t in requested]
        else:
            tables = [t.table_name for t in known]
            if not tables:
                raise ValueError("No tables discovered for this connection.")

        intent["tables"] = tables
        session.parsed_intent = intent
        self.db.commit()
        self._append_step(
            session,
            f"Selected table(s): {', '.join(tables)}",
            meta={"tables": tables},
        )
        return tables

    def _ensure_rules(
        self,
        session: DQWorkflowSession,
        connection: DQConnection,
        tables: List[str],
        intent: Dict[str, Any],
    ) -> None:
        mode = (intent.get("scan_mode") or "standard").lower()
        if mode == "basic":
            engine = RuleEngine(self.db)
            rules = engine.load_rules(
                connection.connection_id,
                tables,
                intent.get("severity_threshold"),
            )
            self._append_step(
                session,
                f"Loaded {len(rules)} existing quality checks",
            )
            return

        self._append_step(session, "Generating quality rules…", status="running")
        scanner = MetadataScanner(self.db, connection)
        scan_result = scanner.scan()
        metadata = scanner.get_metadata_dict()
        # Filter metadata to requested tables
        metadata["tables"] = [
            t
            for t in metadata.get("tables", [])
            if t.get("table") in tables
        ]
        validator = SQLValidator.from_metadata(metadata)
        engine = RuleEngine(self.db)
        created = engine.generate_baseline_rules(
            connection.connection_id,
            metadata,
            None,
            scan_result.get("primary_keys"),
            scan_result.get("foreign_keys"),
            validator,
        )
        self._append_step(
            session,
            f"Generated {len(created)} baseline quality rules",
            meta={"rules_created": len(created)},
        )

    def _run_scan_loop(
        self,
        session: DQWorkflowSession,
        connection: DQConnection,
        tables: List[str],
        intent: Dict[str, Any],
    ) -> Optional[float]:
        self._set_status(session, "running")
        threshold = float(session.score_threshold)
        max_scans = int(session.max_scans)
        failure_rate_thr = float(session.failure_rate_threshold)

        scan_mode = (intent.get("scan_mode") or "standard").lower()
        want_recursive = bool(intent.get("recursive")) or scan_mode == "recursive"
        severity = intent.get("severity_threshold")

        score: Optional[float] = None
        scan_index = 0

        while scan_index < max_scans:
            scan_index += 1
            is_recursive_pass = want_recursive and (
                scan_index > 1 or scan_mode == "recursive"
            )
            mode_label = "Recursive" if is_recursive_pass else scan_mode.capitalize()

            self._append_step(
                session,
                f"Starting {mode_label} scan ({scan_index}/{max_scans})…",
                status="running",
            )

            score = self._execute_one_scan(
                session,
                connection,
                tables,
                scan_mode="recursive" if is_recursive_pass else scan_mode,
                severity=severity,
                recursion_enabled=is_recursive_pass,
                max_depth=min(3, max_scans - scan_index + 1) if is_recursive_pass else 0,
            )

            self._check_failure_rate(session, failure_rate_thr)

            if score is None:
                self._append_step(session, "Scan finished but no score was available.", status="error")
                break

            self._append_step(
                session,
                f"Scan complete — Quality Score: {score:.1f}",
                meta={"score": score, "scan_index": scan_index},
            )

            if score >= threshold:
                self._append_step(
                    session,
                    f"Threshold met ({score:.1f} ≥ {threshold}). Finishing.",
                )
                break

            if scan_index >= max_scans:
                self._append_step(
                    session,
                    f"Threshold not met after {max_scans} scan(s). Stopping.",
                    status="alert",
                )
                self._add_alert(
                    session,
                    {
                        "type": "critical",
                        "title": "Critical Alert",
                        "message": (
                            f"Data quality score {score:.1f} remains below the "
                            f"configured threshold of {threshold} after {max_scans} scans. "
                            "Recommend fixing source data before further processing."
                        ),
                    },
                )
                break

            # Need another pass — force recursive for follow-up iterations
            want_recursive = True
            self._append_step(
                session,
                f"Score {score:.1f} is below threshold {threshold}. Running another scan…",
                status="running",
            )

        return score

    def _execute_one_scan(
        self,
        session: DQWorkflowSession,
        connection: DQConnection,
        tables: List[str],
        *,
        scan_mode: str,
        severity: Optional[str],
        recursion_enabled: bool,
        max_depth: int,
    ) -> Optional[float]:
        run = DQRun(
            connection_id=connection.connection_id,
            run_status="pending",
            scan_scope={
                "tables": tables,
                "scan_mode": scan_mode,
                "workflow_session_id": session.session_id,
            },
            recursion_enabled=recursion_enabled,
            max_recursion_depth=max_depth if recursion_enabled else 0,
            triggered_by=session.triggered_by or "workflow_agent",
        )
        self.db.add(run)
        self.db.commit()
        self.db.refresh(run)

        run_ids = list(session.run_ids or [])
        run_ids.append(run.run_id)
        session.run_ids = run_ids
        flag_modified(session, "run_ids")
        session.final_run_id = run.run_id
        self.db.commit()

        config = AgentConfig(
            max_recursion_depth=max_depth if recursion_enabled else 0,
            recursion_enabled=recursion_enabled,
            scan_mode=scan_mode if scan_mode != "recursive" else "recursive",
            severity_threshold=severity,
        )

        planner = RecursivePlanner(self.db)
        planner.run_quality_agent(
            connection_id=connection.connection_id,
            tables=tables,
            config=config,
            triggered_by=session.triggered_by or "workflow_agent",
            run_id=run.run_id,
        )

        session.scans_completed = int(session.scans_completed or 0) + 1
        self.db.commit()

        # Refresh run status
        self.db.refresh(run)
        if run.run_status == "failed":
            raise ValueError(run.error_message or f"Scan run #{run.run_id} failed")

        return self._latest_score(run.run_id)

    def _latest_score(self, run_id: int) -> Optional[float]:
        report = (
            self.db.query(DQReport)
            .filter(DQReport.run_id == run_id)
            .order_by(DQReport.recursion_depth.desc(), DQReport.report_id.desc())
            .first()
        )
        if report and report.overall_score is not None:
            return float(report.overall_score)
        return None

    def _check_failure_rate(
        self, session: DQWorkflowSession, failure_rate_threshold: float
    ) -> None:
        run_id = session.final_run_id
        if not run_id:
            return
        results = (
            self.db.query(DQRuleResult).filter(DQRuleResult.run_id == run_id).all()
        )
        total = len(results)
        if total == 0:
            return
        failed = sum(1 for r in results if r.status in ("failed", "error"))
        rate = (failed / total) * 100.0
        if rate >= failure_rate_threshold:
            msg = (
                f"Critical Alert\n\n"
                f"Data quality is severely degraded.\n"
                f"{failed} of {total} rules failed "
                f"(failure rate {rate:.1f}%).\n"
                f"This exceeds the configured threshold of {failure_rate_threshold}%.\n"
                f"Recommend fixing source data before further processing."
            )
            self._append_step(session, msg, status="alert", meta={"failure_rate": rate})
            self._add_alert(
                session,
                {
                    "type": "critical",
                    "title": "Critical Alert — High Failure Rate",
                    "message": msg,
                    "failure_rate": rate,
                    "failed": failed,
                    "total": total,
                },
            )

    def _finalize(self, session: DQWorkflowSession, score: Optional[float]) -> None:
        session.final_score = score
        self._append_step(
            session,
            f"Final Score: {score:.1f}" if score is not None else "Final Score: N/A",
            meta={"final_score": score, "final_run_id": session.final_run_id},
        )
        if session.final_run_id:
            self._append_step(
                session,
                f"Opening Results for run #{session.final_run_id}…",
                meta={
                    "navigate_to": (
                        f"/results/{session.final_run_id}?workflow={session.session_id}"
                    )
                },
            )
        self._set_status(session, "completed")
        self.audit.log(
            session.triggered_by,
            "workflow_completed",
            "workflow_session",
            session.session_id,
            {
                "final_score": score,
                "final_run_id": session.final_run_id,
                "scans_completed": session.scans_completed,
            },
        )

    def _find_prior_session(self, triggered_by: Optional[str]) -> Optional[DQWorkflowSession]:
        q = self.db.query(DQWorkflowSession).filter(
            DQWorkflowSession.status == "completed",
            DQWorkflowSession.final_run_id.isnot(None),
        )
        if triggered_by:
            q = q.filter(DQWorkflowSession.triggered_by == triggered_by)
        return q.order_by(DQWorkflowSession.session_id.desc()).first()
