from __future__ import annotations

import math
import uuid

from .chunk_dedup import deduplicate_chunks
from .chunker import DocumentChunker
from .config import CareerRAGSettings
from .gemini_embedding import GeminiEmbeddingService
from .knowledge_graph import CareerKnowledgeGraph
from .local_cpu_embedding import LocalCPUEmbeddingService
from .models import EnrichedChunk, RetrievalResult
from .reranker import RerankerService
from .retriever import CareerRetriever
from .vector_store import LocalVectorStore


class CareerRAGService:
    def __init__(self, settings: CareerRAGSettings | None = None):
        self.settings = settings or CareerRAGSettings()
        if self.settings.embedding_provider.lower() == "local_cpu":
            self.embedder = LocalCPUEmbeddingService(self.settings.embedding_model)
        else:
            self.embedder = GeminiEmbeddingService(
                self.settings.gemini_api_key,
                self.settings.embedding_model,
                self.settings.embedding_dim,
                rpm_limit=self.settings.embedding_rpm_limit,
                tpm_limit=self.settings.embedding_tpm_limit,
                rpd_limit=self.settings.embedding_rpd_limit,
            )
        self.vector_store = LocalVectorStore(
            path=self.settings.data_dir,
            dimension=self.settings.embedding_dim,
        )
        self.reranker = RerankerService(self.settings.reranker_model)
        self.kg = CareerKnowledgeGraph(self.settings)
        self.chunker = DocumentChunker(chunk_size=500, chunk_overlap=50)
        self.retriever = CareerRetriever(self.settings, self.kg, self.vector_store, self.embedder, self.reranker)

    async def ingest(self, markdown: str, metadata: dict | None = None) -> None:
        chunks = self.chunker.split_text(markdown, source=(metadata or {}).get("source", "career_data"), extra_metadata=metadata or {})
        enriched: list[EnrichedChunk] = []
        for c in chunks:
            enriched.append(
                EnrichedChunk(
                    content=c.content,
                    chunk_index=c.chunk_index,
                    source_file=c.metadata.get("source", "career_data"),
                    document_id=int((metadata or {}).get("document_id", 0)),
                    page_no=int((metadata or {}).get("page_no", 0)),
                    heading_path=(metadata or {}).get("heading_path", []),
                    metadata=c.metadata,
                )
            )
        deduped, _ = deduplicate_chunks(enriched)
        if deduped:
            texts = [d.content for d in deduped]
            ids = [str(uuid.uuid4()) for _ in deduped]
            embs = self.embedder.embed_texts(texts)
            metas = [d.metadata for d in deduped]
            self.vector_store.add_documents(ids=ids, embeddings=embs, documents=texts, metadatas=metas)
        await self.kg.ingest(markdown)

    async def query(self, question: str, top_k: int = 5) -> RetrievalResult:
        return await self.retriever.query(question, top_k=top_k)

    def semantic_score(self, text_a: str, text_b: str) -> float:
        va = self.embedder.embed_text(text_a)
        vb = self.embedder.embed_text(text_b)
        dot = sum(a * b for a, b in zip(va, vb))
        na = math.sqrt(sum(a * a for a in va))
        nb = math.sqrt(sum(b * b for b in vb))
        if na == 0 or nb == 0:
            return 0.0
        return dot / (na * nb)

    def semantic_match(self, requirements: list[str], skills: list[str], top_k: int = 3) -> list[dict]:
        matches: list[dict] = []
        for req in requirements:
            scored = []
            for sk in skills:
                scored.append({"skill": sk, "score": self.semantic_score(req, sk)})
            scored.sort(key=lambda x: x["score"], reverse=True)
            matches.append({"requirement": req, "matches": scored[:top_k]})
        return matches


__all__ = ["CareerRAGService", "CareerRAGSettings"]
