import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

import structlog
from django.core.handlers.asgi import ASGIHandler
from django.http import HttpRequest, HttpResponse

from app.shared.metrics.middleware import UNKNOWN_ROUTE, route_label
from app.shared.middleware.request_id import request_context

logger = structlog.get_logger("http")
HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD", "TRACE", "CONNECT"}
Message = Mapping[str, Any]


@dataclass
class RequestLog:
    method: str | None
    start: float = field(default_factory=time.perf_counter)
    request: HttpRequest | None = field(default=None, repr=False)
    context: dict[str, str] = field(default_factory=dict)

    def complete(self, status: int) -> None:
        # The sync view can still be running when ASGI receives a disconnect.
        # Resolve the route from the request, even without a response.
        request, self.request = self.request, None
        error_kind = request.META.get("API_ERROR_KIND", "application") if request else "application"
        if status == 499:
            error_kind = "client_disconnect"
        log = logger.error if status >= 500 else logger.warning if status >= 400 else logger.info
        log(
            "request",
            method=self.method if self.method in HTTP_METHODS else "OTHER",
            route=route_label(request) if request else UNKNOWN_ROUTE,
            status=status,
            duration_ms=round((time.perf_counter() - self.start) * 1000, 2),
            **self.context,
            **({"error_kind": error_kind} if status >= 499 else {}),
        )


class LoggingMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        # ASGI owns the completion when present. WSGI finishes here.
        pending = getattr(request, "scope", {}).get("request_log")
        event = pending or RequestLog(request.method)
        event.request = request
        event.context = structlog.contextvars.get_contextvars()
        response = self.get_response(request)
        if pending is None:
            event.complete(response.status_code)
        return response


class ASGILoggingMiddleware:
    """Django can discard a disconnected request before sync middleware runs."""

    def __init__(self, app: ASGIHandler) -> None:
        self.app = app

    async def __call__(
        self,
        scope: dict[str, Any],
        receive: Callable[[], Awaitable[Message]],
        send: Callable[[Message], Awaitable[None]],
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        event = RequestLog(scope["method"])
        status = 500
        disconnected = False
        sent = False

        async def observe_receive() -> Message:
            nonlocal disconnected
            message = await receive()
            if message["type"] == "http.disconnect" and not sent:
                disconnected = True
            return message

        async def observe_send(message: Message) -> None:
            nonlocal status, disconnected, sent
            try:
                await send(message)
            except OSError:
                disconnected = True
                raise
            if message["type"] == "http.response.start":
                status = message["status"]
            if message["type"] == "http.response.body" and not message.get("more_body"):
                sent = True

        try:
            await self.app({**scope, "request_log": event}, observe_receive, observe_send)
        finally:
            if "request_id" not in event.context:
                values = [v.decode("latin1") for k, v in scope.get("headers", ()) if k.lower() == b"x-request-id"]
                event.context = request_context(",".join(values))
            event.complete(499 if disconnected else status)
