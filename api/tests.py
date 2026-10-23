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


class UserApiTests(SimpleTestCase):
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
