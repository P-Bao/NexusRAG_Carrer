"""
NexusRAG — standalone Knowledge Base + RAG application.
"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.logging import logger
from app.api.middleware import LoggingMiddleware

from datetime import datetime, timedelta

from sqlalchemy import text, update

from app.core.config import settings
from app.core.database import engine, Base

# MongoDB imports for cv-module and evaluation-module
import motor.motor_asyncio
from typing import Any

# Global MongoDB clients
_cv_mongo_client: motor.motor_asyncio.AsyncIOMotorClient | None = None
_cv_mongo_db: motor.motor_asyncio.AsyncIOMotorDatabase | None = None
_eval_mongo_client: motor.motor_asyncio.AsyncIOMotorClient | None = None
_eval_mongo_db: motor.motor_asyncio.AsyncIOMotorDatabase | None = None

# Redis import
try:
    import redis.asyncio as redis
    _redis_client: redis.Redis | None = None
except ImportError:
    redis = None
    _redis_client = None


async def init_cv_mongodb() -> None:
    """Initialize MongoDB connection for cv-module"""
    global _cv_mongo_client, _cv_mongo_db
    # Use settings from configuration
    mongodb_uri = getattr(settings, 'MONGODB_ATLAS_URI', 'mongodb://localhost:27017')
    mongodb_db = getattr(settings, 'MONGODB_DB_NAME', 'cv_interview_app')

    _cv_mongo_client = motor.motor_asyncio.AsyncIOMotorClient(mongodb_uri)
    _cv_mongo_db = _cv_mongo_client[mongodb_db]
    logger.info(f"CV-module MongoDB connected to {mongodb_uri}/{mongodb_db}")


async def close_cv_mongodb() -> None:
    """Close MongoDB connection for cv-module"""
    global _cv_mongo_client, _cv_mongo_db
    if _cv_mongo_client is not None:
        _cv_mongo_client.close()
        _cv_mongo_client = None
        _cv_mongo_db = None
    logger.info("CV-module MongoDB connection closed")


async def init_eval_mongodb() -> None:
    """Initialize MongoDB connection for evaluation-module"""
    global _eval_mongo_client, _eval_mongo_db
    # Use settings from configuration
    mongodb_uri = getattr(settings, 'MONGODB_ATLAS_URI', 'mongodb://localhost:27017')
    mongodb_db = getattr(settings, 'MONGODB_DB_NAME', 'cv_interview_app')

    _eval_mongo_client = motor.motor_asyncio.AsyncIOMotorClient(mongodb_uri)
    _eval_mongo_db = _eval_mongo_client[mongodb_db]
    logger.info(f"Evaluation-module MongoDB connected to {mongodb_uri}/{mongodb_db}")


async def close_eval_mongodb() -> None:
    """Close MongoDB connection for evaluation-module"""
    global _eval_mongo_client, _eval_mongo_db
    if _eval_mongo_client is not None:
        _eval_mongo_client.close()
        _eval_mongo_client = None
        _eval_mongo_db = None
    logger.info("Evaluation-module MongoDB connection closed")


async def init_redis() -> None:
    """Initialize Redis connection"""
    global _redis_client
    if redis is not None and hasattr(settings, 'REDIS_URL'):
        _redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)
        await _redis_client.ping()
        logger.info("Redis connected")
    else:
        logger.info("Redis not configured or unavailable")


async def close_redis() -> None:
    """Close Redis connection"""
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None
    logger.info("Redis connection closed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting NexusRAG API...")
    import os
    auto_create = os.environ.get("AUTO_CREATE_TABLES", "true").lower() == "true"
    if auto_create:
        async with engine.begin() as conn:
            # Check if tables already exist (e.g., alembic_version)
            result = await conn.execute(
                text("SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'alembic_version');")
            )
            is_initialized = result.scalar()

            if not is_initialized:
                schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
                if os.path.exists(schema_path):
                    with open(schema_path, "r", encoding="utf-8") as f:
                        schema_sql = f.read()

                    # Split and execute each statement to avoid asyncpg multi-statement issues
                    for statement in schema_sql.split(';'):
                        stmt = statement.strip()
                        if stmt:
                            await conn.execute(text(stmt))
                    logger.info("Database tables created from schema.sql")

                    # Stamp the alembic version
                    await conn.execute(text("INSERT INTO public.alembic_version (version_num) VALUES ('2047460692d0') ON CONFLICT DO NOTHING;"))
                else:
                    await conn.run_sync(Base.metadata.create_all)
                    logger.info("Database tables created/verified (Base.metadata.create_all)")
            else:
                logger.info("Database is already initialized.")

        # Recover stale processing documents (stuck from previous runs)
        from app.models.document import Document, DocumentStatus
        from sqlalchemy.ext.asyncio import AsyncSession
        from sqlalchemy import select as sa_select
        async with AsyncSession(engine) as session:
            timeout = settings.NEXUSRAG_PROCESSING_TIMEOUT_MINUTES
            cutoff = datetime.utcnow() - timedelta(minutes=timeout)
            stale_statuses = [
                DocumentStatus.PROCESSING,
                DocumentStatus.PARSING,
                DocumentStatus.INDEXING,
            ]
            result = await session.execute(
                update(Document)
                .where(
                    Document.status.in_(stale_statuses),
                    Document.updated_at < cutoff,
                )
                .values(
                    status=DocumentStatus.FAILED,
                    error_message=f"Processing timeout ({timeout}min). Click Analyze to retry.",
                )
                .returning(Document.id)
            )
            stale_ids = [row[0] for row in result.fetchall()]
            if stale_ids:
                await session.commit()
                logger.warning(f"Recovered {len(stale_ids)} stale documents: {stale_ids}")
    else:
        logger.info("AUTO_CREATE_TABLES=false — skipping auto-migration")

    # Initialize connections for integrated modules
    logger.info("Starting integrated modules connections...")

    # Initialize MongoDB for cv-module
    await init_cv_mongodb()

    # Initialize MongoDB for evaluation-module
    await init_eval_mongodb()

    # Initialize Redis (used by cv-module)
    await init_redis()

    logger.info("All integrated modules connections initialized")

    yield

    logger.info("Shutting down...")

    # Close connections in reverse order
    await close_redis()
    await close_eval_mongodb()
    await close_cv_mongodb()

    logger.info("Closing database connections...")
    await engine.dispose()
    logger.info("Database connections closed")


app = FastAPI(
    title=settings.APP_NAME,
    description="NexusRAG — Knowledge Base with semantic search, knowledge graph, and LLM chat",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    root_path=settings.ROOT_PATH,
    redirect_slashes=False,
)

# Logging Middleware
app.add_middleware(LoggingMiddleware)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.get("/ready")
async def ready():
    return {"status": "ready"}


# API routes
from app.api.router import api_router  # noqa: E402

app.include_router(api_router, prefix="/api/v1")

# Static files — document images extracted by NexusRAG (Docling)
_docling_data = Path(__file__).resolve().parent.parent / "data" / "docling"
_docling_data.mkdir(parents=True, exist_ok=True)
app.mount("/static/doc-images", StaticFiles(directory=str(_docling_data)), name="static_doc_images")

# Import models so SQLAlchemy registers them
from app.models import knowledge_base, document, chat_message  # noqa: E402, F401