# tests/test_agent.py
import tempfile
import os
import numpy as np
import pytest
from vaultagent.storage.schema import init_db
from vaultagent.storage.connection import ConnectionManager
from vaultagent.retriever.fts import FTSRetriever
from vaultagent.retriever.vector import VectorRetriever
from vaultagent.retriever.hybrid import HybridRetriever
from vaultagent.agent.core import KnowledgeAgent


class FakeEmbedder:
    def encode(self, texts: list[str]) -> np.ndarray:
        return np.array([[0.0] * 1024] * len(texts), dtype=np.float32)

    def encode_single(self, text: str) -> np.ndarray:
        return np.array([0.0] * 1024, dtype=np.float32)

    @property
    def dim(self) -> int:
        return 1024

    @property
    def model_name(self) -> str:
        return "fake"


class FakeLLM:
    async def generate(self, messages: list[dict]) -> str:
        return "这是一个测试回答。"

    def build_messages(self, query: str, results) -> list[dict]:
        return [{"role": "user", "content": query}]


@pytest.fixture
async def agent():
    db_path = tempfile.mktemp(suffix=".db")
    init_db(db_path)
    conn_mgr = ConnectionManager(db_path)
    await conn_mgr.write(lambda c: c.execute(
        "INSERT INTO notes (note_id, path, title) VALUES ('n1', '/a.md', 'A')"
    ))
    await conn_mgr.write(lambda c: c.execute(
        "INSERT INTO chunks (chunk_id, note_id, content) VALUES "
        "('c1', 'n1', 'Python is a programming language')"
    ))
    await conn_mgr.write(lambda c: c.execute(
        "INSERT INTO embeddings (chunk_id, vector) VALUES ('c1', ?)",
        [[0.0] * 1024]
    ))
    # Refresh FTS index after data insertion (DuckDB FTS index is static)
    await conn_mgr.write(lambda c: c.execute(
        "PRAGMA create_fts_index('chunks', 'chunk_id', 'content', overwrite=1)"
    ))
    retriever = HybridRetriever(FTSRetriever(), VectorRetriever())
    embedder = FakeEmbedder()
    llm = FakeLLM()
    queue = None
    agent = KnowledgeAgent(retriever, embedder, llm, conn_mgr, queue)
    yield agent
    await conn_mgr.close()
    if os.path.exists(db_path):
        os.unlink(db_path)
    if os.path.exists(db_path + ".wal"):
        os.unlink(db_path + ".wal")
    if os.path.exists(db_path + ".tmp"):
        os.unlink(db_path + ".tmp")


@pytest.mark.asyncio
async def test_ask_returns_response(agent):
    from vaultagent.models.types import QueryRequest
    resp = await agent.ask(QueryRequest(query="什么是Python？", top_k=3))
    assert resp.answer == "这是一个测试回答。"
    assert len(resp.sources) > 0
    assert resp.elapsed_ms > 0
