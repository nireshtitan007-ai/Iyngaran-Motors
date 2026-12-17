import logging
import re
from typing import Any

SENSITIVE_KEYS = {
    "password",
    "password_hash",
    "access_token",
    "refresh_token",
    "authorization",
    "secret",
    "jwt_access_secret",
    "jwt_refresh_secret",
    "mongodb_uri",
    "supabase_service_role_key",
}


def redact_dict(data: Any) -> Any:
    """Recursively mask sensitive fields before logging."""
    if isinstance(data, dict):
        return {
            k: ("***REDACTED***" if k.lower() in SENSITIVE_KEYS else redact_dict(v))
            for k, v in data.items()
        }
    if isinstance(data, list):
        return [redact_dict(item) for item in data]
    if isinstance(data, str):
        # Redact bearer tokens or mongodb URIs if accidentally interpolated into strings
        masked = re.sub(r"Bearer\s+[A-Za-z0-9\-_\.]+", "Bearer ***", data, flags=re.IGNORECASE)
        masked = re.sub(r"mongodb(\+srv)?://[^\s]+", "mongodb://***", masked, flags=re.IGNORECASE)
        return masked
    return data


def get_logger(name: str = "iyngaran") -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger
