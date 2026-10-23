import json
import tempfile
import unittest
from pathlib import Path

from planner.board_service import BoardService
from planner.exceptions import (
    ConflictError,
    InvalidStateError,
    NotFoundError,
    ValidationError,
)
from planner.team_service import TeamService
from planner.user_service import UserService


class BoardServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.db_dir = Path(self.temp_dir.name) / "db"
        self.out_dir = Path(self.temp_dir.name) / "out"
        self.users = UserService(db_dir=self.db_dir)
        self.teams = TeamService(db_dir=self.db_dir)
        self.boards = BoardService(db_dir=self.db_dir, out_dir=self.out_dir)
        self.user_seq = 0
        self.team_seq = 0

    def create_user(self, name=None, display_name=None):
        self.user_seq += 1
        name = name or f"User {self.user_seq}"
        display_name = display_name or name
        response = self.users.create_user(
            json.dumps({"name": name, "display_name": display_name})
        )
        return json.loads(response)["id"]

    def create_team(self, admin=None, name=None):
        if admin is None:
            admin = self.create_user()
        self.team_seq += 1
        name = name or f"Team {self.team_seq}"
        response = self.teams.create_team(
            json.dumps(
                {"name": name, "description": "Team description", "admin": admin}
            )
        )
        return json.loads(response)["id"]

    def create_board(
        self,
        team_id,
        name="Board",
        description="Board description",
        creation_time=None,
    ):
        payload = {
            "name": name,
            "description": description,
            "team_id": team_id,
        }
        if creation_time is not None:
            payload["creation_time"] = creation_time
        response = self.boards.create_board(json.dumps(payload))
        return json.loads(response)["id"]

    def add_task(
        self,
        board_id,
        user_id,
        title="Task",
        description="Task description",
        creation_time=None,
    ):
        payload = {
            "board_id": board_id,
            "title": title,
            "description": description,
            "user_id": user_id,
        }
        if creation_time is not None:
            payload["creation_time"] = creation_time
        response = self.boards.add_task(json.dumps(payload))
        return json.loads(response)["id"]

    def set_task_status(self, task_id, status):
        response = self.boards.update_task_status(
            json.dumps({"id": task_id, "status": status})
        )
        return json.loads(response)

    def stored(self, filename):
        return json.loads((self.db_dir / filename).read_text(encoding="utf-8"))

    def test_create_and_list_boards(self):
        admin_id = self.create_user("Admin")
        team_id = self.create_team(admin_id, "Alpha Team")
        board_id = self.create_board(team_id, "Alpha Board")

        result = json.loads(
            self.boards.list_boards(json.dumps({"id": team_id}))
        )

        self.assertEqual(result, [{"id": board_id, "name": "Alpha Board"}])

        stored = self.stored("boards.json")[0]
        self.assertEqual(stored["team_id"], team_id)
        self.assertEqual(stored["status"], "OPEN")
        self.assertIsNone(stored["end_time"])
        self.assertTrue(stored["creation_time"])

    def test_board_name_is_unique_within_a_team_only(self):
        admin_id = self.create_user("Admin")
        first_team = self.create_team(admin_id, "First Team")
        second_team = self.create_team(admin_id, "Second Team")

        self.create_board(first_team, "Alpha Board")

        with self.assertRaises(ConflictError):
            self.create_board(first_team, "alpha board")

        second_board = self.create_board(second_team, "Alpha Board")
        self.assertTrue(second_board)

    def test_board_name_and_description_limits(self):
        admin_id = self.create_user("Admin")
        team_id = self.create_team(admin_id)

        self.create_board(team_id, "x" * 64, "y" * 128)

        with self.assertRaises(ValidationError):
            self.create_board(team_id, "x" * 65, "Description")

        with self.assertRaises(ValidationError):
            self.create_board(team_id, "Another Board", "y" * 129)

    def test_board_description_may_be_empty(self):
        admin_id = self.create_user("Admin")
        team_id = self.create_team(admin_id)

        board_id = self.create_board(team_id, "Alpha Board", "")

        stored = self.stored("boards.json")[0]
        self.assertEqual(stored["id"], board_id)
        self.assertEqual(stored["description"], "")

    def test_board_requires_an_existing_team(self):
        with self.assertRaises(NotFoundError):
            self.create_board("missing-team")

    def test_board_creation_time_is_validated_and_normalized(self):
        admin_id = self.create_user("Admin")
        team_id = self.create_team(admin_id)

        self.create_board(
            team_id, "Timed Board", creation_time="2026-01-02T03:04:05Z"
        )
        stored = self.stored("boards.json")[0]
        self.assertEqual(stored["creation_time"], "2026-01-02T03:04:05+00:00")

        with self.assertRaises(ValidationError):
            self.create_board(
                team_id, "Bad Time", creation_time="not-a-date"
            )

        self.create_board(team_id, "Default Time")
        stored = self.stored("boards.json")[1]
        self.assertTrue(stored["creation_time"].endswith("+00:00"))

    def test_add_task_and_persist(self):
        admin_id = self.create_user("Admin")
        assignee_id = self.create_user("Riya", "Riya S")
        team_id = self.create_team(admin_id)
        board_id = self.create_board(team_id)

        task_id = self.add_task(
            board_id, assignee_id, "Fix login", "Login details"
        )

        stored = self.stored("tasks.json")[0]
        self.assertEqual(stored["id"], task_id)
        self.assertEqual(stored["board_id"], board_id)
        self.assertEqual(stored["title"], "Fix login")
        self.assertEqual(stored["description"], "Login details")
        self.assertEqual(stored["user_id"], assignee_id)
        self.assertEqual(stored["status"], "OPEN")
        self.assertTrue(stored["creation_time"])

        # The assignee does not have to be a member of the team.
        self.assertEqual(
            json.loads(
                self.teams.list_team_users(json.dumps({"id": team_id}))
            ),
            [],
        )

    def test_task_title_is_unique_within_a_board_only(self):
        admin_id = self.create_user("Admin")
        user_id = self.create_user("Riya")
        team_id = self.create_team(admin_id)
        first_board = self.create_board(team_id, "First Board")
        second_board = self.create_board(team_id, "Second Board")

        self.add_task(first_board, user_id, "Fix login")

        with self.assertRaises(ConflictError):
            self.add_task(first_board, user_id, "fix login")

        second_task = self.add_task(second_board, user_id, "Fix login")
        self.assertTrue(second_task)

    def test_add_task_validates_board_user_and_limits(self):
        admin_id = self.create_user("Admin")
        user_id = self.create_user("Riya")
        team_id = self.create_team(admin_id)
        board_id = self.create_board(team_id)

        with self.assertRaises(ValidationError):
            self.add_task(board_id, user_id, "x" * 65)

        with self.assertRaises(ValidationError):
            self.add_task(board_id, user_id, "Another Task", "y" * 129)

        with self.assertRaises(ValidationError):
            self.add_task(
                board_id, user_id, "Bad Time", creation_time="not-a-date"
            )

        with self.assertRaises(NotFoundError):
            self.add_task("missing-board", user_id, "Missing Board Task")

        with self.assertRaises(NotFoundError):
            self.add_task(board_id, "missing-user", "Missing User Task")

        with self.assertRaises(ValidationError):
            self.boards.add_task(
                json.dumps(
                    {
                        "title": "No Board",
                        "description": "Missing board id",
                        "user_id": user_id,
                    }
                )
            )

        empty_description = self.add_task(
            board_id, user_id, "Empty Description", ""
        )
        self.assertTrue(empty_description)

    def test_add_task_to_closed_board_is_rejected(self):
        admin_id = self.create_user("Admin")
        user_id = self.create_user("Riya")
        team_id = self.create_team(admin_id)
        board_id = self.create_board(team_id)
        self.boards.close_board(json.dumps({"id": board_id}))

        with self.assertRaises(InvalidStateError):
            self.add_task(board_id, user_id, "Too Late")

    def test_close_board_with_incomplete_tasks_is_rejected(self):
        admin_id = self.create_user("Admin")
        user_id = self.create_user("Riya")
        team_id = self.create_team(admin_id)
        board_id = self.create_board(team_id)
        self.add_task(board_id, user_id, "Open Task")

        with self.assertRaises(InvalidStateError):
            self.boards.close_board(json.dumps({"id": board_id}))

        stored = self.stored("boards.json")[0]
        self.assertEqual(stored["status"], "OPEN")
        self.assertIsNone(stored["end_time"])

    def test_close_board_after_all_tasks_are_complete(self):
        admin_id = self.create_user("Admin")
        user_id = self.create_user("Riya")
        team_id = self.create_team(admin_id)
        board_id = self.create_board(team_id)
        first_task = self.add_task(board_id, user_id, "First Task")
        second_task = self.add_task(board_id, user_id, "Second Task")

        self.set_task_status(first_task, "COMPLETE")
        self.set_task_status(second_task, "COMPLETE")

        result = json.loads(
            self.boards.close_board(json.dumps({"id": board_id}))
        )
        self.assertEqual(result["status"], "CLOSED")
        self.assertTrue(result["end_time"])

        self.assertEqual(
            json.loads(self.boards.list_boards(json.dumps({"id": team_id}))),
            [],
        )

        with self.assertRaises(InvalidStateError):
            self.boards.close_board(json.dumps({"id": board_id}))

    def test_empty_board_can_be_closed(self):
        admin_id = self.create_user("Admin")
        team_id = self.create_team(admin_id)
        board_id = self.create_board(team_id)

        result = json.loads(
            self.boards.close_board(json.dumps({"id": board_id}))
        )

        self.assertEqual(result["status"], "CLOSED")
        self.assertTrue(result["end_time"])

    def test_update_task_status(self):
        admin_id = self.create_user("Admin")
        user_id = self.create_user("Riya")
        team_id = self.create_team(admin_id)
        board_id = self.create_board(team_id)
        task_id = self.add_task(board_id, user_id, "Fix login")

        result = self.set_task_status(task_id, "IN_PROGRESS")
        self.assertEqual(result["status"], "IN_PROGRESS")

        result = self.set_task_status(task_id, "COMPLETE")
        self.assertEqual(result["status"], "COMPLETE")

        # Setting the same status again is idempotent.
        result = self.set_task_status(task_id, "COMPLETE")
        self.assertEqual(result["status"], "COMPLETE")

        with self.assertRaises(ValidationError):
            self.set_task_status(task_id, "DONE")

        with self.assertRaises(ValidationError):
            self.set_task_status(task_id, "open")

        with self.assertRaises(NotFoundError):
            self.set_task_status("missing-task", "COMPLETE")

    def test_closed_board_rejects_task_status_updates(self):
        admin_id = self.create_user("Admin")
        user_id = self.create_user("Riya")
        team_id = self.create_team(admin_id)
        board_id = self.create_board(team_id)
        task_id = self.add_task(board_id, user_id, "Fix login")
        self.set_task_status(task_id, "COMPLETE")
        self.boards.close_board(json.dumps({"id": board_id}))

        with self.assertRaises(InvalidStateError):
            self.set_task_status(task_id, "OPEN")

        stored = self.stored("tasks.json")[0]
        self.assertEqual(stored["status"], "COMPLETE")

    def test_list_boards_returns_only_open_boards_and_validates_team(self):
        admin_id = self.create_user("Admin")
        team_id = self.create_team(admin_id)
        first_board = self.create_board(team_id, "First Board")
        second_board = self.create_board(team_id, "Second Board")
        self.boards.close_board(json.dumps({"id": first_board}))

        result = json.loads(
            self.boards.list_boards(json.dumps({"id": team_id}))
        )
        self.assertEqual(result, [{"id": second_board, "name": "Second Board"}])

        with self.assertRaises(NotFoundError):
            self.boards.list_boards(json.dumps({"id": "missing-team"}))

    def test_export_board_creates_a_readable_report(self):
        admin_id = self.create_user("Admin", "Admin User")
        member_id = self.create_user("Riya", "Riya S")
        team_id = self.create_team(admin_id, "Alpha Team")
        board_id = self.create_board(
            team_id, "Alpha Board", "Board description"
        )
        self.add_task(board_id, member_id, "Fix login", "Login details")
        documentation_task = self.add_task(
            board_id, admin_id, "Write docs", "Docs details"
        )
        self.set_task_status(documentation_task, "IN_PROGRESS")

        result = json.loads(
            self.boards.export_board(json.dumps({"id": board_id}))
        )
        out_file = result["out_file"]
        path = self.out_dir / out_file

        self.assertTrue(out_file.endswith(".txt"))
        self.assertNotIn("/", out_file)
        self.assertNotIn("\\", out_file)
        self.assertTrue(path.exists())

        report = path.read_text(encoding="utf-8")
        for expected in (
            "BOARD REPORT",
            "Alpha Board",
            "Alpha Team",
            "Fix login",
            "Riya S",
            "Write docs",
            "IN_PROGRESS",
            "TASKS",
            "2 total | 1 open | 1 in progress | 0 complete",
        ):
            self.assertIn(expected, report)

    def test_export_empty_board_and_closed_board(self):
        admin_id = self.create_user("Admin")
        team_id = self.create_team(admin_id)
        board_id = self.create_board(team_id)

        result = json.loads(
            self.boards.export_board(json.dumps({"id": board_id}))
        )
        report = (self.out_dir / result["out_file"]).read_text(encoding="utf-8")
        self.assertIn("No tasks.", report)

        self.boards.close_board(json.dumps({"id": board_id}))
        result = json.loads(
            self.boards.export_board(json.dumps({"id": board_id}))
        )
        report = (self.out_dir / result["out_file"]).read_text(encoding="utf-8")
        self.assertIn("Status      : CLOSED", report)
        self.assertIn("Closed      :", report)

    def test_export_unknown_board_is_rejected(self):
        with self.assertRaises(NotFoundError):
            self.boards.export_board(json.dumps({"id": "missing-board"}))

    def test_export_filename_is_safe(self):
        admin_id = self.create_user("Admin")
        team_id = self.create_team(admin_id)
        board_id = self.create_board(team_id, "../../Alpha / Beta")

        result = json.loads(
            self.boards.export_board(json.dumps({"id": board_id}))
        )
        out_file = result["out_file"]

        self.assertNotIn("/", out_file)
        self.assertNotIn("..", out_file)
        self.assertEqual((self.out_dir / out_file).parent, self.out_dir)
        self.assertTrue((self.out_dir / out_file).exists())

    def test_board_and_task_data_survive_a_new_service_instance(self):
        admin_id = self.create_user("Admin")
        user_id = self.create_user("Riya")
        team_id = self.create_team(admin_id)
        board_id = self.create_board(team_id)
        task_id = self.add_task(board_id, user_id, "Fix login")

        restarted = BoardService(db_dir=self.db_dir, out_dir=self.out_dir)

        boards = json.loads(restarted.list_boards(json.dumps({"id": team_id})))
        self.assertEqual([board["id"] for board in boards], [board_id])

        self.set_task_status(task_id, "COMPLETE")
        restarted_tasks = self.stored("tasks.json")
        self.assertEqual(restarted_tasks[0]["status"], "COMPLETE")


if __name__ == "__main__":
    unittest.main()
