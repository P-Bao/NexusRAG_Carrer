"""
Reranker Service
================
Cross-encoder reranker for improving retrieval precision.

Default model: BAAI/bge-reranker-v2-m3 (multilingual, 100+ languages).
Configurable via NEXUSRAG_RERANKER_MODEL in settings.

KG_EMBEDDING_PROVIDER:
  - "sentence_transformers" (default): CrossEncoder local trên CPU
  - "lightweight": gọi https://lamhieu-lightweight-embeddings.hf.space/v1/rank

Usage:
    reranker = get_reranker_service()
    ranked = reranker.rerank("user question", ["chunk1", "chunk2", ...], top_k=5)
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional, Sequence

from app.core.config import settings

logger = logging.getLogger(__name__)


@dataclass
class RerankResult:
    """A single reranked item with its original index and relevance score."""
    index: int          # Original position in the input list
    score: float        # Cross-encoder relevance score (higher = more relevant)
    text: str           # The chunk text

# Local provider (sentence-transformers)
class RerankerService:
    """
    Cross-encoder reranker service.
    Scores (query, document) pairs jointly through a transformer,
    producing far more accurate relevance scores than bi-encoder cosine similarity.
    """

    def __init__(self, model_name: Optional[str] = None):
        self.model_name = model_name or settings.NEXUSRAG_RERANKER_MODEL
        self._model = None

    @property
    def model(self):
        """Lazy load the cross-encoder model."""
        if self._model is None:
            from sentence_transformers import CrossEncoder
            logger.info(f"Loading reranker model: {self.model_name}")
            self._model = CrossEncoder(self.model_name)
            logger.info(f"Reranker model loaded: {self.model_name}")
        return self._model

    def rerank(
        self,
        query: str,
        documents: Sequence[str],
        top_k: Optional[int] = None,
        min_score: Optional[float] = None,
    ) -> list[RerankResult]:
        """
        Rerank documents by relevance to the query.

        Args:
            query: The user's search query
            documents: List of document texts to rerank
            top_k: Maximum number of results to return (None = all)
            min_score: Minimum relevance score threshold (None = no filtering)

        Returns:
            List of RerankResult sorted by score (descending),
            filtered by top_k and min_score.
        """
        if not documents:
            return []

        # Build (query, document) pairs for the cross-encoder
        pairs = [(query, doc) for doc in documents]

        # Score all pairs in a single batch
        scores = self.model.predict(pairs, batch_size=32).tolist()

        # Build results with original indices
        results = [
            RerankResult(index=i, score=s, text=doc)
            for i, (s, doc) in enumerate(zip(scores, documents))
        ]

        # Sort by score descending (most relevant first)
        results.sort(key=lambda r: r.score, reverse=True)

        # Apply min_score filter
        if min_score is not None:
            results = [r for r in results if r.score >= min_score]

        # Apply top_k limit
        if top_k is not None:
            results = results[:top_k]

        return results
# Lightweight-embeddings API provider (/v1/rank endpoint)
# Map NEXUSRAG_RERANKER_MODEL → tên API
_LW_RERANKER_MAP = {
    "BAAI/bge-reranker-v2-m3": "bge-reranker-v2-m3",
    "bge-reranker-v2-m3": "bge-reranker-v2-m3",
}
 
_LW_BASE_URL = "https://lamhieu-lightweight-embeddings.hf.space/v1"
_LW_RERANK_BATCH = 32  # số documents tối đa mỗi request
 
 
class LightweightRerankerService:
    """
    Reranker via lightweight-embeddings /v1/rank API.
    Free, chạy trên HuggingFace Space GPU.
    Không cần load CrossEncoder local.
    """
 
    def __init__(self, model_name: Optional[str] = None):
        raw_model = model_name or settings.NEXUSRAG_RERANKER_MODEL
        self._api_model = _LW_RERANKER_MAP.get(raw_model, raw_model)
        self._base_url = _LW_BASE_URL
        logger.info(
            f"LightweightRerankerService init: model={raw_model!r} → api={self._api_model!r}"
        )
 
    def _call_rank_api(self, query: str, documents: list[str]) -> list[float]:
        """
        Gọi /v1/rank endpoint.
 
        Request:
            {"model": "...", "queries": "string", "candidates": ["string", ...]}
            Lưu ý: "queries" là string đơn, không phải list.
 
        Response:
            {
              "probabilities": [[score_doc0, score_doc1, ...]],  # 2D array, 1 row per query
              "cosine_similarities": [[score_doc0, score_doc1, ...]]
            }
            → dùng cosine_similarities[0] làm relevance score (index = vị trí trong candidates)
        """
        import time
        import httpx
 
        payload = {
            "model": self._api_model,
            "queries": query,           # string đơn, không phải list
            "candidates": documents,
        }
 
        for attempt in range(3):
            try:
                with httpx.Client(timeout=30) as client:
                    resp = client.post(
                        f"{self._base_url}/rank",
                        json=payload,
                    )
                    resp.raise_for_status()
                    data = resp.json()
 
                # cosine_similarities[0] = list scores theo thứ tự candidates
                cosine = data.get("cosine_similarities", [[]])
                row = cosine[0] if cosine else []
 
                if len(row) != len(documents):
                    # Fallback sang probabilities nếu cosine thiếu
                    prob = data.get("probabilities", [[]])
                    row = prob[0] if prob else []
 
                if len(row) != len(documents):
                    raise ValueError(
                        f"Score count mismatch: got {len(row)}, expected {len(documents)}"
                    )
 
                return [float(s) for s in row]
 
            except Exception as e:
                if attempt < 2:
                    wait = 2 ** attempt
                    logger.warning(
                        f"LightweightReranker API error (attempt {attempt+1}/3): {e}. "
                        f"Retry in {wait}s..."
                    )
                    time.sleep(wait)
                else:
                    logger.error(f"LightweightReranker API failed after 3 attempts: {e}")
                    raise
 
    def rerank(
        self,
        query: str,
        documents: Sequence[str],
        top_k: Optional[int] = None,
        min_score: Optional[float] = None,
    ) -> list[RerankResult]:
        """
        Rerank documents using lightweight-embeddings /v1/rank API.
        Tự động chia batch nếu documents > _LW_RERANK_BATCH.
        """
        if not documents:
            return []
 
        docs = list(documents)
        all_scores: list[float] = []
 
        # Chia batch nếu cần
        for i in range(0, len(docs), _LW_RERANK_BATCH):
            batch = docs[i : i + _LW_RERANK_BATCH]
            batch_scores = self._call_rank_api(query, batch)
            all_scores.extend(batch_scores)
 
        results = [
            RerankResult(index=i, score=s, text=doc)
            for i, (s, doc) in enumerate(zip(all_scores, docs))
        ]
 
        results.sort(key=lambda r: r.score, reverse=True)
 
        if min_score is not None:
            results = [r for r in results if r.score >= min_score]
 
        if top_k is not None:
            results = results[:top_k]
 
        return results
 
_default_service: Optional[RerankerService | LightweightRerankerService] = None


def get_reranker_service() -> RerankerService | LightweightRerankerService:
    """
    Get or create default reranker service.
    """
    global _default_service
    if _default_service is None:
        provider = getattr(settings, "KG_EMBEDDING_PROVIDER", "sentence_transformers").lower()
        if provider == "lightweight":
            logger.info("Using LightweightReranker API provider")
            _default_service = LightweightRerankerService()
        elif provider == "sentence_transformers":
            logger.info("Using local CrossEncoder reranker")
            _default_service = RerankerService()
        else:
            raise ValueError(
                f"Unsupported KG_EMBEDDING_PROVIDER for reranker: {provider!r}. "
                "Supported: sentence_transformers, lightweight"
            )
    return _default_service
