from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from ..dependencies import Cases, CurrentUser
from ..schemas import UserOutput

MAX_READ_BYTES = 2 * 1024 * 1024 + 1

router = APIRouter(prefix="/users")


@router.put("/me/avatar")
async def upload_avatar(
    cases: Cases,
    user: CurrentUser,
    file: UploadFile = File(...),
) -> UserOutput:
    content = await file.read(MAX_READ_BYTES)
    updated = cases.avatar.upload(user, content)
    return UserOutput.from_user(updated)


@router.delete("/me/avatar", status_code=204)
def delete_avatar(cases: Cases, user: CurrentUser) -> None:
    cases.avatar.delete(user)


@router.get("/avatars/{filename}")
def read_avatar(filename: str, cases: Cases) -> FileResponse:
    path = cases.avatar.get_path(filename)
    if path is None:
        raise HTTPException(404, "Аватар не найден")
    return FileResponse(path, headers={"Cache-Control": "public, max-age=86400"})
