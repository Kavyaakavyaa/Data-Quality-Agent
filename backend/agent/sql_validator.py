import re
from typing import Any, Dict, List, Optional, Set, Tuple

import sqlparse
from sqlparse.sql import Identifier, IdentifierList
from sqlparse.tokens import Keyword, DML

from config import get_settings

FORBIDDEN_KEYWORDS = {
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "TRUNCATE", "CREATE",
    "REPLACE", "MERGE", "CALL", "EXEC", "EXECUTE", "GRANT", "REVOKE",
    "LOAD", "OUTFILE", "INFILE",
}

ALLOWED_START_KEYWORDS = {"SELECT", "WITH", "SHOW", "DESCRIBE", "DESC", "EXPLAIN"}


class SQLValidator:
    def __init__(
        self,
        known_tables: Optional[Set[str]] = None,
        known_columns: Optional[Dict[str, Set[str]]] = None,
    ):
        self.known_tables = known_tables or set()
        self.known_columns = known_columns or {}
        self.settings = get_settings()

    def validate(self, sql: str) -> Tuple[bool, str]:
        if not sql or not sql.strip():
            return False, "SQL is empty"

        stripped = sql.strip().rstrip(";")
        if ";" in stripped:
            return False, "Multi-statement SQL is not allowed"

        upper = stripped.upper()
        for kw in FORBIDDEN_KEYWORDS:
            if re.search(rf"\b{kw}\b", upper):
                return False, f"Forbidden keyword: {kw}"

        parsed = sqlparse.parse(stripped)
        if not parsed:
            return False, "Unable to parse SQL"

        if len(parsed) > 1:
            return False, "Multi-statement SQL is not allowed"

        stmt = parsed[0]
        first_token = self._get_first_keyword(stmt)
        if first_token not in ALLOWED_START_KEYWORDS:
            return False, f"Only read-only queries allowed. Got: {first_token or 'unknown'}"

        if self.known_tables:
            refs = self._extract_table_refs(stmt)
            for ref in refs:
                normalized = ref.lower()
                if self.known_tables and normalized not in {t.lower() for t in self.known_tables}:
                    if "." in ref:
                        _, table = ref.rsplit(".", 1)
                        if table.lower() not in {t.split(".")[-1].lower() for t in self.known_tables}:
                            return False, f"Unknown table reference: {ref}"

        return True, "Valid"

    def _get_first_keyword(self, stmt) -> Optional[str]:
        for token in stmt.tokens:
            if token.ttype is DML:
                return token.value.upper()
            if token.ttype is Keyword and token.value.upper() in ALLOWED_START_KEYWORDS:
                return token.value.upper()
        return None

    def _extract_table_refs(self, stmt) -> Set[str]:
        refs: Set[str] = set()
        from_seen = False
        for token in stmt.tokens:
            if from_seen:
                if isinstance(token, IdentifierList):
                    for ident in token.get_identifiers():
                        refs.add(self._identifier_name(ident))
                elif isinstance(token, Identifier):
                    refs.add(self._identifier_name(token))
                elif token.ttype is Keyword and token.value.upper() in ("WHERE", "JOIN", "GROUP", "ORDER", "LIMIT", "HAVING"):
                    from_seen = False
            if token.ttype is Keyword and token.value.upper() == "FROM":
                from_seen = True
            if token.ttype is Keyword and token.value.upper() in ("JOIN", "INNER JOIN", "LEFT JOIN", "RIGHT JOIN"):
                from_seen = True
        return refs

    def _identifier_name(self, ident) -> str:
        name = ident.get_real_name() or str(ident)
        parent = ident.get_parent_name()
        if parent:
            return f"{parent}.{name}"
        return name

    @classmethod
    def from_metadata(cls, metadata: Dict[str, Any]) -> "SQLValidator":
        tables: Set[str] = set()
        columns: Dict[str, Set[str]] = {}
        for t in metadata.get("tables", []):
            key = f"{t['schema']}.{t['table']}"
            tables.add(key)
            tables.add(t["table"])
            columns[key] = {c["name"] for c in t.get("columns", [])}
        return cls(known_tables=tables, known_columns=columns)
