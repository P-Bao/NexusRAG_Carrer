from __future__ import annotations

import numpy as np


class LocalCPUEmbeddingService:
    def __init__(self, model: str = "BAAI/bge-m3"):
        self._model_name = model
        self._model = None
        self._dimension = 1024

    @property
    def model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self._model_name)
            dim = self._model.get_embedding_dimension()
            self._dimension = int(dim) if dim else self._dimension
        return self._model

    def embed_text(self, text: str) -> list[float]:
        vec = self.model.encode([text], normalize_embeddings=True, convert_to_numpy=True)[0]
        return vec.astype(np.float32).tolist()

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        arr = self.model.encode(texts, normalize_embeddings=True, convert_to_numpy=True, batch_size=16)
        return arr.astype(np.float32).tolist()

    def embed_query(self, query: str) -> list[float]:
        return self.embed_text(query)

    @property
    def dimension(self) -> int:
        _ = self.model
        return self._dimension
