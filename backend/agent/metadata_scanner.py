from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from agent.connection_manager import ConnectionManager
from models import DQColumn, DQConnection, DQTable


class MetadataScanner:
    def __init__(self, db: Session, connection: DQConnection):
        self.db = db
        self.connection = connection
        self.manager = ConnectionManager.from_dq_connection(connection)

    def scan(self, schema_filter: Optional[List[str]] = None) -> Dict[str, Any]:
        tables_count = 0
        columns_count = 0

        with self.manager.connection() as conn:
            columns_sql = """
                SELECT
                    c.TABLE_SCHEMA AS schema_name,
                    c.TABLE_NAME AS table_name,
                    c.COLUMN_NAME AS column_name,
                    c.DATA_TYPE AS data_type,
                    c.IS_NULLABLE AS is_nullable,
                    c.COLUMN_KEY AS column_key,
                    c.COLUMN_DEFAULT AS column_default,
                    c.CHARACTER_MAXIMUM_LENGTH AS max_length
                FROM information_schema.COLUMNS c
                JOIN information_schema.TABLES t
                    ON c.TABLE_SCHEMA = t.TABLE_SCHEMA AND c.TABLE_NAME = t.TABLE_NAME
                WHERE c.TABLE_SCHEMA NOT IN ('information_schema', 'mysql', 'performance_schema', 'sys')
            """
            if schema_filter:
                placeholders = ", ".join([f":s{i}" for i in range(len(schema_filter))])
                columns_sql += f" AND c.TABLE_SCHEMA IN ({placeholders})"
                params = {f"s{i}": s for i, s in enumerate(schema_filter)}
            else:
                params = {}

            col_rows = conn.execute(text(columns_sql), params).fetchall()

            size_sql = """
                SELECT
                    TABLE_SCHEMA AS schema_name,
                    TABLE_NAME AS table_name,
                    TABLE_ROWS AS row_count,
                    ROUND((DATA_LENGTH + INDEX_LENGTH) / 1024 / 1024, 2) AS table_size_mb
                FROM information_schema.TABLES
                WHERE TABLE_SCHEMA NOT IN ('information_schema', 'mysql', 'performance_schema', 'sys')
            """
            size_rows = conn.execute(text(size_sql)).fetchall()
            size_map = {(r.schema_name, r.table_name): r for r in size_rows}

            fk_rows = conn.execute(text("""
                SELECT
                    kcu.TABLE_SCHEMA, kcu.TABLE_NAME, kcu.COLUMN_NAME,
                    kcu.REFERENCED_TABLE_SCHEMA, kcu.REFERENCED_TABLE_NAME, kcu.REFERENCED_COLUMN_NAME
                FROM information_schema.KEY_COLUMN_USAGE kcu
                WHERE kcu.REFERENCED_TABLE_NAME IS NOT NULL
            """)).fetchall()

            pk_rows = conn.execute(text("""
                SELECT TABLE_SCHEMA, TABLE_NAME, COLUMN_NAME
                FROM information_schema.KEY_COLUMN_USAGE
                WHERE CONSTRAINT_NAME = 'PRIMARY'
            """)).fetchall()

        existing_tables = {
            (t.schema_name, t.table_name): t
            for t in self.db.query(DQTable).filter(DQTable.connection_id == self.connection.connection_id).all()
        }

        table_groups: Dict[tuple, list] = {}
        for row in col_rows:
            key = (row.schema_name, row.table_name)
            table_groups.setdefault(key, []).append(row)

        foreign_keys = [
            {
                "schema": r.TABLE_SCHEMA,
                "table": r.TABLE_NAME,
                "column": r.COLUMN_NAME,
                "ref_schema": r.REFERENCED_TABLE_SCHEMA,
                "ref_table": r.REFERENCED_TABLE_NAME,
                "ref_column": r.REFERENCED_COLUMN_NAME,
            }
            for r in fk_rows
        ]
        primary_keys = [
            {"schema": r.TABLE_SCHEMA, "table": r.TABLE_NAME, "column": r.COLUMN_NAME}
            for r in pk_rows
        ]

        for (schema_name, table_name), cols in table_groups.items():
            size_info = size_map.get((schema_name, table_name))
            dq_table = existing_tables.get((schema_name, table_name))
            if not dq_table:
                dq_table = DQTable(
                    connection_id=self.connection.connection_id,
                    schema_name=schema_name,
                    table_name=table_name,
                    row_count=size_info.row_count if size_info else None,
                    table_size_mb=float(size_info.table_size_mb) if size_info and size_info.table_size_mb else None,
                )
                self.db.add(dq_table)
                self.db.flush()
                tables_count += 1
            else:
                if size_info:
                    dq_table.row_count = size_info.row_count
                    dq_table.table_size_mb = float(size_info.table_size_mb) if size_info.table_size_mb else None

            existing_cols = {
                c.column_name: c
                for c in self.db.query(DQColumn).filter(DQColumn.table_id == dq_table.table_id).all()
            }
            for col in cols:
                if col.column_name in existing_cols:
                    continue
                dq_col = DQColumn(
                    table_id=dq_table.table_id,
                    column_name=col.column_name,
                    data_type=col.data_type,
                    is_nullable=col.is_nullable == "YES",
                    column_key=col.column_key or None,
                    column_default=str(col.column_default) if col.column_default is not None else None,
                    max_length=col.max_length,
                )
                self.db.add(dq_col)
                columns_count += 1

        self.db.commit()

        return {
            "tables_discovered": tables_count,
            "columns_discovered": columns_count,
            "foreign_keys": foreign_keys,
            "primary_keys": primary_keys,
        }

    def get_metadata_dict(self) -> Dict[str, Any]:
        tables = (
            self.db.query(DQTable)
            .filter(DQTable.connection_id == self.connection.connection_id)
            .all()
        )
        result = {"tables": []}
        for t in tables:
            cols = self.db.query(DQColumn).filter(DQColumn.table_id == t.table_id).all()
            result["tables"].append({
                "schema": t.schema_name,
                "table": t.table_name,
                "row_count": t.row_count,
                "columns": [
                    {
                        "name": c.column_name,
                        "type": c.data_type,
                        "nullable": c.is_nullable,
                        "key": c.column_key,
                    }
                    for c in cols
                ],
            })
        return result
