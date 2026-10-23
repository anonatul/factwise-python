import json
import tempfile
import unittest
from pathlib import Path

from planner.exceptions import ConflictError, NotFoundError, ValidationError
from planner.team_service import TeamService
from planner.user_service import UserService


class TeamServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.db_dir = Path(self.temp_dir.name)
        self.users = UserService(db_dir=self.db_dir)
        self.teams = TeamService(db_dir=self.db_dir)
        self.user_seq = 0

    def create_user(self, name=None, display_name=None):
        self.user_seq += 1
        name = name or f"User {self.user_seq}"
        display_name = display_name or name
        response = self.users.create_user(
            json.dumps({"name": name, "display_name": display_name})
        )
        return json.loads(response)["id"]

    def create_team(self, name="Alpha", description="First team", admin=None):
        if admin is None:
            admin = self.create_user()
        response = self.teams.create_team(
            json.dumps(
                {"name": name, "description": description, "admin": admin}
            )
        )
        return json.loads(response)["id"]

    def test_create_list_and_describe_team(self):
        admin_id = self.create_user("Admin", "Admin User")
        team_id = self.create_team("Alpha", "First team", admin_id)

        teams = json.loads(self.teams.list_teams())
        self.assertEqual(len(teams), 1)
        self.assertEqual(
            set(teams[0]),
            {"id", "name", "description", "creation_time", "admin"},
        )
        self.assertEqual(teams[0]["id"], team_id)
        self.assertEqual(teams[0]["name"], "Alpha")
        self.assertEqual(teams[0]["description"], "First team")
        self.assertEqual(teams[0]["admin"], admin_id)
        self.assertTrue(teams[0]["creation_time"])

        described = json.loads(
            self.teams.describe_team(json.dumps({"id": team_id}))
        )
        self.assertEqual(described, teams[0])

    def test_admin_is_not_automatically_a_member(self):
        admin_id = self.create_user("Admin")
        team_id = self.create_team(admin=admin_id)

        members = json.loads(
            self.teams.list_team_users(json.dumps({"id": team_id}))
        )

        self.assertEqual(members, [])

    def test_duplicate_team_name_is_case_insensitive(self):
        admin_id = self.create_user("Admin")
        self.create_team("Alpha", "First", admin_id)

        with self.assertRaises(ConflictError):
            self.create_team("alpha", "Second", admin_id)

    def test_team_name_and_description_limits(self):
        admin_id = self.create_user("Admin")

        team_id = self.create_team("x" * 64, "y" * 128, admin_id)
        self.assertTrue(team_id)

        with self.assertRaises(ValidationError):
            self.create_team("x" * 65, "Description", admin_id)

        with self.assertRaises(ValidationError):
            self.create_team("Another Team", "y" * 129, admin_id)

    def test_description_may_be_empty(self):
        admin_id = self.create_user("Admin")
        team_id = self.create_team("Alpha", "", admin_id)

        described = json.loads(
            self.teams.describe_team(json.dumps({"id": team_id}))
        )
        self.assertEqual(described["description"], "")

    def test_team_admin_must_exist(self):
        with self.assertRaises(NotFoundError):
            self.create_team("Alpha", "First", "missing-user")

    def test_update_team_fields(self):
        admin_id = self.create_user("Admin")
        next_admin_id = self.create_user("Next Admin")
        team_id = self.create_team("Alpha", "First", admin_id)

        result = json.loads(
            self.teams.update_team(
                json.dumps(
                    {
                        "id": team_id,
                        "team": {
                            "name": "Alpha Updated",
                            "description": "Updated",
                            "admin": next_admin_id,
                        },
                    }
                )
            )
        )

        self.assertEqual(result["name"], "Alpha Updated")
        self.assertEqual(result["description"], "Updated")
        self.assertEqual(result["admin"], next_admin_id)

        described = json.loads(
            self.teams.describe_team(json.dumps({"id": team_id}))
        )
        self.assertEqual(described["name"], "Alpha Updated")
        self.assertEqual(described["description"], "Updated")
        self.assertEqual(described["admin"], next_admin_id)

    def test_update_team_name_must_remain_unique(self):
        admin_id = self.create_user("Admin")
        first_id = self.create_team("Alpha", "First", admin_id)
        self.create_team("Beta", "Second", admin_id)

        with self.assertRaises(ConflictError):
            self.teams.update_team(
                json.dumps({"id": first_id, "team": {"name": "beta"}})
            )

        # Keeping the same name is not a conflict with itself.
        result = json.loads(
            self.teams.update_team(
                json.dumps({"id": first_id, "team": {"name": "Alpha"}})
            )
        )
        self.assertEqual(result["name"], "Alpha")

    def test_update_team_validates_input(self):
        admin_id = self.create_user("Admin")
        team_id = self.create_team("Alpha", "First", admin_id)

        with self.assertRaises(ValidationError):
            self.teams.update_team(json.dumps({"id": team_id, "team": {}}))

        with self.assertRaises(NotFoundError):
            self.teams.update_team(
                json.dumps({"id": team_id, "team": {"admin": "missing-user"}})
            )

        with self.assertRaises(NotFoundError):
            self.teams.update_team(
                json.dumps(
                    {"id": "missing-team", "team": {"description": "Updated"}}
                )
            )

    def test_update_team_description_may_be_empty(self):
        admin_id = self.create_user("Admin")
        team_id = self.create_team("Alpha", "First", admin_id)

        result = json.loads(
            self.teams.update_team(
                json.dumps({"id": team_id, "team": {"description": ""}})
            )
        )

        self.assertEqual(result["description"], "")

    def test_add_and_list_team_users(self):
        admin_id = self.create_user("Admin")
        member_id = self.create_user("Riya", "Riya S")
        second_member_id = self.create_user("Sam", "Sam T")
        team_id = self.create_team("Alpha", "First", admin_id)

        response = json.loads(
            self.teams.add_users_to_team(
                json.dumps({"id": team_id, "users": [member_id, second_member_id]})
            )
        )
        self.assertEqual(response["members"], [member_id, second_member_id])

        members = json.loads(
            self.teams.list_team_users(json.dumps({"id": team_id}))
        )
        self.assertEqual(
            members,
            [
                {"id": member_id, "name": "Riya", "display_name": "Riya S"},
                {"id": second_member_id, "name": "Sam", "display_name": "Sam T"},
            ],
        )

        # Adding an existing member again is idempotent.
        self.teams.add_users_to_team(
            json.dumps({"id": team_id, "users": [member_id]})
        )
        members = json.loads(
            self.teams.list_team_users(json.dumps({"id": team_id}))
        )
        self.assertEqual([member["id"] for member in members], [member_id, second_member_id])

    def test_duplicate_ids_in_one_add_request_are_deduplicated(self):
        admin_id = self.create_user("Admin")
        member_id = self.create_user("Riya")
        team_id = self.create_team(admin=admin_id)

        result = json.loads(
            self.teams.add_users_to_team(
                json.dumps({"id": team_id, "users": [member_id, member_id]})
            )
        )

        self.assertEqual(result["members"], [member_id])

    def test_add_unknown_user_rejects_the_whole_request(self):
        admin_id = self.create_user("Admin")
        member_id = self.create_user("Riya")
        team_id = self.create_team(admin=admin_id)

        with self.assertRaises(NotFoundError):
            self.teams.add_users_to_team(
                json.dumps({"id": team_id, "users": [member_id, "missing-user"]})
            )

        members = json.loads(
            self.teams.list_team_users(json.dumps({"id": team_id}))
        )
        self.assertEqual(members, [])

    def test_add_users_rejects_non_list_and_non_string_ids(self):
        admin_id = self.create_user("Admin")
        team_id = self.create_team(admin=admin_id)

        with self.assertRaises(ValidationError):
            self.teams.add_users_to_team(
                json.dumps({"id": team_id, "users": "not-a-list"})
            )

        with self.assertRaises(ValidationError):
            self.teams.add_users_to_team(
                json.dumps({"id": team_id, "users": [123]})
            )

    def test_team_member_cap_is_50(self):
        admin_id = self.create_user("Admin")
        member_ids = [self.create_user() for _ in range(51)]
        team_id = self.create_team(admin=admin_id)

        self.teams.add_users_to_team(
            json.dumps({"id": team_id, "users": member_ids[:50]})
        )
        with self.assertRaises(ConflictError):
            self.teams.add_users_to_team(
                json.dumps({"id": team_id, "users": [member_ids[50]]})
            )

        members = json.loads(
            self.teams.list_team_users(json.dumps({"id": team_id}))
        )
        self.assertEqual(len(members), 50)

    def test_remove_team_users(self):
        admin_id = self.create_user("Admin")
        first_id = self.create_user("Riya")
        second_id = self.create_user("Sam")
        team_id = self.create_team(admin=admin_id)
        self.teams.add_users_to_team(
            json.dumps({"id": team_id, "users": [first_id, second_id]})
        )

        result = json.loads(
            self.teams.remove_users_from_team(
                json.dumps({"id": team_id, "users": [first_id]})
            )
        )
        self.assertEqual(result["members"], [second_id])

        # Removing a non-member is a no-op.
        result = json.loads(
            self.teams.remove_users_from_team(
                json.dumps({"id": team_id, "users": [first_id]})
            )
        )
        self.assertEqual(result["members"], [second_id])

        members = json.loads(
            self.teams.list_team_users(json.dumps({"id": team_id}))
        )
        self.assertEqual([member["id"] for member in members], [second_id])

    def test_remove_unknown_user_is_rejected(self):
        admin_id = self.create_user("Admin")
        team_id = self.create_team(admin=admin_id)

        with self.assertRaises(NotFoundError):
            self.teams.remove_users_from_team(
                json.dumps({"id": team_id, "users": ["missing-user"]})
            )

    def test_unknown_team_operations_raise_not_found(self):
        admin_id = self.create_user("Admin")

        with self.assertRaises(NotFoundError):
            self.teams.describe_team(json.dumps({"id": "missing-team"}))

        with self.assertRaises(NotFoundError):
            self.teams.update_team(
                json.dumps(
                    {"id": "missing-team", "team": {"description": "Updated"}}
                )
            )

        with self.assertRaises(NotFoundError):
            self.teams.add_users_to_team(
                json.dumps({"id": "missing-team", "users": []})
            )

        with self.assertRaises(NotFoundError):
            self.teams.remove_users_from_team(
                json.dumps({"id": "missing-team", "users": []})
            )

        with self.assertRaises(NotFoundError):
            self.teams.list_team_users(json.dumps({"id": "missing-team"}))

        # A valid admin is not needed for an unknown team, but keep the helper
        # meaningful if this test is extended.
        self.assertTrue(admin_id)

    def test_get_user_teams_includes_admin_and_member_teams(self):
        admin_id = self.create_user("Admin")
        member_id = self.create_user("Member")
        outsider_id = self.create_user("Outsider")
        team_id = self.create_team("Alpha", "First", admin_id)
        self.teams.add_users_to_team(
            json.dumps({"id": team_id, "users": [member_id]})
        )

        for user_id in (admin_id, member_id):
            result = json.loads(
                self.users.get_user_teams(json.dumps({"id": user_id}))
            )
            self.assertEqual([team["id"] for team in result], [team_id])

        result = json.loads(
            self.users.get_user_teams(json.dumps({"id": outsider_id}))
        )
        self.assertEqual(result, [])

    def test_team_data_survives_a_new_service_instance(self):
        admin_id = self.create_user("Admin")
        team_id = self.create_team("Alpha", "First", admin_id)

        restarted = TeamService(db_dir=self.db_dir)
        teams = json.loads(restarted.list_teams())

        self.assertEqual([team["id"] for team in teams], [team_id])


if __name__ == "__main__":
    unittest.main()
