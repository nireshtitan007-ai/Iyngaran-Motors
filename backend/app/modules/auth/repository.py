from typing import Any

from app.shared.bson_types import to_object_id, utc_now


class AuthRepository:
    def __init__(self, db: Any) -> None:
        self.db = db
        self.users = db["users"]
        self.sessions = db["auth_sessions"]

    async def find_user_by_email(self, email: str) -> dict[str, Any] | None:
        return await self.users.find_one({"email": email.strip().lower()})

    async def find_user_by_mobile(self, mobile_number: str) -> dict[str, Any] | None:
        return await self.users.find_one({"mobile_number": mobile_number})

    async def find_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        return await self.users.find_one({"_id": to_object_id(user_id)})

    async def create_user(self, doc: dict[str, Any]) -> dict[str, Any]:
        result = await self.users.insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    async def update_last_login(self, user_id: str) -> None:
        await self.users.update_one(
            {"_id": to_object_id(user_id)},
            {"$set": {"last_login_at": utc_now(), "updated_at": utc_now()}},
        )

    async def create_session(self, doc: dict[str, Any]) -> dict[str, Any]:
        result = await self.sessions.insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    async def find_session_by_token_hash(self, token_hash: str) -> dict[str, Any] | None:
        return await self.sessions.find_one({"refresh_token_hash": token_hash})

    async def mark_session_replaced(self, session_id: Any, replaced_by_id: Any) -> None:
        await self.sessions.update_one(
            {"_id": session_id},
            {
                "$set": {
                    "revoked_at": utc_now(),
                    "replaced_by_session_id": replaced_by_id,
                }
            },
        )

    async def revoke_family(self, family_id: str) -> None:
        await self.sessions.update_many(
            {"family_id": family_id, "revoked_at": None},
            {"$set": {"revoked_at": utc_now()}},
        )
