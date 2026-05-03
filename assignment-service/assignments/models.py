from django.db import models
from django.utils import timezone

class Assignment(models.Model):
    """
    Represents an assignment created by a teacher.
    Targeted at a specific Department, and optionally a specific Speciality and Groupe.
    """
    STATUS_CHOICES = [
        ('draft',     'Brouillon'),
        ('published', 'Publié'),
        ('closed',    'Clôturé'),
    ]

    # ──────────────────────────────────────────────────────────
    # EXTERNAL REFERENCES (Identity & Scope)
    # ──────────────────────────────────────────────────────────
    
    # The auth_user_id of the teacher who created this
    teacher_id = models.IntegerField(db_index=True)

    # The ID of the Department (from User-Service)
    department_id = models.IntegerField(db_index=True)

    # Optional targeting (links to Speciality/Groupe IDs in User-Service)
    # This allows a teacher to send homework to a specific class
    speciality_id = models.IntegerField(null=True, blank=True, db_index=True)
    groupe_id     = models.IntegerField(null=True, blank=True, db_index=True)

    # ──────────────────────────────────────────────────────────
    # CONTENT
    # ──────────────────────────────────────────────────────────
    title       = models.CharField(max_length=200)
    description = models.TextField()
    file        = models.FileField(
        upload_to='assignments/files/', 
        null=True, 
        blank=True
    )
    
    # ──────────────────────────────────────────────────────────
    # STATUS & DEADLINES
    # ──────────────────────────────────────────────────────────
    deadline    = models.DateTimeField()
    status      = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='draft'
    )

    created_at   = models.DateTimeField(auto_now_add=True)
    updated_at   = models.DateTimeField(auto_now=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'assignments'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.title} ({self.status})"

    def save(self, *args, **kwargs):
        """Handle automatic timestamp for publishing."""
        if self.status == 'published' and not self.published_at:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)

    @property
    def is_past_deadline(self):
        """Check if the submission window is closed based on time."""
        return timezone.now() > self.deadline

    @property
    def is_editable(self):
        """Assignments can only be modified while in draft status."""
        return self.status == 'draft'