import re
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from agent.connection_manager import ConnectionManager
from config import get_settings
from models import DQColumn, DQConnection, DQTable


class DataProfiler:
    def __init__(self, db: Session, connection: DQConnection):
        self.db = db
        self.connection = connection
        self.manager = ConnectionManager.from_dq_connection(connection)
        self.settings = get_settings()

    def profile_table(self, table_id: int) -> Dict[str, Any]:
        table = self.db.query(DQTable).filter(DQTable.table_id == table_id).first()
        if not table:
            raise ValueError(f"Table {table_id} not found")

        columns = self.db.query(DQColumn).filter(DQColumn.table_id == table_id).all()
        profile: Dict[str, Any] = {"table": f"{table.schema_name}.{table.table_name}", "columns": {}}

        with self.manager.connection() as conn:
            for col in columns:
                profile["columns"][col.column_name] = self._profile_column(
                    conn, table.schema_name, table.table_name, col
                )

        return profile

    def _profile_column(self, conn, schema: str, table: str, col: DQColumn) -> Dict[str, Any]:
        fq = f"`{schema}`.`{table}`"
        col_name = f"`{col.column_name}`"
        dtype = (col.data_type or "").lower()
        stats: Dict[str, Any] = {"data_type": col.data_type}

        try:
            base = conn.execute(text(f"""
                SELECT
                    COUNT(*) AS total_count,
                    SUM(CASE WHEN {col_name} IS NULL THEN 1 ELSE 0 END) AS null_count,
                    COUNT(DISTINCT {col_name}) AS distinct_count
                FROM {fq}
            """)).fetchone()

            total = int(base.total_count or 0)
            null_count = int(base.null_count or 0)
            distinct_count = int(base.distinct_count or 0)

            stats["total_count"] = total
            stats["null_count"] = null_count
            stats["null_percentage"] = round(null_count / total * 100, 4) if total else 0
            stats["distinct_count"] = distinct_count
            stats["distinct_percentage"] = round(distinct_count / total * 100, 4) if total else 0
            stats["duplicate_count"] = total - distinct_count - null_count

            if any(t in dtype for t in ("int", "decimal", "float", "double", "numeric")):
                num = conn.execute(text(f"""
                    SELECT MIN({col_name}) AS min_val, MAX({col_name}) AS max_val,
                           AVG({col_name}) AS avg_val, STDDEV({col_name}) AS stddev_val
                    FROM {fq} WHERE {col_name} IS NOT NULL
                """)).fetchone()
                stats["min"] = float(num.min_val) if num.min_val is not None else None
                stats["max"] = float(num.max_val) if num.max_val is not None else None
                stats["avg"] = float(num.avg_val) if num.avg_val is not None else None
                stats["stddev"] = float(num.stddev_val) if num.stddev_val is not None else None

                if stats.get("avg") and stats.get("stddev"):
                    outlier = conn.execute(text(f"""
                        SELECT COUNT(*) AS cnt FROM {fq}
                        WHERE {col_name} IS NOT NULL
                        AND ABS({col_name} - :avg) > 3 * :stddev
                    """), {"avg": stats["avg"], "stddev": stats["stddev"] or 0}).fetchone()
                    stats["outlier_count"] = int(outlier.cnt or 0)

            elif any(t in dtype for t in ("char", "varchar", "text")):
                str_stats = conn.execute(text(f"""
                    SELECT MIN(CHAR_LENGTH({col_name})) AS min_len,
                           MAX(CHAR_LENGTH({col_name})) AS max_len
                    FROM {fq} WHERE {col_name} IS NOT NULL
                """)).fetchone()
                stats["min_length"] = int(str_stats.min_len) if str_stats.min_len is not None else None
                stats["max_length"] = int(str_stats.max_len) if str_stats.max_len is not None else None

                top = conn.execute(text(f"""
                    SELECT {col_name} AS val, COUNT(*) AS cnt
                    FROM {fq} WHERE {col_name} IS NOT NULL
                    GROUP BY {col_name} ORDER BY cnt DESC LIMIT 5
                """)).fetchall()
                stats["most_frequent"] = [{"value": str(r.val), "count": int(r.cnt)} for r in top]

                bottom = conn.execute(text(f"""
                    SELECT {col_name} AS val, COUNT(*) AS cnt
                    FROM {fq} WHERE {col_name} IS NOT NULL
                    GROUP BY {col_name} ORDER BY cnt ASC LIMIT 5
                """)).fetchall()
                stats["least_frequent"] = [{"value": str(r.val), "count": int(r.cnt)} for r in bottom]

            elif any(t in dtype for t in ("date", "time", "timestamp")):
                date_stats = conn.execute(text(f"""
                    SELECT MIN({col_name}) AS min_date, MAX({col_name}) AS max_date
                    FROM {fq} WHERE {col_name} IS NOT NULL
                """)).fetchone()
                stats["min_date"] = str(date_stats.min_date) if date_stats.min_date else None
                stats["max_date"] = str(date_stats.max_date) if date_stats.max_date else None

        except Exception as e:
            stats["error"] = str(e)

        return stats

    def profile_tables(self, table_names: Optional[List[str]] = None) -> Dict[str, Any]:
        query = self.db.query(DQTable).filter(DQTable.connection_id == self.connection.connection_id)
        if table_names:
            query = query.filter(DQTable.table_name.in_(table_names))
        tables = query.all()
        profiles = {}
        for t in tables:
            profiles[f"{t.schema_name}.{t.table_name}"] = self.profile_table(t.table_id)
        return profiles
