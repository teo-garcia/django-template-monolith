from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

from app.shared.exceptions.handlers import error_response


class JsonContentTypeMiddleware:
    """Answers 415 when a request body is not declared as application/json."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        has_body = request.method in {"POST", "PUT", "PATCH"} and request.META.get("CONTENT_LENGTH") not in {
            None,
            "",
            "0",
        }
        if has_body and request.content_type != "application/json":
            return error_response(request, 415, "Unsupported Media Type", "UnsupportedMediaType")
        return self.get_response(request)
