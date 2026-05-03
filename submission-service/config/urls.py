from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.http import JsonResponse
from django.utils import timezone


def health(request):
    return JsonResponse({
        'status': 'healthy',
        'service': 'submission-service',
        'time': str(timezone.now()),
    })


urlpatterns = [
    path('admin/', admin.site.urls),
    path('health/', health),
    path('api/submissions/', include('submissions.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)