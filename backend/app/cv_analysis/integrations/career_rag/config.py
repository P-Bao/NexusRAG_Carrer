from dataclasses import dataclass, field
from app.cv_analysis.core.config import get_settings

@dataclass
class CareerRAGSettings:
    data_dir: str = field(default_factory=lambda: get_settings().career_rag_data_dir)
    embedding_provider: str = field(default_factory=lambda: get_settings().career_rag_embedding_provider)
    embedding_model: str = field(default_factory=lambda: get_settings().career_rag_embedding_model)
    embedding_dim: int = field(default_factory=lambda: get_settings().career_rag_embedding_dim)
    kg_enabled: bool = field(default_factory=lambda: get_settings().career_rag_enabled)
    embedding_rpm_limit: int = 95
    embedding_tpm_limit: int = 29000
    embedding_rpd_limit: int = 950
    reranker_model: str = field(default_factory=lambda: get_settings().career_rag_reranker_model)
    kg_language: str = field(default_factory=lambda: get_settings().career_rag_kg_language)
    kg_entity_types: list[str] = field(default_factory=lambda: get_settings().career_rag_kg_entity_types.split(","))
    kg_chunk_token_size: int = 1200
    kg_query_timeout: float = 30.0
    vector_prefetch: int = 20
    reranker_top_k: int = 8
    min_relevance_score: float = 0.15
    gemini_api_key: str = field(default_factory=lambda: get_settings().gemini_api_key)
    gemini_model: str = field(default_factory=lambda: get_settings().gemini_model)
