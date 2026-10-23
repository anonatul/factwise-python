from django.urls import path

from .views import (
    health,
    team_collection,
    team_detail,
    team_users,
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
    path("teams/<str:team_id>/", team_detail, name="team-detail"),
]
