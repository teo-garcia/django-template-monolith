import ipaddress
from collections.abc import Callable
from functools import wraps
from typing import cast

import structlog
from django.conf import settings
from django.http import HttpRequest
from django_ratelimit.core import get_usage
from django_ratelimit.exceptions import Ratelimited

from app.config.env import get_settings

logger = structlog.get_logger("ratelimit")


def client_address(_group: str, request: HttpRequest) -> str:
    """Address the limit is keyed on.

    With TRUST_PROXY_HOPS=N the Nth entry from the right of X-Forwarded-For is
    used (1 = the entry appended by our own proxy). Without enough entries, or
    with an entry that is not an IP, the socket peer is used.
    """
    peer = str(request.META.get("REMOTE_ADDR", ""))
    hops = get_settings().trust_proxy_hops
    if hops < 1:
        return peer

    entries = [entry.strip() for entry in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")]
    if len(entries) < hops:
        return peer
    try:
        return str(ipaddress.ip_address(entries[-hops]))
    except ValueError:
        return peer


def _api_rate(_group: str, _request: HttpRequest) -> str:
    return str(settings.RATELIMIT_RATE)


def api_ratelimit[**P, R](view_func: Callable[P, R]) -> Callable[P, R]:
    @wraps(view_func)
    def limited(request: HttpRequest, *args: P.args, **kwargs: P.kwargs) -> R:
        try:
            usage = get_usage(request, group="api", key=client_address, rate=_api_rate, increment=True)
        except Exception:
            # Fail open: a cache outage must not take the API down with it.
            logger.warning("ratelimit_unavailable", exc_info=True)
            usage = None

        if usage is not None:
            request.META["API_RATELIMIT_USAGE"] = usage
            if usage["should_limit"]:
                raise Ratelimited
        return cast(Callable[..., R], view_func)(request, *args, **kwargs)

    return cast(Callable[P, R], limited)
