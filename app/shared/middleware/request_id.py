import re
import uuid
from collections.abc import Callable

import structlog
from django.http import HttpRequest, HttpResponse
from opentelemetry import trace

_VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,128}")


def request_context(incoming: str) -> dict[str, str]:
    request_id = incoming if _VALID_REQUEST_ID.fullmatch(incoming) else str(uuid.uuid4())
    fields = {"request_id": request_id}
    span_context = trace.get_current_span().get_span_context()
    if span_context.is_valid:
        fields["trace_id"] = format(span_context.trace_id, "032x")
        fields["span_id"] = format(span_context.span_id, "016x")
    return fields


class RequestIdMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        context = request_context(request.headers.get("x-request-id", ""))
        request.META["REQUEST_ID"] = context["request_id"]
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(**context)
        try:
            response = self.get_response(request)
            response["X-Request-ID"] = context["request_id"]
            return response
        finally:
            structlog.contextvars.clear_contextvars()
