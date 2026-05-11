from __future__ import annotations

from .models import EnrichedChunk


def deduplicate_chunks(chunks: list[EnrichedChunk]) -> tuple[list[EnrichedChunk], dict[str, int]]:
    seen: set[str] = set()
    out: list[EnrichedChunk] = []
    for chunk in chunks:
        key = " ".join(chunk.content.lower().split())
        if key in seen:
            continue
        seen.add(key)
        out.append(chunk)

    for i, chunk in enumerate(out):
        chunk.chunk_index = i

    stats = {
        "input": len(chunks),
        "noise_removed": 0,
        "exact_removed": len(chunks) - len(out),
        "near_removed": 0,
        "output": len(out),
    }
    return out, stats
