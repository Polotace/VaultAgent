import numpy as np
from sentence_transformers import SentenceTransformer
from vaultagent.embedder.base import Embedder


class BgeM3Embedder(Embedder):
    _instance: "BgeM3Embedder | None" = None

    def __init__(self, model_name: str = "BAAI/bge-m3"):
        self._model = SentenceTransformer(model_name)

    @classmethod
    def get_instance(cls) -> "BgeM3Embedder":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def unload_instance(cls) -> None:
        """Release singleton to free ~1GB memory. Next get_instance() reloads."""
        if cls._instance is not None:
            del cls._instance._model
            cls._instance = None

    def encode(self, texts: list[str]) -> np.ndarray:
        return self._model.encode(
            texts, normalize_embeddings=True, show_progress_bar=False
        )

    @property
    def dim(self) -> int:
        return 1024

    @property
    def model_name(self) -> str:
        return "bge-m3"
