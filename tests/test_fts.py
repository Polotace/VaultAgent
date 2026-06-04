import tempfile
import os
import pytest
from vaultagent.storage.schema import init_db
from vaultagent.storage.connection import ConnectionManager
from vaultagent.retriever.fts import FTSRetriever


@pytest.fixture
async def conn_mgr():
    db_path = tempfile.mktemp(suffix=".db")
    init_db(db_path)
    mgr = ConnectionManager(db_path)
    await mgr.write(lambda c: c.execute(
        "INSERT INTO notes (note_id, path, title) VALUES ('n1', '/a.md', 'A')"
    ))
    await mgr.write(lambda c: c.execute(
        "INSERT INTO chunks (chunk_id, note_id, content) VALUES "
        "('c1', 'n1', 'Python is a great programming language'), "
        "('c2', 'n1', 'DuckDB is a fast database')"
    ))
    # Refresh FTS index after data insertion (DuckDB FTS index is static)
    await mgr.write(lambda c: c.execute(
        "PRAGMA create_fts_index('chunks', 'chunk_id', 'content', overwrite=1)"
    ))
    yield mgr
    await mgr.close()
    if os.path.exists(db_path):
        os.unlink(db_path)
    if os.path.exists(db_path + ".wal"):
        os.unlink(db_path + ".wal")
    if os.path.exists(db_path + ".tmp"):
        os.unlink(db_path + ".tmp")


@pytest.mark.asyncio
async def test_fts_search(conn_mgr):
    retriever = FTSRetriever()
    results = await retriever.search(conn_mgr, "Python programming", top_k=5)
    assert len(results) > 0
    chunk_ids = [r[0] for r in results]
    assert "c1" in chunk_ids
