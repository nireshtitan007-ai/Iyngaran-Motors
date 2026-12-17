from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.shared.bson_types import PyObjectId


class RoleOut(BaseModel):
    id: str
    business_id: str
    key: str
    name: str
    is_system_template: bool
    permissions: list[str]
    created_at: datetime
    updated_at: datetime


class RolePermissionsUpdate(BaseModel):
    permissions: list[str] = Field(min_length=1)


class PermissionOverrides(BaseModel):
    grant: list[str] = Field(default_factory=list)
    revoke: list[str] = Field(default_factory=list)


class MemberCreateRequest(BaseModel):
    email: EmailStr
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    role_key: str = Field(min_length=2, max_length=50)
    branch_ids: list[PyObjectId] = Field(default_factory=list)
    temporary_password: str | None = Field(default=None, min_length=8, max_length=128)


class MemberUpdateRequest(BaseModel):
    role_key: str | None = None
    branch_ids: list[PyObjectId] | None = None
    permission_overrides: PermissionOverrides | None = None
    status: Literal["active", "suspended"] | None = None


class MemberOut(BaseModel):
    id: str
    business_id: str
    user_id: str
    user_email: str
    user_full_name: str
    role_id: str
    role_key: str
    branch_ids: list[str]
    permission_overrides: PermissionOverrides
    status: str
    created_at: datetime
    updated_at: datetime
