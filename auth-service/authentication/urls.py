from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView
from . import views

urlpatterns = [
    path('register/',                        views.RegisterView.as_view()),
    path('check-availability/',              views.CheckAvailabilityView.as_view()),
    path('login/',                           views.LoginView.as_view()),
    path('logout/',                          views.LogoutView.as_view()),
    path('profile/',                         views.ProfileView.as_view()),
    path('validate/',                        views.ValidateTokenView.as_view()),
    path('token/refresh/',                   TokenRefreshView.as_view()),
    path('users/create-verified-student/',    views.CreateVerifiedStudentView.as_view()),
    path('users/<int:user_id>/activate/',    views.ActivateUserView.as_view()),
    path('users/<int:user_id>/',             views.DeleteUserView.as_view()),

    # ── WS Token — validation interne pour notification-service middleware ──
    path('ws-token/validate/',               views.WsTokenValidateView.as_view()),
]