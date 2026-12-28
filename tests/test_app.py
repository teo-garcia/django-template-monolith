import os
import subprocess
import sys

import pytest
from django.test import Client


@pytest.mark.django_db
def test_service_info_available() -> None:
    client = Client()
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["status"] == "ok"


@pytest.mark.django_db
def test_openapi_docs_available() -> None:
    client = Client()
    response = client.get("/docs", follow=True)
    assert response.status_code == 200
    assert b'"validatorUrl": null' in response.content
    for asset in ("swagger-ui-bundle.js", "swagger-ui-init.js", "swagger-ui.css"):
        path = f"/static/ninja/{asset}"
        assert path.encode() in response.content
        assert client.get(path).status_code == 200


def test_docs_disabled_at_startup() -> None:
    # The Django URLconf is built at process startup.
    subprocess.run(
        [
            sys.executable,
            "-c",
            """import django
django.setup()
from django.test import Client
client = Client(headers={"host": "localhost"})
for path in ("/docs", "/openapi.json", "/static/ninja/swagger-ui-bundle.js"):
    assert client.get(path).status_code == 404, path
assert client.get("/health/live").status_code == 200
""",
        ],
        env={
            **os.environ,
            "DJANGO_SETTINGS_MODULE": "app.config.settings",
            "DOCS_ENABLED": "false",
            "ALLOWED_HOSTS": "localhost",
            "OTEL_ENABLED": "false",
        },
        check=True,
        timeout=20,
    )


@pytest.mark.django_db
def test_openapi_schema_lists_operational_and_api_routes() -> None:
    client = Client()
    response = client.get("/openapi.json")

    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/" in paths
    assert "/health/live" in paths
    assert "/health/ready" in paths
    assert "/health" in paths
    assert "/metrics" in paths
    assert "/api/v1/tasks" in paths
    assert "/api/v1/tasks/{id}" in paths
    schemas = response.json()["components"]["schemas"]
    assert "ErrorEnvelope" in schemas
    assert "SuccessEnvelope" in schemas
    assert "TaskListResponse" in schemas

    # Successful payloads travel inside the envelope, so the documented schema
    # must describe the wrapper with the payload under `data`.
    list_schema = paths["/api/v1/tasks"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    assert list_schema["allOf"][0]["$ref"] == "#/components/schemas/SuccessEnvelope"
    assert list_schema["allOf"][1]["properties"]["data"]["$ref"] == "#/components/schemas/TaskListResponse"

    # Health is parsed by orchestrators and must stay unwrapped.
    health_response = paths["/health"]["get"]["responses"]["200"]
    health_content = health_response.get("content", {}).get("application/json")
    if health_content and "schema" in health_content:
        assert "allOf" not in health_content["schema"]


def test_unknown_route_uses_error_envelope() -> None:
    client = Client()
    response = client.get(
        "/missing",
        headers={"x-request-id": "00000000-0000-4000-8000-000000000001"},
    )

    assert response.status_code == 404
    assert response.json() == {
        "success": False,
        "statusCode": 404,
        "timestamp": response.json()["timestamp"],
        "path": "/missing",
        "method": "GET",
        "message": "Not Found",
        "error": "NotFound",
        "meta": {"requestId": "00000000-0000-4000-8000-000000000001"},
    }


@pytest.mark.django_db
def test_openapi_documents_task_fields_and_validation_errors() -> None:
    schemas = Client().get("/openapi.json").json()["components"]["schemas"]
    task = schemas["TaskResponse"]
    assert len(task["properties"]) == 7
    assert sorted(task["required"]) == sorted(task["properties"])
    assert task["properties"]["status"] == {"$ref": "#/components/schemas/TaskStatus"}
    assert len(schemas["TaskStatus"]["enum"]) == 4
    errors = schemas["ErrorEnvelope"]["properties"]["errors"]["anyOf"][0]
    assert errors["additionalProperties"]["items"] == {"type": "string"}
    assert "success" in schemas["ErrorEnvelope"]["required"]


@pytest.mark.django_db
def test_create_task_openapi_examples_match_the_api() -> None:
    client = Client()
    path = "/api/v1/tasks"
    operation = client.get("/openapi.json").json()["paths"][path]["post"]
    example = operation["requestBody"]["content"]["application/json"]["example"]
    assert example == {
        "title": "Plan the release",
        "description": "Review the checklist",
        "priority": 3,
        "status": "PENDING",
    }
    response = client.post(path, example, content_type="application/json")
    assert response.status_code == 201
    documented = operation["responses"]["201"]["content"]["application/json"]["example"]
    created = response.json()
    assert created.keys() == documented.keys()
    assert created["data"].keys() == documented["data"].keys()
    assert {field: created["data"][field] for field in example} == example

    response = client.post(path, {**example, "title": "   "}, content_type="application/json")
    assert response.status_code == 422
    documented = operation["responses"]["422"]["content"]["application/json"]["example"]
    rejected = response.json()
    assert {**rejected, "timestamp": documented["timestamp"], "meta": documented["meta"]} == documented
