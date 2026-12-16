from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from ..dependencies import Cases, CurrentUser
from ..schemas import PhotoOutput

MAX_READ_BYTES = 5 * 1024 * 1024 + 1

router = APIRouter(prefix="/photos")


@router.post("", status_code=201)
async def upload(
    cases: Cases,
    user: CurrentUser,
    file: UploadFile = File(...),
) -> PhotoOutput:
    content = await file.read(MAX_READ_BYTES)
    return PhotoOutput(photo_url=cases.photos.save(content, file.content_type or ""))


@router.get("/{filename}")
def read_photo(filename: str, cases: Cases) -> FileResponse:
    path = cases.photos.get_path(filename)
    if path is None:
        raise HTTPException(404, "Фото не найдено")
    return FileResponse(path, headers={"Cache-Control": "public, max-age=86400"})
