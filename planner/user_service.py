from pathlib import Path

from user_base import UserBase

from .exceptions import ConflictError, NotFoundError, ValidationError
from .storage import JsonCollection, default_db_dir
from .validation import (
    clean_id,
    clean_string,
    decode_json_object,
    new_id,
    now_iso,
    require_fields,
    to_json,
)


class UserService(UserBase):
    """Concrete user API backed by JSON files under db/."""

    def __init__(self, db_dir: str | Path | None = None):
        base_dir = Path(db_dir) if db_dir is not None else default_db_dir()
        self.users = JsonCollection(base_dir / "users.json")
        self.teams = JsonCollection(base_dir / "teams.json")

    def create_user(self, request: str) -> str:
        data = decode_json_object(request)
        require_fields(data, "name", "display_name")

        name = clean_string(data["name"], "name", 64)
        display_name = clean_string(data["display_name"], "display_name", 64)

        with self.users.transaction() as users:
            if any(user.get("name", "").casefold() == name.casefold() for user in users):
                raise ConflictError(f"user name '{name}' is already taken")

            user = {
                "id": new_id(),
                "name": name,
                "display_name": display_name,
                "creation_time": now_iso(),
            }
            users.append(user)

        return to_json({"id": user["id"]})

    def list_users(self) -> str:
        users = self.users.all()
        users.sort(key=lambda user: (user.get("creation_time", ""), user.get("id", "")))
        return to_json([self._public_user(user) for user in users])

    def describe_user(self, request: str) -> str:
        data = decode_json_object(request)
        require_fields(data, "id")
        user_id = clean_id(data["id"])

        user = self.users.find_by_id(user_id)
        if user is None:
            raise NotFoundError(f"user '{user_id}' not found")

        return to_json(self._public_user(user))

    def update_user(self, request: str) -> str:
        data = decode_json_object(request)
        require_fields(data, "id", "user")

        user_id = clean_id(data["id"])
        updates = data["user"]
        if not isinstance(updates, dict):
            raise ValidationError("user must be a JSON object")

        if not any(field in updates for field in ("name", "display_name")):
            raise ValidationError("at least one of name or display_name is required")

        with self.users.transaction() as users:
            user = self._find_by_id(users, user_id)
            if user is None:
                raise NotFoundError(f"user '{user_id}' not found")

            if "name" in updates:
                requested_name = clean_string(updates["name"], "name", 64)
                if requested_name != user["name"]:
                    raise ValidationError("user name cannot be updated")

            if "display_name" in updates:
                # The update docstring allows up to 128 characters here, even
                # though create_user caps display_name at 64.
                user["display_name"] = clean_string(
                    updates["display_name"], "display_name", 128
                )

            updated = dict(user)

        return to_json(self._public_user(updated))

    def get_user_teams(self, request: str) -> str:
        data = decode_json_object(request)
        require_fields(data, "id")
        user_id = clean_id(data["id"])

        if self.users.find_by_id(user_id) is None:
            raise NotFoundError(f"user '{user_id}' not found")

        summaries = []
        for team in self.teams.all():
            members = team.get("members", [])
            is_member = isinstance(members, list) and user_id in members
            is_admin = team.get("admin") == user_id
            if is_member or is_admin:
                summaries.append(
                    {
                        "id": team.get("id"),
                        "name": team.get("name"),
                        "description": team.get("description"),
                        "creation_time": team.get("creation_time"),
                    }
                )

        summaries.sort(
            key=lambda team: (team.get("creation_time", ""), team.get("id", ""))
        )
        return to_json(summaries)

    @staticmethod
    def _find_by_id(users: list[dict], user_id: str) -> dict | None:
        return next((user for user in users if user.get("id") == user_id), None)

    @staticmethod
    def _public_user(user: dict) -> dict:
        return {
            "id": user.get("id"),
            "name": user.get("name"),
            "display_name": user.get("display_name"),
            "creation_time": user.get("creation_time"),
        }
