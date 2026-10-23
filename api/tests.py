import json
import os
import tempfile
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

        self.env_patch = patch.dict(
            os.environ, {"FACTWISE_DB_DIR": self.temp_dir.name}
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
