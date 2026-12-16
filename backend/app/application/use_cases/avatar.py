from pathlib import Path
from app.application.ports import AvatarStorage, UserRepository
from app.domain.entities import User
from .auth import Unauthorized


class ManageAvatar:
    def __init__(self, users: UserRepository, storage: AvatarStorage):
        self.users, self.storage = users, storage

    def upload(self, user: User, content: bytes) -> User:
        new_url = self.storage.save(user.id, content)
        old_url = user.avatar_url
        updated = self.users.update_avatar(user.id, new_url)
        if updated is None:
            self.storage.delete(new_url)
            raise Unauthorized()
        if old_url and old_url != new_url:
            self.storage.delete(old_url)
        return updated

    def delete(self, user: User) -> None:
        old_url = user.avatar_url
        if self.users.update_avatar(user.id, "") is None:
            raise Unauthorized()
        if old_url:
            self.storage.delete(old_url)

    def get_path(self, filename: str) -> Path | None:
        return self.storage.path(filename)
