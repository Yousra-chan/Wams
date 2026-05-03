from rest_framework.permissions import BasePermission

# ──────────────────────────────────────────────────────────
# TEACHER PERMISSION
# ──────────────────────────────────────────────────────────
class IsTeacher(BasePermission):
    """
    Standard check for the 'teacher' role.
    Used for creating assignments (POST).
    """
    message = 'Accès réservé aux enseignants.'

    def has_permission(self, request, view):
        return (
            request.user and 
            request.user.is_authenticated and
            request.user.role == 'teacher'
        )


# ──────────────────────────────────────────────────────────
# STUDENT PERMISSION
# ──────────────────────────────────────────────────────────
class IsStudent(BasePermission):
    """
    Standard check for the 'student' role.
    Used for viewing assignments or submitting work.
    """
    message = 'Accès réservé aux étudiants.'

    def has_permission(self, request, view):
        return (
            request.user and 
            request.user.is_authenticated and
            request.user.role == 'student'
        )


# ──────────────────────────────────────────────────────────
# OWNER ONLY (CRITICAL FOR TEACHERS)
# ──────────────────────────────────────────────────────────
class IsAssignmentOwner(BasePermission):
    """
    Ensures that a teacher can only edit/delete their own assignments.
    Compares the RemoteUser.id with Assignment.teacher_id.
    """
    message = "Vous n'êtes pas l'auteur de ce devoir."

    def has_object_permission(self, request, view, obj):
        # obj is the Assignment instance
        # request.user.id is the ID from auth-service
        return obj.teacher_id == request.user.id


# ──────────────────────────────────────────────────────────
# COMBINED PERMISSION
# ──────────────────────────────────────────────────────────
class IsTeacherOrStudent(BasePermission):
    """
    Allows both roles to access a view.
    """
    def has_permission(self, request, view):
        return (
            request.user and 
            request.user.is_authenticated and
            request.user.role in ['teacher', 'student']
        )