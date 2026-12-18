from datetime import UTC, datetime
from typing import Any

import structlog
from django.http import HttpRequest, HttpResponse, JsonResponse
from django_ratelimit.exceptions import Ratelimited
from ninja import NinjaAPI
from ninja.errors import HttpError, ValidationError

logger = structlog.get_logger("exceptions")


def _request_path(request: HttpRequest) -> str:
    return request.get_full_path()


def _api_error_body(
    request: HttpRequest,
    status: int,
    message: str,
    error: str,
    errors: Any = None,
) -> dict[str, Any]:
    request_id = request.META.get("REQUEST_ID")
    body = {
        "success": False,
        "statusCode": status,
        "timestamp": datetime.now(UTC).isoformat(),
        "path": _request_path(request),
        "method": request.method,
        "message": message,
        "error": error,
    }
    if request_id:
        body["meta"] = {"requestId": request_id}
    if errors is not None:
        body["errors"] = errors
    return body


def field_errors(details: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Group messages by field: the JSON field or query parameter, a dotted path
    when nested, and `body` when the body itself is invalid."""
    errors: dict[str, list[str]] = {}
    for detail in details:
        loc = [str(part) for part in detail["loc"]]
        # Ninja names the body parameter ("body", "data", <field>); drop that prefix.
        path = loc[2:] if loc[:1] == ["body"] else loc[1:]
        message = str(detail["msg"]).removeprefix("Value error, ")
        message = message[:1].upper() + message[1:]
        if not message.endswith("."):
            message += "."
        errors.setdefault(".".join(path) or "body", []).append(message)
    return errors


def error_response(request: HttpRequest, status: int, message: str, error: str) -> JsonResponse:
    return JsonResponse(_api_error_body(request, status, message, error), status=status)


def not_found_error_handler(request: HttpRequest, exception: Exception) -> JsonResponse:
    del exception
    return error_response(request, 404, "Not Found", "NotFound")


def server_error_handler(request: HttpRequest) -> JsonResponse:
    """Last resort for errors raised outside the API (middleware, URL resolution)."""
    return error_response(request, 500, "An unexpected error occurred.", "InternalServerError")


def register_exception_handlers(api: NinjaAPI) -> None:
    @api.exception_handler(HttpError)
    def http_error_handler(request: HttpRequest, exc: HttpError) -> HttpResponse:
        return api.create_response(
            request,
            _api_error_body(request, exc.status_code, str(exc), type(exc).__name__),
            status=exc.status_code,
        )

    @api.exception_handler(ValidationError)
    def validation_error_handler(request: HttpRequest, exc: ValidationError) -> HttpResponse:
        return api.create_response(
            request,
            _api_error_body(request, 422, "Validation failed", "ValidationError", field_errors(exc.errors)),
            status=422,
        )

    @api.exception_handler(Ratelimited)
    def ratelimited_error_handler(request: HttpRequest, exc: Ratelimited) -> HttpResponse:
        return api.create_response(
            request,
            _api_error_body(request, 429, "Rate limit exceeded.", type(exc).__name__),
            status=429,
        )

    @api.exception_handler(Exception)
    def unhandled_error_handler(request: HttpRequest, exc: Exception) -> HttpResponse:
        request_id = request.META.get("REQUEST_ID", "unknown")
        logger.error("unhandled_error", exc_info=exc, request_id=request_id)
        return api.create_response(
            request,
            _api_error_body(
                request,
                500,
                "An unexpected error occurred.",
                "InternalServerError",
            ),
            status=500,
        )
