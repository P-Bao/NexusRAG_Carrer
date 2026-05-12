"""
Embedding Service
=================
Generates vector embeddings using sentence-transformers.

Default model: BAAI/bge-m3 (1024-dim, multilingual, 100+ languages).
Configurable via NEXUSRAG_EMBEDDING_MODEL in settings.

KG_EMBEDDING_PROVIDER:
  - "sentence_transformers" (default): sentence-transformers chạy trên CPU
  - "lightweight": gọi https://lamhieu-lightweight-embeddings.hf.space/v1
"""
from __future__ import annotations

import logging
from typing import Sequence, Optional

from app.core.config import settings

logger = logging.getLogger(__name__)


class EmbeddingService:
    """
    Service for generating text embeddings.
    Uses sentence-transformers for local embedding generation.
    """

    # Dimension lookup for common models (used before model is loaded)
    _KNOWN_DIMS = {
        "BAAI/bge-m3": 1024,
        "all-MiniLM-L6-v2": 384,
        "all-mpnet-base-v2": 768,
        "paraphrase-multilingual-MiniLM-L12-v2": 384,
        "intfloat/multilingual-e5-large-instruct": 1024,
    }

    def __init__(self, model_name: Optional[str] = None):
        self.model_name = model_name or settings.NEXUSRAG_EMBEDDING_MODEL
        self._model = None

    @property
    def model(self):
        """Lazy load the model."""
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            logger.info(f"Loading embedding model: {self.model_name}")
            self._model = SentenceTransformer(self.model_name)
            logger.info(
                f"Embedding model loaded: {self.model_name} "
                f"(dim={self._model.get_sentence_embedding_dimension()})"
            )
        return self._model

    @property
    def dimension(self) -> int:
        """Return the embedding dimension size."""
        if self._model is not None:
            return self._model.get_sentence_embedding_dimension()
        return self._KNOWN_DIMS.get(self.model_name, 1024)

    def embed_text(self, text: str) -> list[float]:
        """Generate embedding for a single text."""
        if not text.strip():
            raise ValueError("Cannot embed empty text")
        embedding = self.model.encode(
            text,
            convert_to_numpy=True,
            normalize_embeddings=True,
        )
        return embedding.tolist()

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """Generate embeddings for multiple texts in batch."""
        if not texts:
            return []
        valid_texts = [t for t in texts if t.strip()]
        if not valid_texts:
            raise ValueError("All texts are empty")
        embeddings = self.model.encode(
            valid_texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
            batch_size=32,
        )
        return embeddings.tolist()

    def embed_query(self, query: str) -> list[float]:
        """Generate embedding for a search query."""
        return self.embed_text(query)

# Lightweight-embeddings API provider (remote, free, unlimited)
# ---------------------------------------------------------------------------
 
# Model name mapping: NexusRAG config → lightweight-embeddings API name
_LW_MODEL_MAP = {
    "BAAI/bge-m3": "bge-m3",
    "bge-m3": "bge-m3",
    "snowflake-arctic-embed-l-v2.0": "snowflake-arctic-embed-l-v2.0",
    "gte-multilingual-base": "gte-multilingual-base",
    "paraphrase-multilingual-MiniLM-L12-v2": "paraphrase-multilingual-MiniLM-L12-v2",
    "paraphrase-multilingual-mpnet-base-v2": "paraphrase-multilingual-mpnet-base-v2",
    "multilingual-e5-small": "multilingual-e5-small",
    "multilingual-e5-base": "multilingual-e5-base",
    "multilingual-e5-large": "multilingual-e5-large",
}
 
_LW_KNOWN_DIMS = {
    "bge-m3": 1024,
    "snowflake-arctic-embed-l-v2.0": 1024,
    "gte-multilingual-base": 768,
    "paraphrase-multilingual-MiniLM-L12-v2": 384,
    "paraphrase-multilingual-mpnet-base-v2": 768,
    "multilingual-e5-small": 384,
    "multilingual-e5-base": 768,
    "multilingual-e5-large": 1024,
}
 
