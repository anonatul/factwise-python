import json
from functools import wraps

from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from planner.exceptions import AppError, ValidationError


def api_view(methods):
    """Keep API views small: method check, CSRF exemption, error mapping."""

    allowed_methods = set(methods)

    def decorator(view):
        @csrf_exempt
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if request.method not in allowed_methods:
                response = JsonResponse(
                    {
                        "error": {
                            "code": "method_not_allowed",
                            "message": f"method {request.method} is not allowed",
                        }
                    },
                    status=405,
                )
                response["Allow"] = ", ".join(methods)
                return response

            try:
                return view(request, *args, **kwargs)
            except AppError as exc:
                return JsonResponse(
                    {"error": {"code": exc.code, "message": str(exc)}},
                    status=exc.status_code,
                )

        return wrapped

    return decorator


def parse_body(request) -> str:
    try:
        return request.body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValidationError("request body must be UTF-8 encoded JSON") from exc


def decode_body(request) -> dict:
    raw = parse_body(request)

    try:
        body = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValidationError(f"request body must be valid JSON: {exc.msg}") from exc

    if not isinstance(body, dict):
        raise ValidationError("request body must be a JSON object")

    return body


def id_request(resource_id: str, **fields) -> str:
    return json.dumps({"id": resource_id, **fields})


def json_response(raw: str, status: int = 200) -> HttpResponse:
    return HttpResponse(raw, status=status, content_type="application/json")
