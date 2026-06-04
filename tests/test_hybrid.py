import tempfile
import os
import numpy as np
import pytest
from vaultagent.storage.schema import init_db
from vaultagent.storage.connection import ConnectionManager
from vaultagent.retriever.fts import FTSRetriever
from vaultagent.retriever.vector import VectorRetriever
from vaultagent.retriever.hybrid import HybridRetriever


class FakeEmbedder:
    def encode(self, texts: list[str]) -> np.ndarray:
        return np.array([[0.0] * 1024], dtype=np.float32)
    def encode_single(self, text: str) -> np.ndarray:
        return np.array([0.0] * 1024, dtype=np.float32)
    @property
    def dim(self) -> int:
        return 1024
    @property
    def model_name(self) -> str:
        return "fake"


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
        "('c1', 'n1', 'Python is great'), "
        "('c2', 'n1', 'Cooking recipes')"
    ))
    await mgr.write(lambda c: c.execute(
        "INSERT INTO embeddings (chunk_id, vector) VALUES "
        "('c1', ?), ('c2', ?)",
        [[0.0] * 1024, [0.0] * 1024]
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
async def test_hybrid_returns_results(conn_mgr):
    hybrid = HybridRetriever(FTSRetriever(), VectorRetriever())
    embedder = FakeEmbedder()
    results = await hybrid.retrieve(conn_mgr, embedder, "Python", top_k=3)
    assert len(results) > 0
    assert results[0].score >= 0.0
    assert results[0].source in ("fts", "vector", "both", "graph", "all")
