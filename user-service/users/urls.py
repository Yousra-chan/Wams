from django.urls import path
from . import views

urlpatterns = [
    # Public / internal
    path('departments/',                       views.DepartmentListView.as_view()),
    path('groups/',                            views.GroupeListView.as_view()),
    path('pending-register/',                   views.PendingStudentRegistrationView.as_view()),
    path('verify-register/',                    views.VerifyAndRegisterView.as_view()),
    path('register-teacher/',                   views.RegisterTeacherView.as_view()),
    path('profile-status/<int:auth_user_id>/',  views.ProfileStatusView.as_view()),

    # Authenticated
    path('students/',                           views.StudentListView.as_view()),
    path('students/me/',                        views.MyProfileView.as_view()),
    path('teachers/',                           views.TeacherListView.as_view()),
]