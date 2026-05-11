from typing import Any

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import ASCENDING, DESCENDING

# Import the global clients from main app
try:
    from app.main import _eval_mongo_client, _eval_mongo_db
except ImportError:
    # Fallback for when imported outside of main app context
    _eval_mongo_client = None
    _eval_mongo_db = None

# Keep backward compatibility - local fallback if main app clients not available
_local_client: AsyncIOMotorClient | None = None
_local_db: AsyncIOMotorDatabase | None = None


async def init_mongodb() -> None:
    """Initialize MongoDB connection - delegates to main app initialization"""
    # Main app handles initialization, this is kept for compatibility
    pass


async def close_mongodb() -> None:
    """Close MongoDB connection - delegates to main app cleanup"""
    # Main app handles cleanup, this is kept for compatibility
    pass


async def get_db() -> AsyncIOMotorDatabase:
    """Get MongoDB database instance"""
    # Try to get from main app first
    if _eval_mongo_db is not None:
        return _eval_mongo_db

    # Fallback to local initialization (for backward compatibility)
    global _local_client, _local_db
    if _local_db is None:
        # Import here to avoid circular imports
        from app.core.config import get_settings
        settings = get_settings()
        _local_client = AsyncIOMotorClient(settings.mongodb_atlas_uri)
        _local_db = _local_client[settings.mongodb_db_name]
    return _local_db


async def _create_indexes(db: AsyncIOMotorDatabase) -> None:
    await db.evaluations.create_index([("session_id", ASCENDING)], unique=True)
    await db.evaluations.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
    await db.evaluations.create_index([("interview_session_id", ASCENDING)])
    await db.evaluations.create_index([("created_at", DESCENDING)])


def normalize_mongo_doc(document: dict[str, Any] | None) -> dict[str, Any] | None:
    if document is None:
        return None
    document["_id"] = str(document["_id"])
    return document