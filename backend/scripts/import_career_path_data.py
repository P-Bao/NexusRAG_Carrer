#!/usr/bin/env python3
"""
Import career-path data vào NexusRAG vector store.

Features:
  - Concurrent embedding: EMBED_CONCURRENT batch song song qua httpx async
  - Checkpoint/resume: interrupt rồi chạy lại tiếp tục từ chỗ dừng
  - Progress: docs/s và ETA thực tế
  - Insert ChromaDB theo batch, lưu checkpoint sau mỗi batch
  - Config từ .env qua settings, override bằng env var

KG ingest tách riêng:
    python /app/backend/scripts/import_career_path_kg.py

Usage:
    docker compose exec backend python /app/backend/scripts/import_career_path_data.py
    RESET_CHECKPOINT=1 ... # chạy lại từ đầu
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
from app.services.vector_store import get_vector_store

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Config — đọc từ settings (.env), override bằng env var nếu cần
# ---------------------------------------------------------------------------

WORKSPACE_ID     = int(os.getenv("CAREER_DATA_WORKSPACE_ID", "1"))
DATA_DIR         = Path(os.getenv("CAREER_DATA_DIR", "/app/backend/data/carrer_path"))
CHECKPOINT_FILE  = DATA_DIR / f"import_checkpoint_ws{WORKSPACE_ID}.json"
RESET_CHECKPOINT = os.getenv("RESET_CHECKPOINT", "0") == "1"

# Số texts mỗi request embed
EMBED_BATCH_SIZE = int(os.getenv(
    "EMBED_BATCH_SIZE",
    str(getattr(settings, "NEXUSRAG_IMPORT_EMBED_BATCH", 32)),
))
# Số request embed song song
EMBED_CONCURRENT = int(os.getenv(
    "EMBED_CONCURRENT",
    str(getattr(settings, "NEXUSRAG_IMPORT_CONCURRENT", 8)),
))
# Số docs mỗi lần insert ChromaDB
INSERT_BATCH_SIZE = int(os.getenv(
    "INSERT_BATCH_SIZE",
    str(getattr(settings, "NEXUSRAG_IMPORT_INSERT_BATCH", 256)),
))

# Embedding provider
_PROVIDER = getattr(settings, "KG_EMBEDDING_PROVIDER", "local").lower()
_USE_LOCAL = _PROVIDER != "lightweight"

# Lightweight-embeddings API
_LW_BASE_URL = getattr(
    settings, "LIGHTWEIGHT_EMBEDDINGS_URL",
    "https://lamhieu-lightweight-embeddings.hf.space/v1",
)
_LW_MODEL_MAP = {
    "BAAI/bge-m3":                           "bge-m3",
    "snowflake-arctic-embed-l-v2.0":          "snowflake-arctic-embed-l-v2.0",
    "gte-multilingual-base":                  "gte-multilingual-base",
    "paraphrase-multilingual-MiniLM-L12-v2":  "paraphrase-multilingual-MiniLM-L12-v2",
    "paraphrase-multilingual-mpnet-base-v2":  "paraphrase-multilingual-mpnet-base-v2",
    "multilingual-e5-small":                  "multilingual-e5-small",
    "multilingual-e5-base":                   "multilingual-e5-base",
    "multilingual-e5-large":                  "multilingual-e5-large",
}
_LW_API_MODEL = _LW_MODEL_MAP.get(
    settings.NEXUSRAG_EMBEDDING_MODEL,
    settings.NEXUSRAG_EMBEDDING_MODEL,
)
_EMBED_DIM = getattr(settings, "KG_EMBEDDING_DIMENSION", 1024)


# ---------------------------------------------------------------------------
# Checkpoint
# ---------------------------------------------------------------------------

def _load_checkpoint() -> set[str]:
    if RESET_CHECKPOINT or not CHECKPOINT_FILE.exists():
        return set()
    try:
        done = set(json.loads(CHECKPOINT_FILE.read_text()).get("done_ids", []))
        logger.info("Checkpoint: %d docs đã xử lý", len(done))
        return done
    except Exception as e:
        logger.warning("Không đọc được checkpoint: %s — bắt đầu từ đầu", e)
        return set()


def _save_checkpoint(done_ids: set[str]) -> None:
    try:
        CHECKPOINT_FILE.write_text(json.dumps({"done_ids": list(done_ids)}))
    except Exception as e:
        logger.warning("Không lưu được checkpoint: %s", e)


# ---------------------------------------------------------------------------
# Data extraction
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


def _extract_all_docs() -> tuple[list[str], list[dict[str, Any]], list[str]]:
    import hashlib

    docs:  list[str]            = []
    metas: list[dict[str, Any]] = []
    ids:   list[str]            = []

    def _id(prefix: str, text: str) -> str:
        return f"career_{WORKSPACE_ID}_{prefix}_{hashlib.md5(text.encode()).hexdigest()[:16]}"

    for row in _read_jsonl(DATA_DIR / "req_skill_matching.jsonl"):
        req   = str(row.get("req",   "")).strip()
        skill = str(row.get("skill", "")).strip()
        if not req and not skill:
            continue
        label = row.get("label")
        text  = f"Job requirement: {req}\nCandidate skill: {skill}\nMatch label: {label}"
        docs.append(text)
        metas.append({"type": "req_skill_match", "source": "tinix_career_path_kg",
                       "req": req, "skill": skill, "label": label})
        ids.append(_id("rs", text))
    logger.info("req_skill_matching: %d docs", len(docs))
    n = len(docs)

    for row in _read_jsonl(DATA_DIR / "req_sum.jsonl"):
        inp = str(row.get("input_text",  "")).strip()
        tgt = str(row.get("target_text", "")).strip()
        if not inp and not tgt:
            continue
        text = f"Requirement group:\n{inp}\nSummary:\n{tgt}"
        docs.append(text)
        metas.append({"type": "req_summary", "source": "tinix_career_path_kg",
                       "input_text": inp[:1000], "target_text": tgt})
        ids.append(_id("rsum", text))
    logger.info("req_sum: %d docs", len(docs) - n)
    logger.info("Tổng: %d docs", len(docs))
    return docs, metas, ids


# ---------------------------------------------------------------------------
# Async embed — lightweight API concurrent
# ---------------------------------------------------------------------------

async def _embed_batch_async(
    client:    "httpx.AsyncClient",
    texts:     list[str],
    semaphore: asyncio.Semaphore,
    batch_idx: int,
) -> tuple[int, list[list[float]] | Exception]:
    """Trả về (batch_idx, embeddings | Exception) để map về thứ tự gốc."""
    async with semaphore:
        for attempt in range(3):
            try:
                resp = await client.post(
                    f"{_LW_BASE_URL}/embeddings",
                    json={"model": _LW_API_MODEL, "input": texts},
                )
                resp.raise_for_status()
                items = sorted(resp.json()["data"], key=lambda x: x["index"])
                return batch_idx, [item["embedding"] for item in items]
            except Exception as e:
                if attempt < 2:
                    wait = 2 ** attempt
                    logger.warning("Batch %d retry %d/3: %s — chờ %ds",
                                   batch_idx, attempt + 1, e, wait)
                    await asyncio.sleep(wait)
                else:
                    logger.error("Batch %d thất bại sau 3 lần: %s", batch_idx, e)
                    return batch_idx, e


async def _embed_all_async(texts: list[str]) -> list[list[float]]:
    import httpx

    batches   = [texts[i:i + EMBED_BATCH_SIZE] for i in range(0, len(texts), EMBED_BATCH_SIZE)]
    semaphore = asyncio.Semaphore(EMBED_CONCURRENT)

    logger.info(
        "Embed %d texts | %d batches | batch_size=%d | concurrent=%d | model=%s",
        len(texts), len(batches), EMBED_BATCH_SIZE, EMBED_CONCURRENT, _LW_API_MODEL,
    )

    start = time.time()
    async with httpx.AsyncClient(timeout=120) as client:
        tasks   = [_embed_batch_async(client, b, semaphore, i) for i, b in enumerate(batches)]
        results = await asyncio.gather(*tasks)

    # Map về thứ tự gốc theo batch_idx
    ordered = sorted(results, key=lambda x: x[0])
    all_emb: list[list[float]] = []
    for batch_idx, result in ordered:
        if isinstance(result, Exception):
            # Zero vector cho batch lỗi — checkpoint sẽ không lưu chúng
            # nên lần sau sẽ retry
            logger.warning("Batch %d dùng zero vector tạm thời", batch_idx)
            all_emb.extend([[0.0] * _EMBED_DIM] * len(batches[batch_idx]))
        else:
            all_emb.extend(result)

    elapsed = time.time() - start
    logger.info("Embed xong: %.1fs | %.1f texts/s", elapsed, len(texts) / elapsed)
    return all_emb


def _embed_local(texts: list[str]) -> list[list[float]]:
    from app.services.embedder import get_embedding_service
    logger.info("Local embedder: %d texts...", len(texts))
    return get_embedding_service().embed_texts(texts)


# ---------------------------------------------------------------------------
# Vector store ingest
# ---------------------------------------------------------------------------

async def _ingest_to_vector_store(
    docs:  list[str],
    metas: list[dict[str, Any]],
    ids:   list[str],
) -> int:
    done_ids = _load_checkpoint()
    vs       = get_vector_store(WORKSPACE_ID)

    pending_idx = [i for i, doc_id in enumerate(ids) if doc_id not in done_ids]
    if not pending_idx:
        logger.info("Tất cả %d docs đã được index.", len(docs))
        return 0

    logger.info("Cần xử lý: %d / %d docs", len(pending_idx), len(docs))
    p_docs  = [docs[i]  for i in pending_idx]
    p_metas = [metas[i] for i in pending_idx]
    p_ids   = [ids[i]   for i in pending_idx]

    # Embed
    if _USE_LOCAL:
        embeddings = _embed_local(p_docs)
    else:
        embeddings = await _embed_all_async(p_docs)

    # Insert theo batch
    inserted = 0
    total    = len(p_docs)
    start    = time.time()

    for i in range(0, total, INSERT_BATCH_SIZE):
        sl = slice(i, i + INSERT_BATCH_SIZE)
        b_ids  = p_ids[sl]
        b_embs = embeddings[sl]

        # Skip batch có zero vector (embed lỗi) — sẽ retry lần sau
        zero_dim = _EMBED_DIM
        failed = [j for j, e in enumerate(b_embs) if all(v == 0.0 for v in e[:10])]
        if failed:
            logger.warning("Batch insert %d: %d docs bị skip do embed lỗi", i, len(failed))
            ok = [j for j in range(len(b_ids)) if j not in set(failed)]
            if not ok:
                continue
            b_ids   = [b_ids[j]   for j in ok]
            b_embs  = [b_embs[j]  for j in ok]
            b_docs  = [p_docs[i + j]  for j in ok]
            b_metas = [p_metas[i + j] for j in ok]
        else:
            b_docs  = p_docs[sl]
            b_metas = p_metas[sl]

        try:
            vs.add_documents(
                ids=b_ids, embeddings=b_embs,
                documents=b_docs, metadatas=b_metas,
            )
            done_ids.update(b_ids)
            inserted += len(b_ids)
            _save_checkpoint(done_ids)

            elapsed = time.time() - start
            rate    = inserted / elapsed if elapsed > 0 else 0
            remain  = (total - inserted) / rate if rate > 0 else 0
            logger.info(
                "Insert %d/%d (%.1f%%) | %.1f docs/s | ETA %dm%ds",
                inserted, total, inserted / total * 100,
                rate, int(remain // 60), int(remain % 60),
            )
        except Exception as e:
            logger.error("Insert batch %d thất bại: %s", i // INSERT_BATCH_SIZE, e)
            _save_checkpoint(done_ids)

    logger.info("Vector store hoàn tất: %d docs mới", inserted)
    return inserted


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main() -> int:
    logger.info(
        "=== Career import | ws=%d | batch=%d | concurrent=%d | provider=%s(%s) ===",
        WORKSPACE_ID, EMBED_BATCH_SIZE, EMBED_CONCURRENT,
        _PROVIDER, "N/A" if _USE_LOCAL else _LW_API_MODEL,
    )

    docs, metas, ids = _extract_all_docs()
    if not docs:
        logger.warning("Không có document. Kiểm tra DATA_DIR=%s", DATA_DIR)
        return 1

    try:
        await _ingest_to_vector_store(docs, metas, ids)
    except Exception:
        logger.exception("Vector store ingest thất bại")
        return 1

    logger.info("=== Import hoàn tất. Chạy import_career_path_kg.py để build KG ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))