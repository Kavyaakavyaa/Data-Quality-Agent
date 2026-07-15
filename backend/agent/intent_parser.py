"""Intent parsing for the AI workflow agent.

Uses Ollama when available; falls back to deterministic heuristic parsing
so the agent still works without an LLM.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy.orm import Session

from config import get_settings
from models import DQConnection, DQTable
from security import sanitize_for_llm, sanitize_json_for_llm

INTENT_PROMPT = """You convert natural language data-quality requests into JSON.
Return ONLY valid JSON. No markdown. No preamble.

Available connections:
{connections_json}

Available tables (may be incomplete if not yet discovered):
{tables_json}

User prompt: {prompt}

User-provided overrides (prefer these when non-null):
score_threshold={score_threshold}
max_scans={max_scans}
failure_rate_threshold={failure_rate_threshold}

Return this shape:
{{
  "connection_name": "exact or best match connection name or null",
  "database_name": "database name hint or null",
  "tables": ["table1", "table2"],
  "scan_mode": "basic|standard|advanced|recursive",
  "rule_type": "critical|standard|all",
  "severity_threshold": "critical|high|medium|low|null",
  "recursive": true,
  "score_threshold": 70,
  "max_scans": 3,
  "failure_rate_threshold": 70,
  "follow_up": false,
  "deeper_analysis": false,
  "confidence": 0.0
}}

