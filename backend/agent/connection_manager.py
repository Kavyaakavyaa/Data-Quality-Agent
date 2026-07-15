import time
from contextlib import contextmanager
from typing import Any, Dict, Generator, List, Optional, Tuple

from urllib.parse import quote_plus

import pymysql
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from config import get_settings
from security import decrypt_password


class ConnectionManager:
    def __init__(self, host: str, port: int, database: str, username: str, password: str, ssl: bool = False):
        self.host = host
        self.port = port
        self.database = database
        self.username = username
        self.password = password
        self.ssl = ssl

    def _url(self) -> str:
        user = quote_plus(self.username)
        pwd = quote_plus(self.password)
        return f"mysql+pymysql://{user}:{pwd}@{self.host}:{self.port}/{self.database}"

    def get_engine(self) -> Engine:
        connect_args = {}
        if self.ssl:
            connect_args["ssl"] = {"ssl": True}
        return create_engine(
            self._url(),
            pool_pre_ping=True,
            connect_args=connect_args,
        )

    def test_connection(self) -> Tuple[bool, str, Optional[float]]:
        start = time.time()
        try:
            conn = pymysql.connect(
                host=self.host,
                port=self.port,
                user=self.username,
                password=self.password,
                database=self.database,
                connect_timeout=10,
                ssl={"ssl": True} if self.ssl else None,
            )
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
            conn.close()
            latency = (time.time() - start) * 1000
            return True, "Connection successful", latency
        except Exception as e:
            return False, str(e), None

    @contextmanager
    def connection(self) -> Generator:
        engine = self.get_engine()
        conn = engine.connect()
        try:
            yield conn
        finally:
            conn.close()
            engine.dispose()

    @classmethod
    def from_dq_connection(cls, dq_conn) -> "ConnectionManager":
        return cls(
            host=dq_conn.host,
            port=dq_conn.port,
            database=dq_conn.database_name,
            username=dq_conn.username,
            password=decrypt_password(dq_conn.encrypted_password),
            ssl=dq_conn.ssl_enabled,
        )


def execute_query(
    manager: ConnectionManager,
    sql: str,
    params: Optional[Dict[str, Any]] = None,
    timeout_seconds: Optional[int] = None,
) -> List[Dict[str, Any]]:
    settings = get_settings()
    timeout = timeout_seconds or settings.query_timeout_seconds
    with manager.connection() as conn:
        conn.execute(text(f"SET SESSION MAX_EXECUTION_TIME={timeout * 1000}"))
        result = conn.execute(text(sql), params or {})
        rows = result.fetchmany(settings.sample_size)
        return [dict(row._mapping) for row in rows]
