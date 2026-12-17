"""Bootstrap a Platform Super Admin user from environment variables."""

import asyncio

from app.core.config import get_settings
from app.core.database import close_mongo_connection, connect_to_mongo, ensure_phase1_indexes
from app.core.logging import get_logger
from app.core.security import hash_password
from app.shared.bson_types import utc_now

logger = get_logger("iyngaran.seed_superadmin")


async def run() -> None:
    settings = get_settings()
    if not settings.bootstrap_superadmin_email or not settings.bootstrap_superadmin_password:
        raise RuntimeError(
            "BOOTSTRAP_SUPERADMIN_EMAIL and BOOTSTRAP_SUPERADMIN_PASSWORD must be set in .env"
        )
    db = await connect_to_mongo()
    await ensure_phase1_indexes(db)
    email_norm = settings.bootstrap_superadmin_email.strip().lower()
    existing = await db["users"].find_one({"email": email_norm})
    if existing:
        logger.info("Super admin already exists for %s", email_norm)
    else:
        now = utc_now()
        await db["users"].insert_one(
            {
                "email": email_norm,
                "mobile_number": None,
                "full_name": "Platform Super Admin",
                "password_hash": hash_password(settings.bootstrap_superadmin_password),
                "is_platform_super_admin": True,
                "status": "active",
                "last_login_at": None,
                "created_at": now,
                "updated_at": now,
            }
        )
        logger.info("Created Platform Super Admin account for %s", email_norm)
    await close_mongo_connection()


if __name__ == "__main__":
    asyncio.run(run())
