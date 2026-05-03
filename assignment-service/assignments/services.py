import requests
import logging
from django.conf import settings

logger = logging.getLogger(__name__)


def notify_students(assignment):
    """
    Calls notification-service to alert students about a new assignment.
    The notification-service handles:
      - in-app notification (DB)
      - real-time WebSocket push (per student)
      - email notification (per student)
    """
    try:
        payload = {
            'type':          'new_assignment',
            'department_id': assignment.department_id,   # root level — required by notification-service
            'assignment_data': {
                'id':          assignment.id,
                'title':       assignment.title,
                'description': assignment.description[:200] if assignment.description else '',
                'deadline':    assignment.deadline.isoformat() if assignment.deadline else '',
                'teacher_id':  assignment.teacher_id,
                # include speciality/groupe so notification-service can filter further if needed
                'speciality_id': assignment.speciality_id,
                'groupe_id':     assignment.groupe_id,
            }
        }

        url = f"{settings.NOTIFICATION_SERVICE_URL}/api/notifications/send/"

        headers = {
            'X-Internal-Key': getattr(settings, 'INTERNAL_SECRET', 'wadjabati-internal-2024')
        }

        response = requests.post(
            url,
            json=payload,
            headers=headers,
            timeout=10
        )

        if response.status_code in [200, 201, 202]:
            logger.info("Notification job queued/sent for Assignment %s ✅", assignment.id)
            return True
        else:
            logger.error(
                "Notification service error %s for Assignment %s: %s",
                response.status_code, assignment.id, response.text
            )
            return False

    except requests.exceptions.RequestException as e:
        logger.error("Failed to reach notification-service for Assignment %s: %s", assignment.id, e)
        return False