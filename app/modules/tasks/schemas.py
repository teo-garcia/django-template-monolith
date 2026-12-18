from datetime import datetime
from typing import Annotated
from uuid import UUID

from ninja import Schema
from pydantic import AfterValidator, ConfigDict, Field, field_validator
from pydantic.alias_generators import to_camel

from app.modules.tasks.models import TaskStatus


def _no_null_character(value: str) -> str:
    if "\x00" in value:
        raise ValueError("must not contain null characters")
    return value


def _not_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("must not be blank")
    return value


Title = Annotated[
    str, Field(min_length=1, max_length=255), AfterValidator(_not_blank), AfterValidator(_no_null_character)
]
Description = Annotated[str, Field(max_length=2000), AfterValidator(_no_null_character)]


class CreateTaskSchema(Schema):
    model_config = ConfigDict(extra="forbid")

    title: Title
    description: Description | None = None
    status: TaskStatus = TaskStatus.PENDING
    priority: int = Field(default=0, ge=0, le=10)


class UpdateTaskSchema(Schema):
    """Omitted fields stay unchanged; only `description` may be set to null."""

    model_config = ConfigDict(extra="forbid")

    title: Title | None = None
    description: Description | None = None
    status: TaskStatus | None = None
    priority: int | None = Field(default=None, ge=0, le=10)

    @field_validator("title", "status", "priority", mode="before")
    @classmethod
    def _reject_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("must not be null")
        return value


class TaskResponse(Schema):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    id: UUID
    title: str
    description: str | None
    status: TaskStatus
    priority: int
    created_at: datetime
    updated_at: datetime


class PaginationMeta(Schema):
    total: int = Field(..., ge=0)
    page: int = Field(..., ge=1)
    pageSize: int = Field(..., ge=1, le=100)  # noqa: N815


class TaskListResponse(Schema):
    data: list[TaskResponse]
    meta: PaginationMeta
