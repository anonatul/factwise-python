from pathlib import Path
from typing import Any

from team_base import TeamBase

from .exceptions import ConflictError, NotFoundError, ValidationError
from .storage import JsonCollection, default_db_dir
from .validation import (
    clean_id,
    clean_string,
    clean_text,
    decode_json_object,
    new_id,
    now_iso,
    require_fields,
    to_json,
)

MAX_TEAM_MEMBERS = 50


class TeamService(TeamBase):
    """Concrete team API backed by JSON files under db/."""

    def __init__(self, db_dir: str | Path | None = None):
        base_dir = Path(db_dir) if db_dir is not None else default_db_dir()
        self.users = JsonCollection(base_dir / "users.json")
        self.teams = JsonCollection(base_dir / "teams.json")

    def create_team(self, request: str) -> str:
        data = decode_json_object(request)
        require_fields(data, "name", "description", "admin")

        name = clean_string(data["name"], "name", 64)
        description = clean_text(data["description"], "description", 128)
        admin_id = clean_id(data["admin"], "admin")

        if self.users.find_by_id(admin_id) is None:
            raise NotFoundError(f"user '{admin_id}' not found")

        with self.teams.transaction() as teams:
            if self._name_taken(teams, name):
                raise ConflictError(f"team name '{name}' is already taken")

            team = {
                "id": new_id(),
                "name": name,
                "description": description,
                "creation_time": now_iso(),
                "admin": admin_id,
                # The docs never say the admin is automatically a member.
                "members": [],
            }
            teams.append(team)

        return to_json({"id": team["id"]})

    def list_teams(self) -> str:
        teams = self.teams.all()
        teams.sort(key=lambda team: (team.get("creation_time", ""), team.get("id", "")))
        return to_json([self._public_team(team) for team in teams])

    def describe_team(self, request: str) -> str:
        data = decode_json_object(request)
        require_fields(data, "id")
        team_id = clean_id(data["id"])

        team = self.teams.find_by_id(team_id)
        if team is None:
            raise NotFoundError(f"team '{team_id}' not found")

        return to_json(self._public_team(team))

    def update_team(self, request: str) -> str:
        data = decode_json_object(request)
        require_fields(data, "id", "team")

        team_id = clean_id(data["id"])
        updates = data["team"]
        if not isinstance(updates, dict):
            raise ValidationError("team must be a JSON object")

        if not any(field in updates for field in ("name", "description", "admin")):
            raise ValidationError(
                "at least one of name, description, or admin is required"
            )

        admin_id = None
        if "admin" in updates:
            admin_id = clean_id(updates["admin"], "admin")
            if self.users.find_by_id(admin_id) is None:
                raise NotFoundError(f"user '{admin_id}' not found")

        with self.teams.transaction() as teams:
            team = self._find_by_id(teams, team_id)
            if team is None:
                raise NotFoundError(f"team '{team_id}' not found")

            if "name" in updates:
                name = clean_string(updates["name"], "name", 64)
                if self._name_taken(teams, name, exclude_id=team_id):
                    raise ConflictError(f"team name '{name}' is already taken")
                team["name"] = name

            if "description" in updates:
                team["description"] = clean_text(
                    updates["description"], "description", 128
                )

            if "admin" in updates:
                team["admin"] = admin_id

            updated = dict(team)

        return to_json(self._public_team(updated))

    def add_users_to_team(self, request: str) -> str:
        data = decode_json_object(request)
        require_fields(data, "id", "users")

        team_id = clean_id(data["id"])
        user_ids = self._clean_user_ids(data["users"])

        users_by_id = self._users_by_id()
        missing = [user_id for user_id in user_ids if user_id not in users_by_id]
        if missing:
            raise NotFoundError(f"user '{missing[0]}' not found")

        with self.teams.transaction() as teams:
            team = self._find_by_id(teams, team_id)
            if team is None:
                raise NotFoundError(f"team '{team_id}' not found")

            members = self._members(team)
            new_ids = [user_id for user_id in user_ids if user_id not in members]

            if len(members) + len(new_ids) > MAX_TEAM_MEMBERS:
                raise ConflictError(
                    f"a team cannot have more than {MAX_TEAM_MEMBERS} members"
                )

            members.extend(new_ids)
            team["members"] = members
            result = list(members)

        return to_json({"id": team_id, "members": result})

    def remove_users_from_team(self, request: str) -> str:
        data = decode_json_object(request)
        require_fields(data, "id", "users")

        team_id = clean_id(data["id"])
        user_ids = self._clean_user_ids(data["users"])

        users_by_id = self._users_by_id()
        missing = [user_id for user_id in user_ids if user_id not in users_by_id]
        if missing:
            raise NotFoundError(f"user '{missing[0]}' not found")

        with self.teams.transaction() as teams:
            team = self._find_by_id(teams, team_id)
            if team is None:
                raise NotFoundError(f"team '{team_id}' not found")

            removed = set(user_ids)
            team["members"] = [
                user_id for user_id in self._members(team) if user_id not in removed
            ]
            result = list(team["members"])

        return to_json({"id": team_id, "members": result})

    def list_team_users(self, request: str) -> str:
        data = decode_json_object(request)
        require_fields(data, "id")
        team_id = clean_id(data["id"])

        team = self.teams.find_by_id(team_id)
        if team is None:
            raise NotFoundError(f"team '{team_id}' not found")

        users_by_id = self._users_by_id()
        result = []
        for user_id in self._members(team):
            user = users_by_id.get(user_id)
            if user is not None:
                result.append(
                    {
                        "id": user.get("id"),
                        "name": user.get("name"),
                        "display_name": user.get("display_name"),
                    }
                )

        return to_json(result)

    @staticmethod
    def _clean_user_ids(raw: Any) -> list[str]:
        if not isinstance(raw, list):
            raise ValidationError("users must be a JSON list")

        user_ids = []
        seen = set()
        for value in raw:
            user_id = clean_id(value, "users[]")
            if user_id not in seen:
                seen.add(user_id)
                user_ids.append(user_id)

        return user_ids

    def _users_by_id(self) -> dict[str, dict]:
        return {
            user["id"]: user for user in self.users.all() if user.get("id")
        }

    @staticmethod
    def _find_by_id(teams: list[dict], team_id: str) -> dict | None:
        return next((team for team in teams if team.get("id") == team_id), None)

    @staticmethod
    def _name_taken(
        teams: list[dict], name: str, *, exclude_id: str | None = None
    ) -> bool:
        for team in teams:
            existing_name = team.get("name")
            if (
                team.get("id") != exclude_id
                and isinstance(existing_name, str)
                and existing_name.casefold() == name.casefold()
            ):
                return True
        return False

    @staticmethod
    def _members(team: dict) -> list[str]:
        members = team.get("members")
        return list(members) if isinstance(members, list) else []

    @staticmethod
    def _public_team(team: dict) -> dict:
        return {
            "id": team.get("id"),
            "name": team.get("name"),
            "description": team.get("description"),
            "creation_time": team.get("creation_time"),
            "admin": team.get("admin"),
        }
