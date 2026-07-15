from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Union


def json_safe(value: Any) -> Any:
    """Convert DB values to JSON-serializable types."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, dict):
        return {k: json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    return value


def json_safe_row(row: Dict[str, Any]) -> Dict[str, Any]:
    return {k: json_safe(v) for k, v in row.items()}
