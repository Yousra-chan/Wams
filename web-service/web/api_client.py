import os
import logging
import requests

logger = logging.getLogger(__name__)

AUTH_URL   = os.getenv('AUTH_SERVICE_URL',         'http://localhost:8001')
USER_URL   = os.getenv('USER_SERVICE_URL',         'http://localhost:8002')
CV_URL     = os.getenv('CV_SERVICE_URL',           'http://localhost:8006')
ASSIGN_URL = os.getenv('ASSIGNMENT_SERVICE_URL',   'http://localhost:8003')
SUBMIT_URL = os.getenv('SUBMISSION_SERVICE_URL',   'http://localhost:8004')
NOTIF_URL  = os.getenv('NOTIFICATION_SERVICE_URL', 'http://localhost:8005')

INTERNAL_SECRET = os.getenv('INTERNAL_SECRET')
TIMEOUT         = 10
CV_TIMEOUT      = 300


def _response_json(response):
    """Return JSON safely; never let invalid JSON crash a view."""
    if response is None:
        return {'error': 'service unavailable'}
    try:
        return response.json()
    except ValueError:
        logger.error(
            "Non-JSON response from %s: status=%s body=%s",
            getattr(response, 'url', 'unknown'),
            getattr(response, 'status_code', 'unknown'),
            getattr(response, 'text', '')[:500],
        )
        return {'error': 'Réponse invalide du service distant.'}


