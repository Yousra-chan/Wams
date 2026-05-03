from django.urls import path
from . import views

urlpatterns = [
    path('scan/',   views.ScanCardView.as_view()),
    path('verify/', views.VerifyFacesView.as_view()),
    path('health/', views.HealthView.as_view()),
    path('model-status/', views.ModelStatusView.as_view()),
]