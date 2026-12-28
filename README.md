<div align="center">

# Django Template Monolith

**Production-ready Django starter with Django Ninja, PostgreSQL, Redis, and
modern Python tooling**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](https://python.org)
[![Django](https://img.shields.io/badge/Django-6.1-092E20?logo=django&logoColor=white)](https://djangoproject.com)
[![Django Ninja](https://img.shields.io/badge/Django_Ninja-1.4-009688)](https://django-ninja.dev)

Part of the [@teo-garcia/stack](https://github.com/teo-garcia/stack)
ecosystem

</div>

---

## Features

| Category          | Technologies                                          |
| ----------------- | ----------------------------------------------------- |
| **Framework**     | Django 6.1 with ASGI (Uvicorn/Gunicorn)               |
| **API**           | Django Ninja (automatic OpenAPI, Pydantic schemas)     |
| **Database**      | PostgreSQL 17, Django ORM, native migrations           |
| **Cache**         | Redis with django-redis                                |
| **Type Safety**   | mypy strict mode with django-stubs                     |
| **Testing**       | pytest-django, pytest-cov                              |
| **Code Quality**  | Ruff (lint + format), pre-commit, commitizen           |
| **Observability** | structlog (JSON), Prometheus metrics, request ID       |
| **Security**      | Security headers, rate limiting, CORS                  |
| **Infra**         | Docker (multi-stage), Compose, Renovate                |

---

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) for dependency management
- Docker and Docker Compose
- PostgreSQL
- Redis

---

## Quick Start

```bash
uv sync --frozen
cp .env.example .env
cp .env.test.example .env.test
docker compose up -d db redis
uv run python manage.py migrate
make dev
```

Open Swagger UI at `http://localhost:8000/docs`. Expand `POST /api/v1/tasks`,
select **Try it out**, and execute the example request. The OpenAPI schema is
available at `/openapi.json`.

`make dev` and development Compose enable Swagger UI by default. Use
`DOCS_ENABLED=false` to disable the documentation, schema, and Swagger UI assets.
Production Compose keeps them disabled unless you explicitly set `DOCS_ENABLED=true`.

---

## Scripts (Makefile)

| Command            | Description                              |
| ------------------ | ---------------------------------------- |
| `make dev`         | Start dev server with hot reload         |
| `make start`       | Run production server (Gunicorn)         |
| `make build`       | Build production Docker image            |
| `make test`        | Run tests                                |
| `make test-cov`    | Run tests with coverage                  |
| `make check`       | Run lint, format, types, Django system and deployment checks, and tests |
| `make django-check-deploy` | Run Django deployment checks and fail on warnings |
| `make lint`        | Lint and fix with Ruff                   |
| `make lint-types`  | Type check with mypy                     |
| `make format`      | Format with Ruff                         |
| `make db-migrate`  | Generate new migration                   |
| `make db-deploy`   | Apply all migrations                     |
| `make db-reset`    | Flush and re-migrate                     |
| `make db-seed`     | Seed deterministic sample data           |
| `make docker-dev`  | Start full stack via Docker Compose      |

---

## Migration Safety

Run Django migrations as a pre-deploy step with `make db-deploy` before the new
application version starts. Do not run migrations from application startup,
request handlers, seed scripts, or tests that point at a shared database.

Production migrations must be backward-compatible with the currently running
version. Use expand-contract changes: add nullable columns, new tables, and new
indexes before code depends on them; backfill explicitly when needed; deploy code
that stops reading the old shape; then remove or narrow schema in a later
release.

`make db-deploy` is safe to re-run when there are no pending migrations.
Production rollback is a database backup restore plus compatible code, or a
forward-fix migration. Django's targeted migrate commands may be useful locally,
but this template does not treat down migrations as the primary production
rollback strategy. `make db-reset` is local/test-only.

Avoid destructive one-step migrations, renaming columns without a compatibility
window, adding non-null columns without defaults/backfills, and combining schema
contraction with the first code release that stops using the old shape.

---

## Health and Observability

| Endpoint            | Description                                          |
| ------------------- | ---------------------------------------------------- |
| `GET /health/live`  | Liveness probe                                       |
| `GET /health/ready` | Readiness probe (checks PostgreSQL + Redis)          |
| `GET /health`       | Full health summary with dependency and runtime info |
| `GET /metrics`      | Prometheus metrics endpoint                          |

Structured JSON logs are emitted via `structlog`, with request ID propagation
through the shared middleware stack. An incoming `X-Request-ID` is kept only if
it matches `[A-Za-z0-9._-]{1,128}`. Other values are replaced. The `request`
event includes `request_id`, method, route pattern, status and `duration_ms`.
Set `LOG_JSON=false` for console output in development. Framework logs retain
the source and severity without message text.

### API behavior

- Task fields are camelCase (`createdAt`, `updatedAt`). `PATCH` leaves omitted
  fields unchanged; `description: null` clears the description.
- Invalid values, unknown fields and blank titles return 422; broken JSON 400;
  a non-JSON body 415; unknown or malformed ids 404; unsupported methods 405.
  Every error uses the error envelope; a 422 adds `errors`, a map from each
  field (or query parameter, dotted when nested, `body` for a non-object body)
  to its messages. Task ids are UUID strings. Unexpected errors return a generic 500
  and the completion log records the failure category without exception text.
- Requests that match no route are counted as `route="unmatched"` in metrics.
- Rate limits are keyed on the client address. With `TRUST_PROXY_HOPS=N` the Nth
  entry from the right of `X-Forwarded-For` is used (`1` behind the bundled
  nginx, which the production compose file sets). With `0` the header is
  ignored. `gunicorn.conf.py` stops uvicorn from rewriting the address itself.
  A `429` carries `X-RateLimit-*` and `Retry-After`.
- If Redis is down, requests keep working (rate limiting is skipped, with a
  warning) and `/health/ready` returns 503. If PostgreSQL is down, readiness
  returns 503 and API requests fail fast (3 s connect timeout) with a 500
  error envelope. Both recover on their own.

---

## Environment Variables

| Variable         | Description                  | Default                  |
| ---------------- | ---------------------------- | ------------------------ |
| `DEBUG`          | Django debug mode            | `false`                  |
| `PORT`           | Direct server or development Compose host port | `8000` |
| `HTTP_PORT`      | Nginx host port in production compose | `8080` |
| `DATABASE_URL`   | PostgreSQL connection string | Required                 |
| `REDIS_HOST`     | Redis host                   | `localhost`              |
| `REDIS_PORT`     | Redis port                   | `6379`                   |
| `API_PREFIX`     | Versioned API route prefix   | `/api/v1`                |
| `CORS_ORIGIN`    | Allowed frontend origin      | `http://localhost:3000`  |
| `THROTTLE_LIMIT` | Rate limit per client address | `100/m`                 |
| `TRUST_PROXY_HOPS` | Proxies that append to `X-Forwarded-For` (`0` ignores the header) | `0` |
| `TRUST_FORWARDED_PROTO` | Trust `X-Forwarded-Proto` from a controlled reverse proxy | `false` |
| `LOG_LEVEL`      | Logging verbosity            | `INFO`                   |
| `METRICS_ENABLED`| Enable Prometheus metrics    | `true`                   |
| `SECURE_SSL_REDIRECT` | Redirect HTTP to HTTPS in deployment | `false` |
| `SECURE_HSTS_SECONDS` | HSTS max age in deployment | `0` |
| `SESSION_COOKIE_SECURE` | Require HTTPS for session cookies | `false` |
| `CSRF_COOKIE_SECURE` | Require HTTPS for CSRF cookies | `false` |

See `.env.example` and `.env.test.example` for the full set.

### Environment Promotion

Use `.env.example` as the complete variable inventory, then review values before
promoting beyond local development:

- Keep `DEBUG=false`, `LOG_LEVEL=info`, and `LOG_JSON=true`.
- Replace `SECRET_KEY`, local Postgres, Redis, and pgAdmin defaults; pgAdmin is
  local-only. Rotate any development key copied from an older `.env.example`
  before promoting. Older keys can pass Django's deployment check because they
  meet its length requirement and lack the `django-insecure-` prefix.
- Set `ALLOWED_HOSTS` and `CORS_ORIGIN` to deployed hosts/origins. Do not use
  wildcards.
- Enable `TRUST_FORWARDED_PROTO=true` only when the app is reachable exclusively
  through a proxy that overwrites `X-Forwarded-Proto` with the original scheme.
  Production Compose enables this for nginx. Its default listener is HTTP only.
  Terminate TLS at nginx before enabling redirects, or configure the proxy chain
  to pass the verified scheme from a trusted TLS terminator. Forwarding `http`
  for HTTPS requests causes a redirect loop.
- Once TLS is active, set
  `SECURE_SSL_REDIRECT=true`, `SECURE_HSTS_SECONDS=31536000`,
  `SESSION_COOKIE_SECURE=true`, and `CSRF_COOKIE_SECURE=true`. Container probes
  can still use HTTP GET on `/health/live`. GET requests to `/health/ready`
  and application routes redirect to HTTPS.
- Before promoting, export the production values for `DEBUG`, `SECRET_KEY`,
  HTTPS redirects, HSTS, and secure cookies, then run `make django-check-deploy`.
  The check fails on warnings. When these variables are unset in the shell,
  the target uses synthetic production defaults in place of the corresponding
  `.env` entries so the same check can run locally and in CI.
- The image runs one Gunicorn worker per container so `/metrics` represents the
  whole process. Scale containers horizontally instead of adding in-process
  workers unless Prometheus multiprocess aggregation is configured first.
- Production schema changes go through `make db-deploy`.
- Use `docker-compose.prod.yml` for a production-like local smoke test:
  `docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build`.
  Set `HTTP_PORT` to change the public nginx port. In production Compose,
  nginx always forwards to `app:8000` regardless of `PORT`. The app, Postgres
  and Redis stay internal to the Compose network.

### Container Releases

Pushing a `vX.Y.Z` tag verifies the production image, then publishes semver tags
to `ghcr.io/<owner>/<repository>` with an SBOM and provenance attestation. Run
`make db-deploy` as a separate pre-deploy step. Roll back application code by
deploying a prior immutable image digest; keep database changes compatible with
both versions.

---

## Project Structure

| Path                 | Purpose                                                       |
| -------------------- | ------------------------------------------------------------- |
| `app/config/`        | Django settings, URLs, ASGI/WSGI bootstrap                    |
| `app/modules/tasks/` | Sample tasks domain with model, schema, service, and router   |
| `app/shared/`        | Shared DB, Redis, health, metrics, middleware, and logging    |
| `app/main.py`        | Django Ninja API instance                                     |
| `manage.py`          | Django management CLI                                         |
| `tests/`             | pytest suite                                                  |
| `docker/`            | Development and production container files                    |

---

## Related Templates

| Template                       | Description             |
| ------------------------------ | ----------------------- |
| `fastapi-template-monolith`    | FastAPI backend          |
| `nest-template-monolith`       | NestJS backend           |
| `next-template-fullstack`           | Next.js full-stack app       |
| `react-router-template-fullstack`   | React Router full-stack app  |
| `tanstack-template-fullstack` | TanStack Start full-stack app |

---

## License

MIT

---

<div align="center">
  <sub>Built by <a href="https://github.com/teo-garcia">teo-garcia</a></sub>
</div>
