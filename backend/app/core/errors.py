"""Domain exceptions and the consistent error response schema."""
from typing import Any


class AppError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, details: Any = None):
        super().__init__(message)
        self.message = message
        self.details = details


class NotFoundError(AppError):
    status_code, code = 404, "not_found"


class ConflictError(AppError):
    status_code, code = 409, "conflict"


class AuthenticationError(AppError):
    status_code, code = 401, "unauthenticated"


class PermissionDeniedError(AppError):
    status_code, code = 403, "forbidden"


class RateLimitedError(AppError):
    status_code, code = 429, "rate_limited"


class UpstreamError(AppError):
    status_code, code = 502, "upstream_error"