class APIClient:
    def __init__(self, token=None):
        self.token   = token
        self.headers = {'Authorization': f'Bearer {token}'} if token else {}

    # ─────────────────────────────
    # SAFE REQUEST HELPERS
    # ─────────────────────────────

    def safe_get(self, url, params=None):
        try:
            r = requests.get(url, headers=self.headers, params=params, timeout=TIMEOUT)
            if r.status_code == 200:
                return _response_json(r)
            logger.warning("safe_get %s returned %s: %s", url, r.status_code, r.text[:200])
        except requests.exceptions.RequestException as e:
            logger.error("safe_get %s failed: %s", url, e)
        return None

    def safe_post(self, url, **kwargs):
        try:
            # Merging headers to ensure auth is present even if other headers are passed
            headers = self.headers.copy()
            if 'headers' in kwargs:
                headers.update(kwargs.pop('headers'))
            
            r = requests.post(url, headers=headers, timeout=TIMEOUT, **kwargs)
            return r
        except requests.exceptions.RequestException as e:
            logger.error("safe_post %s failed: %s", url, e)
            return None

    def _internal_post(self, url, payload):
        if not INTERNAL_SECRET:
            logger.error("INTERNAL_SECRET not set — cannot call %s", url)
            return {'error': 'internal secret not configured'}, 500
        try:
            r = requests.post(
                url,
                json=payload,
                headers={'X-Internal-Key': INTERNAL_SECRET},
                timeout=TIMEOUT,
            )
            return _response_json(r), r.status_code
        except requests.exceptions.RequestException as e:
            logger.error("_internal_post %s failed: %s", url, e)
            return {'error': 'service unavailable'}, 500

    # ─────────────────────────────
    # AUTH
    # ─────────────────────────────

    def register(self, username, email, password, role):
        try:
            r = requests.post(
                f"{AUTH_URL}/api/auth/register/",
                json={'username': username, 'email': email,
                      'password': password, 'role': role},
                timeout=TIMEOUT,
            )
            return _response_json(r), r.status_code
        except requests.exceptions.Timeout:
            return {"error": "Le service d'authentification ne répond pas assez vite. Réessayez."}, 504
        except requests.exceptions.RequestException as exc:
            logger.error("auth register failed: %s", exc)
            return {'error': 'auth service unavailable'}, 500


    def create_pending_student_registration(self, username, email, password):
        """Create a temporary registration request in user-service.

        This does not create an auth account and does not create a StudentProfile.
        Final tables are populated only after CV identity confirmation.
        """
        return self._internal_post(
            f"{USER_URL}/api/users/pending-register/",
            {
                'username': username,
                'email': email,
                'password': password,
            },
        )

    def login(self, username, password):
        try:
            r = requests.post(
                f"{AUTH_URL}/api/auth/login/",
                json={'username': username, 'password': password},
                timeout=TIMEOUT,
            )
            return _response_json(r), r.status_code
        except requests.exceptions.Timeout:
            return {"error": "Le service d'authentification ne répond pas assez vite. Réessayez."}, 504
        except requests.exceptions.RequestException as exc:
            logger.error("auth login failed: %s", exc)
            return {'error': 'auth service unavailable'}, 500

    def validate_token(self):
        return self.safe_get(f"{AUTH_URL}/api/auth/validate/")

    def delete_user(self, user_id):
        try:
            r = requests.delete(
                f"{AUTH_URL}/api/auth/users/{user_id}/",
                headers={'X-Internal-Key': INTERNAL_SECRET},
                timeout=TIMEOUT,
            )
            return _response_json(r), r.status_code
        except requests.exceptions.RequestException:
            return {'error': 'auth service unavailable'}, 500

    # ─────────────────────────────
    # CV
    # ─────────────────────────────

    def scan_card(self, card_file, live_file=None,
                  student_auth_id=None, student_email='', student_name=''):
        try:
            card_file.seek(0)
            files = {'card_image': (card_file.name, card_file, card_file.content_type)}

            if live_file:
                live_file.seek(0)
                files['live_photo'] = (live_file.name, live_file, live_file.content_type)

            data = {}
            if student_auth_id:
                data['student_auth_id'] = student_auth_id
            if student_email:
                data['student_email'] = student_email
            if student_name:
                data['student_name'] = student_name

            r = requests.post(
                f"{CV_URL}/api/cv/scan/",
                files=files, data=data, timeout=CV_TIMEOUT,
            )
            return _response_json(r), r.status_code

        except requests.exceptions.Timeout:
            return {'error': 'cv service timeout'}, 504
        except requests.exceptions.ConnectionError:
            return {'error': 'cv service injoignable'}, 503
        except requests.exceptions.RequestException as e:
            return {'error': f'cv service unavailable: {str(e)}'}, 500

    # ─────────────────────────────
    # USER
    # ─────────────────────────────

    def register_teacher(self, auth_user_id, username, email):
        return self._internal_post(
            f"{USER_URL}/api/users/register-teacher/",
            {'auth_user_id': auth_user_id, 'username': username, 'email': email},
        )

    def get_groups(self):
        """FIX: Now uses safe_get to include Authorization headers"""
        data = self.safe_get(f"{USER_URL}/api/users/groups/")
        return data if data is not None else []

    def get_departments(self):
        """FIX: Now uses safe_get to include Authorization headers"""
        data = self.safe_get(f"{USER_URL}/api/users/departments/")
        return data if data is not None else []

    def get_student_scope(self, auth_user_id):
        """
        FIX: Returns both the extracted scope and the full profile 
        to prevent duplicate API calls in views.py.
        """
        data = self.safe_get(f"{USER_URL}/api/users/profile-status/{auth_user_id}/")
        if data:
            us = data.get('university_student') or {}
            return {
                'scope': {
                    'department_id': us.get('department'),
                    'speciality_id': us.get('speciality'),
                    'groupe_id':     us.get('groupe'),
                },
                'full_profile': data
            }
        return {'scope': {}, 'full_profile': {}}

    def get_student_profile(self, student_id):
        return self.safe_get(f"{USER_URL}/api/users/students/{student_id}/")

    # ─────────────────────────────
    # ASSIGNMENTS
    # ─────────────────────────────

    def get_assignment(self, assignment_id):
        return self.safe_get(f"{ASSIGN_URL}/api/assignments/{assignment_id}/")

    def get_assignments(self, department_id=None, speciality_id=None, groupe_id=None):
        params = {}
        if department_id:
            params['department_id'] = department_id
        if speciality_id:
            params['speciality_id'] = speciality_id
        if groupe_id:
            params['groupe_id'] = groupe_id

        data = self.safe_get(f"{ASSIGN_URL}/api/assignments/", params=params)
        return data if data is not None else []

    def create_assignment(self, data, files=None):
        try:
            r = requests.post(
                f"{ASSIGN_URL}/api/assignments/",
                data=data,
                files=files,
                headers=self.headers,
                timeout=TIMEOUT,
            )
            return _response_json(r), r.status_code
        except requests.exceptions.RequestException:
            return {'error': 'assignment service unavailable'}, 500

    def publish_assignment(self, assignment_id):
        r = self.safe_post(f"{ASSIGN_URL}/api/assignments/{assignment_id}/publish/")
        return (r.json() if r else {'error': 'service unavailable'}), (r.status_code if r else 500)

    # ─────────────────────────────
    # SUBMISSIONS
    # ─────────────────────────────

    def get_submissions(self):
        data = self.safe_get(f"{SUBMIT_URL}/api/submissions/")
        return data if data is not None else []

    def get_submissions_for_assignment(self, assignment_id):
        data = self.safe_get(
            f"{SUBMIT_URL}/api/submissions/",
            params={'assignment_id': assignment_id},
        )
        return data if data is not None else []

    def submit_assignment(self, assignment_id, file):
        try:
            if hasattr(file, 'seek'):
                file.seek(0)

            content_type = getattr(file, 'content_type', 'application/octet-stream')
            file_name    = getattr(file, 'name', 'upload')

            r = requests.post(
                f"{SUBMIT_URL}/api/submissions/",
                data={'assignment_id': assignment_id},
                files={'file': (file_name, file, content_type)},
                headers=self.headers,
                timeout=TIMEOUT,
            )
            return _response_json(r), r.status_code
        except requests.exceptions.RequestException as e:
            logger.error("submit_assignment failed: %s", e)
            return {'error': 'submission service unavailable'}, 500

    def grade_submission(self, submission_id, grade, comment=''):
        r = self.safe_post(
            f"{SUBMIT_URL}/api/submissions/{submission_id}/grade/",
            json={'grade': grade, 'comment': comment},
        )
        return (r.json() if r else {'error': 'service unavailable'}), (r.status_code if r else 500)

    # ─────────────────────────────
    # NOTIFICATIONS
    # ─────────────────────────────

    def get_notifications(self):
        data = self.safe_get(f"{NOTIF_URL}/api/notifications/my/")
        if isinstance(data, dict):
            return data.get('notifications', [])
        return data if data is not None else []

    def get_unread_count(self):
        data = self.safe_get(f"{NOTIF_URL}/api/notifications/unread-count/")
        return data.get('unread_count', 0) if data else 0

    def mark_all_read(self):
        self.safe_post(f"{NOTIF_URL}/api/notifications/read-all/")

    def mark_notification_read(self, notification_id):
        r = self.safe_post(f"{NOTIF_URL}/api/notifications/{notification_id}/read/")
        return (r.json() if r else {}), (r.status_code if r else 500)

    def send_welcome_notification(self, auth_user_id, email, name):
        self._internal_post(
            f"{NOTIF_URL}/api/notifications/send/",
            {'type': 'welcome', 'auth_user_id': auth_user_id,
             'email': email, 'name': name},
        )