from django.urls import path
from . import views

urlpatterns = [
    # List all assignments or create a new draft
    path('', 
         views.AssignmentListView.as_view(), 
         name='assignment-list-create'),

    # Retrieve, Update, or Delete a specific assignment
    path('<int:pk>/', 
         views.AssignmentDetailView.as_view(), 
         name='assignment-detail'),

    # Action: Change status from 'draft' to 'published'
    path('<int:pk>/publish/', 
         views.PublishAssignmentView.as_view(), 
         name='assignment-publish'),

    # Action: Change status to 'closed' (no more submissions)
    path('<int:pk>/close/', 
         views.CloseAssignmentView.as_view(), 
         name='assignment-close'),

    # View: Statistics (how many students submitted, etc.)
    path('<int:pk>/stats/', 
         views.AssignmentStatsView.as_view(), 
         name='assignment-stats'),
]