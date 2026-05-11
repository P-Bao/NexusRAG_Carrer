from __future__ import annotations

from typing import NamedTuple

from langchain_text_splitters import RecursiveCharacterTextSplitter


class TextChunk(NamedTuple):
    content: str
    chunk_index: int
    char_start: int
    char_end: int
    metadata: dict


class DocumentChunker:
    def __init__(self, chunk_size: int = 500, chunk_overlap: int = 50, separators: list[str] | None = None):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separators = separators or ["\n\n", "\n", ". ", " ", ""]
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            length_function=len,
            separators=self.separators,
        )

    def split_text(self, text: str, source: str = "", extra_metadata: dict | None = None) -> list[TextChunk]:
        if not text.strip():
            return []
        chunks = self._splitter.split_text(text)
        out: list[TextChunk] = []
        current_pos = 0
        for i, chunk_content in enumerate(chunks):
            start_pos = text.find(chunk_content[:50], current_pos)
            if start_pos == -1:
                start_pos = current_pos
            end_pos = start_pos + len(chunk_content)
            metadata = {"source": source, "chunk_index": i, "total_chunks": len(chunks), **(extra_metadata or {})}
            out.append(TextChunk(chunk_content, i, start_pos, end_pos, metadata))
            current_pos = max(start_pos + len(chunk_content) - self.chunk_overlap, current_pos + 1)
        return out
