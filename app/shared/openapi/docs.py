from importlib.resources import files

from django.http import Http404, HttpRequest, HttpResponse
from django.views.decorators.http import require_safe

_SWAGGER_ASSETS = {
    "swagger-ui-bundle.js": "application/javascript",
    "swagger-ui-init.js": "application/javascript",
    "swagger-ui.css": "text/css",
    "favicon.png": "image/png",
    "favicon.svg": "image/svg+xml",
}


@require_safe
def swagger_asset(_request: HttpRequest, asset: str) -> HttpResponse:
    """Serve the assets required by Django Ninja's built-in Swagger template."""
    media_type = _SWAGGER_ASSETS.get(asset)
    if media_type is None:
        raise Http404
    content = files("ninja").joinpath("static", "ninja", asset).read_bytes()
    return HttpResponse(content, content_type=media_type)
