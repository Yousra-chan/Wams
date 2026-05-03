from django.contrib import admin
from django.utils.html import format_html
from django.utils import timezone
from .models import Assignment

@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    # Display more info in the list view
    list_display = [
        'title', 
        'status_badge', 
        'teacher_id', 
        'department_id', 
        'deadline_status',
        'created_at'
    ]
    
    list_filter = ['status', 'department_id', 'created_at']
    search_fields = ['title', 'description', 'teacher_id']
    
    # Organize fields into sections (Fieldsets)
    fieldsets = (
        ('General Information', {
            'fields': ('title', 'description', 'file', 'status')
        }),
        ('Targeting (External IDs)', {
            'description': 'IDs referenced from the User-Service',
            'fields': ('teacher_id', 'department_id', 'speciality_id', 'groupe_id'),
        }),
        ('Deadlines & Timestamps', {
            'fields': ('deadline', 'published_at', 'created_at', 'updated_at'),
        }),
    )

    readonly_fields = ['created_at', 'updated_at', 'published_at']

    # ── Custom Display Methods ──

    @admin.display(description='Status')
    def status_badge(self, obj):
        colors = {
            'draft': '#6c757d',     # Grey
            'published': '#28a745', # Green
            'closed': '#dc3545',    # Red
        }
        return format_html(
            '<span style="background: {}; color: white; padding: 3px 10px; border-radius: 10px; font-weight: bold; text-transform: uppercase; font-size: 10px;">{}</span>',
            colors.get(obj.status, '#000'),
            obj.get_status_display()
        )

    @admin.display(description='Deadline Status')
    def deadline_status(self, obj):
        if obj.is_past_deadline:
            return format_html('<span style="color: red;">⌛ Expired</span>')
        
        # Calculate time remaining
        diff = obj.deadline - timezone.now()
        days = diff.days
        if days == 0:
            return format_html('<span style="color: orange;">🔥 Due Today</span>')
        return f"In {days} days"