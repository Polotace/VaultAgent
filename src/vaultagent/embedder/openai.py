import numpy as np
from openai import OpenAI
from vaultagent.embedder.base import Embedder


class OpenAIEmbedder(Embedder):
    def __init__(self, api_key: str, base_url: str = "",
                 model: str = "text-embedding-3-small"):
        self._client = OpenAI(api_key=api_key, base_url=base_url or None)
        self._model = model

    def encode(self, texts: list[str]) -> np.ndarray:
        batch_size = 100
        all_embeddings = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            resp = self._client.embeddings.create(model=self._model, input=batch)
            all_embeddings.extend([np.array(d.embedding) for d in resp.data])
        return np.array(all_embeddings)

    @property
    def dim(self) -> int:
        return 1536

    @property
    def model_name(self) -> str:
        return self._model
