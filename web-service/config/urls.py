from django.contrib import admin
from django.urls import path
from django.http import JsonResponse
from django.utils import timezone
from web import views


def health(request):
    return JsonResponse({
        'status':  'healthy',
        'service': 'web-service',
        'time':    str(timezone.now()),
    })


urlpatterns = [
    path('admin/',   admin.site.urls),
    path('health/',  health),

    # Auth
    path('',         views.login_view,    name='login'),
    path('login/',   views.login_view,    name='login'),
    path('register/',views.register_view, name='register'),
    path('logout/',  views.logout_view,   name='logout'),

    # Student
    path('dashboard/',
         views.student_dashboard,   name='student_dashboard'),
    path('assignments/',
         views.student_assignments, name='student_assignments'),
    path('assignments/<int:pk>/',
         views.assignment_detail,   name='assignment_detail'),
    path('submissions/',
         views.student_submissions, name='student_submissions'),

    # Teacher
    path('teacher/dashboard/',
         views.teacher_dashboard,    name='teacher_dashboard'),
    path('teacher/assignments/',
         views.teacher_assignments,  name='teacher_assignments'),
    path('teacher/assignments/create/',
         views.create_assignment,    name='create_assignment'),
    path('teacher/assignments/<int:pk>/publish/',
         views.publish_assignment,   name='publish_assignment'),
    path('teacher/assignments/<int:pk>/submissions/',
         views.teacher_submissions,  name='teacher_submissions'),
    path('teacher/submissions/<int:pk>/grade/',
         views.grade_submission,     name='grade_submission'),

    # Notifications
    path('notifications/',
         views.notifications_view,  name='notifications'),
    path('notifications/read-all/',
         views.mark_all_read,       name='mark_all_read'),
     path('teacher/assignments/<int:pk>/stats/',
     views.submission_stats, name='submission_stats'),
     path('notifications/<int:pk>/read/', views.mark_notification_read, name='mark_read'),
]