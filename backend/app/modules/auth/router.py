from fastapi import APIRouter, Depends, Request, status

from app.core.config import get_settings
from app.core.database import get_database
from app.core.dependencies import AuthenticatedUser, get_current_user
from app.core.rate_limit import limiter
from app.modules.auth.schemas import (
    LoginRequest,
    LogoutRequest,
    MeOut,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
)
from app.modules.auth.service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])
_settings = get_settings()


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(_settings.rate_limit_register)
async def register(request: Request, payload: RegisterRequest) -> dict:
    service = AuthService(get_database())
    ip = request.client.host if request.client else None
    return await service.register(payload, ip_address=ip)


@router.post("/login", response_model=TokenResponse)
@limiter.limit(_settings.rate_limit_login)
async def login(request: Request, payload: LoginRequest) -> dict:
    service = AuthService(get_database())
    ip = request.client.host if request.client else None
    return await service.login(payload, ip_address=ip)


@router.post("/refresh", response_model=TokenResponse)
async def refresh_tokens(request: Request, payload: RefreshRequest) -> dict:
    service = AuthService(get_database())
    ip = request.client.host if request.client else None
    return await service.refresh(payload.refresh_token, ip_address=ip)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    payload: LogoutRequest,
    _: AuthenticatedUser = Depends(get_current_user),
) -> None:
    service = AuthService(get_database())
    await service.logout(payload.refresh_token)


@router.get("/me", response_model=MeOut)
async def get_me(user: AuthenticatedUser = Depends(get_current_user)) -> dict:
    service = AuthService(get_database())
    return await service.get_me(user.user_id)
