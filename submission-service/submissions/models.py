from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from django.utils import timezone

class Submission(models.Model):
    STATUS_CHOICES = [
        ('submitted', 'Soumis'),
        ('late',      'En retard'),
        ('graded',    'Noté'),
    ]

    # Cross-service IDs
    student_id    = models.IntegerField(help_text="ID from Auth-Service")
    assignment_id = models.IntegerField(help_text="ID from Assignment-Service")

    # The Work
    file = models.FileField(upload_to='submissions/files/%Y/%m/')
    original_filename = models.CharField(max_length=255, blank=True)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='submitted'
    )

    # Grading Logic
    grade = models.FloatField(
        null=True, blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(20)]
    )
    comment   = models.TextField(blank=True, default='')
    graded_by = models.IntegerField(null=True, blank=True, help_text="Teacher ID")

    # Timestamps
    submitted_at = models.DateTimeField(auto_now_add=True)
    updated_at   = models.DateTimeField(auto_now=True)
    graded_at    = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'submissions'
        ordering = ['-submitted_at']
        # Critical: Ensures one submission per student per assignment
        unique_together = ['student_id', 'assignment_id']

    def __str__(self):
        return f"Student {self.student_id} -> Assignment {self.assignment_id}"

    @property
    def is_graded(self):
        return self.status == 'graded'