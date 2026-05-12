#!/usr/bin/env python3
"""
Import career-path data vào LightRAG Knowledge Graph.

Chạy SAU khi import_career_path_data.py đã hoàn tất vector store.
KG ingest rất chậm (~vài giây/doc) — nên chạy overnight hoặc background.

Usage:
    docker compose exec backend python /app/backend/scripts/import_career_path_kg.py

    # Chỉ ingest req_skill_matching (bỏ req_sum):
    KG_SKIP_REQ_SUM=1 docker compose exec backend python ...

    # Giới hạn số docs để test:
    KG_LIMIT=100 docker compose exec backend python ...
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any

sys.path.append("/app")
sys.path.append("/app/backend")

from app.core.config import settings
from app.services.knowledge_graph_service import KnowledgeGraphService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Config từ settings / env
# ---------------------------------------------------------------------------

WORKSPACE_ID    = int(os.getenv("CAREER_DATA_WORKSPACE_ID", "1"))
DATA_DIR        = Path(os.getenv("CAREER_DATA_DIR", "/app/backend/data/carrer_path"))
KG_CHECKPOINT   = DATA_DIR / f"kg_checkpoint_ws{WORKSPACE_ID}.json"
RESET_KG        = os.getenv("RESET_KG_CHECKPOINT", "0") == "1"
KG_SKIP_REQ_SUM = os.getenv("KG_SKIP_REQ_SUM", "0") == "1"
KG_LIMIT        = int(os.getenv("KG_LIMIT", "0"))  # 0 = không giới hạn

# Số doc ingest song song vào KG (cẩn thận — KG không thread-safe hoàn toàn)
KG_CONCURRENT   = int(os.getenv(
    "KG_CONCURRENT",
    str(getattr(settings, "NEXUSRAG_IMPORT_KG_CONCURRENT", 1)),
))


# ---------------------------------------------------------------------------
# Checkpoint
# ---------------------------------------------------------------------------

def _load_kg_checkpoint() -> set[str]:
    if RESET_KG or not KG_CHECKPOINT.exists():
        return set()
    try:
        done = set(json.loads(KG_CHECKPOINT.read_text()).get("done_ids", []))
        logger.info("KG checkpoint: %d docs đã ingest", len(done))
        return done
    except Exception as e:
        logger.warning("Không đọc được KG checkpoint: %s", e)
        return set()


def _save_kg_checkpoint(done_ids: set[str]) -> None:
    try:
        KG_CHECKPOINT.write_text(json.dumps({"done_ids": list(done_ids)}))
    except Exception as e:
        logger.warning("Không lưu được KG checkpoint: %s", e)


# ---------------------------------------------------------------------------
# Data extraction (giống import_career_path_data.py)
# ---------------------------------------------------------------------------

def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        logger.warning("Missing: %s", path)
        return rows
    with path.open("r", encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
                if isinstance(row, dict):
                    rows.append(row)
            except Exception as e:
                logger.warning("Skip line %d in %s: %s", i, path.name, e)
    return rows


def _extract_docs() -> tuple[list[str], list[str]]:
    import hashlib

    docs: list[str] = []
    ids:  list[str] = []

    def _id(prefix: str, text: str) -> str:
        return f"kg_{WORKSPACE_ID}_{prefix}_{hashlib.md5(text.encode()).hexdigest()[:16]}"

    for row in _read_jsonl(DATA_DIR / "req_skill_matching.jsonl"):
        req   = str(row.get("req",   "")).strip()
        skill = str(row.get("skill", "")).strip()
        if not req and not skill:
            continue
        text = f"Job requirement: {req}\nCandidate skill: {skill}\nMatch label: {row.get('label')}"
        docs.append(text)
        ids.append(_id("rs", text))
    logger.info("req_skill_matching: %d docs", len(docs))

    if not KG_SKIP_REQ_SUM:
        n = len(docs)
        for row in _read_jsonl(DATA_DIR / "req_sum.jsonl"):
            inp = str(row.get("input_text",  "")).strip()
            tgt = str(row.get("target_text", "")).strip()
            if not inp and not tgt:
                continue
            text = f"Requirement group:\n{inp}\nSummary:\n{tgt}"
            docs.append(text)
            ids.append(_id("rsum", text))
        logger.info("req_sum: %d docs", len(docs) - n)
    else:
        logger.info("req_sum: bị skip (KG_SKIP_REQ_SUM=1)")

    if KG_LIMIT > 0:
        docs = docs[:KG_LIMIT]
        ids  = ids[:KG_LIMIT]
        logger.info("Giới hạn KG_LIMIT=%d docs", KG_LIMIT)

    logger.info("Tổng KG ingest: %d docs", len(docs))
    return docs, ids


# ---------------------------------------------------------------------------
# KG ingest
# ---------------------------------------------------------------------------

async def _ingest_to_kg(docs: list[str], ids: list[str]) -> int:
    done_ids = _load_kg_checkpoint()

    pending = [(doc, doc_id) for doc, doc_id in zip(docs, ids) if doc_id not in done_ids]
    if not pending:
        logger.info("Tất cả %d docs đã được ingest vào KG.", len(docs))
        return 0

    logger.info("KG cần ingest: %d / %d docs", len(pending), len(docs))

    kg = KnowledgeGraphService(WORKSPACE_ID)
    ingested = 0
    total    = len(pending)
    start    = time.time()

    try:
        if KG_CONCURRENT > 1:
            # Semaphore concurrent — chỉ dùng nếu KnowledgeGraphService thread-safe
            semaphore = asyncio.Semaphore(KG_CONCURRENT)

            async def _ingest_one(doc: str, doc_id: str) -> str | None:
                async with semaphore:
                    try:
                        await kg.ingest(doc)
                        return doc_id
                    except Exception as e:
                        logger.error("KG ingest lỗi doc %s: %s", doc_id[:20], e)
                        return None

            tasks   = [_ingest_one(doc, doc_id) for doc, doc_id in pending]
            results = await asyncio.gather(*tasks)

            for doc_id in results:
                if doc_id:
                    done_ids.add(doc_id)
                    ingested += 1
            _save_kg_checkpoint(done_ids)

        else:
            # Sequential — an toàn hơn, lưu checkpoint mỗi 50 docs
            SAVE_EVERY = 50
            for i, (doc, doc_id) in enumerate(pending, 1):
                try:
                    await kg.ingest(doc)
                    done_ids.add(doc_id)
                    ingested += 1
                except Exception as e:
                    logger.error("KG ingest lỗi doc %d: %s", i, e)

                if i % SAVE_EVERY == 0:
                    _save_kg_checkpoint(done_ids)
                    elapsed = time.time() - start
                    rate    = ingested / elapsed if elapsed > 0 else 0
                    remain  = (total - ingested) / rate if rate > 0 else 0
                    logger.info(
                        "KG %d/%d (%.1f%%) | %.2f docs/s | ETA %dh%dm",
                        ingested, total, ingested / total * 100,
                        rate, int(remain // 3600), int((remain % 3600) // 60),
                    )

            _save_kg_checkpoint(done_ids)

    finally:
        await kg.cleanup()

    elapsed = time.time() - start
    logger.info("KG hoàn tất: %d docs trong %.1fs", ingested, elapsed)
    return ingested


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main() -> int:
    logger.info(
        "=== KG import | ws=%d | concurrent=%d | skip_req_sum=%s | limit=%s ===",
        WORKSPACE_ID, KG_CONCURRENT,
        KG_SKIP_REQ_SUM, KG_LIMIT or "không giới hạn",
    )

    if not settings.NEXUSRAG_ENABLE_KG:
        logger.warning("NEXUSRAG_ENABLE_KG=false trong .env — KG bị tắt. Set=true để chạy.")
        return 1

    docs, ids = _extract_docs()
    if not docs:
        logger.warning("Không có document. Kiểm tra DATA_DIR=%s", DATA_DIR)
        return 1

    try:
        await _ingest_to_kg(docs, ids)
    except Exception:
        logger.exception("KG ingest thất bại")
        return 1

    logger.info("=== KG import hoàn tất ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))