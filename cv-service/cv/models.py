from django.db import models

class ScanLog(models.Model):
    username = models.CharField(max_length=150, blank=True, null=True)
    matricule_extracted = models.CharField(max_length=50, blank=True, null=True)
    face_match = models.BooleanField(default=False)
    verified = models.BooleanField(default=False)
    similarity_score = models.FloatField(null=True, blank=True)
    
    # AJOUTE CETTE LIGNE ICI :
    processing_time_ms = models.IntegerField(null=True, blank=True)
    
    error_message = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'scan_logs'
        ordering = ['-created_at']