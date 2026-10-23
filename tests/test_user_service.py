import json
import tempfile
import unittest
from pathlib import Path

from planner.exceptions import ConflictError, NotFoundError, ValidationError
from planner.user_service import UserService


class UserServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.db_dir = Path(self.temp_dir.name)
        self.service = UserService(db_dir=self.db_dir)

    def create_user(self, name="Atul", display_name="Atul K"):
        response = self.service.create_user(
            json.dumps({"name": name, "display_name": display_name})
        )
        return json.loads(response)["id"]

    def test_create_user_returns_id_and_persists(self):
        response = self.service.create_user(
            json.dumps({"name": "Atul", "display_name": "Atul K"})
        )

        self.assertIsInstance(response, str)
        user_id = json.loads(response)["id"]
        self.assertTrue(user_id)
        self.assertTrue((self.db_dir / "users.json").exists())

        stored = json.loads((self.db_dir / "users.json").read_text(encoding="utf-8"))
        self.assertEqual(stored[0]["id"], user_id)
        self.assertEqual(stored[0]["name"], "Atul")

    def test_list_users_returns_public_fields(self):
        self.create_user("Atul", "Atul K")
        self.create_user("Riya", "Riya S")

        users = json.loads(self.service.list_users())

        self.assertEqual([user["name"] for user in users], ["Atul", "Riya"])
        self.assertEqual(
            set(users[0]),
            {"id", "name", "display_name", "creation_time"},
        )

    def test_duplicate_user_name_is_rejected_case_insensitively(self):
        self.create_user("Atul")

        with self.assertRaises(ConflictError):
            self.create_user("atul")

    def test_create_user_validates_required_fields_and_limits(self):
        with self.assertRaises(ValidationError):
            self.service.create_user(json.dumps({"name": "Atul"}))

        with self.assertRaises(ValidationError):
            self.create_user(name="x" * 65)

        with self.assertRaises(ValidationError):
            self.create_user(name="Atul", display_name="x" * 65)

    def test_invalid_json_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.service.create_user("{")

        with self.assertRaises(ValidationError):
            self.service.create_user("[]")

    def test_describe_user_and_unknown_id(self):
        user_id = self.create_user()

        user = json.loads(self.service.describe_user(json.dumps({"id": user_id})))
        self.assertEqual(user["id"], user_id)
        self.assertEqual(user["display_name"], "Atul K")

        with self.assertRaises(NotFoundError):
            self.service.describe_user(json.dumps({"id": "missing"}))

    def test_update_display_name_is_persisted(self):
        user_id = self.create_user()

        updated = json.loads(
            self.service.update_user(
                json.dumps({"id": user_id, "user": {"display_name": "Atul Kevat"}})
            )
        )

        self.assertEqual(updated["display_name"], "Atul Kevat")
        self.assertEqual(
            json.loads(self.service.describe_user(json.dumps({"id": user_id})))[
                "display_name"
            ],
            "Atul Kevat",
        )

    def test_user_name_cannot_be_updated(self):
        user_id = self.create_user()

        with self.assertRaises(ValidationError):
            self.service.update_user(
                json.dumps({"id": user_id, "user": {"name": "Someone Else"}})
            )

    def test_update_display_name_follows_the_128_character_docstring(self):
        user_id = self.create_user()

        result = self.service.update_user(
            json.dumps({"id": user_id, "user": {"display_name": "x" * 128}})
        )
        self.assertEqual(len(json.loads(result)["display_name"]), 128)

        with self.assertRaises(ValidationError):
            self.service.update_user(
                json.dumps({"id": user_id, "user": {"display_name": "x" * 129}})
            )

    def test_update_requires_an_updatable_field(self):
        user_id = self.create_user()

        with self.assertRaises(ValidationError):
            self.service.update_user(json.dumps({"id": user_id, "user": {}}))

    def test_get_user_teams_includes_member_and_admin_teams(self):
        user_id = self.create_user()
        teams = [
            {
                "id": "team-admin",
                "name": "Admin Team",
                "description": "Admin",
                "creation_time": "2026-01-01T00:00:00+00:00",
                "admin": user_id,
                "members": [],
            },
            {
                "id": "team-member",
                "name": "Member Team",
                "description": "Member",
                "creation_time": "2026-01-02T00:00:00+00:00",
                "admin": "someone-else",
                "members": [user_id],
            },
            {
                "id": "team-other",
                "name": "Other Team",
                "description": "Other",
                "creation_time": "2026-01-03T00:00:00+00:00",
                "admin": "someone-else",
                "members": [],
            },
        ]
        (self.db_dir / "teams.json").write_text(json.dumps(teams), encoding="utf-8")

        result = json.loads(self.service.get_user_teams(json.dumps({"id": user_id})))

        self.assertEqual([team["id"] for team in result], ["team-admin", "team-member"])

    def test_get_user_teams_returns_empty_list_without_teams(self):
        user_id = self.create_user()

        result = json.loads(self.service.get_user_teams(json.dumps({"id": user_id})))

        self.assertEqual(result, [])

    def test_data_survives_a_new_service_instance(self):
        user_id = self.create_user()
        restarted = UserService(db_dir=self.db_dir)

        users = json.loads(restarted.list_users())

        self.assertEqual([user["id"] for user in users], [user_id])


if __name__ == "__main__":
    unittest.main()
