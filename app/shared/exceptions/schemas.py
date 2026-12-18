from typing import Literal

from ninja import Schema
from pydantic import Field


class ErrorMeta(Schema):
    requestId: str  # noqa: N815


class ErrorEnvelope(Schema):
    success: Literal[False]
    statusCode: int = Field(..., ge=400)  # noqa: N815
    timestamp: str
    path: str
    method: str
    message: str
    error: str
    errors: dict[str, list[str]] | None = None
    meta: ErrorMeta | None = None
