import numpy as np
from vaultagent.storage.connection import ConnectionManager


class VectorRetriever:
    async def search(self, conn_mgr: ConnectionManager,
                     query_vec: np.ndarray, top_k: int = 10
                     ) -> list[tuple[str, float]]:
        vec_list = query_vec.astype(np.float32).tolist()

        def _search(conn):
            rows = conn.execute("""
                SELECT chunk_id,
                       (1 - array_cosine_distance(vector, ?::FLOAT[1024])) AS score
                FROM embeddings
                ORDER BY score DESC
                LIMIT ?
            """, [vec_list, top_k]).fetchall()
            return rows

        rows = await conn_mgr.read(_search)
        return [(r[0], max(0.0, min(1.0, r[1]))) for r in rows]
