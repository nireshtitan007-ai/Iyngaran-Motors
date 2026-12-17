from typing import Any

from pymongo import ASCENDING, DESCENDING, AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("iyngaran.database")

_client: AsyncMongoClient | None = None
_db: AsyncDatabase | None = None


async def connect_to_mongo() -> AsyncDatabase:
    """Initialize PyMongo AsyncMongoClient connection pool."""
    global _client, _db
    settings = get_settings()
    if _client is None:
        _client = AsyncMongoClient(
            settings.mongodb_uri,
            serverSelectionTimeoutMS=5000,
            maxPoolSize=50,
            minPoolSize=1,
        )
        _db = _client[settings.mongodb_db_name]
        logger.info("Initialized PyMongo AsyncMongoClient for db=%s", settings.mongodb_db_name)
    return _db


async def close_mongo_connection() -> None:
    """Close PyMongo AsyncMongoClient cleanly on shutdown."""
    global _client, _db
    if _client is not None:
        await _client.close()
        _client = None
        _db = None
        logger.info("Closed PyMongo AsyncMongoClient")


def get_database() -> AsyncDatabase:
    """Return active AsyncDatabase instance."""
    if _db is None:
        raise RuntimeError("Database has not been initialized. Call connect_to_mongo() first.")
    return _db


def set_database_override(db: Any) -> None:
    """Allow test suites to inject an isolated database instance."""
    global _db
    _db = db


async def ensure_phase1_indexes(db: AsyncDatabase) -> None:
    """Create indexes and validation rules for Phase 1 collections."""
    # users
    await db["users"].create_index([("email", ASCENDING)], unique=True, name="uq_users_email")
    await db["users"].create_index(
        [("mobile_number", ASCENDING)],
        unique=True,
        partialFilterExpression={"mobile_number": {"$type": "string"}},
        name="uq_users_mobile_partial",
    )

    # auth_sessions (refresh token rotation & TTL cleanup)
    await db["auth_sessions"].create_index(
        [("expires_at", ASCENDING)], expireAfterSeconds=0, name="ttl_auth_sessions_expiry"
    )
    await db["auth_sessions"].create_index(
        [("family_id", ASCENDING)], name="idx_auth_sessions_family"
    )
    await db["auth_sessions"].create_index(
        [("refresh_token_hash", ASCENDING)], unique=True, name="uq_auth_sessions_token_hash"
    )

    # businesses
    await db["businesses"].create_index([("slug", ASCENDING)], unique=True, name="uq_businesses_slug")
    await db["businesses"].create_index([("owner_user_id", ASCENDING)], name="idx_businesses_owner")

    # branches
    await db["branches"].create_index(
        [("business_id", ASCENDING), ("code", ASCENDING)],
        unique=True,
        name="uq_branches_business_code",
    )
    await db["branches"].create_index(
        [("business_id", ASCENDING), ("status", ASCENDING)],
        name="idx_branches_business_status",
    )

    # roles
    await db["roles"].create_index(
        [("business_id", ASCENDING), ("key", ASCENDING)],
        unique=True,
        name="uq_roles_business_key",
    )

    # memberships
    await db["memberships"].create_index(
        [("user_id", ASCENDING), ("business_id", ASCENDING)],
        unique=True,
        name="uq_memberships_user_business",
    )
    await db["memberships"].create_index(
        [("business_id", ASCENDING), ("status", ASCENDING), ("role_key", ASCENDING)],
        name="idx_memberships_business_status_role",
    )

    # subscriptions
    await db["subscriptions"].create_index(
        [("business_id", ASCENDING)], unique=True, name="uq_subscriptions_business"
    )

    # audit_logs
    await db["audit_logs"].create_index(
        [("business_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_audit_business_created",
    )
    await db["audit_logs"].create_index(
        [("business_id", ASCENDING), ("entity_type", ASCENDING), ("entity_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_audit_entity",
    )
