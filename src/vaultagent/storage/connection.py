import asyncio
from typing import Callable, TypeVar
import duckdb

T = TypeVar("T")


class ConnectionManager:
    """DuckDB connection manager with serialized writes and concurrent reads."""

    def __init__(self, db_path: str):
        self._db_path = db_path
        self._write_lock = asyncio.Lock()

    async def write(self, fn: Callable[[duckdb.DuckDBPyConnection], T]) -> T:
        async with self._write_lock:
            conn = duckdb.connect(self._db_path)
            try:
                return fn(conn)
            finally:
                conn.close()

    async def read(self, fn: Callable[[duckdb.DuckDBPyConnection], T]) -> T:
        conn = duckdb.connect(self._db_path, read_only=True)
        try:
            return fn(conn)
        finally:
            conn.close()

    async def close(self) -> None:
        pass  # No persistent connection to close
