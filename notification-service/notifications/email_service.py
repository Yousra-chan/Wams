# notifications/email_service.py
#
# VERSION MISE À JOUR — Ajout des templates email pour la vérification d'identité

from django.core.mail import send_mail
from django.conf import settings
from .models import EmailLog


def send_new_assignment_email(student_email, student_name,
                               assignment_title, deadline, description):
    """Envoie un email pour un nouveau devoir publié."""
    subject = f"📚 Nouveau devoir : {assignment_title}"
    message = f"""
Bonjour {student_name},

Un nouveau devoir a été publié sur la plateforme Wadjabati.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📝 Devoir    : {assignment_title}
📅 Deadline  : {deadline}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Description :
{description}

Connectez-vous sur Wadjabati pour consulter
le devoir complet et soumettre votre solution.

Cordialement,
L'équipe Wadjabati
    """.strip()

    return _send_email(student_email, subject, message)


def send_grade_email(student_email, student_name,
                     assignment_title, grade, comment):
    """Envoie un email quand le devoir est noté."""
    subject = f"✅ Devoir noté : {assignment_title}"
    message = f"""
Bonjour {student_name},

Votre devoir a été corrigé et noté.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📝 Devoir  : {assignment_title}
📊 Note    : {grade}/20
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    """.strip()

    if comment:
        message += f"\n\nCommentaire de l'enseignant :\n{comment}"

    message += "\n\nConnectez-vous sur Wadjabati pour voir le détail."
    return _send_email(student_email, subject, message)


def send_welcome_email(student_email, student_name):
    """Envoie un email de bienvenue."""
    subject = "🎓 Bienvenue sur Wadjabati !"
    message = f"""
Bonjour {student_name},

Bienvenue sur la plateforme Wadjabati !

Votre compte a été créé avec succès.
Vous pouvez maintenant :
- Consulter vos devoirs
- Soumettre vos solutions
- Suivre vos notes

Cordialement,
L'équipe Wadjabati
    """.strip()

    return _send_email(student_email, subject, message)


# ─────────────────────────────────────────────────────────────────────────────
# NOUVEAUX TEMPLATES — Vérification d'identité
# ─────────────────────────────────────────────────────────────────────────────

def send_identity_verified_email(student_email: str, student_name: str,
                                  similarity: float, scan_id: str = ''):
    """
    Email de confirmation d'identité — envoyé quand le scan réussit.
    Score de similarité affiché en pourcentage pour rassurer l'étudiant.
    """
    subject = "✅ Votre identité a été confirmée — Wadjabati"

    score_pct = int(similarity * 100)

    message = f"""
Bonjour {student_name},

Bonne nouvelle ! Votre identité a été vérifiée avec succès sur Wadjabati.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
✅ Statut       : Identité confirmée
📊 Fiabilité    : {score_pct}%
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Vous avez maintenant accès à toutes les fonctionnalités de la plateforme :
  • Consulter et soumettre vos devoirs
  • Suivre vos notes et résultats
  • Accéder à vos ressources pédagogiques

Connectez-vous sur Wadjabati pour commencer.

Si vous n'êtes pas à l'origine de cette vérification,
contactez immédiatement l'administration.

Cordialement,
L'équipe Wadjabati
    """.strip()

    if scan_id:
        message += f"\n\n(Référence scan : {scan_id})"

    return _send_email(student_email, subject, message)


def send_identity_failed_email(student_email: str, student_name: str,
                                similarity: float, threshold: float):
    """
    Email d'échec de vérification d'identité.
    Guide l'étudiant pour réessayer dans de meilleures conditions.
    """
    subject = "⚠️ Vérification d'identité — Action requise — Wadjabati"

    score_pct     = int(similarity * 100)
    threshold_pct = int(threshold * 100)

    message = f"""
Bonjour {student_name},

La vérification de votre identité sur Wadjabati n'a pas pu être confirmée.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
❌ Statut       : Vérification échouée
📊 Score obtenu : {score_pct}% (minimum requis : {threshold_pct}%)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Cela peut arriver pour plusieurs raisons :
  • Photo de la carte floue ou mal éclairée
  • Reflets ou ombres sur la carte
  • Selfie pris dans de mauvaises conditions de lumière
  • Carte mal cadée (bords coupés)

COMMENT RÉESSAYER :
  1. Placez votre carte sur une surface plane et bien éclairée
  2. Évitez les reflets (ne pas utiliser le flash directement)
  3. Assurez-vous que votre visage est bien visible sur le selfie
  4. Reconnectez-vous sur Wadjabati et relancez la vérification

Si le problème persiste après 3 tentatives, contactez l'administration.

Cordialement,
L'équipe Wadjabati
    """.strip()

    return _send_email(student_email, subject, message)


# ─────────────────────────────────────────────────────────────────────────────
# HELPER INTERNE
# ─────────────────────────────────────────────────────────────────────────────

def _send_email(to_email: str, subject: str, message: str) -> bool:
    """Envoie l'email via SMTP et enregistre le résultat dans EmailLog."""
    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[to_email],
            fail_silently=False,
        )
        EmailLog.objects.create(
            recipient_email=to_email,
            subject=subject,
            status='sent'
        )
        print(f"  📧 Email envoyé → {to_email} ✅")
        return True

    except Exception as e:
        EmailLog.objects.create(
            recipient_email=to_email,
            subject=subject,
            status='failed',
            error_message=str(e)
        )
        print(f"  📧 Erreur email → {to_email} : {e}")
        return False