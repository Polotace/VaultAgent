import tempfile
import os
import duckdb
from vaultagent.storage.schema import init_db


def test_init_db_creates_tables():
    db_path = tempfile.mktemp(suffix=".db")
    try:
        init_db(db_path)
        conn = duckdb.connect(db_path)
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()
        table_names = [t[0] for t in tables]
        assert "notes" in table_names
        assert "chunks" in table_names
        assert "embeddings" in table_names
        conn.close()
    finally:
        if os.path.exists(db_path):
            os.unlink(db_path)
        if os.path.exists(db_path + ".wal"):
            os.unlink(db_path + ".wal")


def test_init_db_idempotent():
    db_path = tempfile.mktemp(suffix=".db")
    try:
        init_db(db_path)
        init_db(db_path)  # second call should not raise
    finally:
        if os.path.exists(db_path):
            os.unlink(db_path)
        if os.path.exists(db_path + ".wal"):
            os.unlink(db_path + ".wal")
