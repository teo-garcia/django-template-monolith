import redis

from app.config.env import get_settings

_settings = get_settings()

_redis_client = redis.Redis(
    host=_settings.redis_host,
    port=_settings.redis_port,
    password=_settings.redis_password or None,
    decode_responses=True,
    socket_connect_timeout=1,
    socket_timeout=1,
)


def get_redis_client() -> redis.Redis:
    return _redis_client
