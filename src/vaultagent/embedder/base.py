from abc import ABC, abstractmethod
import numpy as np


class Embedder(ABC):
    @abstractmethod
    def encode(self, texts: list[str]) -> np.ndarray:
        """Encode texts to embeddings. Returns (n, dim) array."""
        ...

    def encode_single(self, text: str) -> np.ndarray:
        return self.encode([text])[0]

    @property
    @abstractmethod
    def dim(self) -> int:
        ...

    @property
    @abstractmethod
    def model_name(self) -> str:
        ...
