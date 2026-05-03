# notifications/notification_service.py

import requests
from django.conf import settings
from django.utils import timezone
from .models import Notification
from .realtime import push_notification
from .email_service import (
    send_new_assignment_email,
    send_grade_email,
    send_welcome_email,
    send_identity_verified_email,
    send_identity_failed_email,
)


def get_department_students(department_id, speciality_id=None, groupe_id=None):
    """
    Récupère les étudiants vérifiés concernés depuis user-service.

    Le devoir cible toujours un département, et peut cibler aussi une
    spécialité et/ou un groupe. Les paramètres optionnels évitent d'envoyer
    un email à tous les étudiants du département lorsque le devoir concerne
    seulement un groupe précis.
    """
    try:
        params = {'department_id': department_id}
        if speciality_id:
            params['speciality_id'] = speciality_id
        if groupe_id:
            params['groupe_id'] = groupe_id

        response = requests.get(
            f"{settings.USER_SERVICE_URL}/api/users/students/",
            params=params,
            headers={'X-Internal-Key': getattr(settings, 'INTERNAL_SECRET', '')},
            timeout=10
        )
        print(
            f"  get_department_students {params} → {response.status_code} "
            f"({len(response.json()) if response.status_code == 200 else response.text[:200]})"
        )
        if response.status_code == 200:
            return response.json()
        return []
    except Exception as e:
        print(f"Erreur récupération étudiants : {e}")
        return []


def get_student_by_id(student_auth_id):
    """Récupère un étudiant par son auth_user_id."""
    try:
        response = requests.get(
            f"{settings.USER_SERVICE_URL}/api/users/students/",
            headers={'X-Internal-Key': getattr(settings, 'INTERNAL_SECRET', '')},
            timeout=5
        )
        if response.status_code == 200:
            students = response.json()
            for s in students:
                if s.get('auth_user_id') == student_auth_id:
                    return s
        return None
    except Exception:
        return None


# FIX 1: get_student_email now correctly fetches from auth-service
# The previous version passed params={'user_id': ...} to /api/auth/profile/
# which is a profile endpoint that validates the *current* user's token —
# it does not accept a user_id query param for looking up other users.
# Instead we call /api/auth/users/<id>/ with the internal secret.
def get_student_email(student_auth_id):
    """
    Récupère l'email d'un étudiant depuis auth-service via l'endpoint admin interne.
    Utilisé uniquement quand user-service ne renvoie pas l'email directement.
    """
    try:
        response = requests.get(
            f"{settings.AUTH_SERVICE_URL}/api/auth/users/{student_auth_id}/",
            headers={'X-Internal-Key': getattr(settings, 'INTERNAL_SECRET', '')},
            timeout=5
        )
        if response.status_code == 200:
            return response.json().get('email', '')
        return ''
    except Exception:
        return ''


def notify_new_assignment(department_id, assignment_data):
    """
    Notifie tous les étudiants d'un département qu'un nouveau devoir est publié.
    """
    speciality_id = assignment_data.get('speciality_id')
    groupe_id     = assignment_data.get('groupe_id')

    students = get_department_students(
        department_id=department_id,
        speciality_id=speciality_id,
        groupe_id=groupe_id,
    )

    if not students:
        print(f"Aucun étudiant dans le département {department_id}")
        return {'notified': 0, 'emails_sent': 0}

    title       = f"Nouveau devoir : {assignment_data.get('title')}"
    deadline    = assignment_data.get('deadline', '')
    description = assignment_data.get('description', '')
    notified    = 0
    emails_sent = 0

    for student in students:
        auth_user_id  = student.get('auth_user_id')
        student_name  = student.get('full_name', 'Étudiant')

        # FIX 2: user-service may not carry the email field (email lives in
        # auth-service). Fall back to get_student_email() when it is missing.
        student_email = student.get('email', '') or get_student_email(auth_user_id)

        Notification.objects.create(
            recipient_id=auth_user_id,
            notification_type='new_assignment',
            title=title,
            message=(
                f"Un nouveau devoir a été publié : "
                f"{assignment_data.get('title')}. "
                f"Deadline : {deadline}"
            ),
            extra_data={
                'assignment_id': assignment_data.get('id'),
                'deadline':      deadline,
            }
        )
        notified += 1

        try:
            push_notification(auth_user_id, {
                "type":    "new_assignment",
                "title":   title,
                "message": f"Deadline : {deadline}",
            })
        except Exception as e:
            print(f"Realtime push failed for user {auth_user_id}: {e}")

        if student_email:
            sent = send_new_assignment_email(
                student_email=student_email,
                student_name=student_name,
                assignment_title=assignment_data.get('title'),
                deadline=deadline,
                description=description
            )
            if sent:
                emails_sent += 1
        else:
            print(f"  ⚠️  No email found for student auth_user_id={auth_user_id} — skipping email")

    print(f"Département {department_id} : "
          f"{notified} notifiés, {emails_sent} emails envoyés")

    return {'notified': notified, 'emails_sent': emails_sent}


