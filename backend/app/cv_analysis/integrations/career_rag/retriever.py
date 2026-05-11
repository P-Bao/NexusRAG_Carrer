from __future__ import annotations

import asyncio

from .config import CareerRAGSettings
from .knowledge_graph import CareerKnowledgeGraph
from .models import Citation, EnrichedChunk, RetrievalResult
from .reranker import RerankerService
from .vector_store import LocalVectorStore


class CareerRetriever:
    def __init__(
        self,
        settings: CareerRAGSettings,
        kg_service: CareerKnowledgeGraph,
        vector_store: LocalVectorStore,
        embedder,
        reranker: RerankerService,
    ):
        self.settings = settings
        self.kg_service = kg_service
        self.vector_store = vector_store
        self.embedder = embedder
        self.reranker = reranker

    async def query(self, question: str, mode: str = "hybrid", top_k: int = 5) -> RetrievalResult:
        kg_task = asyncio.create_task(self.kg_service.get_relevant_context(question))
        vector_task = asyncio.create_task(asyncio.to_thread(self._vector_query, question, max(self.settings.vector_prefetch, top_k * 3)))

        kg_summary = ""
        try:
            kg_summary = await kg_task
        except Exception:
            kg_summary = ""

        raw_chunks, raw_citations = await vector_task
        chunks, citations = await asyncio.to_thread(self._rerank_chunks, question, raw_chunks, raw_citations, top_k)
        context = self._assemble_context(chunks, citations, kg_summary)
        return RetrievalResult(chunks=chunks, citations=citations, context=context, query=question, mode=mode, knowledge_graph_summary=kg_summary)

    def _vector_query(self, question: str, top_k: int) -> tuple[list[EnrichedChunk], list[Citation]]:
        query_embedding = self.embedder.embed_query(question)
        results = self.vector_store.query(query_embedding=query_embedding, n_results=top_k)
        chunks = []
        citations = []
        for i, doc_text in enumerate(results.get("documents", [])):
            meta = results["metadatas"][i] if results.get("metadatas") else {}
            heading_path = meta.get("heading_path", [])
            if isinstance(heading_path, str):
                heading_path = heading_path.split(" > ") if heading_path else []
            chunk = EnrichedChunk(
                content=doc_text,
                chunk_index=meta.get("chunk_index", i),
                source_file=meta.get("source", ""),
                document_id=meta.get("document_id", 0),
                page_no=meta.get("page_no", 0),
                heading_path=heading_path,
                metadata=meta,
            )
            chunks.append(chunk)
            citations.append(Citation(source_file=chunk.source_file or "Unknown", document_id=chunk.document_id, page_no=chunk.page_no, heading_path=chunk.heading_path))
        return chunks, citations

    def _rerank_chunks(self, question: str, chunks: list[EnrichedChunk], citations: list[Citation], top_k: int):
        if not chunks:
            return [], []
        reranked = self.reranker.rerank(question, [c.content for c in chunks], top_k=top_k, min_score=self.settings.min_relevance_score)
        if not reranked:
            keep = min(3, len(chunks))
            return chunks[:keep], citations[:keep]
        return [chunks[r.index] for r in reranked], [citations[r.index] for r in reranked]

    @staticmethod
    def _assemble_context(chunks: list[EnrichedChunk], citations: list[Citation], kg_summary: str) -> str:
        parts: list[str] = []
        if kg_summary:
            parts.append("## Knowledge Graph Insights")
            parts.append(kg_summary)
            parts.append("")
        if chunks:
            parts.append("## Retrieved Document Sections")
            for i, (chunk, citation) in enumerate(zip(chunks, citations)):
                parts.append(f"### [{i + 1}] {citation.format()}")
                parts.append(chunk.content)
                parts.append("")
        return "\n".join(parts) if parts else "No relevant documents found for this query."
