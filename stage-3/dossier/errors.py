"""Error type and JSON error bodies (spec §5)."""
from __future__ import annotations


class ApiError(Exception):
    """An HTTP error with the spec's status, code and a human-readable message."""

    def __init__(self, status: int, code: str, message: str = ""):
        super().__init__(message or code)
        self.status = status
        self.code = code
        self.message = message or code.replace("_", " ")

    def body(self) -> dict:
        return {"error": {"code": self.code, "message": self.message}}


def malformed(msg: str = "request body is malformed") -> ApiError:
    return ApiError(400, "malformed_request", msg)


def missing_idem() -> ApiError:
    return ApiError(400, "missing_idempotency_key", "Idempotency-Key header is required")


def unauthenticated(msg: str = "missing or invalid bearer token") -> ApiError:
    return ApiError(401, "unauthenticated", msg)


def not_found(msg: str = "not found") -> ApiError:
    return ApiError(404, "not_found", msg)


def idem_reuse() -> ApiError:
    return ApiError(409, "idempotency_key_reuse", "Idempotency-Key already used with a different request body")


def email_taken() -> ApiError:
    return ApiError(409, "email_taken", "email already registered")


def invalid(msg: str = "validation failed") -> ApiError:
    return ApiError(422, "validation_failed", msg)
