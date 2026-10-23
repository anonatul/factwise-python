import json
import uuid
from datetime import datetime, timezone
from typing import Any

from .exceptions import ValidationError


def new_id() -> str:
    return uuid.uuid4().hex


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def to_json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False)


def decode_json_object(raw: str, field: str = "request") -> dict:
    if not isinstance(raw, str):
        raise ValidationError(f"{field} must be a JSON string")

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValidationError(f"{field} must be valid JSON: {exc.msg}") from exc

    if not isinstance(data, dict):
        raise ValidationError(f"{field} must be a JSON object")

    return data


def require_fields(data: dict, *fields: str) -> None:
    missing = [field for field in fields if data.get(field) is None]
    if missing:
        raise ValidationError(f"missing required field(s): {', '.join(missing)}")


def clean_text(
    value: Any, field: str, max_length: int, *, allow_empty: bool = True
) -> str:
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be a string")

    value = value.strip()
    if not value and not allow_empty:
        raise ValidationError(f"{field} cannot be empty")

    if len(value) > max_length:
        raise ValidationError(f"{field} must be at most {max_length} characters")

    return value


def clean_string(value: Any, field: str, max_length: int) -> str:
    return clean_text(value, field, max_length, allow_empty=False)


def clean_id(value: Any, field: str = "id") -> str:
    return clean_string(value, field, 128)


def parse_iso_datetime(value: Any, field: str, *, default_now: bool = False) -> str:
    if value is None and default_now:
        return now_iso()

    if not isinstance(value, str):
        raise ValidationError(f"{field} must be an ISO-8601 date/time string")

    text = value.strip()
    if not text:
        raise ValidationError(f"{field} cannot be empty")

    if text.endswith("Z"):
        text = text[:-1] + "+00:00"

    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValidationError(f"{field} must be a valid ISO-8601 date/time") from exc

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)

    return parsed.astimezone(timezone.utc).isoformat()
