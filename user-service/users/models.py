from django.db import models

# ─────────────────────────────────────────────
# DEPARTMENT
# ─────────────────────────────────────────────
class Department(models.Model):
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=20, unique=True)

    def __str__(self):
        return self.name

    class Meta:
        db_table = 'departments'


# ─────────────────────────────────────────────
# SPECIALITY (NEW: Added to fix ImportError)
# ─────────────────────────────────────────────
class Speciality(models.Model):
    name = models.CharField(max_length=100)
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name="specialities")

    def __str__(self):
        return f"{self.name} ({self.department.code})"

    class Meta:
        verbose_name_plural = "Specialities"


# ─────────────────────────────────────────────
# GROUPE (NEW: Added to fix ImportError)
# ─────────────────────────────────────────────
class Groupe(models.Model):
    name = models.CharField(max_length=50)
    department = models.ForeignKey(Department, on_delete=models.CASCADE)
    speciality = models.ForeignKey(Speciality, on_delete=models.CASCADE, related_name="groupes")

    def __str__(self):
        return f"{self.name} - {self.speciality.name}"


# ─────────────────────────────────────────────
# UNIVERSITY STUDENT (GROUND TRUTH DB)
# ─────────────────────────────────────────────
class UniversityStudent(models.Model):
    matricule = models.CharField(max_length=20, unique=True)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    email = models.EmailField(unique=True)

    date_of_birth = models.DateField(null=True, blank=True)
    
    # Changed from CharField to ForeignKey to match admin/serializers
    speciality = models.ForeignKey(Speciality, on_delete=models.SET_NULL, null=True, blank=True)
    groupe = models.ForeignKey(Groupe, on_delete=models.SET_NULL, null=True, blank=True)

    department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    year_enrolled = models.IntegerField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.matricule} - {self.last_name}"

    class Meta:
        db_table = 'university_students'
        ordering = ['matricule']


# ─────────────────────────────────────────────
# PENDING STUDENT REGISTRATION (TEMPORARY REGISTER BUFFER)
# ─────────────────────────────────────────────
class PendingStudentRegistration(models.Model):
    STATUS_PENDING = 'pending'
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'
    STATUS_ERROR = 'error'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_APPROVED, 'Approved'),
        (STATUS_REJECTED, 'Rejected'),
        (STATUS_ERROR, 'Error'),
    ]

    username = models.CharField(max_length=150)
    email = models.EmailField()
    # Django password hash only. The raw password is never stored.
    password_hash = models.CharField(max_length=128, blank=True)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    auth_user_id = models.IntegerField(null=True, blank=True)
    university_student = models.ForeignKey(
        UniversityStudent,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    matricule_extracted = models.CharField(max_length=20, blank=True)
    face_similarity = models.FloatField(null=True, blank=True)
    face_match = models.BooleanField(null=True, blank=True)
    matricule_match = models.BooleanField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    error_message = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.username} / {self.email} / {self.status}"

    class Meta:
        db_table = 'pending_student_registrations'
        ordering = ['-created_at']


# ─────────────────────────────────────────────
# STUDENT PROFILE
# ─────────────────────────────────────────────
class StudentProfile(models.Model):
    STATUS_PENDING = 'pending'
    STATUS_VERIFIED = 'verified'
    STATUS_REJECTED = 'rejected'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_VERIFIED, 'Verified'),
        (STATUS_REJECTED, 'Rejected'),
    ]

    auth_user_id = models.IntegerField(unique=True)
    username = models.CharField(max_length=150)
    email = models.EmailField()

    university_student = models.OneToOneField(
        UniversityStudent,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    face_similarity = models.FloatField(null=True, blank=True)
    face_match = models.BooleanField(null=True, blank=True)
    matricule_match = models.BooleanField(null=True, blank=True)
    matricule_extracted = models.CharField(max_length=20, blank=True)
    face_embedding = models.JSONField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.username

    class Meta:
        db_table = 'student_profiles'


# ─────────────────────────────────────────────
# TEACHER PROFILE
# ─────────────────────────────────────────────
class TeacherProfile(models.Model):
    auth_user_id = models.IntegerField(unique=True)
    username = models.CharField(max_length=150)
    email = models.EmailField()
    first_name = models.CharField(max_length=100, blank=True)
    last_name = models.CharField(max_length=100, blank=True)
    employee_id = models.CharField(max_length=20, blank=True)
    
    # Fields required by your updated Admin and Serializers
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True)
    specialities = models.ManyToManyField(Speciality, blank=True)
    groupes = models.ManyToManyField(Groupe, blank=True)
    
    fcm_token = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.username

    class Meta:
        db_table = 'teacher_profiles'


# ─────────────────────────────────────────────
# TEACHING ASSIGNMENT
# ─────────────────────────────────────────────
class TeachingAssignment(models.Model):
    teacher = models.ForeignKey(TeacherProfile, on_delete=models.CASCADE, related_name="teaching_assignments")
    department = models.ForeignKey(Department, on_delete=models.CASCADE)
    group = models.CharField(max_length=20)
    speciality = models.CharField(max_length=200, blank=True)
    year = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'teaching_assignments'
        unique_together = ('teacher', 'department', 'group', 'speciality')

    def __str__(self):
        return f"{self.teacher.username} → {self.department.code} / {self.group}"