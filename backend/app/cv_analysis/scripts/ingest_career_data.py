from __future__ import annotations

import asyncio
import json
import logging
import sys
from pathlib import Path

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parents[1]
sys.path.append(str(backend_dir))

from tqdm import tqdm

from core.config import get_settings
from integrations.career_rag import CareerRAGService, CareerRAGSettings

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def _domain_of(req: str) -> str:
    text = req.lower()
    if any(k in text for k in ["react", "frontend", "css", "javascript", "typescript"]):
        return "frontend"
    if any(k in text for k in ["api", "backend", "django", "flask", "fastapi", "java", "python"]):
        return "backend"
    if any(k in text for k in ["android", "ios", "mobile", "flutter", "react native"]):
        return "mobile"
    if any(k in text for k in ["sql", "database", "postgres", "mysql", "mongodb"]):
        return "database"
    if any(k in text for k in ["devops", "docker", "kubernetes", "ci/cd", "aws", "gcp", "azure"]):
        return "devops"
    if any(k in text for k in ["ml", "ai", "machine learning", "deep learning", "llm"]):
        return "ai_ml"
    if any(k in text for k in ["test", "qa", "automation", "unit test"]):
        return "testing"
    return "soft_skills"


def _build_docs(jsonl_path: Path) -> list[tuple[str, str]]:
    grouped: dict[str, list[str]] = {}
    logger.info(f"Reading data from {jsonl_path}...")
    
    line_count = 0
    with jsonl_path.open("r", encoding="utf-8") as f:
        for _ in f:
            line_count += 1
            
    with jsonl_path.open("r", encoding="utf-8") as f:
        for line in tqdm(f, total=line_count, desc="Processing rows"):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            req = str(row.get("requirement") or row.get("req") or "").strip()
            skill = str(row.get("skill") or row.get("matched_skill") or "").strip()
            if not req and not skill:
                continue
            domain = _domain_of(req or skill)
            grouped.setdefault(domain, []).append(f"- Requirement: {req}\n  Skill: {skill}")

    docs: list[tuple[str, str]] = []
    for domain, items in grouped.items():
        content = f"# Domain: {domain}\n\n" + "\n".join(items)
        docs.append((domain, content))
    return docs


async def main() -> None:
    settings = get_settings()
    repo_root = Path(__file__).resolve().parents[3]
    jsonl_path = repo_root / "Tinix-CareerPathKG" / "data" / "req_skill_matching.jsonl"
    if not jsonl_path.exists():
        logger.error(f"Missing data file: {jsonl_path}")
        raise FileNotFoundError(f"Missing data file: {jsonl_path}")

    logger.info("Initializing CareerRAGService...")
    # CareerRAGSettings defaults are populated from get_settings() in its definition
    service = CareerRAGService()

    docs = _build_docs(jsonl_path)
    logger.info(f"Ingesting {len(docs)} domain documents into CareerRAG...")
    
    for domain, markdown in tqdm(docs, desc="Ingesting domains"):
        logger.info(f"Ingesting domain: {domain}")
        await service.ingest(markdown, metadata={"source": f"career_{domain}.md", "domain": domain})

    logger.info(f"Successfully ingested {len(docs)} domain documents.")


if __name__ == "__main__":
    asyncio.run(main())
