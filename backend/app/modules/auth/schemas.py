from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    mobile_number: str | None = Field(default=None, min_length=8, max_length=20)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    device_info: str | None = Field(default=None, max_length=200)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=16)


class LogoutRequest(BaseModel):
    refresh_token: str = Field(min_length=16)


class BusinessMembershipSummary(BaseModel):
    business_id: str
    business_name: str
    business_slug: str
    role_key: str
    branch_ids: list[str]
    status: str


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    mobile_number: str | None = None
    is_platform_super_admin: bool
    status: str
    created_at: datetime


class MeOut(BaseModel):
    user: UserOut
    memberships: list[BusinessMembershipSummary]


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut
