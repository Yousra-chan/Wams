from django.contrib import admin
from .models import Notification, EmailLog


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'short_title',
        'notification_type',
        'recipient_id',
        'display_is_read',
        'created_at',
    )

    list_filter = (
        'notification_type',
        'is_read',
        'created_at',
    )

    search_fields = (
        'title',
        'message',
        'recipient_id',
    )

    readonly_fields = (
        'created_at',
        'read_at',
    )

    ordering = ('-created_at',)
    list_per_page = 20

    # ✅ Fix long titles
    def short_title(self, obj):
        if not obj.title:
            return "-"
        return obj.title[:40] + "..." if len(obj.title) > 40 else obj.title
    short_title.short_description = "Title"

    # ✅ Better boolean display (IMPORTANT: renamed function)
    def display_is_read(self, obj):
        return "✔" if obj.is_read else "✖"
    display_is_read.short_description = "Read"


@admin.register(EmailLog)
class EmailLogAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'recipient_email',
        'short_subject',
        'status',
        'sent_at',
    )

    list_filter = (
        'status',
        'sent_at',
    )

    search_fields = (
        'recipient_email',
        'subject',
    )

    readonly_fields = ('sent_at',)

    ordering = ('-sent_at',)
    list_per_page = 20

    # ✅ Fix long subject
    def short_subject(self, obj):
        if not obj.subject:
            return "-"
        return obj.subject[:50] + "..." if len(obj.subject) > 50 else obj.subject
    short_subject.short_description = "Subject"