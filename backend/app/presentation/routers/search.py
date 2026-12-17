from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from app.application.use_cases.search_by_photo import MAX_QUERY_BYTES
from ..dependencies import Cases
from ..schemas import PhotoMatchOutput

router = APIRouter(prefix="/search")


@router.post("/by-photo")
async def by_photo(
    request: Request, cases: Cases, file: UploadFile = File(...)
) -> list[PhotoMatchOutput]:
    """Listings that look like the photo. Open to guests, like the feed; the photo is not kept."""
    if cases.search_by_photo is None:  # PHOTO_SEARCH_ENABLED is off
        raise HTTPException(404, "Поиск по фото выключен")
    content = await file.read(MAX_QUERY_BYTES + 1)
    client = request.client.host if request.client else "unknown"
    return [
        PhotoMatchOutput.from_match(view, similarity)
        for view, similarity in cases.search_by_photo.execute(content, client)
    ]
