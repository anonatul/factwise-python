import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.test import Client, SimpleTestCase


class HealthTests(SimpleTestCase):
    def test_health_endpoint(self):
        response = self.client.get("/api/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})


class ApiTestBase(SimpleTestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.db_dir = Path(self.temp_dir.name) / "db"
        self.out_dir = Path(self.temp_dir.name) / "out"
        self.db_dir.mkdir(parents=True, exist_ok=True)
        self.out_dir.mkdir(parents=True, exist_ok=True)

        self.env_patch = patch.dict(
            os.environ,
            {
                "FACTWISE_DB_DIR": str(self.db_dir),
                "FACTWISE_OUT_DIR": str(self.out_dir),
            },
        )
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)

    def create_user(self, name="Atul", display_name="Atul K"):
        response = self.client.post(
            "/api/users/",
            data=json.dumps({"name": name, "display_name": display_name}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        return response.json()["id"]

    def create_team(self, admin, name="Alpha", description="First team"):
        response = self.client.post(
            "/api/teams/",
            data=json.dumps(
                {"name": name, "description": description, "admin": admin}
            ),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        return response.json()["id"]


class UserApiTests(ApiTestBase):

    def test_create_and_list_users(self):
        user_id = self.create_user()

        response = self.client.get("/api/users/")

        self.assertEqual(response.status_code, 200)
        users = response.json()
        self.assertEqual(users[0]["id"], user_id)
        self.assertEqual(
            set(users[0]),
            {"id", "name", "display_name", "creation_time"},
        )

    def test_duplicate_name_returns_409(self):
        self.create_user("Atul")

        response = self.client.post(
            "/api/users/",
            data=json.dumps({"name": "atul", "display_name": "Another"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "conflict")

    def test_invalid_payload_returns_400(self):
        response = self.client.post(
            "/api/users/",
            data=json.dumps({"name": "Atul"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "validation_error")

        response = self.client.post(
            "/api/users/",
            data="{",
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)

    def test_describe_and_update_user(self):
        user_id = self.create_user()

        response = self.client.get(f"/api/users/{user_id}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["name"], "Atul")

        response = self.client.patch(
            f"/api/users/{user_id}/",
            data=json.dumps({"display_name": "Atul Kevat"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["display_name"], "Atul Kevat")

        response = self.client.get(f"/api/users/{user_id}/")
        self.assertEqual(response.json()["display_name"], "Atul Kevat")

    def test_name_update_is_rejected(self):
        user_id = self.create_user()

        response = self.client.patch(
            f"/api/users/{user_id}/",
            data=json.dumps({"name": "Someone Else"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "validation_error")

    def test_unknown_user_returns_404(self):
        response = self.client.get("/api/users/missing/")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "not_found")

    def test_user_teams_is_empty_without_teams(self):
        user_id = self.create_user()

        response = self.client.get(f"/api/users/{user_id}/teams/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_write_endpoint_works_with_csrf_checks_enabled(self):
        client = Client(enforce_csrf_checks=True)

        response = client.post(
            "/api/users/",
            data=json.dumps({"name": "Atul", "display_name": "Atul K"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 201)

    def test_method_not_allowed_returns_405(self):
        user_id = self.create_user()

        response = self.client.post(
            f"/api/users/{user_id}/",
            data=json.dumps({}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 405)
        self.assertEqual(response.json()["error"]["code"], "method_not_allowed")
        self.assertEqual(response["Allow"], "GET, PATCH, PUT")


class TeamApiTests(ApiTestBase):
    def test_create_list_and_describe_team(self):
        admin_id = self.create_user("Admin", "Admin User")
        team_id = self.create_team(admin_id)

        response = self.client.get("/api/teams/")
        self.assertEqual(response.status_code, 200)
        teams = response.json()
        self.assertEqual(len(teams), 1)
        self.assertEqual(
            set(teams[0]),
            {"id", "name", "description", "creation_time", "admin"},
        )
        self.assertEqual(teams[0]["id"], team_id)
        self.assertEqual(teams[0]["name"], "Alpha")
        self.assertEqual(teams[0]["admin"], admin_id)

        response = self.client.get(f"/api/teams/{team_id}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), teams[0])

        response = self.client.get(f"/api/teams/{team_id}/users/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_duplicate_team_name_returns_409(self):
        admin_id = self.create_user("Admin", "Admin User")
        self.create_team(admin_id, "Alpha")

        response = self.client.post(
            "/api/teams/",
            data=json.dumps(
                {"name": "alpha", "description": "Second", "admin": admin_id}
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "conflict")

    def test_update_team(self):
        admin_id = self.create_user("Admin", "Admin User")
        team_id = self.create_team(admin_id)

        response = self.client.patch(
            f"/api/teams/{team_id}/",
            data=json.dumps({"description": "Updated"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["description"], "Updated")

        response = self.client.put(
            f"/api/teams/{team_id}/",
            data=json.dumps({"name": "Alpha Updated"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["name"], "Alpha Updated")

        response = self.client.get(f"/api/teams/{team_id}/")
        self.assertEqual(response.json()["description"], "Updated")
        self.assertEqual(response.json()["name"], "Alpha Updated")

    def test_add_list_and_remove_team_users(self):
        admin_id = self.create_user("Admin", "Admin User")
        member_id = self.create_user("Riya", "Riya S")
        team_id = self.create_team(admin_id)

        response = self.client.post(
            f"/api/teams/{team_id}/users/",
            data=json.dumps({"users": [member_id]}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["members"], [member_id])

        response = self.client.get(f"/api/teams/{team_id}/users/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            [{"id": member_id, "name": "Riya", "display_name": "Riya S"}],
        )

        response = self.client.delete(
            f"/api/teams/{team_id}/users/",
            data=json.dumps({"users": [member_id]}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["members"], [])

        response = self.client.get(f"/api/teams/{team_id}/users/")
        self.assertEqual(response.json(), [])

    def test_unknown_admin_returns_404(self):
        response = self.client.post(
            "/api/teams/",
            data=json.dumps(
                {
                    "name": "Alpha",
                    "description": "First team",
                    "admin": "missing-user",
                }
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "not_found")

    def test_unknown_team_returns_404(self):
        response = self.client.get("/api/teams/missing-team/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "not_found")

        response = self.client.get("/api/teams/missing-team/users/")
        self.assertEqual(response.status_code, 404)

    def test_add_unknown_user_returns_404_and_does_not_mutate_team(self):
        admin_id = self.create_user("Admin", "Admin User")
        team_id = self.create_team(admin_id)

        response = self.client.post(
            f"/api/teams/{team_id}/users/",
            data=json.dumps({"users": ["missing-user"]}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 404)

        response = self.client.get(f"/api/teams/{team_id}/users/")
        self.assertEqual(response.json(), [])

    def test_remove_unknown_user_returns_404(self):
        admin_id = self.create_user("Admin", "Admin User")
        team_id = self.create_team(admin_id)

        response = self.client.delete(
            f"/api/teams/{team_id}/users/",
            data=json.dumps({"users": ["missing-user"]}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "not_found")

    def test_invalid_team_payload_returns_400(self):
        response = self.client.post(
            "/api/teams/",
            data=json.dumps({"name": "Alpha"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)

        admin_id = self.create_user("Admin", "Admin User")
        team_id = self.create_team(admin_id)
        response = self.client.patch(
            f"/api/teams/{team_id}/",
            data=json.dumps({}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "validation_error")

    def test_team_users_method_not_allowed_returns_405(self):
        response = self.client.put(
            "/api/teams/any-team/users/",
            data=json.dumps({}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 405)
        self.assertEqual(response.json()["error"]["code"], "method_not_allowed")
        self.assertEqual(response["Allow"], "GET, POST, DELETE")


class BoardApiTests(ApiTestBase):
    def create_board(
        self, team_id, name="Board", description="Board description"
    ):
        response = self.client.post(
            "/api/boards/",
            data=json.dumps(
                {"name": name, "description": description, "team_id": team_id}
            ),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        return response.json()["id"]

    def add_task(
        self, board_id, user_id, title="Task", description="Task description"
    ):
        response = self.client.post(
            f"/api/boards/{board_id}/tasks/",
            data=json.dumps(
                {
                    "title": title,
                    "description": description,
                    "user_id": user_id,
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        return response.json()["id"]

    def set_task_status(self, task_id, status):
        response = self.client.patch(
            f"/api/tasks/{task_id}/status/",
            data=json.dumps({"status": status}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_create_list_and_close_board(self):
        admin_id = self.create_user("Admin", "Admin User")
        team_id = self.create_team(admin_id)
        board_id = self.create_board(team_id)

        response = self.client.get(f"/api/teams/{team_id}/boards/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(), [{"id": board_id, "name": "Board"}]
        )

        response = self.client.post(f"/api/boards/{board_id}/close/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "CLOSED")
        self.assertTrue(response.json()["end_time"])

        response = self.client.get(f"/api/teams/{team_id}/boards/")
        self.assertEqual(response.json(), [])

    def test_add_complete_and_export_board(self):
        admin_id = self.create_user("Admin", "Admin User")
        member_id = self.create_user("Riya", "Riya S")
        team_id = self.create_team(admin_id)
        board_id = self.create_board(team_id)
        task_id = self.add_task(board_id, member_id, "Fix login")

        result = self.set_task_status(task_id, "COMPLETE")
        self.assertEqual(result["status"], "COMPLETE")

        response = self.client.post(f"/api/boards/{board_id}/close/")
        self.assertEqual(response.status_code, 200)

        response = self.client.post(f"/api/boards/{board_id}/export/")
        self.assertEqual(response.status_code, 200)
        out_file = response.json()["out_file"]
        self.assertTrue(out_file.endswith(".txt"))

        report = (self.out_dir / out_file).read_text(encoding="utf-8")
        self.assertIn("Fix login", report)
        self.assertIn("Riya S", report)
        self.assertIn("CLOSED", report)

    def test_closed_board_rejects_new_tasks(self):
        admin_id = self.create_user("Admin", "Admin User")
        user_id = self.create_user("Riya", "Riya S")
        team_id = self.create_team(admin_id)
        board_id = self.create_board(team_id)
        self.client.post(f"/api/boards/{board_id}/close/")

        response = self.client.post(
            f"/api/boards/{board_id}/tasks/",
            data=json.dumps(
                {
                    "title": "Too Late",
                    "description": "Closed board",
                    "user_id": user_id,
                }
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "invalid_state")

    def test_duplicate_board_name_returns_409(self):
        admin_id = self.create_user("Admin", "Admin User")
        team_id = self.create_team(admin_id)
        self.create_board(team_id, "Board")

        response = self.client.post(
            "/api/boards/",
            data=json.dumps(
                {
                    "name": "board",
                    "description": "Duplicate",
                    "team_id": team_id,
                }
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "conflict")

    def test_invalid_task_status_returns_400(self):
        admin_id = self.create_user("Admin", "Admin User")
        user_id = self.create_user("Riya", "Riya S")
        team_id = self.create_team(admin_id)
        board_id = self.create_board(team_id)
        task_id = self.add_task(board_id, user_id)

        response = self.client.patch(
            f"/api/tasks/{task_id}/status/",
            data=json.dumps({"status": "DONE"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "validation_error")

    def test_unknown_board_team_and_user_return_404(self):
        admin_id = self.create_user("Admin", "Admin User")
        team_id = self.create_team(admin_id)
        board_id = self.create_board(team_id)

        response = self.client.get("/api/teams/missing-team/boards/")
        self.assertEqual(response.status_code, 404)

        response = self.client.post("/api/boards/missing-board/close/")
        self.assertEqual(response.status_code, 404)

        response = self.client.post("/api/boards/missing-board/export/")
        self.assertEqual(response.status_code, 404)

        response = self.client.post(
            "/api/boards/",
            data=json.dumps(
                {
                    "name": "Missing Team Board",
                    "description": "Missing team",
                    "team_id": "missing-team",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 404)

        response = self.client.post(
            f"/api/boards/{board_id}/tasks/",
            data=json.dumps(
                {
                    "title": "Missing User Task",
                    "description": "Missing user",
                    "user_id": "missing-user",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 404)

    def test_board_method_not_allowed_returns_405(self):
        response = self.client.get("/api/boards/")
        self.assertEqual(response.status_code, 405)
        self.assertEqual(response.json()["error"]["code"], "method_not_allowed")
        self.assertEqual(response["Allow"], "POST")

        response = self.client.post("/api/teams/any-team/boards/")
        self.assertEqual(response.status_code, 405)
        self.assertEqual(response["Allow"], "GET")
