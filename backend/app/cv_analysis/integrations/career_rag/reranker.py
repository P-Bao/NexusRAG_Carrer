from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence


@dataclass
class RerankResult:
    index: int
    score: float
    text: str


class RerankerService:
    def __init__(self, model_name: Optional[str] = None):
        self.model_name = model_name or "BAAI/bge-reranker-v2-m3"
        self._model = None

    @property
    def model(self):
        if self._model is None:
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(self.model_name)
        return self._model

    def rerank(
        self,
        query: str,
        documents: Sequence[str],
        top_k: Optional[int] = None,
        min_score: Optional[float] = None,
    ) -> list[RerankResult]:
        if not documents:
            return []

        pairs = [(query, doc) for doc in documents]
        scores = self.model.predict(pairs, batch_size=32).tolist()

        results = [RerankResult(index=i, score=s, text=doc) for i, (s, doc) in enumerate(zip(scores, documents))]
        results.sort(key=lambda r: r.score, reverse=True)

        if min_score is not None:
            results = [r for r in results if r.score >= min_score]
        if top_k is not None:
            results = results[:top_k]
        return results
