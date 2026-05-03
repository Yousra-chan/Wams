import requests
import logging
from django.conf import settings

# Initialize logger to track inter-service failures without crashing the app
logger = logging.getLogger(__name__)

def get_assignment_details(assignment_id, token):
    """
    Fetches assignment details from Assignment-Service.
    Uses Bearer token forwarding to maintain user context.
    """
    if not assignment_id:
        return None

    try:
        url = f"{settings.ASSIGNMENT_SERVICE_URL.rstrip('/')}/api/assignments/{assignment_id}/"
        response = requests.get(
            url,
            headers={'Authorization': f'Bearer {token}'},
            timeout=5
        )
        # Check if the request was successful
        response.raise_for_status() 
        return response.json()
        
    except requests.exceptions.RequestException as e:
        logger.error(f"Error connecting to Assignment Service: {e}")
        return None

def notify_grade(submission, token):
    """
    Calls notification-service when a grade is posted.
    Fails silently to ensure the main transaction (grading) isn't rolled back.
    """
    try:
        url = f"{settings.NOTIFICATION_SERVICE_URL.rstrip('/')}/api/notifications/send/"
        payload = {
            'type': 'submission_graded',
            'student_id': submission.student_id,
            'title': 'Devoir noté 📝',
            'body': f'Votre devoir pour l\'assignation {submission.assignment_id} a été noté : {submission.grade}/20',
            'data': {
                'submission_id': submission.id,
                'assignment_id': submission.assignment_id,
                'grade': submission.grade,
                'comment': getattr(submission, 'comment', '') # Ensure comment exists
            }
        }
        
        response = requests.post(
            url,
            json=payload,
            headers={'Authorization': f'Bearer {token}'},
            timeout=5
        )
        # We don't raise_for_status here because we want this to be a "fire and forget" 
        return response.status_code == 201
        
    except requests.exceptions.RequestException as e:
        logger.warning(f"Failed to send notification for submission {submission.id}: {e}")
        return False