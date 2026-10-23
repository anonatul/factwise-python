class AppError(Exception):
    """Base class for expected application errors."""

    status_code = 500
    code = "internal_error"


class ValidationError(AppError, ValueError):
    """The request is malformed or violates a documented constraint."""

    status_code = 400
    code = "validation_error"


class NotFoundError(AppError):
    """The requested record does not exist."""

    status_code = 404
    code = "not_found"


class ConflictError(AppError):
    """The request conflicts with existing data, such as a duplicate name."""

    status_code = 409
    code = "conflict"


class InvalidStateError(ConflictError):
    """The record exists, but the requested state change is not allowed."""

    code = "invalid_state"


class StorageError(AppError):
    """The local persistence layer could not be read or written."""

    status_code = 500
    code = "storage_error"
