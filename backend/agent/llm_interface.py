import json
import re
from typing import Any, Dict, List, Optional

import httpx

from config import get_settings
from security import sanitize_for_llm, sanitize_json_for_llm

PROMPT_TEMPLATE = """You are a data quality analyst.
Analyze the report and propose additional data quality checks.
Rules:

Only generate read-only SELECT SQL (MySQL syntax)
Do NOT generate INSERT, UPDATE, DELETE, DROP, ALTER, TRUNCATE, CREATE
Return ONLY valid JSON, no markdown, no preamble
Avoid duplicate rules already executed
Each rule must include: rule_name, dimension, severity, table_name, column_name, sql_check, threshold_type, threshold_value, explanation, confidence
If no useful follow-up checks exist, return {{"recommended_rules": []}}

Database metadata: {metadata_json}
Column profiles: {profile_json}
Current report: {report_json}
Existing rules: {existing_rules_json}
Return JSON:
{{
"recommended_rules": [
{{
"rule_name": "",
"dimension": "",
"severity": "",
"table_name": "",
"column_name": "",
"sql_check": "",
"threshold_type": "",
"threshold_value": 0,
"explanation": "",
"confidence": 0.0
}}
]
}}"""


class LLMInterface:
    def __init__(self, model: Optional[str] = None):
        self.settings = get_settings()
        self.model = model or self.settings.default_llm_model
        self.base_url = self.settings.ollama_url.rstrip("/")

    async def generate_recommendations(
        self,
        metadata: Dict[str, Any],
        profile: Dict[str, Any],
        report: Dict[str, Any],
        existing_rules: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        prompt = PROMPT_TEMPLATE.format(
            metadata_json=sanitize_json_for_llm(metadata),
            profile_json=sanitize_json_for_llm(profile),
            report_json=sanitize_json_for_llm(report),
            existing_rules_json=sanitize_json_for_llm(existing_rules),
        )

        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                response = await client.post(
                    f"{self.base_url}/api/generate",
                    json={
                        "model": self.model,
                        "prompt": sanitize_for_llm(prompt),
                        "stream": False,
                        "format": "json",
                    },
                )
                response.raise_for_status()
                data = response.json()
                raw = data.get("response", "{}")
                return self._parse_recommendations(raw)
        except Exception:
            return []

    def generate_recommendations_sync(
        self,
        metadata: Dict[str, Any],
        profile: Dict[str, Any],
        report: Dict[str, Any],
        existing_rules: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        import asyncio
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        return loop.run_until_complete(
            self.generate_recommendations(metadata, profile, report, existing_rules)
        )

    def _parse_recommendations(self, raw: str) -> List[Dict[str, Any]]:
        cleaned = raw.strip()
        cleaned = re.sub(r"^```json\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)

        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", cleaned, re.DOTALL)
            if not match:
                return []
            try:
                data = json.loads(match.group())
            except json.JSONDecodeError:
                return []

        rules = data.get("recommended_rules", [])
        if not isinstance(rules, list):
            return []

        validated = []
        for rule in rules:
            if not isinstance(rule, dict):
                continue
            if not all(k in rule for k in ("rule_name", "sql_check", "confidence")):
                continue
            validated.append({
                "rule_name": str(rule.get("rule_name", ""))[:500],
                "dimension": str(rule.get("dimension", "validity"))[:100],
                "severity": rule.get("severity", "medium") if rule.get("severity") in ("low", "medium", "high", "critical") else "medium",
                "table_name": rule.get("table_name"),
                "column_name": rule.get("column_name"),
                "sql_check": str(rule.get("sql_check", "")),
                "threshold_type": rule.get("threshold_type", "count"),
                "threshold_value": float(rule.get("threshold_value", 0)),
                "explanation": str(rule.get("explanation", ""))[:2000],
                "confidence": min(1.0, max(0.0, float(rule.get("confidence", 0)))),
            })
        return validated

    async def generate_summary(self, report: Dict[str, Any]) -> str:
        prompt = f"""Summarize this data quality report in 2-3 paragraphs for a business audience.
Return plain text only, no markdown.
Report: {sanitize_json_for_llm(report)}"""

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    f"{self.base_url}/api/generate",
                    json={"model": self.model, "prompt": prompt, "stream": False},
                )
                response.raise_for_status()
                return response.json().get("response", "Quality assessment completed.")
        except Exception:
            score = report.get("overall_score", "N/A")
            band = report.get("score_band", "Unknown")
            return f"Data quality assessment completed with an overall score of {score} ({band}). Review failed rules for remediation."

    def generate_summary_sync(self, report: Dict[str, Any]) -> str:
        import asyncio
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        return loop.run_until_complete(self.generate_summary(report))
