import re
import secrets
from datetime import timedelta
from typing import Any

from bson import ObjectId

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, ConflictError
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.modules.audit.service import AuditService
from app.modules.auth.repository import AuthRepository
from app.modules.auth.schemas import LoginRequest, RegisterRequest
from app.shared.bson_types import serialize_doc, to_object_id, utc_now


def normalize_mobile(mobile: str | None) -> str | None:
    if not mobile:
        return None
    digits = re.sub(r"\D", "", mobile)
    if len(digits) == 10:
        return f"+91{digits}"
    if len(digits) == 12 and digits.startswith("91"):
        return f"+{digits}"
    return f"+{digits}" if digits else None


class AuthService:
    def __init__(self, db: Any) -> None:
        self.db = db
        self.repo = AuthRepository(db)
        self.audit = AuditService(db)

    async def register(
        self, payload: RegisterRequest, ip_address: str | None = None
    ) -> dict[str, Any]:
        email_norm = payload.email.strip().lower()
        if await self.repo.find_user_by_email(email_norm):
            raise ConflictError("An account with this email already exists", code="email_exists")

        mobile_norm = normalize_mobile(payload.mobile_number)
        if mobile_norm and await self.repo.find_user_by_mobile(mobile_norm):
            raise ConflictError(
                "An account with this mobile number already exists", code="mobile_exists"
            )

        now = utc_now()
        user_doc = {
            "email": email_norm,
            "mobile_number": mobile_norm,
            "full_name": payload.full_name.strip(),
            "password_hash": hash_password(payload.password),
            "is_platform_super_admin": False,
            "status": "active",
            "last_login_at": now,
            "created_at": now,
            "updated_at": now,
        }
        created = await self.repo.create_user(user_doc)
        await self.audit.log_event(
            business_id=None,
            actor_user_id=str(created["_id"]),
            actor_role_key="user",
            action="auth.registered",
            entity_type="user",
            entity_id=str(created["_id"]),
            ip_address=ip_address,
        )
        return await self._issue_session_tokens(created, device_info="web/register", ip_address=ip_address)

    async def login(
        self, payload: LoginRequest, ip_address: str | None = None
    ) -> dict[str, Any]:
        email_norm = payload.email.strip().lower()
        user_doc = await self.repo.find_user_by_email(email_norm)
        if not user_doc or not verify_password(payload.password, user_doc["password_hash"]):
            if user_doc:
                await self.audit.log_event(
                    business_id=None,
                    actor_user_id=str(user_doc["_id"]),
                    actor_role_key="user",
                    action="auth.login_failed",
                    entity_type="user",
                    entity_id=str(user_doc["_id"]),
                    ip_address=ip_address,
                )
            raise AuthenticationError("Invalid email or password")

        if user_doc.get("status") != "active":
            raise AuthenticationError("Account is suspended or inactive")

        await self.repo.update_last_login(str(user_doc["_id"]))
        await self.audit.log_event(
            business_id=None,
            actor_user_id=str(user_doc["_id"]),
            actor_role_key="user",
            action="auth.login_succeeded",
            entity_type="user",
            entity_id=str(user_doc["_id"]),
            ip_address=ip_address,
        )
        return await self._issue_session_tokens(
            user_doc, device_info=payload.device_info, ip_address=ip_address
        )

    async def refresh(
        self, raw_refresh_token: str, ip_address: str | None = None
    ) -> dict[str, Any]:
        token_digest = hash_token(raw_refresh_token)
        session_doc = await self.repo.find_session_by_token_hash(token_digest)
        if not session_doc:
            raise AuthenticationError("Invalid refresh token", code="invalid_refresh_token")

        # Token reuse detection: if an already-revoked token is replayed, revoke the entire family
        if session_doc.get("revoked_at") is not None:
            await self.repo.revoke_family(session_doc["family_id"])
            raise AuthenticationError(
                "Refresh token reuse detected; session family revoked",
                code="token_reuse_detected",
            )

        expires_at = session_doc["expires_at"]
        if expires_at.tzinfo is None:
            from datetime import timezone

            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= utc_now():
            raise AuthenticationError("Refresh token expired", code="refresh_token_expired")

        user_doc = await self.repo.find_user_by_id(str(session_doc["user_id"]))
        if not user_doc or user_doc.get("status") != "active":
            raise AuthenticationError("User account inactive or missing")

        new_session_id = ObjectId()
        new_raw_refresh = generate_refresh_token()
        settings = get_settings()
        now = utc_now()
        new_session_doc = {
            "_id": new_session_id,
            "user_id": user_doc["_id"],
            "family_id": session_doc["family_id"],
            "refresh_token_hash": hash_token(new_raw_refresh),
            "device_info": session_doc.get("device_info"),
            "ip_address": ip_address,
            "expires_at": now + timedelta(days=settings.refresh_token_expire_days),
            "revoked_at": None,
            "replaced_by_session_id": None,
            "created_at": now,
        }
        await self.repo.create_session(new_session_doc)
        await self.repo.mark_session_replaced(session_doc["_id"], new_session_id)

        access_token, expires_in = create_access_token(
            user_id=str(user_doc["_id"]),
            is_platform_super_admin=bool(user_doc.get("is_platform_super_admin", False)),
        )
        return {
            "access_token": access_token,
            "refresh_token": new_raw_refresh,
            "token_type": "bearer",
            "expires_in": expires_in,
            "user": self._public_user(user_doc),
        }

    async def logout(self, raw_refresh_token: str) -> None:
        token_digest = hash_token(raw_refresh_token)
        session_doc = await self.repo.find_session_by_token_hash(token_digest)
        if session_doc:
            await self.repo.revoke_family(session_doc["family_id"])

    async def get_me(self, user_id: str) -> dict[str, Any]:
        user_doc = await self.repo.find_user_by_id(user_id)
        if not user_doc:
            raise AuthenticationError("User not found")

        memberships_cursor = self.db["memberships"].find(
            {"user_id": to_object_id(user_id), "status": "active"}
        )
        memberships = await memberships_cursor.to_list(length=100)
        business_ids = [m["business_id"] for m in memberships]
        businesses_by_id: dict[str, dict[str, Any]] = {}
        if business_ids:
            biz_cursor = self.db["businesses"].find(
                {"_id": {"$in": business_ids}, "status": "active"}
            )
            for b in await biz_cursor.to_list(length=100):
                businesses_by_id[str(b["_id"])] = b

        summary = []
        for m in memberships:
            biz = businesses_by_id.get(str(m["business_id"]))
            if not biz:
                continue
            summary.append(
                {
                    "business_id": str(biz["_id"]),
                    "business_name": biz["name"],
                    "business_slug": biz["slug"],
                    "role_key": m["role_key"],
                    "branch_ids": [str(bid) for bid in m.get("branch_ids", [])],
                    "status": m["status"],
                }
            )

        return {"user": self._public_user(user_doc), "memberships": summary}

    async def _issue_session_tokens(
        self,
        user_doc: dict[str, Any],
        device_info: str | None = None,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        settings = get_settings()
        raw_refresh = generate_refresh_token()
        family_id = secrets.token_hex(16)
        now = utc_now()
        session_doc = {
            "user_id": user_doc["_id"],
            "family_id": family_id,
            "refresh_token_hash": hash_token(raw_refresh),
            "device_info": device_info,
            "ip_address": ip_address,
            "expires_at": now + timedelta(days=settings.refresh_token_expire_days),
            "revoked_at": None,
            "replaced_by_session_id": None,
            "created_at": now,
        }
        await self.repo.create_session(session_doc)
        access_token, expires_in = create_access_token(
            user_id=str(user_doc["_id"]),
            is_platform_super_admin=bool(user_doc.get("is_platform_super_admin", False)),
        )
        return {
            "access_token": access_token,
            "refresh_token": raw_refresh,
            "token_type": "bearer",
            "expires_in": expires_in,
            "user": self._public_user(user_doc),
        }

    @staticmethod
    def _public_user(user_doc: dict[str, Any]) -> dict[str, Any]:
        serialized = serialize_doc(user_doc) or {}
        serialized.pop("password_hash", None)
        return serialized
