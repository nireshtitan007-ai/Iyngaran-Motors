"""Database initialization script for MongoDB Atlas collections and indexes."""

import asyncio

from app.core.database import close_mongo_connection, connect_to_mongo, ensure_phase1_indexes
from app.core.logging import get_logger

logger = get_logger("iyngaran.init_db")


async def run() -> None:
    db = await connect_to_mongo()
    await ensure_phase1_indexes(db)
    logger.info("Successfully initialized Phase 1 MongoDB indexes.")
    await close_mongo_connection()


if __name__ == "__main__":
    asyncio.run(run())
