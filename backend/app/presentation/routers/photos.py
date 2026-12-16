from fastapi import APIRouter, File, HTTPException, Response, UploadFile
from app.application.use_cases.upload_photo import MAX_PHOTO_BYTES
from ..dependencies import Cases, CurrentUser
from ..schemas import PhotoOutput

router = APIRouter(prefix="/photos")


@router.post("", status_code=201)
async def upload(cases: Cases, user: CurrentUser, file: UploadFile = File(...)) -> PhotoOutput:
    # One byte over the limit is enough to reject the file without reading all of it.
    content = await file.read(MAX_PHOTO_BYTES + 1)
    return PhotoOutput(photo_url=cases.photos.save(user.id, content))


@router.get("/{name}")
def read_photo(name: str, cases: Cases) -> Response:
    photo = cases.photos.get(name)
    if photo is None:
        raise HTTPException(404, "Фото не найдено")
    return Response(
        photo.content,
        media_type=photo.media_type,
        headers={
            # The name is a random UUID and the content never changes.
            "Cache-Control": "public, max-age=31536000, immutable",
            "X-Content-Type-Options": "nosniff",
        },
    )
