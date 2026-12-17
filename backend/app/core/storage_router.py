from fastapi import APIRouter, Query, Request, Response

from app.core.exceptions import AppError
from app.core.storage import LocalPrivateStorage, get_storage_backend

router = APIRouter(prefix="/storage", tags=["Private Storage"])


@router.get("/local-download")
async def local_signed_download(
    path: str = Query(...),
    expires: int = Query(...),
    sig: str = Query(...),
) -> Response:
    backend = get_storage_backend()
    if not isinstance(backend, LocalPrivateStorage):
        raise AppError("Local signed endpoint disabled when cloud storage is active", status_code=404)
    LocalPrivateStorage.verify_token(path, expires, sig)
    data = await backend.read_bytes(path)
    media_type = "application/pdf" if path.lower().endswith(".pdf") else "application/octet-stream"
    if path.lower().endswith((".jpg", ".jpeg")):
        media_type = "image/jpeg"
    elif path.lower().endswith(".png"):
        media_type = "image/png"
    elif path.lower().endswith(".webp"):
        media_type = "image/webp"
    return Response(content=data, media_type=media_type)


@router.put("/local-upload")
async def local_signed_upload(
    request: Request,
    path: str = Query(...),
    expires: int = Query(...),
    sig: str = Query(...),
) -> dict[str, str]:
    backend = get_storage_backend()
    if not isinstance(backend, LocalPrivateStorage):
        raise AppError("Local signed endpoint disabled when cloud storage is active", status_code=404)
    LocalPrivateStorage.verify_token(path, expires, sig)
    body = await request.body()
    content_type = request.headers.get("content-type", "application/octet-stream")
    await backend.save_bytes_direct(path, body, content_type)
    return {"status": "uploaded", "path": path}
