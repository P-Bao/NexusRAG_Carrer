#!/usr/bin/env python3
"""
Import career-path data from Tinix-CareerPathKG into NexusRAG stores.

Usage:
    docker compose exec backend python /app/backend/scripts/import_career_path_data.py
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import uuid
from pathlib import Path
from typing import Any

# Allow imports from backend app package
sys.path.append("/app")
sys.path.append("/app/backend")

from app.services.embedder import get_embedding_service
from app.services.knowledge_graph_service import KnowledgeGraphService
from app.services.vector_store import get_vector_store

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


WORKSPACE_ID = int(os.getenv("CAREER_DATA_WORKSPACE_ID", "1"))
DATA_DIR = Path(os.getenv("CAREER_DATA_DIR", "/app/backend/data/carrer_path"))


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        logger.warning("Missing data file: %s", path)
        return rows

    with path.open("r", encoding="utf-8") as f:
        for i, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                import json
                row = json.loads(line)
                if isinstance(row, dict):
                    rows.append(row)
            except Exception as e:
                logger.warning("Skip invalid JSONL line %d in %s: %s", i, path.name, e)
    return rows


def _extract_req_skill_docs() -> tuple[list[str], list[dict[str, Any]]]:
    docs: list[str] = []
    metas: list[dict[str, Any]] = []

    rows = _read_jsonl(DATA_DIR / "req_skill_matching.jsonl")
    for row in rows:
        req = str(row.get("req", "")).strip()
        skill = str(row.get("skill", "")).strip()
        label = row.get("label")
        if not req and not skill:
            continue

        docs.append(f"Job requirement: {req}\nCandidate skill: {skill}\nMatch label: {label}")
        metas.append(
            {
                "type": "req_skill_match",
                "source": "tinix_career_path_kg",
                "req": req,
                "skill": skill,
                "label": label,
            }
        )

    logger.info("Extracted %d req-skill documents", len(docs))
    return docs, metas


def _extract_req_sum_docs() -> tuple[list[str], list[dict[str, Any]]]:
    docs: list[str] = []
    metas: list[dict[str, Any]] = []

    rows = _read_jsonl(DATA_DIR / "req_sum.jsonl")
    for row in rows:
        input_text = str(row.get("input_text", "")).strip()
        target_text = str(row.get("target_text", "")).strip()
        if not input_text and not target_text:
            continue

        docs.append(f"Requirement group:\n{input_text}\nSummary:\n{target_text}")
        metas.append(
            {
                "type": "req_summary",
                "source": "tinix_career_path_kg",
                "input_text": input_text[:1000],
                "target_text": target_text,
            }
        )

    logger.info("Extracted %d requirement-summary documents", len(docs))
    return docs, metas


def _ingest_to_vector_store(docs: list[str], metas: list[dict[str, Any]]) -> int:
    if not docs:
        return 0

    if len(docs) != len(metas):
        raise ValueError(f"Length mismatch docs={len(docs)} metas={len(metas)}")

    embedder = get_embedding_service()
    vs = get_vector_store(WORKSPACE_ID)

    logger.info("Generating embeddings for %d documents...", len(docs))
    embeddings = embedder.embed_texts(docs)
    ids = [f"career_{WORKSPACE_ID}_{uuid.uuid4().hex}" for _ in docs]

    vs.add_documents(ids=ids, embeddings=embeddings, documents=docs, metadatas=metas)
    logger.info("Inserted %d documents into ChromaDB collection kb_%d", len(docs), WORKSPACE_ID)
    return len(docs)


async def _ingest_to_kg(docs: list[str]) -> int:
    if not docs:
        return 0

    kg = KnowledgeGraphService(WORKSPACE_ID)
    try:
        for doc in docs:
            await kg.ingest(doc)
    finally:
        await kg.cleanup()

    logger.info("Ingested %d documents into LightRAG workspace %d", len(docs), WORKSPACE_ID)
    return len(docs)


async def main() -> int:
    logger.info("Starting career data import for workspace_id=%d", WORKSPACE_ID)

    req_skill_docs, req_skill_metas = _extract_req_skill_docs()
    req_sum_docs, req_sum_metas = _extract_req_sum_docs()

    docs = req_skill_docs + req_sum_docs
    metas = req_skill_metas + req_sum_metas

    if not docs:
        logger.warning("No documents extracted. Nothing to import.")
        return 1

    try:
        vec_count = _ingest_to_vector_store(docs, metas)
    except Exception:
        logger.exception("Failed ingesting to vector store")
        return 1

    try:
        kg_count = await _ingest_to_kg(docs)
    except Exception:
        logger.exception("Failed ingesting to knowledge graph")
        return 1

    logger.info(
        "Import completed successfully. vector_store_docs=%d, kg_docs=%d",
        vec_count,
        kg_count,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
