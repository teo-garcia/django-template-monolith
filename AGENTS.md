# Django monolith

Started from
[`django-template-monolith`](https://github.com/teo-garcia/django-template-monolith).
Setup, commands, and settings are in the README.

The tasks module is the worked example: `app/modules/tasks` (router, schemas,
service, model, migrations) with `tests/modules/tasks`. Copy its shape for a new
module, and delete it once the project has its own.

## Done means

- `make check` passes: lint, format, strict types, Django's deployment check, and
  tests.
- The tests need their own PostgreSQL and Redis. The example settings use
  `localhost:5432` and `6379`; when another project owns those ports, pass
  different addresses instead of sharing its database.

## API contract

Clients, and the types generated from `/openapi.json`, depend on these:

- Success and error envelopes. A `422` has `error: "ValidationError"` and
  `errors`, a map from each field to an array of messages.
- camelCase fields, string ids, unknown fields rejected, errors without SQL or
  stack traces.
- Every new endpoint is documented exactly: required and nullable fields, enums,
  and the error responses it can return.

CI runs the shared suite against the production build, including PostgreSQL and
Redis outages. It exercises `/api/v1/tasks`, so remove the "Shared backend
conformance" step when you delete the tasks module.

## Data

- `make db-migrate` generates migrations; `make db-deploy` applies them. Read the
  generated file before using it.
- Applied migrations are permanent: change the schema with a new one. Migrations
  run as their own step, never at application startup.

## Gotchas

- Each route needs `@api_ratelimit` under the router decorator, and
  `by_alias=True` so responses are camelCase. Forgetting either fails silently.
- Register a new module in `INSTALLED_APPS` and add its router in `app/main.py`.
- `gunicorn.conf.py` stops uvicorn from rewriting the client address;
  `TRUST_PROXY_HOPS` is the only control.
- Redis is optional at runtime. Code that uses it must keep the request working
  when it is down.
- Use `uv sync --frozen` to install. An older `uv` rewrites `uv.lock` otherwise.
