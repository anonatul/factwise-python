from django.urls import path

from .views import health, user_collection, user_detail, user_teams

urlpatterns = [
    path("health/", health, name="health"),
    path("users/", user_collection, name="user-collection"),
    path("users/<str:user_id>/teams/", user_teams, name="user-teams"),
    path("users/<str:user_id>/", user_detail, name="user-detail"),
]
