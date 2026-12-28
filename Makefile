.PHONY: dev start build ruff-config lint lint-check lint-types format format-check django-check django-check-deploy test test-cov check db-migrate db-deploy db-reset db-seed docker-dev

# PORT from the environment wins, then .env, then 8000.
PORT ?= $(or $(shell sed -n 's/^PORT=\([0-9][0-9]*\).*/\1/p' .env 2>/dev/null),8000)

# -- Development --

dev:
	DOCS_DEV_DEFAULT=true uv run uvicorn app.config.asgi:application --reload --no-proxy-headers --host 0.0.0.0 --port $(PORT)

start:
	uv run gunicorn app.config.asgi:application -k uvicorn_worker.UvicornWorker --bind 0.0.0.0:$(PORT)

build:
	docker build -f docker/Dockerfile -t django-template-monolith .

# -- Quality --

ruff-config:
	@printf 'extend = "%s"\n' "$$(uv run teo-ruff-config-path)" > ruff.extend.toml

lint: ruff-config
	uv run ruff check --fix .

lint-check: ruff-config
	uv run ruff check .

lint-types:
	uv run mypy .

format: ruff-config
	uv run ruff format .

format-check: ruff-config
	uv run ruff format --check .

django-check:
	uv run python manage.py check

# Check synthetic defaults unless deployment values are exported in the shell.
django-check-deploy:
	DEBUG="$${DEBUG-false}" \
	SECRET_KEY="$${SECRET_KEY-deployment-check-secret-key-with-enough-entropy-for-django}" \
	SECURE_SSL_REDIRECT="$${SECURE_SSL_REDIRECT-true}" \
	SECURE_HSTS_SECONDS="$${SECURE_HSTS_SECONDS-31536000}" \
	SESSION_COOKIE_SECURE="$${SESSION_COOKIE_SECURE-true}" \
	CSRF_COOKIE_SECURE="$${CSRF_COOKIE_SECURE-true}" \
	uv run python manage.py check --deploy --fail-level WARNING

test:
	uv run pytest

test-cov:
	uv run pytest --cov --cov-report=term-missing --cov-report=lcov --cov-report=html

check: lint-check format-check lint-types django-check django-check-deploy test

# -- Database --

db-migrate:
	uv run python manage.py makemigrations

db-deploy:
	uv run python manage.py migrate

db-reset:
	uv run python manage.py flush --no-input && uv run python manage.py migrate

db-seed:
	uv run python manage.py seed

# -- Docker --

docker-dev:
	docker compose up --build
