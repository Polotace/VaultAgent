import tempfile
import os
import numpy as np
import pytest
from vaultagent.storage.schema import init_db
from vaultagent.storage.connection import ConnectionManager
from vaultagent.retriever.vector import VectorRetriever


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
        "('c1', 'n1', 'Python programming'), "
        "('c2', 'n1', 'Cooking recipes')"
    ))
    vec1 = [0.0] * 1024
    vec1[0] = 1.0
    vec2 = [0.0] * 1024
    vec2[512] = 1.0
    await mgr.write(lambda c: c.execute(
        "INSERT INTO embeddings (chunk_id, vector) VALUES ('c1', ?), ('c2', ?)",
        [vec1, vec2]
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
async def test_vector_search(conn_mgr):
    retriever = VectorRetriever()
    query_vec = np.array([0.0] * 1024, dtype=np.float32)
    query_vec[0] = 1.0
    results = await retriever.search(conn_mgr, query_vec, top_k=5)
    assert len(results) > 0
    assert results[0][0] == "c1"
