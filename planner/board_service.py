import os
import re
from pathlib import Path

from project_board_base import ProjectBoardBase

from .exceptions import (
    ConflictError,
    InvalidStateError,
    NotFoundError,
    StorageError,
    ValidationError,
)
from .storage import JsonCollection, default_db_dir, default_out_dir
from .validation import (
    clean_id,
    clean_string,
    clean_text,
    decode_json_object,
    new_id,
    now_iso,
    parse_iso_datetime,
    require_fields,
    to_json,
)

BOARD_OPEN = "OPEN"
BOARD_CLOSED = "CLOSED"
TASK_STATUSES = ("OPEN", "IN_PROGRESS", "COMPLETE")


class BoardService(ProjectBoardBase):
    """Concrete board/task API backed by JSON files under db/."""

    def __init__(
        self,
        db_dir: str | Path | None = None,
        out_dir: str | Path | None = None,
    ):
        base_dir = Path(db_dir) if db_dir is not None else default_db_dir()
        self.boards = JsonCollection(base_dir / "boards.json")
        self.tasks = JsonCollection(base_dir / "tasks.json")
        self.users = JsonCollection(base_dir / "users.json")
        self.teams = JsonCollection(base_dir / "teams.json")
        self.out_dir = (
            Path(out_dir) if out_dir is not None else default_out_dir()
        )

    def create_board(self, request: str) -> str:
        data = decode_json_object(request)
        require_fields(data, "name", "description", "team_id")

        name = clean_string(data["name"], "name", 64)
        description = clean_text(data["description"], "description", 128)
        team_id = clean_id(data["team_id"], "team_id")
        creation_time = parse_iso_datetime(
            data.get("creation_time"), "creation_time", default_now=True
        )

        if self.teams.find_by_id(team_id) is None:
            raise NotFoundError(f"team '{team_id}' not found")

        with self.boards.transaction() as boards:
            if self._board_name_taken(boards, team_id, name):
                raise ConflictError(
                    f"board name '{name}' is already taken for this team"
                )

            board = {
                "id": new_id(),
                "name": name,
                "description": description,
                "team_id": team_id,
                "creation_time": creation_time,
                "status": BOARD_OPEN,
                "end_time": None,
            }
            boards.append(board)

        return to_json({"id": board["id"]})

    def close_board(self, request: str) -> str:
        data = decode_json_object(request)
        require_fields(data, "id")
        board_id = clean_id(data["id"])

        with self.boards.transaction() as boards:
            board = self._find_by_id(boards, board_id)
            if board is None:
                raise NotFoundError(f"board '{board_id}' not found")

            if board.get("status") != BOARD_OPEN:
                raise InvalidStateError(f"board '{board_id}' is already closed")

            incomplete = [
                task
                for task in self._tasks_for_board(board_id)
                if task.get("status") != "COMPLETE"
            ]
            if incomplete:
                raise InvalidStateError(
                    f"board has {len(incomplete)} incomplete task(s)"
                )

            board["status"] = BOARD_CLOSED
            board["end_time"] = now_iso()
            closed = dict(board)

        return to_json(self._public_board(closed))

    def add_task(self, request: str) -> str:
        data = decode_json_object(request)
        # The supplied docstring omits board_id, but a task cannot be linked to
        # a board without it. The HTTP layer supplies it from the URL.
        require_fields(data, "board_id", "title", "description", "user_id")

        board_id = clean_id(data["board_id"], "board_id")
        title = clean_string(data["title"], "title", 64)
        description = clean_text(data["description"], "description", 128)
        user_id = clean_id(data["user_id"], "user_id")
        creation_time = parse_iso_datetime(
            data.get("creation_time"), "creation_time", default_now=True
        )

        board = self.boards.find_by_id(board_id)
        if board is None:
            raise NotFoundError(f"board '{board_id}' not found")
        if board.get("status") != BOARD_OPEN:
            raise InvalidStateError(
                f"cannot add tasks to closed board '{board_id}'"
            )

        if self.users.find_by_id(user_id) is None:
            raise NotFoundError(f"user '{user_id}' not found")

        with self.tasks.transaction() as tasks:
            if self._task_title_taken(tasks, board_id, title):
                raise ConflictError(
                    f"task title '{title}' is already taken for this board"
                )

            task = {
                "id": new_id(),
                "board_id": board_id,
                "title": title,
                "description": description,
                "user_id": user_id,
                "creation_time": creation_time,
                "status": "OPEN",
            }
            tasks.append(task)

        return to_json({"id": task["id"]})

    def update_task_status(self, request: str) -> str:
        data = decode_json_object(request)
        require_fields(data, "id", "status")

        task_id = clean_id(data["id"])
        status = clean_text(data["status"], "status", 32)
        if status not in TASK_STATUSES:
            raise ValidationError(
                "status must be one of OPEN, IN_PROGRESS, or COMPLETE"
            )

        task = self.tasks.find_by_id(task_id)
        if task is None:
            raise NotFoundError(f"task '{task_id}' not found")

        board_id = task.get("board_id")
        board = (
            self.boards.find_by_id(board_id)
            if isinstance(board_id, str) and board_id
            else None
        )
        if board is None:
            raise NotFoundError(f"board for task '{task_id}' not found")
        if board.get("status") != BOARD_OPEN:
            raise InvalidStateError(
                f"cannot update tasks on closed board '{board_id}'"
            )

        with self.tasks.transaction() as tasks:
            task = self._find_by_id(tasks, task_id)
            if task is None:
                raise NotFoundError(f"task '{task_id}' not found")

            task["status"] = status
            updated = dict(task)

        return to_json(self._public_task(updated))

    def list_boards(self, request: str) -> str:
        data = decode_json_object(request)
        require_fields(data, "id")
        team_id = clean_id(data["id"])

        if self.teams.find_by_id(team_id) is None:
            raise NotFoundError(f"team '{team_id}' not found")

        boards = [
            board
            for board in self.boards.all()
            if board.get("team_id") == team_id
            and board.get("status") == BOARD_OPEN
        ]
        boards.sort(
            key=lambda board: (board.get("creation_time", ""), board.get("id", ""))
        )

        return to_json(
            [{"id": board.get("id"), "name": board.get("name")} for board in boards]
        )

    def export_board(self, request: str) -> str:
        data = decode_json_object(request)
        require_fields(data, "id")
        board_id = clean_id(data["id"])

        board = self.boards.find_by_id(board_id)
        if board is None:
            raise NotFoundError(f"board '{board_id}' not found")

        tasks = self._tasks_for_board(board_id)
        tasks.sort(
            key=lambda task: (task.get("creation_time", ""), task.get("id", ""))
        )

        team_id = board.get("team_id")
        team = (
            self.teams.find_by_id(team_id)
            if isinstance(team_id, str) and team_id
            else None
        )
        users_by_id = self._users_by_id()

        report = self._render_report(board, team, tasks, users_by_id)
        filename = self._report_filename(board)
        self._write_report(filename, report)

        return to_json({"out_file": filename})

    def _tasks_for_board(self, board_id: str) -> list[dict]:
        return [
            dict(task)
            for task in self.tasks.all()
            if task.get("board_id") == board_id
        ]

    def _users_by_id(self) -> dict[str, dict]:
        return {
            user["id"]: user for user in self.users.all() if user.get("id")
        }

    @staticmethod
    def _find_by_id(records: list[dict], record_id: str) -> dict | None:
        return next(
            (record for record in records if record.get("id") == record_id), None
        )

    @staticmethod
    def _board_name_taken(
        boards: list[dict], team_id: str, name: str
    ) -> bool:
        return any(
            board.get("team_id") == team_id
            and isinstance(board.get("name"), str)
            and board["name"].casefold() == name.casefold()
            for board in boards
        )

    @staticmethod
    def _task_title_taken(
        tasks: list[dict], board_id: str, title: str
    ) -> bool:
        return any(
            task.get("board_id") == board_id
            and isinstance(task.get("title"), str)
            and task["title"].casefold() == title.casefold()
            for task in tasks
        )

    @staticmethod
    def _public_board(board: dict) -> dict:
        return {
            "id": board.get("id"),
            "name": board.get("name"),
            "description": board.get("description"),
            "team_id": board.get("team_id"),
            "creation_time": board.get("creation_time"),
            "status": board.get("status"),
            "end_time": board.get("end_time"),
        }

    @staticmethod
    def _public_task(task: dict) -> dict:
        return {
            "id": task.get("id"),
            "board_id": task.get("board_id"),
            "title": task.get("title"),
            "description": task.get("description"),
            "user_id": task.get("user_id"),
            "creation_time": task.get("creation_time"),
            "status": task.get("status"),
        }

    @staticmethod
    def _render_report(
        board: dict,
        team: dict | None,
        tasks: list[dict],
        users_by_id: dict[str, dict],
    ) -> str:
        team_id = board.get("team_id") or "-"
        team_name = team.get("name") if team else None
        team_label = f"{team_name} ({team_id})" if team_name else str(team_id)

        counts = {
            status: sum(1 for task in tasks if task.get("status") == status)
            for status in TASK_STATUSES
        }
        summary = (
            f"{len(tasks)} total | "
            f"{counts['OPEN']} open | "
            f"{counts['IN_PROGRESS']} in progress | "
            f"{counts['COMPLETE']} complete"
        )

        lines = [
            "=" * 78,
            "BOARD REPORT".center(78),
            "=" * 78,
            f"Board       : {board.get('name') or '-'}",
            f"Board ID    : {board.get('id') or '-'}",
            f"Team        : {team_label}",
            f"Description : {board.get('description') or '-'}",
            f"Status      : {board.get('status') or '-'}",
            f"Created     : {board.get('creation_time') or '-'}",
            f"Closed      : {board.get('end_time') or '-'}",
            f"Tasks       : {summary}",
            "-" * 78,
            "TASKS",
            "-" * 78,
        ]

        if not tasks:
            lines.append("No tasks.")
        else:
            for index, task in enumerate(tasks, start=1):
                user = users_by_id.get(task.get("user_id"))
                if user:
                    display_name = (
                        user.get("display_name") or user.get("name") or user.get("id")
                    )
                    name = user.get("name")
                    assignee = (
                        f"{display_name} ({name})"
                        if name and name != display_name
                        else str(display_name)
                    )
                else:
                    assignee = str(task.get("user_id") or "-")

                lines.extend(
                    [
                        f"{index}. [{task.get('status') or '-'}] "
                        f"{task.get('title') or '-'}",
                        f"   ID          : {task.get('id') or '-'}",
                        f"   Assigned to : {assignee}",
                        f"   Created     : {task.get('creation_time') or '-'}",
                        f"   Description : {task.get('description') or '-'}",
                        "",
                    ]
                )

        lines.append("=" * 78)
        return "\n".join(lines) + "\n"

    @staticmethod
    def _report_filename(board: dict) -> str:
        board_id = re.sub(r"[^A-Za-z0-9]", "", str(board.get("id") or ""))
        safe_id = board_id[:40] or "unknown"
        name = str(board.get("name") or "board")
        slug = re.sub(r"[^a-z0-9]+", "_", name.casefold()).strip("_")[:40]
        return f"board_{slug or 'board'}_{safe_id}.txt"

    def _write_report(self, filename: str, report: str) -> None:
        path = self.out_dir / filename
        temp_path = self.out_dir / f".{filename}.{os.getpid()}.tmp"

        try:
            self.out_dir.mkdir(parents=True, exist_ok=True)
            temp_path.write_text(report, encoding="utf-8")
            os.replace(temp_path, path)
        except OSError as exc:
            raise StorageError(f"could not write report '{filename}': {exc}") from exc
        finally:
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)
