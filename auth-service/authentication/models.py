from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    ROLE_CHOICES = [
        ('student', 'Student'),
        ('teacher', 'Teacher'),
        ('admin',   'Admin'),
    ]

    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        default='student'
    )

    # Students start INACTIVE until scan verification passes.
    # Teachers start ACTIVE immediately.
    # Default is False here — the serializer/view sets it correctly per role.
    is_active = models.BooleanField(default=False)

    class Meta:
        db_table = 'auth_users'

    def __str__(self):
        return f"{self.username} ({self.role})"