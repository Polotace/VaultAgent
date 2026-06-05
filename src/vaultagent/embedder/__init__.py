from typing import Callable
import numpy as np
from vaultagent.config import Config
from vaultagent.embedder.base import Embedder
from vaultagent.embedder.bge_m3 import BgeM3Embedder
from vaultagent.embedder.openai import OpenAIEmbedder


class LazyEmbedder(Embedder):
    """Embeder proxy that defers model loading to first encode() call.

    Keeps idle memory low (~50MB) when no indexing or queries are active.
    BGE-M3 (~1GB) loads only when a chunk needs embedding.
    """

    def __init__(self, factory: Callable[[], Embedder]):
        self._factory = factory
        self._embedder: Embedder | None = None

    def _ensure_loaded(self) -> Embedder:
        if self._embedder is None:
            from vaultagent.logging_config import get_logger
            logger = get_logger()
            logger.info("Loading embedding model (first use)...")
            self._embedder = self._factory()
        return self._embedder

    def encode(self, texts: list[str]) -> np.ndarray:
        return self._ensure_loaded().encode(texts)

    @property
    def dim(self) -> int:
        return self._ensure_loaded().dim

    @property
    def model_name(self) -> str:
        if self._embedder is not None:
            return self._embedder.model_name
        # Return provider name without loading the model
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