Rules:
- tables: empty list means all tables for that connection
- rule_type critical means severity_threshold=critical
- recursive true if user asks to repeat until score/threshold or deeper analysis
- follow_up true if user asks to run another scan on an existing session
- deeper_analysis true for "deeper analysis" / "more thorough"
"""


class IntentParser:
    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()

    def parse(
        self,
        prompt: str,
        score_threshold: Optional[float] = None,
        max_scans: Optional[int] = None,
        failure_rate_threshold: Optional[float] = None,
    ) -> Dict[str, Any]:
        connections = (
            self.db.query(DQConnection)
            .filter(DQConnection.is_active == True)
            .all()
        )
        tables = self.db.query(DQTable).all()

        connections_json = [
            {
                "connection_id": c.connection_id,
                "connection_name": c.connection_name,
                "database_name": c.database_name,
            }
            for c in connections
        ]
        tables_json = [
            {
                "connection_id": t.connection_id,
                "schema_name": t.schema_name,
                "table_name": t.table_name,
            }
            for t in tables
        ]

        llm_intent = self._parse_with_llm(
            prompt,
            connections_json,
            tables_json,
            score_threshold,
            max_scans,
            failure_rate_threshold,
        )
        heuristic = self._parse_heuristic(
            prompt,
            connections,
            tables,
            score_threshold,
            max_scans,
            failure_rate_threshold,
        )

        intent = self._merge(heuristic, llm_intent)
        intent = self._resolve_connection(intent, connections)
        intent = self._resolve_tables(intent, tables)
        intent = self._apply_rule_type(intent)

        # Explicit UI overrides win
        if score_threshold is not None:
            intent["score_threshold"] = float(score_threshold)
        if max_scans is not None:
            intent["max_scans"] = int(max_scans)
        if failure_rate_threshold is not None:
            intent["failure_rate_threshold"] = float(failure_rate_threshold)

        return intent

    def _parse_with_llm(
        self,
        prompt: str,
        connections_json: List[Dict],
        tables_json: List[Dict],
        score_threshold: Optional[float],
        max_scans: Optional[int],
        failure_rate_threshold: Optional[float],
    ) -> Optional[Dict[str, Any]]:
        filled = INTENT_PROMPT.format(
            connections_json=sanitize_json_for_llm(connections_json),
            tables_json=sanitize_json_for_llm(tables_json),
            prompt=sanitize_for_llm(prompt),
            score_threshold=score_threshold,
            max_scans=max_scans,
            failure_rate_threshold=failure_rate_threshold,
        )
        try:
            with httpx.Client(timeout=45.0) as client:
                response = client.post(
                    f"{self.settings.ollama_url.rstrip('/')}/api/generate",
                    json={
                        "model": self.settings.default_llm_model,
                        "prompt": filled,
                        "stream": False,
                        "format": "json",
                    },
                )
                response.raise_for_status()
                raw = response.json().get("response", "{}")
                return self._safe_json(raw)
        except Exception:
            return None

    def _parse_heuristic(
        self,
        prompt: str,
        connections: List[DQConnection],
        tables: List[DQTable],
        score_threshold: Optional[float],
        max_scans: Optional[int],
        failure_rate_threshold: Optional[float],
    ) -> Dict[str, Any]:
        lower = prompt.lower()
        settings = self.settings

        intent: Dict[str, Any] = {
            "connection_name": None,
            "database_name": None,
            "connection_id": None,
            "tables": [],
            "scan_mode": "standard",
            "rule_type": "all",
            "severity_threshold": None,
            "recursive": False,
            "score_threshold": float(
                score_threshold
                if score_threshold is not None
                else settings.workflow_score_threshold
            ),
            "max_scans": int(
                max_scans if max_scans is not None else settings.workflow_max_scans
            ),
            "failure_rate_threshold": float(
                failure_rate_threshold
                if failure_rate_threshold is not None
                else settings.workflow_failure_rate_threshold
            ),
            "follow_up": False,
            "deeper_analysis": False,
            "confidence": 0.55,
            "parse_source": "heuristic",
        }

        # Follow-up / deeper
        if re.search(r"\b(run another|another scan|scan again|retry)\b", lower):
            intent["follow_up"] = True
        if re.search(r"\b(deeper|more thorough|recursive|follow[- ]?up)\b", lower):
            intent["deeper_analysis"] = True
            intent["recursive"] = True
            intent["scan_mode"] = "recursive"

        # Scan mode
        if "basic" in lower or "quick check" in lower:
            intent["scan_mode"] = "basic"
        elif "advanced" in lower:
            intent["scan_mode"] = "advanced"
        elif "recursive" in lower or "ai-assisted" in lower:
            intent["scan_mode"] = "recursive"
            intent["recursive"] = True
        elif "standard" in lower or "recommended" in lower:
            intent["scan_mode"] = "standard"

        # Severity / rule type
        if re.search(r"\bcritical\b", lower):
            intent["rule_type"] = "critical"
            intent["severity_threshold"] = "critical"
        elif re.search(r"\bhigh\b", lower) and "priority" in lower:
            intent["rule_type"] = "standard"
            intent["severity_threshold"] = "high"
        elif re.search(r"\ball (quality )?rules\b|\ball checks\b", lower):
            intent["rule_type"] = "all"
            intent["severity_threshold"] = None

        # Threshold from text e.g. "below 70", "reaches 80", "threshold 75"
        thr = re.search(
            r"(?:below|under|less than|score\s*(?:of|is|=|:)?|threshold(?:\s*(?:of|=|:))?|reaches|until)\s*(\d{1,3})",
            lower,
        )
        if thr:
            intent["score_threshold"] = float(thr.group(1))
            intent["recursive"] = True

        max_m = re.search(r"(?:max(?:imum)?|up to)\s*(\d+)\s*(?:scan|round|recursion)", lower)
        if max_m:
            intent["max_scans"] = int(max_m.group(1))

        if "until" in lower and ("score" in lower or "threshold" in lower):
            intent["recursive"] = True

        # Explicit: "using the HR database connection"
        using = re.search(
            r"using\s+(?:the\s+)?(.+?)(?:\s+database)?\s+connection",
            lower,
        )
        if using:
            hint = using.group(1).strip()
            for c in connections:
                name = c.connection_name.lower()
                dbn = c.database_name.lower()
                if hint in name or hint in dbn or name in hint or dbn in hint:
                    intent["connection_id"] = c.connection_id
                    intent["connection_name"] = c.connection_name
                    intent["database_name"] = c.database_name
                    break

        # Match connection by name or database name
        best_conn = None
        best_score = 0
        for c in connections:
            name = c.connection_name.lower()
            dbn = c.database_name.lower()
            score = 0
            if name and name in lower:
                score += 3
            if dbn and dbn in lower:
                score += 2
            # token overlap
            for token in re.split(r"[\s_\-]+", name):
                if len(token) > 2 and token in lower:
                    score += 1
            for token in re.split(r"[\s_\-]+", dbn):
                if len(token) > 2 and token in lower:
                    score += 1
            if score > best_score:
                best_score = score
                best_conn = c
        if best_conn:
            intent["connection_id"] = best_conn.connection_id
            intent["connection_name"] = best_conn.connection_name
            intent["database_name"] = best_conn.database_name

        # Match tables
        matched_tables = []
        for t in tables:
            if best_conn and t.connection_id != best_conn.connection_id:
                continue
            tname = t.table_name.lower()
            if tname in lower or tname.replace("_", " ") in lower:
                matched_tables.append(t.table_name)
            # plural/singular soft match: employees / employee
            if tname.endswith("s") and tname[:-1] in lower:
                matched_tables.append(t.table_name)
        intent["tables"] = list(dict.fromkeys(matched_tables))

        # Explicit table patterns: "Employees table", "`employees`"
        for m in re.finditer(r"(?:table[s]?\s+)?[`'\"]?([a-zA-Z_][\w]*)[`'\"]?\s+table", lower):
            candidate = m.group(1)
            for t in tables:
                if t.table_name.lower() == candidate or t.table_name.lower() == candidate + "s":
                    if not best_conn or t.connection_id == best_conn.connection_id:
                        intent["tables"].append(t.table_name)

        intent["tables"] = list(dict.fromkeys(intent["tables"]))
        return intent

    def _merge(self, heuristic: Dict[str, Any], llm: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        if not llm:
            return heuristic
        merged = dict(heuristic)
        merged["parse_source"] = "llm+heuristic"
        for key in (
            "connection_name",
            "database_name",
            "scan_mode",
            "rule_type",
            "severity_threshold",
            "recursive",
            "follow_up",
            "deeper_analysis",
        ):
            if llm.get(key) not in (None, "", []):
                merged[key] = llm[key]
        if isinstance(llm.get("tables"), list) and llm["tables"]:
            merged["tables"] = llm["tables"]
        for key in ("score_threshold", "max_scans", "failure_rate_threshold", "confidence"):
            if llm.get(key) is not None:
                try:
                    merged[key] = float(llm[key]) if key != "max_scans" else int(llm[key])
                except (TypeError, ValueError):
                    pass
        return merged

    def _resolve_connection(
        self, intent: Dict[str, Any], connections: List[DQConnection]
    ) -> Dict[str, Any]:
        if intent.get("connection_id"):
            return intent
        name = (intent.get("connection_name") or "").lower()
        dbn = (intent.get("database_name") or "").lower()
        for c in connections:
            if name and c.connection_name.lower() == name:
                intent["connection_id"] = c.connection_id
                intent["connection_name"] = c.connection_name
                intent["database_name"] = c.database_name
                return intent
        for c in connections:
            if dbn and c.database_name.lower() == dbn:
                intent["connection_id"] = c.connection_id
                intent["connection_name"] = c.connection_name
                intent["database_name"] = c.database_name
                return intent
        for c in connections:
            if name and (name in c.connection_name.lower() or c.connection_name.lower() in name):
                intent["connection_id"] = c.connection_id
                intent["connection_name"] = c.connection_name
                intent["database_name"] = c.database_name
                return intent
        if len(connections) == 1:
            c = connections[0]
            intent["connection_id"] = c.connection_id
            intent["connection_name"] = c.connection_name
            intent["database_name"] = c.database_name
        return intent

    def _resolve_tables(self, intent: Dict[str, Any], tables: List[DQTable]) -> Dict[str, Any]:
        conn_id = intent.get("connection_id")
        resolved = []
        for name in intent.get("tables") or []:
            for t in tables:
                if conn_id and t.connection_id != conn_id:
                    continue
                if t.table_name.lower() == str(name).lower():
                    resolved.append(t.table_name)
                    break
        intent["tables"] = list(dict.fromkeys(resolved))
        return intent

    def _apply_rule_type(self, intent: Dict[str, Any]) -> Dict[str, Any]:
        rt = (intent.get("rule_type") or "all").lower()
        if rt == "critical":
            intent["severity_threshold"] = "critical"
        elif rt == "standard":
            intent["severity_threshold"] = intent.get("severity_threshold") or "medium"
        return intent

    def _safe_json(self, raw: str) -> Optional[Dict[str, Any]]:
        cleaned = raw.strip()
        cleaned = re.sub(r"^```json\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        try:
            data = json.loads(cleaned)
            return data if isinstance(data, dict) else None
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", cleaned, re.DOTALL)
            if not match:
                return None
            try:
                data = json.loads(match.group())
                return data if isinstance(data, dict) else None
            except json.JSONDecodeError:
                return None
