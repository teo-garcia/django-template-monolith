import pytest
from django.test import Client, override_settings

from app.config.env import AppSettings


@override_settings(SECURE_SSL_REDIRECT=True, ALLOWED_HOSTS=["api.example.com"])
def test_https_redirect_exempts_only_the_liveness_probe() -> None:
    client = Client()
    assert client.get("/health/live", HTTP_HOST="localhost:8000").status_code == 200
    for path in ("/", "/health", "/health/ready", "/health/live/extra", "/api/v1/tasks"):
        response = client.get(path, HTTP_HOST="api.example.com")
        assert response.status_code == 301
        assert response.headers["Location"] == f"https://api.example.com{path}"


@override_settings(SECURE_SSL_REDIRECT=True)
@pytest.mark.parametrize(("trusted", "expected"), [(False, 301), (True, 200)])
def test_forwarded_https_requires_a_trusted_proxy(trusted: bool, expected: int) -> None:
    config = AppSettings(trust_forwarded_proto=trusted)
    with override_settings(SECURE_PROXY_SSL_HEADER=config.proxy_ssl_header):
        client = Client()
        assert client.get("/", HTTP_X_FORWARDED_PROTO="https").status_code == expected
        assert client.get("/", HTTP_X_FORWARDED_PROTO="http").status_code == 301


@pytest.mark.django_db
def test_liveness_reports_no_dependency_checks() -> None:
    response = Client().get("/health/live")
    assert response.status_code == 200

    data = response.json()
    assert data["status"] == "ok"
    assert isinstance(data["timestamp"], str)
    assert isinstance(data["version"], str)
    # Probing dependencies here would let an outage restart a healthy process.
    assert "checks" not in data


@pytest.mark.django_db
def test_readiness_uses_the_shared_health_contract() -> None:
    response = Client().get("/health/ready")
    assert response.status_code == 200

    data = response.json()
    assert data["status"] == "ok"
    assert isinstance(data["timestamp"], str)
    assert isinstance(data["version"], str)
    assert data["checks"]["database"] == "up"
    assert data["checks"]["redis"] == "up"


@pytest.mark.django_db
def test_health_agrees_with_readiness() -> None:
    client = Client()
    overall = client.get("/health").json()
    ready = client.get("/health/ready").json()

    assert overall["status"] in ("ok", "degraded", "down")
    # Reporting different statuses for the same failure was drift, not a feature.
    assert overall["status"] == ready["status"]
    assert overall["checks"] == ready["checks"]
