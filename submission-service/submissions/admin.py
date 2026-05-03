from django.contrib import admin
from django.utils import timezone
from .models import Submission


@admin.register(Submission)
class SubmissionAdmin(admin.ModelAdmin):
    # What to show in the main list
    list_display = [
        'id', 'student_id', 'assignment_id',
        'status', 'grade', 'submitted_at', 'is_graded_check'
    ]
    
    list_filter = ['status', 'submitted_at']
    search_fields = ['student_id', 'assignment_id']
    
    # Organizing the detail view
    fieldsets = (
        ('Informations Générales', {
            'fields': ('student_id', 'assignment_id', 'status')
        }),
        ('Contenu de la Soumission', {
            'fields': ('file', 'submitted_at', 'updated_at')
        }),
        ('Correction & Note', {
            'fields': ('grade', 'comment', 'graded_by', 'graded_at'),
            'description': 'Informations remplies par l\'enseignant lors de la correction.'
        }),
    )

    readonly_fields = ['submitted_at', 'updated_at', 'graded_at']

    # Visual helper: adds a green checkmark in the list if graded
    @admin.display(boolean=True, description='A été noté')
    def is_graded_check(self, obj):
        return obj.status == 'graded'

    def save_model(self, request, obj, form, change):
        """
        Logic inside Admin: If someone manually enters a grade 
        via the admin panel, set the graded_at timestamp.
        """
        if obj.grade is not None and not obj.graded_at:
            obj.graded_at = timezone.now()
            obj.status = 'graded'
        super().save_model(request, obj, form, change)