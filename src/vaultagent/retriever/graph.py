from vaultagent.storage.connection import ConnectionManager


class GraphRetriever:
    def __init__(self, depth: int = 3):
        self._depth = depth

    async def search(
        self, conn_mgr: ConnectionManager, seed_note_ids: list[str]
    ) -> list[tuple[str, float]]:
        if not seed_note_ids:
            return []

        visited: dict[str, float] = {}
        frontier = list(seed_note_ids)

        def _query_links(conn, from_ids):
            placeholders = ",".join(["?"] * len(from_ids))
            return conn.execute(
                f"SELECT to_note FROM links "
                f"WHERE from_note IN ({placeholders})",
                from_ids,
            ).fetchall()

        def _query_chunks(conn, note_ids):
            placeholders = ",".join(["?"] * len(note_ids))
            return conn.execute(
                f"SELECT chunk_id FROM chunks "
                f"WHERE note_id IN ({placeholders})",
                note_ids,
            ).fetchall()

        for d in range(self._depth + 1):
            if not frontier:
                break
            weight = 1.0 / (2 ** d)
            for nid in frontier:
                if nid not in visited or weight > visited[nid]:
                    visited[nid] = weight
            if d < self._depth:
                rows = await conn_mgr.read(lambda c: _query_links(c, frontier))
                frontier = [r[0] for r in rows if r[0] not in visited]

        result: list[tuple[str, float]] = []
        for note_id, weight in visited.items():
            if note_id not in seed_note_ids:  # Skip seeds, they already have FTS/Vector scores
                chunks = await conn_mgr.read(
                    lambda c: _query_chunks(c, [note_id])
                )
                for (chunk_id,) in chunks:
                    result.append((chunk_id, weight))

        return result
