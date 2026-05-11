from dataclasses import dataclass, field


@dataclass
class EnrichedChunk:
    content: str
    chunk_index: int
    source_file: str
    document_id: int = 0
    page_no: int = 0
    heading_path: list[str] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)


@dataclass
class Citation:
    source_file: str
    document_id: int = 0
    page_no: int = 0
    heading_path: list[str] = field(default_factory=list)

    def format(self) -> str:
        parts = [self.source_file]
        if self.page_no > 0:
            parts.append(f"p.{self.page_no}")
        if self.heading_path:
            parts.append(" > ".join(self.heading_path))
        return " | ".join(parts)


@dataclass
class RetrievalResult:
    chunks: list[EnrichedChunk]
    citations: list[Citation]
    context: str
    query: str
    mode: str = "hybrid"
    knowledge_graph_summary: str = ""
