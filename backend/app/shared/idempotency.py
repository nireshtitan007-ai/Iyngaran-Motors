import hashlib
import json
from datetime import timedelta
from typing import Any

from app.core.exceptions import ConflictError
from app.shared.bson_types import to_object_id, utc_now


async def check_idempotency(
    db: Any,
    *,
    business_id: str,
    endpoint: str,
    key: str | None,
    payload: Any,
) -> dict[str, Any] | None:
    """
    Return stored response_body if the exact same idempotency key + payload was already processed.
    Raises ConflictError if the same key is reused with a different payload.
    """
    if not key:
        return None
    req_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()
    existing = await db["idempotency_records"].find_one(
        {
            "business_id": to_object_id(business_id),
            "endpoint": endpoint,
            "key": key,
        }
    )
    if not existing:
        return None
    if existing["request_hash"] != req_hash:
        raise ConflictError(
            "Idempotency-Key already used with a different request payload",
            code="idempotency_mismatch",
        )
    return existing["response_body"]


async def save_idempotency(
    db: Any,
    *,
    business_id: str,
    user_id: str,
    endpoint: str,
    key: str | None,
    payload: Any,
    status_code: int,
    response_body: dict[str, Any],
) -> None:
    if not key:
        return
    req_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()
    now = utc_now()
    await db["idempotency_records"].insert_one(
        {
            "business_id": to_object_id(business_id),
            "user_id": to_object_id(user_id),
            "key": key,
            "endpoint": endpoint,
            "request_hash": req_hash,
            "status_code": status_code,
            "response_body": response_body,
            "expires_at": now + timedelta(hours=24),
            "created_at": now,
        }
    )
