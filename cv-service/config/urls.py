from django.contrib import admin
from django.urls import path, include
from django.http import JsonResponse
from django.utils import timezone


def health(request):
    return JsonResponse({
        'status':  'healthy',
        'service': 'cv-service',
        'time':    str(timezone.now()),
    })


urlpatterns = [
    path('admin/',    admin.site.urls),
    path('health/',   health),
    path('api/cv/',   include('cv.urls')),  # prefix lives HERE only
]