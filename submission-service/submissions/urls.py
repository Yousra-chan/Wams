from django.urls import path
from . import views

urlpatterns = [
    path('',
         views.SubmissionListView.as_view()),
    path('stats/',
         views.SubmissionStatsView.as_view()),
    path('<int:pk>/',
         views.SubmissionDetailView.as_view()),
    path('<int:pk>/grade/',
         views.GradeSubmissionView.as_view()),
]