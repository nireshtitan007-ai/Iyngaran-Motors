from datetime import datetime, timezone
from typing import Annotated, Any

from bson import ObjectId
from bson.errors import InvalidId
from pydantic import AfterValidator, PlainSerializer, WithJsonSchema


def utc_now() -> datetime:
    """Return timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def validate_object_id(value: Any) -> str:
    """Validate an ObjectId or 24-char hex string and normalize to string."""
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, str):
        try:
            ObjectId(value)
        except InvalidId as exc:
            raise ValueError("Invalid ObjectId format") from exc
        return value
    raise ValueError("Expected ObjectId or hex string")


def to_object_id(value: str | ObjectId) -> ObjectId:
    """Convert a validated hex string or ObjectId to BSON ObjectId."""
    if isinstance(value, ObjectId):
        return value
    try:
        return ObjectId(value)
    except InvalidId as exc:
        raise ValueError(f"Invalid ObjectId: {value}") from exc


PyObjectId = Annotated[
    str,
    AfterValidator(validate_object_id),
    PlainSerializer(lambda x: str(x), return_type=str),
    WithJsonSchema({"type": "string", "example": "676123456789abcdef012345"}),
]


def serialize_doc(doc: dict[str, Any] | None) -> dict[str, Any] | None:
    """Recursively convert BSON ObjectIds in a MongoDB document into strings."""
    if doc is None:
        return None
    out: dict[str, Any] = {}
    for key, val in doc.items():
        if key == "_id":
            out["id"] = str(val)
        elif isinstance(val, ObjectId):
            out[key] = str(val)
        elif isinstance(val, list):
            out[key] = [
                serialize_doc(item)
                if isinstance(item, dict)
                else (str(item) if isinstance(item, ObjectId) else item)
                for item in val
            ]
        elif isinstance(val, dict):
            out[key] = serialize_doc(val)
        else:
            out[key] = val
    return out
