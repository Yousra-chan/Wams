# notifications/tasks.py
#
# FLUX IDENTITÉ :
#   user-service
#     → POST /api/notifications/send/ { type: "identity_result", ... }
#     → SendNotificationView.post()
#     → send_identity_result_email.delay(...)   ← tâche Celery publiée via RabbitMQ
#     → 202 Accepted retourné immédiatement à user-service
#   notification-worker
#     → consomme la tâche RabbitMQ
#     → envoie l'email SMTP en arrière-plan

from celery import shared_task
from .realtime import push_notification
from .models import Notification
from .email_service import (
    send_identity_verified_email,
    send_identity_failed_email,
)


@shared_task(
    bind=True,
    max_retries=3,
    default_retry_delay=30,
    name='notifications.tasks.send_identity_result_email',
)
def send_identity_result_email(self,
                                student_auth_id: int,
                                student_email:   str,
                                student_name:    str,
                                verified:        bool,
                                similarity:      float,
                                threshold:       float,
                                scan_id:         str = ''):
    """
    Tâche Celery/RabbitMQ — envoie le résultat de vérification d'identité par email.

    Cette tâche est appelée après l'inscription étudiant. Elle ne concerne pas
    le login. Le but est d'éviter tout timeout côté navigateur : le web-service
    répond immédiatement, le worker CV traite l'image sur CPU, puis
    notification-service envoie l'email en arrière-plan.
    """
    try:
        if verified:
            if student_email:
                sent = send_identity_verified_email(
                    student_email=student_email,
                    student_name=student_name,
                    similarity=similarity,
                    scan_id=scan_id,
                )
                if not sent:
                    raise RuntimeError('SMTP send failed for identity verified email')
            print(
                f"✅ Email identité confirmée envoyé/demandé → user {student_auth_id} "
                f"(similarité={similarity:.2f})"
            )
        else:
            if student_email:
                sent = send_identity_failed_email(
                    student_email=student_email,
                    student_name=student_name,
                    similarity=similarity,
                    threshold=threshold,
                )
                if not sent:
                    raise RuntimeError('SMTP send failed for identity failed email')
            print(
                f"❌ Email identité échouée envoyé/demandé → user {student_auth_id} "
                f"(similarité={similarity:.2f} < seuil={threshold})"
            )

    except Exception as exc:
        print(f"⚠️  Erreur tâche email identité : {exc} — retry {self.request.retries}/3")
        raise self.retry(exc=exc)


@shared_task(
    name='notifications.tasks.send_bulk_assignment_notification',
    bind=True,
    max_retries=2,
    default_retry_delay=60,
)
def send_bulk_assignment_notification(self, department_id: int,
                                       assignment_data: dict):
    """
    Tâche Celery — notifie par email les étudiants concernés par un nouveau devoir.
    """
    from .notification_service import notify_new_assignment
    try:
        result = notify_new_assignment(department_id, assignment_data)
        print(f"📚 Notification devoir envoyée — {result}")
    except Exception as exc:
        raise self.retry(exc=exc)