import requests
from django.conf import settings
from urllib.parse import parse_qs
from channels.db import database_sync_to_async


class JWTWebSocketMiddleware:
    """
    WebSocket authentication middleware for the notification service.

    Supporte deux types de tokens dans le query string :
      ?token=<jwt>       → étudiant déjà actif (JWT standard)
      ?ws_token=<hmac>   → étudiant en attente de vérification d'identité
                           (is_active=False, token temporaire signé HMAC TTL 10min)

    Si aucun token valide : scope["user_id"] = None → consumer ferme avec code 4001.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            query_string = scope.get("query_string", b"").decode()
            params       = parse_qs(query_string)

            scope["user"]    = None
            scope["user_id"] = None

            # ── Priorité 1 : ws_token (étudiant inactif pendant vérif) ──
            ws_token = params.get("ws_token", [None])[0]
            if ws_token:
                user = await self._validate_ws_token(ws_token)
                if user:
                    scope["user"]    = user
                    scope["user_id"] = user.id

            # ── Priorité 2 : JWT classique (étudiant/teacher actif) ──
            if not scope["user_id"]:
                token = params.get("token", [None])[0]
                if token:
                    user = await self._validate_jwt_token(token)
                    if user:
                        scope["user"]    = user
                        scope["user_id"] = user.id

        return await self.app(scope, receive, send)

    @database_sync_to_async
    def _validate_ws_token(self, ws_token: str):
        """
        Valide un ws_token en appelant auth-service.
        Retourne un RemoteUser si valide, None sinon.
        """
        try:
            response = requests.get(
                f"{settings.AUTH_SERVICE_URL}/api/auth/ws-token/validate/",
                params={"token": ws_token},
                headers={"X-Internal-Key": getattr(settings, 'INTERNAL_SECRET', '')},
                timeout=5,
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('valid'):
                    from notifications.authentication import RemoteUser
                    return RemoteUser(data)
        except Exception as e:
            print(f"[JWTWebSocketMiddleware] ws_token validation failed: {e}")
        return None

    @database_sync_to_async
    def _validate_jwt_token(self, token: str):
        """
        Valide un JWT standard via auth-service /api/auth/profile/.
        Retourne un RemoteUser si valide, None sinon.
        """
        try:
            response = requests.get(
                f"{settings.AUTH_SERVICE_URL}/api/auth/profile/",
                headers={"Authorization": f"Bearer {token}"},
                timeout=5,
            )
            if response.status_code == 200:
                from notifications.authentication import RemoteUser
                return RemoteUser(response.json())
        except Exception as e:
            print(f"[JWTWebSocketMiddleware] JWT validation failed: {e}")
        return None