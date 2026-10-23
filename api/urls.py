from django.urls import path

from .views import (
    board_close,
    board_collection,
    board_export,
    board_tasks,
    health,
    team_boards,
    team_collection,
    team_detail,
    team_users,
    task_status,
    user_collection,
    user_detail,
    user_teams,
)

urlpatterns = [
    path("health/", health, name="health"),
    path("users/", user_collection, name="user-collection"),
    path("users/<str:user_id>/teams/", user_teams, name="user-teams"),
    path("users/<str:user_id>/", user_detail, name="user-detail"),
    path("teams/", team_collection, name="team-collection"),
    path("teams/<str:team_id>/users/", team_users, name="team-users"),
    path("teams/<str:team_id>/boards/", team_boards, name="team-boards"),
    path("teams/<str:team_id>/", team_detail, name="team-detail"),
    path("boards/", board_collection, name="board-collection"),
    path("boards/<str:board_id>/tasks/", board_tasks, name="board-tasks"),
    path("boards/<str:board_id>/close/", board_close, name="board-close"),
    path("boards/<str:board_id>/export/", board_export, name="board-export"),
    path("tasks/<str:task_id>/status/", task_status, name="task-status"),
]
