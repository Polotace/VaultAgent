from typing import Callable
import time
import numpy as np
from vaultagent.config import Config
from vaultagent.embedder.base import Embedder
from vaultagent.embedder.bge_m3 import BgeM3Embedder
from vaultagent.embedder.openai import OpenAIEmbedder


class LazyEmbedder(Embedder):
    """Embeder proxy that defers model loading to first encode() call.

    Keeps idle memory low (~50MB) when no indexing or queries are active.
    BGE-M3 (~1GB) loads only when a chunk needs embedding and unloads
    after idle timeout to reclaim memory.
    """

    def __init__(self, factory: Callable[[], Embedder], idle_timeout: int = 300):
        self._factory = factory
        self._embedder: Embedder | None = None
        self._last_access = 0.0
        self._idle_timeout = idle_timeout

    def _ensure_loaded(self) -> Embedder:
        if self._embedder is None:
            from vaultagent.logging_config import get_logger
            logger = get_logger()
            logger.info("Loading embedding model (first use)...")
            self._embedder = self._factory()
        return self._embedder

    def encode(self, texts: list[str]) -> np.ndarray:
        self._last_access = time.monotonic()
        return self._ensure_loaded().encode(texts)

    def try_unload(self) -> bool:
        """Unload model if idle beyond timeout. Returns True if unloaded."""
        if self._embedder is not None and self._idle_timeout > 0:
            if time.monotonic() - self._last_access > self._idle_timeout:
                from vaultagent.logging_config import get_logger
                BgeM3Embedder.unload_instance()
                self._embedder = None
                import gc
                gc.collect()
                logger = get_logger()
                logger.info("Unloaded embedding model after %ds idle", self._idle_timeout)
                return True
        return False

    @property
    def dim(self) -> int:
        return self._ensure_loaded().dim

    @property
    def model_name(self) -> str:
        if self._embedder is not None:
            return self._embedder.model_name
        return "bge-m3"


def create_embedder(config: Config) -> Embedder:
    provider = config.embedding_provider

    if provider == "bge-m3":
        return BgeM3Embedder.get_instance()

    if provider == "openai":
        if not config.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required for OpenAI embedder")
        return OpenAIEmbedder(
            api_key=config.openai_api_key,
            base_url=config.openai_base_url,
        )

    if provider == "auto":
        try:
            return BgeM3Embedder.get_instance()
        except Exception:
            if config.openai_api_key:
                return OpenAIEmbedder(
                    api_key=config.openai_api_key,
                    base_url=config.openai_base_url,
                )
            raise RuntimeError(
                "Failed to load BGE-M3 and no OpenAI API key configured"
            )

    raise ValueError(f"Unknown embedding provider: {provider}")
