from vaultagent.storage.connection import ConnectionManager


class FTSRetriever:
    async def search(self, conn_mgr: ConnectionManager,
                     query: str, top_k: int = 10) -> list[tuple[str, float]]:
        def _search(conn):
            try:
                result = conn.execute("""
                    SELECT chunk_id, score
                    FROM (
                        SELECT chunk_id, fts_main_chunks.match_bm25(chunk_id, ?) AS score
                        FROM chunks
                    )
                    WHERE score IS NOT NULL
                    ORDER BY score DESC
                    LIMIT ?
                """, [query, top_k]).fetchall()
                return result
            except Exception:
                return []

        rows = await conn_mgr.read(_search)
        if not rows:
            return []
        scores = [r[1] for r in rows]
        min_s, max_s = min(scores), max(scores)
        if max_s == min_s:
            return [(r[0], 1.0) for r in rows]
        return [(r[0], (r[1] - min_s) / (max_s - min_s)) for r in rows]
