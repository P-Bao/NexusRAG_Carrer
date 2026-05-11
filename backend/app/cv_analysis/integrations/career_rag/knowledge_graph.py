from __future__ import annotations

import asyncio
import os

from lightrag import LightRAG, QueryParam
from lightrag.utils import wrap_embedding_func_with_attrs

from .config import CareerRAGSettings
from .gemini_embedding import GeminiEmbeddingService
from .local_cpu_embedding import LocalCPUEmbeddingService
from .llm_adapter import lightrag_llm_func


class CareerKnowledgeGraph:
    def __init__(self, settings: CareerRAGSettings):
        self._settings = settings
        self._rag = None
        self._enabled = settings.kg_enabled
        if not self._enabled:
            self._embedder = None
            return
        if settings.embedding_provider.lower() == "local_cpu":
            self._embedder = LocalCPUEmbeddingService(model=settings.embedding_model)
        else:
            self._embedder = GeminiEmbeddingService(
                api_key=settings.gemini_api_key,
                model=settings.embedding_model,
                dimension=settings.embedding_dim,
                rpm_limit=settings.embedding_rpm_limit,
                tpm_limit=settings.embedding_tpm_limit,
                rpd_limit=settings.embedding_rpd_limit,
            )

    async def _get_rag(self):
        if not self._enabled:
            return None
        if self._rag is not None:
            return self._rag

        os.makedirs(self._settings.data_dir, exist_ok=True)

        @wrap_embedding_func_with_attrs(embedding_dim=self._embedder.dimension, max_token_size=8192)
        async def embedding_func(texts: list[str]):
            import numpy as np
            embs = self._embedder.embed_texts(texts)
            return np.array(embs)

        addon_params = {
            "language": self._settings.kg_language,
            "entity_types": self._settings.kg_entity_types,
        }

        self._rag = LightRAG(
            working_dir=self._settings.data_dir,
            llm_model_func=lambda prompt, **kwargs: lightrag_llm_func(
                prompt,
                gemini_api_key=self._settings.gemini_api_key,
                gemini_model=self._settings.gemini_model,
                **kwargs,
            ),
            embedding_func=embedding_func,
            chunk_token_size=self._settings.kg_chunk_token_size,
            addon_params=addon_params,
        )
        await self._rag.initialize_storages()
        return self._rag

    async def ingest(self, markdown_content: str) -> None:
        if not self._enabled or not markdown_content.strip():
            return
        rag = await self._get_rag()
        if rag is None:
            return
        await rag.ainsert(markdown_content)

    async def query(self, question: str, mode: str = "hybrid", top_k: int = 10) -> str:
        if not self._enabled:
            return ""
        rag = await self._get_rag()
        if rag is None:
            return ""
        try:
            return await asyncio.wait_for(rag.aquery(question, param=QueryParam(mode=mode, top_k=top_k)), timeout=self._settings.kg_query_timeout)
        except Exception:
            return ""

    async def get_relevant_context(self, question: str) -> str:
        return await self.query(question, mode="hybrid", top_k=10)

    async def get_entities(self, limit: int = 200, **kwargs) -> list[dict]:
        if not self._enabled:
            return []
        rag = await self._get_rag()
        if rag is None:
            return []
        nodes = await rag.chunk_entity_relation_graph.get_all_nodes()
        out = []
        for node in nodes[:limit]:
            out.append({
                "name": node.get("id", ""),
                "entity_type": node.get("entity_type", "Unknown"),
                "description": node.get("description", ""),
            })
        return out

    async def get_relationships(self, limit: int = 500, **kwargs) -> list[dict]:
        if not self._enabled:
            return []
        rag = await self._get_rag()
        if rag is None:
            return []
        edges = await rag.chunk_entity_relation_graph.get_all_edges()
        return [
            {
                "source": e.get("source", ""),
                "target": e.get("target", ""),
                "description": e.get("description", ""),
            }
            for e in edges[:limit]
        ]

    async def get_analytics(self) -> dict:
        entities = await self.get_entities(limit=100000)
        relationships = await self.get_relationships(limit=100000)
        return {
            "entity_count": len(entities),
            "relationship_count": len(relationships),
        }
