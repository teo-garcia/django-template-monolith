import asyncio
import json
import logging
from collections.abc import Iterator, Mapping
from typing import Any
from unittest.mock import patch

import pytest
import structlog
from django.db import DatabaseError
from django.test import Client
from httpx import ASGITransport, AsyncClient
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider

from app.modules.tasks.management.commands.seed import Command
from app.modules.tasks.service import TasksService
from app.shared.logging.config import configure_logging


@pytest.fixture(autouse=True)
def restore_logging(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    config = structlog.get_config()
    for name in ("", "uvicorn", "uvicorn.error", "uvicorn.access", "django", "django.request", "django.server"):
        logger = logging.getLogger(name)
        for attr in ("handlers", "level", "propagate", "disabled"):
            monkeypatch.setattr(logger, attr, getattr(logger, attr))
        logger.handlers = []
    try:
        yield
    finally:
        structlog.configure(**config)


def request_events(capsys: pytest.CaptureFixture[str]) -> list[dict[str, Any]]:
    captured = capsys.readouterr()
    assert "private" not in captured.out + captured.err
    events = [json.loads(line) for line in captured.out.splitlines()]
    return [event for event in events if event["event"] == "request"]


async def test_concurrent_request_logs(capsys: pytest.CaptureFixture[str]) -> None:
    from app.config.asgi import application

    configure_logging()
    tracer = TracerProvider().get_tracer(__name__)

    def fail(item: str) -> None:
        if item == "private-db":
            raise DatabaseError(item)
        raise RuntimeError(item)

    async with AsyncClient(transport=ASGITransport(app=application), base_url="http://localhost") as client:
        with (
            tracer.start_as_current_span("probe"),
            patch.object(TasksService, "find_one", fail),
            patch("app.shared.ratelimit.get_usage", side_effect=ConnectionError("private")),
        ):
            context = trace.get_current_span().get_span_context()
            responses = await asyncio.gather(
                client.get("/", headers={"authorization": "private"}),
                client.get("/api/v1/tasks/private-db?private", headers={"x-request-id": "req1"}),
                client.get("/api/v1/tasks/private-app", headers={"x-request-id": "req2"}),
                client.post("/api/v1/tasks", json={"private": True}, headers={"x-request-id": "invalid private"}),
                client.get("/private-unmatched"),
            )
    logging.getLogger("uvicorn.access").info("private")
    logging.getLogger("django.request").error("private", exc_info=RuntimeError("private"))
    events = request_events(capsys)
    assert len(events) == len(responses)
    assert [r.status_code for r in responses] == [200, 500, 500, 422, 404]
    assert responses[1].headers["x-request-id"] == "req1"
    assert responses[2].headers["x-request-id"] == "req2"
    assert len({r.headers["x-request-id"] for r in responses}) == len(responses)
    expected_routes = ["/", "/api/v1/tasks/<id>", "/api/v1/tasks/<id>", "/api/v1/tasks", "unmatched"]
    for index, response in enumerate(responses):
        request_id = response.headers["x-request-id"]
        assert request_id == response.json()["meta"]["requestId"]
        (event,) = [event for event in events if event["request_id"] == request_id]
        assert event["method"] == response.request.method
        assert event["status"] == response.status_code
        assert event["duration_ms"] >= 0
        assert event["timestamp"]
        assert event["trace_id"] == f"{context.trace_id:032x}"
        assert event["span_id"] == f"{context.span_id:016x}"
        assert event["route"] == expected_routes[index]
        assert event["level"] == ["info", "error", "error", "warning", "warning"][index]
        if index in (1, 2):
            assert event["error_kind"] == ("database" if index == 1 else "application")


def test_wsgi_request(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging()
    response = Client().get("/private")
    (event,) = request_events(capsys)
    assert event["status"] == 404
    assert event["route"] == "unmatched"
    assert event["request_id"] == response.headers["x-request-id"]


def test_seed_failure(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging()
    with (
        patch("app.modules.tasks.management.commands.seed.Task.objects.all", side_effect=RuntimeError("private")),
        pytest.raises(SystemExit) as exc,
    ):
        Command().handle()
    assert exc.value.code == 1
    captured = capsys.readouterr()
    assert "private" not in captured.out + captured.err
    assert json.loads(captured.out)["event"] == "seed_failed"


async def test_disconnect_before_body(capsys: pytest.CaptureFixture[str]) -> None:
    from app.config.asgi import application

    configure_logging()

    async def disconnect() -> dict[str, Any]:
        return {"type": "http.disconnect"}

    async def send(message: Mapping[str, Any]) -> None:
        pytest.fail("disconnected client cannot receive a response")

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/private",
        "query_string": b"",
        "headers": [(b"x-request-id", b"req3")],
    }
    await application(scope, disconnect, send)
    (event,) = request_events(capsys)
    assert event["status"] == 499
    assert event["request_id"] == "req3"
    assert event["error_kind"] == "client_disconnect"


def test_seed_startup_failure(capsys: pytest.CaptureFixture[str]) -> None:
    import manage

    with (
        patch("sys.argv", ["manage.py", "seed"]),
        patch("app.config.env.get_settings", side_effect=ValueError("private")),
        pytest.raises(SystemExit) as exc,
    ):
        manage.main()
    assert exc.value.code == 1
    captured = capsys.readouterr()
    assert "private" not in captured.out + captured.err
    assert json.loads(captured.out)["event"] == "seed_failed"


async def test_disconnect_during_task_lookup(capsys: pytest.CaptureFixture[str]) -> None:
    from threading import Event

    from app.config.asgi import application

    configure_logging()
    entered = Event()
    release = Event()
    first = True

    def slow_lookup(item: str) -> None:
        entered.set()
        release.wait(timeout=3)
        raise RuntimeError(item)

    async def receive() -> dict[str, Any]:
        nonlocal first
        if first:
            first = False
            return {"type": "http.request", "body": b""}
        assert await asyncio.to_thread(entered.wait, 3)
        asyncio.get_running_loop().call_later(0.05, release.set)
        return {"type": "http.disconnect"}

    async def send(message: Mapping[str, Any]) -> None:
        pytest.fail("disconnected client cannot receive a response")

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/v1/tasks/private",
        "query_string": b"",
        "headers": [(b"x-request-id", b"slow-get")],
    }
    with (
        patch.object(TasksService, "find_one", slow_lookup),
        patch("app.shared.ratelimit.get_usage", return_value=None),
    ):
        await application(scope, receive, send)
    (event,) = request_events(capsys)
    assert event["status"] == 499
    assert event["route"] == "/api/v1/tasks/<id>"
    assert event["request_id"] == "slow-get"
