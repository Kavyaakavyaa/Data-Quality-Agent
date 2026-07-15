from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from models import DQAuditLog


class AuditLogger:
    def __init__(self, db: Session):
        self.db = db

    def log(
        self,
        user_id: Optional[str],
        event_type: str,
        entity_type: str,
        entity_id: Optional[int] = None,
        event_details: Optional[Dict[str, Any]] = None,
    ):
        entry = DQAuditLog(
            user_id=user_id,
            event_type=event_type,
            entity_type=entity_type,
            entity_id=entity_id,
            event_details=event_details,
        )
        self.db.add(entry)
        self.db.commit()
        return entry
