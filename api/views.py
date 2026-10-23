import json

from django.http import JsonResponse

from planner.board_service import BoardService
from planner.team_service import TeamService
from planner.user_service import UserService

from .http import api_view, decode_body, id_request, json_response, parse_body


@api_view(["GET"])
def health(request):
    """Small liveness endpoint used to verify the Django wiring."""
    return JsonResponse({"status": "ok"})


@api_view(["GET", "POST"])
def user_collection(request):
    service = UserService()

    if request.method == "GET":
        return json_response(service.list_users())

    return json_response(service.create_user(parse_body(request)), status=201)


@api_view(["GET", "PATCH", "PUT"])
def user_detail(request, user_id):
    service = UserService()

    if request.method == "GET":
        return json_response(service.describe_user(id_request(user_id)))

    body = decode_body(request)
    return json_response(service.update_user(id_request(user_id, user=body)))


@api_view(["GET"])
def user_teams(request, user_id):
    service = UserService()
    return json_response(service.get_user_teams(id_request(user_id)))


@api_view(["GET", "POST"])
def team_collection(request):
    service = TeamService()

    if request.method == "GET":
        return json_response(service.list_teams())

    return json_response(service.create_team(parse_body(request)), status=201)


@api_view(["GET", "PATCH", "PUT"])
def team_detail(request, team_id):
    service = TeamService()

    if request.method == "GET":
        return json_response(service.describe_team(id_request(team_id)))

    body = decode_body(request)
    return json_response(service.update_team(id_request(team_id, team=body)))


@api_view(["GET", "POST", "DELETE"])
def team_users(request, team_id):
    service = TeamService()

    if request.method == "GET":
        return json_response(service.list_team_users(id_request(team_id)))

    body = decode_body(request)
    payload = id_request(team_id, users=body.get("users"))
    if request.method == "POST":
        return json_response(service.add_users_to_team(payload))

    return json_response(service.remove_users_from_team(payload))


@api_view(["GET"])
def team_boards(request, team_id):
    service = BoardService()
    return json_response(service.list_boards(id_request(team_id)))


@api_view(["POST"])
def board_collection(request):
    service = BoardService()
    return json_response(service.create_board(parse_body(request)), status=201)


@api_view(["POST"])
def board_tasks(request, board_id):
    service = BoardService()
    body = decode_body(request)
    body["board_id"] = board_id
    return json_response(service.add_task(json.dumps(body)), status=201)


@api_view(["POST"])
def board_close(request, board_id):
    service = BoardService()
    return json_response(service.close_board(id_request(board_id)))


@api_view(["POST"])
def board_export(request, board_id):
    service = BoardService()
    return json_response(service.export_board(id_request(board_id)))


@api_view(["PATCH", "PUT"])
def task_status(request, task_id):
    service = BoardService()
    body = decode_body(request)
    return json_response(
        service.update_task_status(id_request(task_id, status=body.get("status")))
    )
