import json
import tempfile
import os
import pytest
import numpy as np
from vaultagent.storage.schema import init_db
from vaultagent.storage.connection import ConnectionManager
from vaultagent.agent.core import KnowledgeAgent
from vaultagent.embedder.base import Embedder
from vaultagent.models.types import QueryRequest, SearchResult, Chunk


class MinimalEmbedder(Embedder):
    def encode(self, texts):
        return np.zeros((len(texts), 4))
    @property
    def dim(self):
        return 4
    @property
    def model_name(self):
        return "test"


class MinimalLLM:
    async def generate(self, messages):
        return "test answer"
    def build_messages_with_context(self, query, context):
        return [{"role": "system", "content": context}, {"role": "user", "content": query}]


class MinimalRetriever:
    async def retrieve(self, conn_mgr, embedder, query, top_k=5):
        return [
            SearchResult(
                chunk=Chunk(chunk_id="c1", note_id="n1", content="test", heading="## H", start_line=0, end_line=1),
                score=0.9, source="fts",
            ),
            SearchResult(
                chunk=Chunk(chunk_id="c2", note_id="n1", content="test2", heading="## H2", start_line=2, end_line=3),
                score=0.5, source="vector",
            ),
        ]


@pytest.mark.asyncio
async def test_retrieval_runs_table_exists():
    db_path = tempfile.mktemp(suffix=".db")
    init_db(db_path)
    mgr = ConnectionManager(db_path)
    try:
        def _check(conn):
            tables = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='retrieval_runs'"
            ).fetchall()
            return len(tables)
        count = await mgr.read(_check)
        assert count == 1
    finally:
        await mgr.close()
        if os.path.exists(db_path):
            os.unlink(db_path)


@pytest.mark.asyncio
async def test_insert_and_read_run():
    db_path = tempfile.mktemp(suffix=".db")
    init_db(db_path)
    mgr = ConnectionManager(db_path)
    try:
        sources = json.dumps([{"chunk_id": "c1", "note_id": "n1", "source": "fts", "score": 0.95}])
        await mgr.write(lambda c: c.execute(
            "INSERT INTO retrieval_runs (run_id, query, top_k, candidates, kept, sources, answer, elapsed_ms) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ["r1", "test query", 5, 10, 4, sources, "answer text", 123.4],
        ))
        def _read(conn):
            row = conn.execute(
                "SELECT query, candidates, kept, sources, answer, elapsed_ms FROM retrieval_runs WHERE run_id = ?",
                ["r1"],
            ).fetchone()
            return row
        row = await mgr.read(_read)
        assert row[0] == "test query"
        assert row[1] == 10
        assert row[2] == 4
        parsed = json.loads(row[3])
        assert len(parsed) == 1
        assert parsed[0]["source"] == "fts"
        assert row[4] == "answer text"
        assert row[5] == pytest.approx(123.4)
    finally:
        await mgr.close()
        if os.path.exists(db_path):
            os.unlink(db_path)


@pytest.mark.asyncio
async def test_ask_writes_retrieval_run():
    db_path = tempfile.mktemp(suffix=".db")
    init_db(db_path)
    mgr = ConnectionManager(db_path)
    try:
        agent = KnowledgeAgent(
            MinimalRetriever(), MinimalEmbedder(), MinimalLLM(), mgr, None
        )
        resp = await agent.ask(QueryRequest(query="test query", top_k=5))
        assert resp.answer == "test answer"
        assert len(resp.sources) == 2

        def _read(conn):
            return conn.execute(
                "SELECT query, candidates, answer FROM retrieval_runs"
            ).fetchone()
        row = await mgr.read(_read)
        assert row[0] == "test query"
        assert row[1] == 2
        assert row[2] == "test answer"
    finally:
        await mgr.close()
        if os.path.exists(db_path):
            os.unlink(db_path)
