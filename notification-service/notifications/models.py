from django.db import models


class Notification(models.Model):
    """
    Notification in-app — visible dans le compte
    de l'étudiant sur le web et mobile.

    Chaque notification est liée à un étudiant.
    Elle peut être lue ou non lue.
    """
    TYPE_CHOICES = [
        ('new_assignment',    'Nouveau devoir'),
        ('submission_graded', 'Devoir noté'),
        ('reminder',          'Rappel deadline'),
        ('welcome',           'Bienvenue'),
        # FIX : types manquants — utilisés par notify_identity_verified()
        # et notify_identity_failed() dans notification_service.py
        # mais absents de TYPE_CHOICES → Django stockait la valeur brute
        # sans validation ni affichage lisible dans l'admin
        ('identity_verified', 'Identité confirmée'),
        ('identity_failed',   'Vérification d\'identité échouée'),
        ('general',           'Général'),
    ]

    # Destinataire — auth_user_id de l'étudiant
    recipient_id = models.IntegerField()

    # Contenu
    notification_type = models.CharField(
        max_length=30,
        choices=TYPE_CHOICES,
        default='general'
    )
    title   = models.CharField(max_length=200)
    message = models.TextField()

    # Données supplémentaires
    # ex: {"assignment_id": 1, "deadline": "2026-05-01"}
    extra_data = models.JSONField(default=dict, blank=True)

    # Statut lecture
    is_read  = models.BooleanField(default=False)
    read_at  = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'notifications'
        ordering = ['-created_at']

    def __str__(self):
        status = 'lu' if self.is_read else 'non lu'
        return f"{self.title} → user {self.recipient_id} ({status})"


class EmailLog(models.Model):
    """
    Historique de tous les emails envoyés.
    Utile pour le debug et éviter les doublons.
    """
    STATUS_CHOICES = [
        ('sent',   'Envoyé'),
        ('failed', 'Échoué'),
    ]

    recipient_email = models.EmailField()
    subject         = models.CharField(max_length=200)
    status          = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='sent'
    )
    error_message   = models.TextField(blank=True, default='')
    sent_at         = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'email_logs'
        ordering = ['-sent_at']

    def __str__(self):
        return f"Email → {self.recipient_email} ({self.status})"