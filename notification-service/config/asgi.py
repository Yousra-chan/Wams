import os
from django.core.asgi import get_asgi_application
from channels.routing import ProtocolTypeRouter, URLRouter
import notifications.routing
from notifications.middleware import JWTWebSocketMiddleware

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

django_asgi_app = get_asgi_application()

application = ProtocolTypeRouter({
    # HTTP — handled by Django as normal
    "http": django_asgi_app,

    # WebSocket — JWT middleware validates the token from ?token=<jwt>
    # then routes to the correct consumer
    "websocket": JWTWebSocketMiddleware(
        URLRouter(
            notifications.routing.websocket_urlpatterns
        )
    ),
})