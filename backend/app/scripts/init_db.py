"""Database initialization script for MongoDB Atlas collections and indexes."""

import asyncio

from app.core.database import (
    close_mongo_connection,
    connect_to_mongo,
    ensure_phase1_indexes,
    ensure_phase2_and_audit_indexes,
    ensure_phase3_indexes,
    ensure_phase4_indexes,
    ensure_phase5_6_indexes,
)
from app.core.logging import get_logger

logger = get_logger("iyngaran.init_db")


async def run() -> None:
    db = await connect_to_mongo()
    await ensure_phase1_indexes(db)
    await ensure_phase2_and_audit_indexes(db)
    await ensure_phase3_indexes(db)
    await ensure_phase4_indexes(db)
    await ensure_phase5_6_indexes(db)
    logger.info("Successfully initialized all MongoDB indexes (Phases 1-6).")
    await close_mongo_connection()


if __name__ == "__main__":
    asyncio.run(run())
