# FactWise Team Project Planner

A small Django JSON API for managing users, teams, project boards, and tasks. Application data is persisted as local JSON files under `db/`, and board reports are written as `.txt` files under `out/`.

The supplied `UserBase`, `TeamBase`, and `ProjectBoardBase` classes are implemented by concrete services in `planner/`. Django is used as the HTTP adapter.

## Stack

- Python 3.12+
- Django 6.1.2
- Standard library for JSON storage, validation, timestamps, and file writes
- No ORM models, DRF, authentication, or frontend

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py runserver
```

The API is available at `http://127.0.0.1:8000/api/`.

`db/` and `out/` are created automatically when needed. Their runtime contents are ignored by Git; only `.gitkeep` is committed.

## Tests

```bash
python manage.py test
```

This runs the core service tests and the HTTP API tests: **81 tests** at the time of writing.

The service tests can also be run without Django:

```bash
python -m unittest discover -s tests -t . -v
```

The tests use temporary directories through `FACTWISE_DB_DIR` and `FACTWISE_OUT_DIR`, so they do not touch the real `db/` or `out/` folders.

## Architecture

```text
HTTP request
  -> api/views.py
  -> planner/<user|team|board>_service.py
  -> planner/storage.py (JsonCollection)
  -> db/*.json
```

```text
config/                 Django project settings and root URLs
api/                    Thin HTTP adapter: routing, JSON parsing, error mapping
planner/                Framework-independent domain layer
  exceptions.py         Expected application errors and HTTP metadata
  storage.py            Locked, atomic JSON collection
  validation.py         JSON, string, id, and ISO-8601 validation
  user_service.py       UserBase implementation
  team_service.py       TeamBase implementation
  board_service.py      ProjectBoardBase implementation
tests/                  Core service tests (no Django setup required)
db/                     Runtime JSON data
out/                    Exported board reports
```

Why this shape:

- **The domain layer has no Django imports.** This makes the base-class contract directly usable and keeps most tests fast and framework-free.
- **Django is only an adapter.** Views translate URLs and JSON into the base-class request shape and map custom exceptions to HTTP responses.
- **Storage is intentionally small.** `JsonCollection` reads one JSON list per file, writes atomically through a temporary file, and uses a per-file lock for read-modify-write operations.
- **Validation is shared.** Name, id, description, and timestamp rules live in one place so the three services behave consistently.

## API

All request and response bodies are JSON. The API base path is `/api`.

Error shape:

```json
{"error": {"code": "validation_error", "message": "..."}}
```

Status codes:

| Code | Meaning |
|---|---|
| 400 | Invalid input or failed constraint |
| 404 | Referenced record not found |
| 405 | Unsupported HTTP method |
| 409 | Duplicate or invalid state transition |
| 500 | Storage failure |

### Users

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/users/` | Create a user |
| GET | `/api/users/` | List users |
| GET | `/api/users/<id>/` | Describe a user |
| PATCH/PUT | `/api/users/<id>/` | Update a display name |
| GET | `/api/users/<id>/teams/` | List teams where the user is admin or member |

Create body:

```json
{"name": "atul", "display_name": "Atul K"}
```

### Teams

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/teams/` | Create a team |
| GET | `/api/teams/` | List teams |
| GET | `/api/teams/<id>/` | Describe a team |
| PATCH/PUT | `/api/teams/<id>/` | Update team fields |
| GET | `/api/teams/<id>/users/` | List explicit team members |
| POST | `/api/teams/<id>/users/` | Add members |
| DELETE | `/api/teams/<id>/users/` | Remove members |

Create body:

```json
{"name": "alpha", "description": "Alpha team", "admin": "<user-id>"}
```

Add/remove body:

```json
{"users": ["<user-id>", "<user-id>"]}
```

### Boards and tasks

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/boards/` | Create a board |
| GET | `/api/teams/<team-id>/boards/` | List open boards for a team |
| POST | `/api/boards/<board-id>/tasks/` | Add a task |
| PATCH/PUT | `/api/tasks/<task-id>/status/` | Update task status |
| POST | `/api/boards/<board-id>/close/` | Close a board |
| POST | `/api/boards/<board-id>/export/` | Write a board report |

Create board body:

```json
{"name": "launch", "description": "Launch plan", "team_id": "<team-id>"}
```

Add task body:

```json
{
  "title": "Write release notes",
  "description": "Draft the release notes",
  "user_id": "<user-id>"
}
```

Update status body:

```json
{"status": "IN_PROGRESS"}
```

Export response:

```json
{"out_file": "board_launch_<board-id>.txt"}
```

The report is written under `out/` and includes board details, team, status, timestamps, task counts, and each task's assignee and status.

## Assumptions and edge cases

The brief leaves several details open. These are the deliberate choices:

1. **`add_task` needs a board id.** The supplied docstring omits it. The service request accepts `board_id`; the HTTP route supplies it from `/api/boards/<board-id>/tasks/`.
2. **The team admin is not automatically a member.** `get_user_teams` includes teams where the user is the admin or an explicit member. `list_team_users` returns explicit members only.
3. **Descriptions may be empty.** The brief specifies a maximum length but no minimum, so only names and titles are required to be non-empty.
4. **Display-name limits follow the docstrings literally.** Create allows 64 characters; update allows 128.
5. **Names are compared case-insensitively.** Team names are unique globally; board names are unique within a team; task titles are unique within a board.
6. **Lists include ids.** `list_users` and `list_teams` omit ids in the docstrings, but clients need them. The ids are included as a documented extension.
7. **Times are UTC ISO-8601.** User and team creation times are server-generated. Board and task creation times are accepted from the request, normalized to UTC, and default to now if omitted.
8. **A task assignee must exist but need not be a team member.** The brief only requires the user id to be valid.
9. **A closed board is immutable.** It rejects new tasks and task-status changes. A board can close only when all its tasks are `COMPLETE`; an empty board can close.
10. **`DELETE` carries a JSON body.** It keeps the team membership URL compact. Some proxies drop DELETE bodies, so a production API might use a dedicated remove endpoint instead.
11. **`PUT` is a partial update.** This is convenient for the assessment; strict REST semantics would replace the full resource.

## Persistence and limitations

- Data lives in `db/users.json`, `db/teams.json`, `db/boards.json`, and `db/tasks.json`.
- Writes use a temporary file plus `os.replace`, and a per-file `RLock` protects read-modify-write operations inside one process.
- The lock does **not** coordinate multiple OS processes. For production, use a real database with transactions and unique constraints.
- Application data is not stored in Django's database. The in-memory SQLite setting is only a placeholder so Django management commands work.
- There is no authentication, authorization, pagination, or frontend. Those were not part of the brief and would be scope creep here.

## Deliberately not built

- DRF serializers, viewsets, and routers
- Database models or migrations for application data
- Auth/RBAC
- Pagination and filtering APIs
- Frontend
- Docker or deployment configuration
- Task-list or board-detail endpoints not present in the base classes

## Submission

- Repository: private GitHub repository
- Required collaborator: `Factwise1`
- The supplied base classes and `ProblemStatement.md` are left unchanged.
- Runtime files under `db/` and `out/` are not committed.