def notify_grade(student_auth_id, student_email,
                 student_name, assignment_title,
                 grade, comment, assignment_id):
    """Notifie un étudiant que son devoir a été noté."""
    title   = f"Devoir noté : {assignment_title}"
    message = f"Votre devoir a été noté : {grade}/20"

    if comment:
        message += f"\nCommentaire : {comment}"

    Notification.objects.create(
        recipient_id=student_auth_id,
        notification_type='submission_graded',
        title=title,
        message=message,
        extra_data={
            'assignment_id': assignment_id,
            'grade':         grade,
        }
    )

    try:
        push_notification(student_auth_id, {
            "type":    "submission_graded",
            "title":   title,
            "message": f"Note : {grade}/20",
        })
    except Exception as e:
        print(f"Realtime push failed for user {student_auth_id}: {e}")

    if student_email:
        send_grade_email(
            student_email=student_email,
            student_name=student_name,
            assignment_title=assignment_title,
            grade=grade,
            comment=comment
        )


def notify_welcome(auth_user_id, email, name):
    """Notifie un nouvel étudiant inscrit."""
    Notification.objects.create(
        recipient_id=auth_user_id,
        notification_type='welcome',
        title='Bienvenue sur Wadjabati 🎓',
        message=(
            'Votre compte a été créé avec succès. '
            'Vous pouvez maintenant consulter vos devoirs.'
        )
    )

    try:
        push_notification(auth_user_id, {
            "type":    "welcome",
            "title":   "Bienvenue sur Wadjabati 🎓",
            "message": "Votre compte a été créé avec succès.",
        })
    except Exception as e:
        print(f"Realtime push failed for user {auth_user_id}: {e}")

    if email:
        send_welcome_email(email, name)


# ─────────────────────────────────────────────────────────────────────────────
# Vérification d'identité (cv-service)
# ─────────────────────────────────────────────────────────────────────────────

def notify_identity_verified(auth_user_id: int, email: str, name: str,
                               similarity: float, scan_id: str = ''):
    Notification.objects.create(
        recipient_id=auth_user_id,
        notification_type='identity_verified',
        title='✅ Identité confirmée',
        message=(
            'Votre identité a été vérifiée avec succès. '
            'Vous avez maintenant accès à toutes les fonctionnalités.'
        ),
        extra_data={
            'similarity': round(similarity, 4),
            'scan_id':    scan_id,
            'verified':   True,
        }
    )

    try:
        push_notification(auth_user_id, {
            "type":    "identity_verified",
            "title":   "✅ Identité confirmée",
            "message": "Vous avez maintenant accès à toutes les fonctionnalités.",
        })
    except Exception as e:
        print(f"Realtime push failed for user {auth_user_id}: {e}")

    if email:
        send_identity_verified_email(
            student_email=email,
            student_name=name,
            similarity=similarity,
            scan_id=scan_id,
        )

    print(f"  🔔 Notif in-app + email identité confirmée → user {auth_user_id}")


def notify_identity_failed(auth_user_id: int, email: str, name: str,
                            similarity: float, threshold: float,
                            scan_id: str = ''):
    Notification.objects.create(
        recipient_id=auth_user_id,
        notification_type='identity_failed',
        title='❌ Vérification d\'identité échouée',
        message=(
            'La vérification de votre identité a échoué. '
            'Veuillez vous assurer que la photo de votre carte '
            'est claire et que votre selfie est bien éclairé, '
            'puis réessayez.'
        ),
        extra_data={
            'similarity': round(similarity, 4),
            'threshold':  threshold,
            'scan_id':    scan_id,
            'verified':   False,
        }
    )

    try:
        push_notification(auth_user_id, {
            "type":    "identity_failed",
            "title":   "❌ Vérification d'identité échouée",
            "message": "Veuillez réessayer avec des photos plus claires.",
        })
    except Exception as e:
        print(f"Realtime push failed for user {auth_user_id}: {e}")

    if email:
        send_identity_failed_email(
            student_email=email,
            student_name=name,
            similarity=similarity,
            threshold=threshold,
        )

    print(f"  🔔 Notif in-app + email identité échouée → user {auth_user_id}")