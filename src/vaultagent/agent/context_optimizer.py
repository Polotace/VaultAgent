import numpy as np
from vaultagent.embedder.base import Embedder
from vaultagent.models.types import SearchResult


class ContextOptimizer:
    def __init__(self, max_tokens: int = 4096, dedup_threshold: float = 0.85,
                 answer_reserve: int = 1024):
        self._max_tokens = max_tokens
        self._dedup_threshold = dedup_threshold
        self._answer_reserve = answer_reserve

    async def optimize(
        self, results: list[SearchResult], embedder: Embedder, llm=None
    ) -> str:
        results = self._dedup(results, embedder)
        results = self._truncate(results)
        results = self._rerank(results)
        return self._build_context(results)

    def _dedup(self, results: list[SearchResult],
               embedder: Embedder) -> list[SearchResult]:
        if len(results) <= 1:
            return results
        contents = [r.chunk.content for r in results]
        vecs = embedder.encode(contents)
        keep = [True] * len(results)
        for i in range(len(results)):
            if not keep[i]:
                continue
            for j in range(i + 1, len(results)):
                if not keep[j]:
                    continue
                sim = float(np.dot(vecs[i], vecs[j])
                      / (np.linalg.norm(vecs[i]) * np.linalg.norm(vecs[j]) + 1e-8))
                if sim > self._dedup_threshold:
                    keep[j] = False
        return [r for r, k in zip(results, keep) if k]

    def _truncate(self, results: list[SearchResult]) -> list[SearchResult]:
        budget = self._max_tokens - self._answer_reserve
        kept: list[SearchResult] = []
        tokens_used = 0
        for r in sorted(results, key=lambda r: r.score, reverse=True):
            chunk_tokens = len(r.chunk.content) // 3
            if tokens_used + chunk_tokens > budget and kept:
                break
            kept.append(r)
            tokens_used += chunk_tokens
        return kept

    def _rerank(self, results: list[SearchResult]) -> list[SearchResult]:
        return sorted(results, key=lambda r: (-r.score, r.chunk.heading or ""))

    def _build_context(self, results: list[SearchResult]) -> str:
        parts = []
        for i, sr in enumerate(results, 1):
            parts.append(
                f'<chunk id="{i}" source="{sr.chunk.note_id}" '
                f'score="{sr.score:.4f}">\n{sr.chunk.content}\n</chunk>'
            )
        return "\n".join(parts)
