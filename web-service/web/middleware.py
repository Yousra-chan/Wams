from django.shortcuts import redirect

from .api_client import APIClient


class AuthMiddleware:
    """
    Redirects unauthenticated users to /login/ for all protected routes.
    Session token is set by login_view and cleared by logout_view.
    Also attaches request.client so protected views can call microservices.
    """
    PUBLIC_PATHS = ['/login/', '/register/', '/register-result/', '/health/']
    PUBLIC_PREFIXES = ['/static/', '/media/', '/admin/']

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path

        is_public = (
            path in self.PUBLIC_PATHS
            or any(path.startswith(prefix) for prefix in self.PUBLIC_PREFIXES)
        )

        token = request.session.get('access_token')

        if not is_public and not token:
            return redirect('login')

        if token:
            request.client = APIClient(token=token)

        return self.get_response(request)
