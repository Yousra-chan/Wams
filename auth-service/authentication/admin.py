from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display  = ['username', 'email', 'role', 'is_active']
    list_filter   = ['role', 'is_active']
    search_fields = ['username', 'email']

    fieldsets = UserAdmin.fieldsets + (
        ('Role & Verification', {'fields': ('role',)}),
    )

    # Allow editing is_active and role when creating users in admin
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Role & Verification', {'fields': ('role', 'is_active')}),
    )