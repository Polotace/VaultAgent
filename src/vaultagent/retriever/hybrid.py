import asyncio
from typing import cast
from vaultagent.storage.connection import ConnectionManager
from vaultagent.embedder.base import Embedder
from vaultagent.retriever.fts import FTSRetriever
from vaultagent.retriever.vector import VectorRetriever
from vaultagent.retriever.graph import GraphRetriever
from vaultagent.models.types import SearchResult, Chunk, SourceKind


def _merge_source(a: str, b: str) -> SourceKind:
    """Merge two SourceKind values into a combined SourceKind."""
    if a == b:
        return cast(SourceKind, a)
    parts: set[str] = set()
    for s in (a, b):
        if s == "both":
            parts.update(["fts", "vector"])
        elif s == "all":
            parts.update(["fts", "vector", "graph"])
        else:
            parts.add(s)
    if len(parts) >= 3:
        return cast(SourceKind, "all")
    if parts == {"fts", "vector"}:
        return cast(SourceKind, "both")
    if len(parts) == 1:
        return cast(SourceKind, parts.pop())
    return cast(SourceKind, "both")


class HybridRetriever:
    def __init__(self, fts: FTSRetriever, vector: VectorRetriever,
                 graph: GraphRetriever | None = None,
                 fts_weight: float = 0.35, vec_weight: float = 0.40,
                 graph_weight: float = 0.25):
        self._fts = fts
        self._vector = vector
        self._graph = graph
        self._fts_w = fts_weight
        self._vec_w = vec_weight
        self._graph_w = graph_weight

    async def retrieve(self, conn_mgr: ConnectionManager,
                       embedder: Embedder, query: str,
                       top_k: int = 5) -> list[SearchResult]:
        query_vec = embedder.encode_single(query)

        fts_results, vec_results = await asyncio.gather(
            self._fts.search(conn_mgr, query, top_k=top_k * 2),
            self._vector.search(conn_mgr, query_vec, top_k=top_k * 2),
        )

        scores: dict[str, tuple[float, SourceKind]] = {}
        for chunk_id, score in fts_results:
            scores[chunk_id] = (score * self._fts_w, "fts")
        for chunk_id, score in vec_results:
            w_score = score * self._vec_w
            if chunk_id in scores:
                existing_score, _ = scores[chunk_id]
                scores[chunk_id] = (max(existing_score, w_score), "both")
            else:
                scores[chunk_id] = (w_score, "vector")

        # Graph pass: seed from note_ids of existing FTS+Vector results
        if self._graph is not None:
            def _get_note_ids(conn, cids):
                placeholders = ",".join(["?"] * len(cids))
                return conn.execute(
                    f"SELECT DISTINCT note_id FROM chunks WHERE chunk_id IN ({placeholders})",
                    cids,
                ).fetchall()
            note_ids = [r[0] for r in await conn_mgr.read(
                lambda c: _get_note_ids(c, list(scores.keys())))
            ]
            if note_ids:
                graph_results = await self._graph.search(conn_mgr, note_ids)
                for chunk_id, g_score in graph_results:
                    w_score = g_score * self._graph_w
                    if chunk_id in scores:
                        existing_score, existing_source = scores[chunk_id]
                        new_source = _merge_source(existing_source, "graph")
                        scores[chunk_id] = (existing_score + w_score, new_source)
                    else:
                        scores[chunk_id] = (w_score, "graph")

        sorted_scores = sorted(scores.items(), key=lambda x: x[1][0], reverse=True)
        top = sorted_scores[:top_k]

        chunk_ids = [t[0] for t in top]
        chunks = await self._fetch_chunks(conn_mgr, chunk_ids)

        results = []
        for chunk_id, (score, source) in top:
            if chunk_id in chunks:
                results.append(SearchResult(
                    chunk=chunks[chunk_id], score=round(score, 4), source=source,
                ))
        return results

    async def _fetch_chunks(self, conn_mgr, chunk_ids: list[str]):
        if not chunk_ids:
            return {}

        def _fetch(conn):
            placeholders = ",".join(["?"] * len(chunk_ids))
            rows = conn.execute(
                f"SELECT chunk_id, note_id, content, heading, start_line, end_line "
                f"FROM chunks WHERE chunk_id IN ({placeholders})",
                chunk_ids
            ).fetchall()
            return rows

        rows = await conn_mgr.read(_fetch)
        return {
            r[0]: Chunk(
                chunk_id=r[0], note_id=r[1], content=r[2],
                heading=r[3], start_line=r[4], end_line=r[5],
            )
            for r in rows
        }
