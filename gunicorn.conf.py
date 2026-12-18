# Loaded automatically by gunicorn from the working directory.
# Uvicorn must not rewrite the client address from X-Forwarded-For;
# TRUST_PROXY_HOPS (app/shared/ratelimit.py) is the only control.
forwarded_allow_ips = ""
