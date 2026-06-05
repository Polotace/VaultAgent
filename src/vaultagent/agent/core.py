# src/vaultagent/agent/core.py
import asyncio
import json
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

        # Optimize context before building messages
        from vaultagent.agent.context_optimizer import ContextOptimizer
        optimizer = ContextOptimizer(
            max_tokens=4096,
            dedup_threshold=0.85,
            answer_reserve=1024,
        )
        context = await optimizer.optimize(results, self._embedder)

        messages = self._llm.build_messages_with_context(request.query, context)
        answer = await self._llm.generate(messages)

        elapsed = (time.perf_counter() - t0) * 1000

        # Write retrieval run — best effort, must not break response
        try:
            candidates = len(results)
            kept = context.count("<chunk")
            sources_json = json.dumps([
                {"chunk_id": s.chunk.chunk_id, "note_id": s.chunk.note_id,
                 "source": s.source, "score": s.score}
                for s in results
            ])
            run_id = uuid.uuid4().hex
            await self._conn_mgr.write(lambda c: c.execute(
                "INSERT INTO retrieval_runs (run_id, query, top_k, candidates, kept, sources, answer, elapsed_ms) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [run_id, request.query, request.top_k, candidates, kept, sources_json, answer, round(elapsed, 2)],
            ))
        except Exception:
            pass

        return QueryResponse(answer=answer, sources=results, elapsed_ms=round(elapsed, 2))

    async def generate_suggestions(self, response) -> str:
        """Generate maintenance suggestions based on the Q&A context."""
        if not response.sources:
            return ""
        messages = self._llm.build_writer_messages(response)
        return await self._llm.generate(messages)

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
        from vaultagent.chunker.parser import parse_markdown, extract_links

        UUID_NS = uuid.UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8")

        if event["action"] in ("created", "modified"):
            if not os.path.exists(event["path"]):
                return
            with open(event["path"], "r", encoding="utf-8") as f:
                text = f.read()
            title = os.path.splitext(os.path.basename(event["path"]))[0]
            vault_id, tags, chunks = parse_markdown(text, event["path"])

            # Inject vault_id into frontmatter if missing
            if "vault_id:" not in text:
                self._inject_vault_id(event["path"], text, vault_id)

            note_id = vault_id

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

            # Index links
            links = extract_links(text)
            if links:
                await self._conn_mgr.write(lambda c: c.executemany(
                    "INSERT INTO links (from_note, to_note, link_type) VALUES (?, ?, ?)",
                    [(note_id, self._resolve_link_target(ln, lt), lt)
                     for ln, lt in links]
                ))

            # Rebuild FTS index after data changes (DuckDB FTS index is static)
            await self._conn_mgr.write(lambda c: c.execute("LOAD fts"))
            await self._conn_mgr.write(lambda c: c.execute(
                "PRAGMA create_fts_index('chunks', 'chunk_id', 'content', overwrite=1)"
            ))

        elif event["action"] == "deleted":
            row = await self._conn_mgr.read(lambda c: c.execute(
                "SELECT note_id FROM notes WHERE path = ?",
                [event["path"]]
            ).fetchone())
            note_id = row[0] if row else None  # type: ignore[assignment]
            if not note_id:
                note_id = str(uuid.uuid5(UUID_NS, event["path"]))

            await self._conn_mgr.write(lambda c: c.execute(
                "DELETE FROM links WHERE from_note = ?", [note_id]
            ))
            await self._conn_mgr.write(lambda c: c.execute(
                "DELETE FROM links WHERE to_note = ?", [note_id]
            ))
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

    def _inject_vault_id(self, filepath: str, original_text: str, vault_id: str):
        """Inject vault_id into markdown frontmatter."""
        if original_text.startswith("---"):
            new_text = original_text[:4] + f"vault_id: {vault_id}\n" + original_text[4:]
        else:
            new_text = f"---\nvault_id: {vault_id}\n---\n\n{original_text}"
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(new_text)

    def _resolve_link_target(self, link_target: str, link_type: str) -> str:
        """Resolve link target to a string identifier.
        Wiki links: return the note title as-is (resolution via notes.title at query time).
        MD links: extract filename without .md extension."""
        if link_type == "md":
            return os.path.splitext(os.path.basename(link_target))[0]
        return link_target
