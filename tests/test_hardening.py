import json
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.test import Client, RequestFactory, override_settings

from app.config.env import get_settings
from app.shared.metrics.middleware import UNKNOWN_ROUTE
from app.shared.ratelimit import client_address

TASKS = "/api/v1/tasks"


def post(client: Client, body: object, content_type: str = "application/json") -> object:
    data = body if isinstance(body, str) else json.dumps(body)
    return client.post(TASKS, data=data, content_type=content_type)


@pytest.fixture
def client() -> Client:
    return Client()


@pytest.mark.parametrize(
    ("hops", "forwarded", "expected"),
    [
        (0, "198.51.100.7", "10.0.0.1"),
        (1, "", "10.0.0.1"),
        (1, "198.51.100.7", "198.51.100.7"),
        (1, "192.0.2.1, 198.51.100.7", "198.51.100.7"),
        (2, "192.0.2.1, 198.51.100.7", "192.0.2.1"),
        (2, "198.51.100.7", "10.0.0.1"),
        (1, "not-an-ip", "10.0.0.1"),
        (1, "2001:db8::1", "2001:db8::1"),
    ],
)
def test_client_address_follows_trusted_hops(hops: int, forwarded: str, expected: str) -> None:
    request = RequestFactory().get("/", REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR=forwarded)
    with patch.object(get_settings(), "trust_proxy_hops", hops):
        assert client_address("api", request) == expected


@pytest.mark.django_db(transaction=True)
class TestErrorMapping:
    @pytest.mark.parametrize(
        "body",
        [
            {"title": "   "},
            {"title": "a\u0000b"},
            {"title": "a", "unexpected": True},
            {"title": "a", "description": "x" * 2001},
            {"title": None},
        ],
    )
    def test_invalid_create_is_422(self, client: Client, body: dict[str, object]) -> None:
        response = post(client, body)
        assert response.status_code == 422  # type: ignore[attr-defined]
        assert response.json()["success"] is False  # type: ignore[attr-defined]

    @pytest.mark.parametrize(
        ("body", "field"),
        [
            ({"title": "   "}, "title"),
            ({"title": None}, "title"),
            ({"title": "a", "priority": 99}, "priority"),
            ({"title": "a", "status": "nope"}, "status"),
            ({"title": "a", "unexpected": True}, "unexpected"),
            ({"title": "a\u0000b"}, "title"),
            ([1], "body"),
        ],
    )
    def test_validation_errors_map_fields_to_messages(self, client: Client, body: object, field: str) -> None:
        data = post(client, body).json()  # type: ignore[attr-defined]
        assert data["error"] == "ValidationError"
        assert list(data["errors"]) == [field]
        assert all(m.endswith(".") and "Value error" not in m for m in data["errors"][field])

    @pytest.mark.parametrize("query", ["page=0", "page=abc", "pageSize=0", "pageSize=101", "status=nope"])
    def test_invalid_query_errors_name_the_parameter(self, client: Client, query: str) -> None:
        response = client.get(f"{TASKS}?{query}")
        assert response.status_code == 422
        assert list(response.json()["errors"]) == [query.split("=")[0]]

    def test_broken_json_is_400_and_wrong_content_type_is_415(self, client: Client) -> None:
        assert post(client, '{"title":').status_code == 400  # type: ignore[attr-defined]
        assert post(client, "title=a", "text/plain").status_code == 415  # type: ignore[attr-defined]

    def test_patch_can_clear_description_but_not_title(self, client: Client) -> None:
        created = post(client, {"title": "t", "description": "d"}).json()["data"]  # type: ignore[attr-defined]
        url = f"{TASKS}/{created['id']}"

        cleared = client.patch(url, data=json.dumps({"description": None}), content_type="application/json")
        assert cleared.status_code == 200
        assert client.get(url).json()["data"]["description"] is None

        rejected = client.patch(url, data=json.dumps({"title": None}), content_type="application/json")
        assert rejected.status_code == 422

    def test_task_fields_are_camel_case(self, client: Client) -> None:
        data = post(client, {"title": "t"}).json()["data"]  # type: ignore[attr-defined]
        assert {"createdAt", "updatedAt"} <= data.keys()
        assert "created_at" not in data

    def test_malformed_id_is_404(self, client: Client) -> None:
        response = client.get(f"{TASKS}/not-an-id")
        assert response.status_code == 404
        assert response.json()["success"] is False

    def test_unsupported_method_uses_error_envelope(self, client: Client) -> None:
        response = client.delete(TASKS)
        assert response.status_code == 405
        assert response.json()["success"] is False
        assert "Allow" in response.headers


def test_invalid_request_id_is_replaced(client: Client) -> None:
    response = client.get("/health/live", headers={"x-request-id": "bad id <script>"})
    assert response.headers["x-request-id"] != "bad id <script>"
    assert client.get("/health/live", headers={"x-request-id": "abc-1.2_3"}).headers["x-request-id"] == "abc-1.2_3"


def test_unmatched_routes_share_one_metric_label(client: Client) -> None:
    client.get("/__scan__/one")
    body = client.get("/metrics").content.decode()
    assert f'route="{UNKNOWN_ROUTE}"' in body
    assert "__scan__" not in body


@pytest.mark.django_db(transaction=True)
@override_settings(RATELIMIT_RATE="1/m")
def test_rate_limited_response_has_retry_after(client: Client) -> None:
    cache.clear()
    client.get(TASKS)
    limited = client.get(TASKS)
    assert limited.status_code == 429
    assert int(limited.headers["retry-after"]) > 0


@pytest.mark.django_db(transaction=True)
def test_rate_limiting_fails_open_when_the_cache_is_down(client: Client) -> None:
    with patch("app.shared.ratelimit.get_usage", side_effect=ConnectionError("redis down")):
        assert client.get(TASKS).status_code == 200
