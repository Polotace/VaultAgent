from vaultagent.config import Config
from vaultagent.embedder.base import Embedder
from vaultagent.embedder.bge_m3 import BgeM3Embedder
from vaultagent.embedder.openai import OpenAIEmbedder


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