# Giới hạn batch size của API (tránh request quá lớn)
_LW_BATCH_SIZE = 64
_LW_BASE_URL = "https://lamhieu-lightweight-embeddings.hf.space/v1"
 
 
class LightweightEmbeddingService:
    """
    Embedding service via lightweight-embeddings API.
    Free, unlimited, chạy trên Hugging Face Space với GPU.
    Không cần load model local — phù hợp cho CPU-only và index số lượng lớn.
 
    Docs: https://lamhieu-lightweight-embeddings.hf.space/docs
    """
 
    def __init__(self, model_name: Optional[str] = None):
        raw_model = model_name or settings.NEXUSRAG_EMBEDDING_MODEL
        # Map sang tên API
        self._api_model = _LW_MODEL_MAP.get(raw_model, raw_model)
        logger.info(
            f"LightweightEmbeddingService init: model={raw_model!r} → api={self._api_model!r}"
        )
 
    @property
    def dimension(self) -> int:
        return _LW_KNOWN_DIMS.get(self._api_model, 1024)
 
    def _call_api(self, texts: list[str]) -> list[list[float]]:
        """
        Gọi /v1/embeddings và trả về list embeddings theo thứ tự input.
 
        Request:  {"model": "bge-m3", "input": ["text1", "text2", ...]}
        Response: {"object": ..., "data": [...], "model": ..., "usage": ...}
                  data[i] có thể là {"embedding": [...], ...} hoặc {"additionalProp": ...}
                  → lấy giá trị đầu tiên là list nếu không có key "embedding"
        """
        import time
        import httpx
 
        payload = {
            "model": self._api_model,
            "input": texts,
        }
 
        for attempt in range(3):
            try:
                with httpx.Client(timeout=60) as client:
                    resp = client.post(
                        f"{_LW_BASE_URL}/embeddings",
                        json=payload,
                    )
                    resp.raise_for_status()
                    data = resp.json()
 
                items = data.get("data", [])
                embeddings: list[list[float]] = []
                for item in items:
                    if "embedding" in item:
                        embeddings.append(item["embedding"])
                    else:
                        # Format không chuẩn — lấy value đầu tiên là list
                        vec = next(
                            (v for v in item.values() if isinstance(v, list)),
                            None,
                        )
                        if vec is None:
                            raise ValueError(f"Cannot parse embedding from item: {item}")
                        embeddings.append(vec)
                return embeddings
 
            except Exception as e:
                if attempt < 2:
                    wait = 2 ** attempt
                    logger.warning(
                        f"LightweightEmbeddings API error (attempt {attempt+1}/3): {e}. "
                        f"Retry in {wait}s..."
                    )
                    time.sleep(wait)
                else:
                    logger.error(f"LightweightEmbeddings API failed after 3 attempts: {e}")
                    raise
 
    def embed_text(self, text: str) -> list[float]:
        """Generate embedding for a single text."""
        if not text.strip():
            raise ValueError("Cannot embed empty text")
        return self._call_api([text])[0]
 
    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """
        Generate embeddings for multiple texts.
        Tự động chia batch để tránh request quá lớn.
        """
        if not texts:
            return []
 
        valid_texts = [t if t.strip() else " " for t in texts]  # giữ index
        all_embeddings: list[list[float]] = []
 
        total_batches = (len(valid_texts) + _LW_BATCH_SIZE - 1) // _LW_BATCH_SIZE
        for i in range(0, len(valid_texts), _LW_BATCH_SIZE):
            batch = valid_texts[i : i + _LW_BATCH_SIZE]
            batch_num = i // _LW_BATCH_SIZE + 1
            logger.info(
                f"LightweightEmbeddings: batch {batch_num}/{total_batches} "
                f"({len(batch)} texts)"
            )
            embeddings = self._call_api(batch)
            all_embeddings.extend(embeddings)
 
        return all_embeddings
 
    def embed_query(self, query: str) -> list[float]:
        """Generate embedding for a search query."""
        return self.embed_text(query)
        
# Default service instance (singleton)
_default_service:Optional[EmbeddingService | LightweightEmbeddingService] = None


def get_embedding_service() -> EmbeddingService | LightweightEmbeddingService:
    """
    Get or create the default embedding service.
    Chọn provider dựa theo KG_EMBEDDING_PROVIDER:
      - "sentence_transformers" → EmbeddingService (sentence-transformers, CPU)
      - "lightweight"  → LightweightEmbeddingService (API, free, GPU)
    """
    global _default_service
    if _default_service is None:
        provider = getattr(settings, "KG_EMBEDDING_PROVIDER", "sentence_transformers").lower()
        if provider == "lightweight":
            logger.info("Using LightweightEmbeddings API provider")
            _default_service = LightweightEmbeddingService(
                model_name=settings.NEXUSRAG_EMBEDDING_MODEL
            )
        elif provider == "sentence_transformers":
            logger.info("Using local EmbeddingService (sentence-transformers)")
            _default_service = EmbeddingService(
                model_name=settings.NEXUSRAG_EMBEDDING_MODEL
            )
        else:
            raise ValueError(
                f"Unsupported KG_EMBEDDING_PROVIDER for embedder: {provider!r}. "
                "Supported: sentence_transformers, lightweight"
            )
    return _default_service


def embed_text(text: str) -> list[float]:
    """Convenience function to embed a single text."""
    return get_embedding_service().embed_text(text)


def embed_texts(texts: Sequence[str]) -> list[list[float]]:
    """Convenience function to embed multiple texts."""
    return get_embedding_service().embed_texts(texts)
