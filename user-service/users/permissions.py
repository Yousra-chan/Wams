import os
from rest_framework.permissions import BasePermission

INTERNAL_SECRET = os.getenv('INTERNAL_SECRET', 'wadjabati-internal-2024')


# ─────────────────────────────
# STUDENT PERMISSION
# ─────────────────────────────
class IsStudent(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return (
            user and
            user.is_authenticated and
            getattr(user, 'role', None) == 'student'
        )


# ─────────────────────────────
# TEACHER PERMISSION
# ─────────────────────────────
class IsTeacher(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return (
            user and
            user.is_authenticated and
            getattr(user, 'role', None) == 'teacher'
        )


# ─────────────────────────────
# INTERNAL SERVICE ONLY
# ─────────────────────────────
class IsInternalService(BasePermission):
    def has_permission(self, request, view):
        return request.headers.get('X-Internal-Key') == INTERNAL_SECRET


# ─────────────────────────────
# TEACHER  OR  INTERNAL SERVICE
# ─────────────────────────────
class IsTeacherOrInternalService(BasePermission):
    """
    Grants access when EITHER condition is true:
      - The request carries a valid teacher JWT   (web dashboard)
      - The request carries a valid X-Internal-Key (notification-service,
        assignment-service, any other microservice)

    Used on StudentListView so that:
      - Teachers can browse students from the UI
      - notification-service can fetch the department student list
        without needing a teacher account
    """
    def has_permission(self, request, view):
        # Internal service key — no JWT needed
        if request.headers.get('X-Internal-Key') == INTERNAL_SECRET:
            return True

        # Teacher JWT
        user = request.user
        return (
            user and
            user.is_authenticated and
            getattr(user, 'role', None) == 'teacher'
        )


# ─────────────────────────────
# SAFE OWNERSHIP CHECK
# ─────────────────────────────
class IsOwnerOrTeacher(BasePermission):
    """
    Teacher can access everything.
    Student can only access their own objects.
    """
    def has_object_permission(self, request, view, obj):
        user = request.user

        if getattr(user, 'role', None) == 'teacher':
            return True

        user_id = getattr(user, 'id', None) or getattr(user, 'user_service_id', None)
        object_owner_id = (
            getattr(obj, 'auth_user_id', None)
            or getattr(obj, 'student_id', None)
        )
        return object_owner_id == user_id