from django.conf import settings
from django.urls import URLPattern, URLResolver, path

from app.main import api
from app.shared.openapi.docs import swagger_asset

handler404 = "app.shared.exceptions.handlers.not_found_error_handler"
handler500 = "app.shared.exceptions.handlers.server_error_handler"

urlpatterns: list[URLPattern | URLResolver] = [
    path("", api.urls),
]

if settings.DOCS_ENABLED:
    urlpatterns.append(path("static/ninja/<str:asset>", swagger_asset))
