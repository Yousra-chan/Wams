from rest_framework import serializers
from .models import (
    Department, Speciality, Groupe,
    UniversityStudent, StudentProfile, TeacherProfile
)

# ─────────────────────────────
# DEPARTMENT
# ─────────────────────────────
class DepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model  = Department
        fields = ['id', 'name', 'code']


# ─────────────────────────────
# SPECIALITY
# ─────────────────────────────
class SpecialitySerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source='department.name', read_only=True)

    class Meta:
        model  = Speciality
        fields = ['id', 'name', 'department', 'department_name']


# ─────────────────────────────
# GROUPE
# ─────────────────────────────
class GroupeSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source='department.name', read_only=True)
    speciality_name = serializers.CharField(source='speciality.name', read_only=True)

    class Meta:
        model  = Groupe
        fields = [
            'id', 'name',
            'department', 'department_name',
            'speciality', 'speciality_name',
        ]


# ─────────────────────────────
# UNIVERSITY STUDENT
# ─────────────────────────────
class UniversityStudentSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source='department.name', read_only=True)
    speciality_name = serializers.CharField(source='speciality.name', read_only=True)
    groupe_name     = serializers.CharField(source='groupe.name',     read_only=True)

    class Meta:
        model  = UniversityStudent
        fields = [
            'id', 'matricule', 'first_name', 'last_name',
            'email', 'date_of_birth',
            'speciality', 'speciality_name',
            'groupe',     'groupe_name',
            'department', 'department_name',
            'year_enrolled', 'is_active',
        ]


# ─────────────────────────────
# STUDENT PROFILE
# ─────────────────────────────
class StudentProfileSerializer(serializers.ModelSerializer):
    university_student = UniversityStudentSerializer(read_only=True)

    # FIX: notification-service reads student.get('full_name') but the
    # serializer had no such field — emails were always addressed to 'Étudiant'.
    # Composed from university_student names, falls back to auth username.
    full_name = serializers.SerializerMethodField()

    def get_full_name(self, obj):
        us = obj.university_student
        if us:
            return f"{us.first_name} {us.last_name}".strip() or obj.username
        return obj.username

    class Meta:
        model  = StudentProfile
        fields = [
            'id', 'auth_user_id', 'username', 'email',
            'full_name',
            'status', 'face_match', 'matricule_match',
            'face_similarity', 'matricule_extracted',
            'rejection_reason',
            'university_student',
            'created_at', 'verified_at',
        ]


# ─────────────────────────────
# TEACHER PROFILE
# ─────────────────────────────
class TeacherProfileSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source='department.name', read_only=True)
    specialities    = SpecialitySerializer(many=True, read_only=True)
    groupes         = GroupeSerializer(many=True,     read_only=True)

    class Meta:
        model  = TeacherProfile
        fields = [
            'id', 'auth_user_id', 'username', 'email',
            'first_name', 'last_name',
            'department', 'department_name',
            'specialities',
            'groupes',
            'employee_id',
            'created_at',
        ]


# ─────────────────────────────
# REGISTER TEACHER
# ─────────────────────────────
class RegisterTeacherSerializer(serializers.Serializer):
    """
    FIX #4: added employee_id, department_id, speciality_ids, groupe_ids.

    Previously RegisterTeacherView could only set username/email/name,
    so every teacher had department=None and empty specialities/groupes.
    This broke any downstream logic that filtered assignments by teacher scope.

    - department_id   → FK, optional (set via TeacherProfile.department_id)
    - speciality_ids  → list of Speciality PKs for M2M (set via .set() after save)
    - groupe_ids      → list of Groupe PKs for M2M (set via .set() after save)
    """
    auth_user_id    = serializers.IntegerField()
    username        = serializers.CharField(max_length=150)
    email           = serializers.EmailField()
    first_name      = serializers.CharField(max_length=100, required=False, default='')
    last_name       = serializers.CharField(max_length=100, required=False, default='')
    # FIX #4: new fields
    employee_id     = serializers.CharField(max_length=20,  required=False, default='')
    department_id   = serializers.IntegerField(required=False, allow_null=True, default=None)
    speciality_ids  = serializers.ListField(
        child=serializers.IntegerField(), required=False, default=list
    )
    groupe_ids      = serializers.ListField(
        child=serializers.IntegerField(), required=False, default=list
    )