from django.urls import path
from .views import (
    SendNotificationView,
    MyNotificationsView,
    UnreadCountView,
    MarkAllAsReadView,
    MarkAsReadView,
)

urlpatterns = [
    # ── internal microservice endpoint ──
    path('send/', SendNotificationView.as_view()),

    # ── user endpoints ──
    path('my/', MyNotificationsView.as_view()),
    path('unread-count/', UnreadCountView.as_view()),

    # ── mark notifications ──
    path('read-all/', MarkAllAsReadView.as_view()),
    path('<int:pk>/read/', MarkAsReadView.as_view()),
]