# src/vaultagent/agent/core.py
import asyncio
import os
import time
import uuid
from vaultagent.storage.connection import ConnectionManager
from vaultagent.embedder.base import Embedder
from vaultagent.retriever.hybrid import HybridRetriever
from vaultagent.agent.llm import LLMProvider
from vaultagent.models.types import QueryRequest, QueryResponse


class KnowledgeAgent:
    def __init__(self, retriever: HybridRetriever, embedder: Embedder,
                 llm: LLMProvider, conn_mgr: ConnectionManager,
                 index_queue: asyncio.Queue | None = None):
        self._retriever = retriever
        self._embedder = embedder
        self._llm = llm
        self._conn_mgr = conn_mgr
        self._index_queue = index_queue

    async def ask(self, request: QueryRequest) -> QueryResponse:
        t0 = time.perf_counter()

        if self._index_queue is not None:
            await self._drain_queue()

        results = await self._retriever.retrieve(
            self._conn_mgr, self._embedder, request.query, top_k=request.top_k
        )

        messages = self._llm.build_messages(request.query, results)
        answer = await self._llm.generate(messages)

        elapsed = (time.perf_counter() - t0) * 1000
        return QueryResponse(answer=answer, sources=results, elapsed_ms=round(elapsed, 2))

    async def _drain_queue(self):
        events = []
        while not self._index_queue.empty():
            try:
                events.append(self._index_queue.get_nowait())
            except asyncio.QueueEmpty:
                break
        if events:
            # Deduplicate by path: keep the latest event for each path
            seen = {}
            for e in events:
                seen[e["path"]] = e
            for e in seen.values():
                await self._handle_index_event(e)

    async def _handle_index_event(self, event: dict):
        from vaultagent.chunker.parser import parse_markdown

        UUID_NS = uuid.UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8")
        note_id = str(uuid.uuid5(UUID_NS, event["path"]))

        if event["action"] in ("created", "modified"):
            if not os.path.exists(event["path"]):
                return
            with open(event["path"], "r", encoding="utf-8") as f:
                text = f.read()
            title = os.path.splitext(os.path.basename(event["path"]))[0]
            tags, chunks = parse_markdown(text, note_id)

            # Delete old embeddings first (need chunks table still intact)
            await self._conn_mgr.write(lambda c: c.execute(
                "DELETE FROM embeddings WHERE chunk_id IN ("
                "  SELECT chunk_id FROM chunks WHERE note_id = ?"
                ")", [note_id]
            ))
            await self._conn_mgr.write(lambda c: c.execute(
                "DELETE FROM chunks WHERE note_id = ?", [note_id]
            ))

            await self._conn_mgr.write(lambda c: c.execute("""
                INSERT OR REPLACE INTO notes (note_id, path, title, tags, updated_at)
                VALUES (?, ?, ?, ?, now())
            """, [note_id, event["path"], title, tags]))

            if chunks:
                for ch in chunks:
                    await self._conn_mgr.write(lambda c: c.execute(
                        "INSERT INTO chunks VALUES (?, ?, ?, ?, ?, ?)",
                        [ch.chunk_id, ch.note_id, ch.content,
                         ch.heading, ch.start_line, ch.end_line]
                    ))
                vectors = self._embedder.encode([c.content for c in chunks])
                for i, ch in enumerate(chunks):
                    vec_list = vectors[i].astype(float).tolist()
                    await self._conn_mgr.write(lambda c: c.execute(
                        "INSERT OR REPLACE INTO embeddings VALUES (?, ?, ?)",
                        [ch.chunk_id, vec_list, self._embedder.model_name]
                    ))

            # Rebuild FTS index after data changes (DuckDB FTS index is static)
            await self._conn_mgr.write(lambda c: c.execute("LOAD fts"))
            await self._conn_mgr.write(lambda c: c.execute(
                "PRAGMA create_fts_index('chunks', 'chunk_id', 'content', overwrite=1)"
            ))

        elif event["action"] == "deleted":
            await self._conn_mgr.write(lambda c: c.execute(
                "DELETE FROM embeddings WHERE chunk_id IN ("
                "  SELECT chunk_id FROM chunks WHERE note_id = ?"
                ")", [note_id]
            ))
            await self._conn_mgr.write(lambda c: c.execute(
                "DELETE FROM chunks WHERE note_id = ?", [note_id]
            ))
            await self._conn_mgr.write(lambda c: c.execute(
                "DELETE FROM notes WHERE note_id = ?", [note_id]
            ))
