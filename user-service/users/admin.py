from django.contrib import admin
from django.utils.html import format_html, mark_safe
from .models import (
    Department, Speciality, Groupe,
    UniversityStudent, PendingStudentRegistration, StudentProfile, TeacherProfile
)


# ─────────────────────────────
# DEPARTMENT
# ─────────────────────────────
@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ['code', 'name']
    search_fields = ['name', 'code']


# ─────────────────────────────
# SPECIALITY
# ─────────────────────────────
@admin.register(Speciality)
class SpecialityAdmin(admin.ModelAdmin):
    list_display = ['name', 'department']
    search_fields = ['name']
    list_filter = ['department']


# ─────────────────────────────
# GROUPE
# ─────────────────────────────
@admin.register(Groupe)
class GroupeAdmin(admin.ModelAdmin):
    list_display = ['name', 'department', 'speciality']
    search_fields = ['name']
    list_filter = ['department', 'speciality']


# ─────────────────────────────
# UNIVERSITY STUDENT
# ─────────────────────────────
@admin.register(UniversityStudent)
class UniversityStudentAdmin(admin.ModelAdmin):
    list_display = [
        'matricule', 'last_name', 'first_name',
        'email', 'speciality', 'groupe', 'department',
        'year_enrolled', 'is_active', 'registration_status'
    ]

    list_filter = ['department', 'speciality', 'groupe', 'is_active']
    search_fields = ['matricule', 'last_name', 'first_name', 'email']
    ordering = ['matricule']

    def registration_status(self, obj):
        try:
            profile = StudentProfile.objects.get(university_student=obj)

            colors = {
                'verified': '#2e7d32',
                'pending':  '#e65100',
                'rejected': '#c62828',
            }

            return format_html(
                '<span style="color:{};font-weight:600">{}</span>',
                colors.get(profile.status, '#9e9e9e'),
                str(profile.status).upper(),
            )

        except StudentProfile.DoesNotExist:
            return mark_safe('<span style="color:#9e9e9e">NO PROFILE</span>')

    registration_status.short_description = 'App Status'


# ─────────────────────────────
# PENDING STUDENT REGISTRATION
# ─────────────────────────────
@admin.register(PendingStudentRegistration)
class PendingStudentRegistrationAdmin(admin.ModelAdmin):
    list_display = [
        'id', 'username', 'email', 'status',
        'matricule_extracted', 'face_match', 'matricule_match',
        'auth_user_id', 'created_at', 'processed_at',
    ]
    list_filter = ['status', 'face_match', 'matricule_match']
    search_fields = ['username', 'email', 'matricule_extracted']
    ordering = ['-created_at']
    readonly_fields = [
        'username', 'email', 'password_hash', 'status', 'auth_user_id',
        'university_student', 'matricule_extracted', 'face_similarity',
        'face_match', 'matricule_match', 'rejection_reason', 'error_message',
        'created_at', 'processed_at',
    ]


# ─────────────────────────────
# STUDENT PROFILE
# ─────────────────────────────
@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = [
        'username', 'email', 'status',
        'face_match', 'matricule_match',
        'face_similarity_display', 'created_at'
    ]

    list_filter = ['status', 'face_match', 'matricule_match']
    search_fields = ['username', 'email']
    ordering = ['-created_at']

    readonly_fields = [
        'face_similarity_display',
        'matricule_extracted',
        'face_match',
        'matricule_match',
        'face_embedding',
        'rejection_reason',
        'created_at',
        'verified_at',
    ]

    fieldsets = [
        ('Account', {
            'fields': ['auth_user_id', 'username', 'email', 'university_student', 'status'],
        }),
        ('Verification', {
            'fields': [
                'face_match',
                'face_similarity_display',
                'matricule_match',
                'matricule_extracted',
                'rejection_reason',
            ],
        }),
        ('System', {
            'fields': ['face_embedding'],
            'classes': ['collapse'],
        }),
        ('Timestamps', {
            'fields': ['created_at', 'verified_at'],
        }),
    ]

    def face_similarity_display(self, obj):
        if obj.face_similarity is None:
            return mark_safe('<span style="color:#9e9e9e">—</span>')

        try:
            pct = float(obj.face_similarity) * 100
            formatted = "{:.1f}%".format(pct)
        except (TypeError, ValueError):
            return mark_safe('<span style="color:#c62828">Invalid</span>')

        color = '#2e7d32' if pct >= 72 else '#c62828'

        return format_html(
            '<span style="color:{};font-weight:600">{}</span>',
            color,
            formatted
        )

    face_similarity_display.short_description = 'Face Similarity'


# ─────────────────────────────
# TEACHER PROFILE
# ─────────────────────────────
@admin.register(TeacherProfile)
class TeacherProfileAdmin(admin.ModelAdmin):
    list_display = [
        'username', 'email',
        'first_name', 'last_name',
        'department', 'employee_id',
        'created_at'
    ]

    search_fields = [
        'username', 'email',
        'first_name', 'last_name',
        'employee_id'
    ]

    list_filter = ['department', 'specialities', 'groupes']
    filter_horizontal = ['specialities', 'groupes']
    ordering = ['last_name', 'first_name']
    readonly_fields = ['created_at']

    fieldsets = [
        ('Account', {
            'fields': ['auth_user_id', 'username', 'email'],
        }),
        ('Personal Info', {
            'fields': ['first_name', 'last_name'],
        }),
        ('Teaching Scope', {
            'fields': ['department', 'employee_id', 'specialities', 'groupes'],
            'description': 'Defines where this teacher can publish assignments.',
        }),
        ('System', {
            'fields': [],
            'classes': ['collapse'],
        }),
        ('Timestamps', {
            'fields': ['created_at'],
        }),
    ]