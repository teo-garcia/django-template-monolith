import structlog
from django.core.management.base import BaseCommand

from app.modules.tasks.models import Task, TaskStatus

logger = structlog.get_logger("seed")

SEED_TASKS = [
    {
        "title": "Review onboarding checklist",
        "description": "Confirm the template health, docs, metrics, and task APIs.",
        "status": TaskStatus.PENDING,
        "priority": 3,
    },
    {
        "title": "Ship API contract polish",
        "description": "Validate pagination, errors, and OpenAPI schema examples.",
        "status": TaskStatus.IN_PROGRESS,
        "priority": 7,
    },
    {
        "title": "Archive completed setup",
        "description": "Keep a completed task available for filtering examples.",
        "status": TaskStatus.COMPLETED,
        "priority": 1,
    },
]


class Command(BaseCommand):
    help = "Seed deterministic sample tasks for local development."

    def handle(self, *args: object, **options: object) -> None:
        try:
            Task.objects.all().delete()
            Task.objects.bulk_create(Task(**task) for task in SEED_TASKS)
        except Exception:
            logger.error("seed_failed")
            raise SystemExit(1) from None
        logger.info("seed_completed", count=len(SEED_TASKS))
