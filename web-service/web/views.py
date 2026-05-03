import logging
import base64

import requests
from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .api_client import APIClient
from .rabbitmq import publish_event

logger = logging.getLogger(__name__)


def _registration_context(username='', email='', role='student'):
    return {
        'form_username': username,
        'form_email': email,
        'form_role': role or 'student',
    }


def _human_api_error(data, default="Une erreur est survenue."):
    if not isinstance(data, dict):
        return default
    error = data.get('error')
    if error:
        return str(error)
    details = data.get('details') or data
    if isinstance(details, dict):
        messages = []
        for field, values in details.items():
            if isinstance(values, (list, tuple)):
                for value in values:
                    messages.append(f"{field}: {value}")
            else:
                messages.append(f"{field}: {values}")
        if messages:
            return ' | '.join(messages)
    return default

MAX_IDENTITY_UPLOAD_BYTES = int(getattr(settings, 'IDENTITY_UPLOAD_MAX_BYTES', 8 * 1024 * 1024))


def _uploaded_file_to_event(uploaded_file):
    """Convert an uploaded image to a JSON-safe RabbitMQ payload.

    The web-service must not call cv-service during registration. It only
    publishes the images to RabbitMQ; cv-identity-worker performs OCR/FaceNet
    later.
    """
    if uploaded_file is None:
        return None

    if getattr(uploaded_file, 'size', 0) > MAX_IDENTITY_UPLOAD_BYTES:
        raise ValueError(
            f'Le fichier {uploaded_file.name} est trop volumineux. '
            f'Taille maximale : {MAX_IDENTITY_UPLOAD_BYTES // (1024 * 1024)} Mo.'
        )

    uploaded_file.seek(0)
    raw = uploaded_file.read()
    uploaded_file.seek(0)

    if len(raw) > MAX_IDENTITY_UPLOAD_BYTES:
        raise ValueError(
            f'Le fichier {uploaded_file.name} est trop volumineux. '
            f'Taille maximale : {MAX_IDENTITY_UPLOAD_BYTES // (1024 * 1024)} Mo.'
        )

    return {
        'filename': uploaded_file.name,
        'content_type': uploaded_file.content_type or 'application/octet-stream',
        'size': len(raw),
        'data_base64': base64.b64encode(raw).decode('ascii'),
    }


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _store_student_scope(request, user_id):
    """
    Fetches academic scope using the middleware-provided client
    and caches it in the session.
    """
    try:
        result = request.client.get_student_scope(user_id)
        scope  = result.get('scope', {})
        request.session.update({
            'department_id': scope.get('department_id'),
            'speciality_id': scope.get('speciality_id'),
            'groupe_id':     scope.get('groupe_id'),
        })
        return result.get('full_profile')
    except Exception as e:
        logger.warning("Could not fetch student scope: %s", e)
        return None


def _inject_deadline_flag(assignments):
    """Injects 'is_past_deadline' boolean into assignment dictionaries."""
    now = timezone.now()
    for a in assignments:
        dl_str = a.get('deadline')
        if dl_str:
            try:
                dl = parse_datetime(dl_str.replace('Z', '+00:00'))
                a['is_past_deadline'] = dl is not None and now > dl
            except Exception:
                a['is_past_deadline'] = False
        else:
            a['is_past_deadline'] = False
    return assignments


def _enrich_submissions(client, submissions):
    """
    Attach student profile data (name, matricule, groupe) to each submission.
    Batches profile lookups by unique student_id to avoid N+1 API calls.
    """
    unique_ids = {sub['student_id'] for sub in submissions if sub.get('student_id')}
    profiles   = {uid: (client.get_student_profile(uid) or {}) for uid in unique_ids}

    enriched = []
    for sub in submissions:
        profile = profiles.get(sub['student_id'], {})
        enriched.append({
            **sub,
            'student_name':      profile.get('full_name') or profile.get('username') or f"Étudiant #{sub['student_id']}",
            'student_matricule': profile.get('matricule', '—'),
            'student_groupe':    profile.get('groupe', '—'),
        })
    return enriched


# ─────────────────────────────────────────────────────────────────────────────
# AUTH VIEWS
# ─────────────────────────────────────────────────────────────────────────────

def login_view(request):
    if request.method == 'GET':
        if request.session.get('access_token'):
            role = request.session.get('user_role', 'student')
            return redirect('teacher_dashboard' if role == 'teacher' else 'student_dashboard')
        return render(request, 'auth/login.html')

    username = request.POST.get('username', '').strip()
    password = request.POST.get('password', '').strip()

    if not username or not password:
        messages.error(request, "Nom d'utilisateur et mot de passe requis.")
        return render(request, 'auth/login.html')

    client = APIClient()
    data, code = client.login(username, password)

    if code == 200:
        request.session.update({
            'access_token':  data['access'],
            'refresh_token': data['refresh'],
            'user_role':     data['role'],
            'username':      data['username'],
            'user_id':       data['user_id'],
        })

        if data['role'] == 'teacher':
            return redirect('teacher_dashboard')

        # Manually attach client for scope fetching immediately after login
        request.client = APIClient(token=data['access'])
        _store_student_scope(request, data['user_id'])
        return redirect('student_dashboard')

    if code == 403:
        messages.error(request, "Votre compte n'est pas encore activé.")
    else:
        messages.error(request, data.get('error', 'Identifiants invalides.'))

    return render(request, 'auth/login.html')


def register_view(request):
    if request.method == 'GET':
        return render(request, 'auth/register.html', _registration_context())

    username  = request.POST.get('username', '').strip()
    email     = request.POST.get('email', '').strip()
    password  = request.POST.get('password', '').strip()
    role      = request.POST.get('role', 'student')
    card_file = request.FILES.get('card_image')
    live_file = request.FILES.get('live_photo')

    # Sanitise role to prevent privilege escalation
    if role not in ('student', 'teacher'):
        role = 'student'

    if not all([username, email, password]):
        messages.error(request, 'Tous les champs (nom, email, mot de passe) sont obligatoires.')
        return render(request, 'auth/register.html', _registration_context(username, email, role))

    client = APIClient()

    # ── Étape 1 : préparer les images pour RabbitMQ (étudiants seulement) ───
    # La vérification doit être réellement asynchrone : on ne contacte PAS
    # cv-service ici. Le web-service crée le compte inactif, publie un message
    # RabbitMQ, puis la page répond immédiatement.
    identity_images = {}
    if role == 'student':
        if not card_file or not live_file:
            messages.error(request, 'La photo de votre carte et un selfie sont requis.')
            return render(request, 'auth/register.html', _registration_context(username, email, role))

        try:
            identity_images = {
                'card_image': _uploaded_file_to_event(card_file),
                'live_photo': _uploaded_file_to_event(live_file),
            }
        except ValueError as e:
            messages.error(request, str(e))
            return render(request, 'auth/register.html', _registration_context(username, email, role))

    # ── Étape 2 : finalisation selon le rôle ─────────────────────────────────
    # Teacher registration still creates the auth account immediately.
    # Student registration must NOT create auth user / StudentProfile now.
    if role == 'teacher':
        auth_data, auth_code = client.register(username, email, password, role)

        if auth_code not in [200, 201]:
            logger.warning("auth-service register returned %s for username=%s email=%s: %s", auth_code, username, email, auth_data)
            messages.error(request, _human_api_error(auth_data, "L'inscription a échoué."))
            return render(request, 'auth/register.html', _registration_context(username, email, role))

        access_token = auth_data['access']
        auth_user_id = auth_data['user_id']

        teacher_data, teacher_code = client.register_teacher(
            auth_user_id=auth_user_id,
            username=username,
            email=email,
        )
        if teacher_code not in [200, 201]:
            logger.error("Erreur création profil enseignant : %s", teacher_data)

        request.session.update({
            'access_token':  access_token,
            'refresh_token': auth_data['refresh'],
            'user_role':     role,
            'username':      username,
            'user_id':       auth_user_id,
        })

        APIClient(access_token).send_welcome_notification(auth_user_id, email, username)
        messages.success(request, f'Bienvenue Professeur {username} !')
        return redirect('teacher_dashboard')

    # ── Étudiant : demande temporaire + vérification asynchrone RabbitMQ ──────
    # Important: no auth user and no StudentProfile are created here. The final
    # records are created only after cv-service confirms the identity.
    pending_data, pending_code = client.create_pending_student_registration(username, email, password)
    if pending_code not in [200, 201]:
        logger.warning("pending-register returned %s for username=%s email=%s: %s", pending_code, username, email, pending_data)
        messages.error(request, _human_api_error(pending_data, "L'inscription a échoué."))
        return render(request, 'auth/register.html', _registration_context(username, email, role))

    pending_registration_id = pending_data['pending_registration_id']

    try:
        publish_event("identity_verification_queue", {
            "event_type": "student_identity_verification_requested",
            "pending_registration_id": pending_registration_id,
            "username": username,
            "email": email,
            "images": identity_images,
        })
    except Exception as e:
        logger.exception(
            "Failed to publish identity verification event for pending_id=%s: %s",
            pending_registration_id, e,
        )
        messages.error(request, "Impossible d'envoyer la vérification asynchrone. Veuillez réessayer.")
        return render(request, 'auth/register.html', _registration_context(username, email, role))

    return render(request, 'auth/register_result.html', {
        'username': username,
        'verified': False,
        'pending_registration_id': pending_registration_id,
        'ws_token': '',
        'NOTIF_WS_HOST': getattr(settings, 'NOTIF_WS_HOST', ''),
    })


def logout_view(request):
    request.session.flush()
    return redirect('login')


# ─────────────────────────────────────────────────────────────────────────────
# STUDENT VIEWS
# ─────────────────────────────────────────────────────────────────────────────

def student_dashboard(request):
    user_id = request.session.get('user_id')

    # Optimized: get scope + profile in one network call via middleware client
    result = request.client.get_student_scope(user_id)
    scope   = result.get('scope', {})
    profile = result.get('full_profile', {})

    request.session.update({
        'department_id': scope.get('department_id'),
        'speciality_id': scope.get('speciality_id'),
        'groupe_id':     scope.get('groupe_id'),
    })

    assignments = []
    if scope.get('department_id'):
        assignments = request.client.get_assignments(
            department_id=scope['department_id'],
            speciality_id=scope['speciality_id'],
            groupe_id=scope['groupe_id'],
        )
        _inject_deadline_flag(assignments)

    submissions   = request.client.get_submissions()
    submitted_ids = {s['assignment_id'] for s in submissions if s.get('assignment_id')}
    not_submitted = [
        a for a in assignments
        if a['id'] not in submitted_ids and not a.get('is_past_deadline')
    ]

    return render(request, 'student/dashboard.html', {
        'username':            request.session.get('username'),
        'profile':             profile,
        'assignments':         assignments[:5],
        'submissions':         submissions[:5],
        'not_submitted_count': len(not_submitted),
        'unread_count':        request.client.get_unread_count(),
        'total_assignments':   len(assignments),
        'total_submissions':   len(submissions),
        'graded':              sum(1 for s in submissions if s.get('status') == 'graded'),
    })


def student_assignments(request):
    assignments = request.client.get_assignments(
        department_id=request.session.get('department_id'),
        speciality_id=request.session.get('speciality_id'),
        groupe_id=request.session.get('groupe_id'),
    )
    _inject_deadline_flag(assignments)

    submissions   = request.client.get_submissions()
    submitted_ids = {s['assignment_id'] for s in submissions if s.get('assignment_id')}

    for a in assignments:
        a['submitted'] = a['id'] in submitted_ids

    return render(request, 'student/assignments.html', {
        'assignments':  assignments,
        'unread_count': request.client.get_unread_count(),
    })


def assignment_detail(request, pk):
    role = request.session.get('user_role', 'student')

    if request.method == 'POST':
        file = request.FILES.get('file')
        if file:
            data, code = request.client.submit_assignment(pk, file)
            if code in [200, 201]:
                messages.success(request, 'Solution soumise avec succès ✅')
            else:
                messages.error(request, data.get('error', 'Échec de la soumission.'))
        else:
            messages.error(request, 'Veuillez sélectionner un fichier.')
        return redirect('assignment_detail', pk=pk)

    assignment = request.client.get_assignment(pk)
    if not assignment:
        messages.error(request, 'Devoir introuvable.')
        return redirect('student_assignments' if role == 'student' else 'teacher_assignments')

    _inject_deadline_flag([assignment])

    if role == 'teacher':
        submissions = request.client.get_submissions_for_assignment(pk)
        return render(request, 'teacher/assignment_detail.html', {
            'assignment':   assignment,
            'submissions':  _enrich_submissions(request.client, submissions),
            'unread_count': request.client.get_unread_count(),
        })

    return render(request, 'student/assignment_detail.html', {
        'assignment':   assignment,
        'unread_count': request.client.get_unread_count(),
    })


def submit_assignment(request, pk):
    if request.method == 'POST':
        file = request.FILES.get('file')
        if not file:
            messages.error(request, 'Fichier requis.')
            return redirect('student_assignments')

        result, code = request.client.submit_assignment(pk, file)
        if code in [200, 201]:
            messages.success(request, 'Devoir soumis ✅')
        else:
            messages.error(request, result.get('error', 'La soumission a échoué.'))

    return redirect('student_assignments')


def student_submissions(request):
    submissions = request.client.get_submissions()

    assignment_cache = {}
    for sub in submissions:
        aid = sub.get('assignment_id')
        if aid and aid not in assignment_cache:
            assignment_cache[aid] = request.client.get_assignment(aid) or {}
        if aid:
            sub['assignment_title']    = assignment_cache[aid].get('title', f'Devoir #{aid}')
            sub['assignment_deadline'] = assignment_cache[aid].get('deadline')

    all_assignments = request.client.get_assignments(
        department_id=request.session.get('department_id'),
        speciality_id=request.session.get('speciality_id'),
        groupe_id=request.session.get('groupe_id'),
    )
    _inject_deadline_flag(all_assignments)

    submitted_ids             = {sub.get('assignment_id') for sub in submissions if sub.get('assignment_id')}
    not_submitted_assignments = [
        a for a in all_assignments
        if a.get('id') not in submitted_ids and a.get('status') == 'published'
    ]

    return render(request, 'student/submissions.html', {
        'username':                  request.session.get('username'),
        'submissions':               submissions,
        'not_submitted_assignments': not_submitted_assignments,
        'submitted_count':           len(submissions),
        'not_submitted_count':       len(not_submitted_assignments),
        'unread_count':              request.client.get_unread_count(),
    })


# ─────────────────────────────────────────────────────────────────────────────
# TEACHER VIEWS
# ─────────────────────────────────────────────────────────────────────────────

def teacher_dashboard(request):
    assignments = request.client.get_assignments()
    _inject_deadline_flag(assignments)

    return render(request, 'teacher/dashboard.html', {
        'username':     request.session.get('username'),
        'assignments':  assignments[:5],
        'unread_count': request.client.get_unread_count(),
        'total':        len(assignments),
        'published':    sum(1 for a in assignments if a.get('status') == 'published'),
        'drafts':       sum(1 for a in assignments if a.get('status') == 'draft'),
    })


def teacher_assignments(request):
    assignments = request.client.get_assignments()
    _inject_deadline_flag(assignments)

    return render(request, 'teacher/assignments.html', {
        'assignments':  assignments,
        'unread_count': request.client.get_unread_count(),
    })


def create_assignment(request):
    if request.method == 'POST':
        raw_deadline = request.POST.get('deadline', '')
        if raw_deadline and len(raw_deadline) == 16:
            raw_deadline += ':00Z'
        elif raw_deadline and not raw_deadline.endswith('Z'):
            raw_deadline += 'Z'

        group_ids = request.POST.getlist('group_ids')
        if len(group_ids) > 1:
            messages.warning(
                request,
                'Plusieurs groupes ont été sélectionnés ; seul le premier sera utilisé.'
            )

        groupe_id     = group_ids[0] if group_ids else None
        speciality_id = None

        if groupe_id:
            all_groups = request.client.get_groups()
            matched    = next((g for g in all_groups if str(g['id']) == str(groupe_id)), None)
            if matched:
                speciality_id = matched.get('speciality')

        data = {
            'title':         request.POST.get('title'),
            'description':   request.POST.get('description'),
            'deadline':      raw_deadline,
            'department_id': request.POST.get('department_id'),
            'speciality_id': speciality_id,
            'groupe_id':     groupe_id,
        }
        files = {'file': request.FILES['file']} if request.FILES.get('file') else None

        result, code = request.client.create_assignment(data, files)

        if code in [200, 201]:
            if request.POST.get('action') == 'publish':
                pub_result, pub_code = request.client.publish_assignment(result['id'])
                if pub_code not in [200, 201]:
                    messages.warning(request, 'Devoir créé mais la publication a échoué.')
            messages.success(request, 'Exercice créé ✅')
            return redirect('teacher_assignments')

        messages.error(request, result.get('error', 'Erreur de création.'))

    return render(request, 'teacher/create_assignment.html', {
        'departments':  request.client.get_departments(),
        'groups':       request.client.get_groups(),
        'unread_count': request.client.get_unread_count(),
    })


def publish_assignment(request, pk):
    result, code = request.client.publish_assignment(pk)
    if code in [200, 201]:
        messages.success(request, 'Exercice publié aux étudiants ✅')
    else:
        messages.error(request, result.get('error', 'La publication a échoué.'))
    return redirect('teacher_assignments')


def teacher_submissions(request, pk):
    submissions = request.client.get_submissions_for_assignment(pk)

    return render(request, 'teacher/submissions.html', {
        'submissions':   _enrich_submissions(request.client, submissions),
        'assignment_id': pk,
        'unread_count':  request.client.get_unread_count(),
    })


def grade_submission(request, pk):
    if request.method == 'POST':
        grade   = request.POST.get('grade')
        comment = request.POST.get('comment', '')

        try:
            grade_float = float(grade)
            if not (0 <= grade_float <= 20):
                raise ValueError
        except (TypeError, ValueError):
            messages.error(request, 'La note doit être un nombre entre 0 et 20.')
            return redirect('teacher_dashboard')

        result, code = request.client.grade_submission(pk, grade_float, comment)
        if code in [200, 201]:
            messages.success(request, 'Note enregistrée ✅')
        else:
            messages.error(request, result.get('error', 'La notation a échoué.'))

    return redirect('teacher_dashboard')


def submission_stats(request, pk):
    assignment = request.client.get_assignment(pk)
    if not assignment:
        messages.error(request, 'Devoir introuvable.')
        return redirect('teacher_dashboard')

    _inject_deadline_flag([assignment])

    submissions = request.client.get_submissions_for_assignment(pk)
    enriched    = _enrich_submissions(request.client, submissions)

    total   = len(enriched)
    graded  = sum(1 for s in enriched if s.get('status') == 'graded')
    pending = total - graded
    late    = sum(1 for s in enriched if s.get('status') == 'late')
    grades  = [s['grade'] for s in enriched if s.get('grade') is not None]
    average = round(sum(grades) / len(grades), 2) if grades else None

    return render(request, 'teacher/submission_stats.html', {
        'assignment':   assignment,
        'submissions':  enriched,
        'unread_count': request.client.get_unread_count(),
        'total':        total,
        'graded':       graded,
        'pending':      pending,
        'late':         late,
        'average':      average,
    })


# ─────────────────────────────────────────────────────────────────────────────
# NOTIFICATIONS
# ─────────────────────────────────────────────────────────────────────────────

def notifications_view(request):
    return render(request, 'notifications.html', {
        'notifications': request.client.get_notifications(),
        'unread_count':  request.client.get_unread_count(),
    })


def mark_all_read(request):
    request.client.mark_all_read()
    return redirect('notifications')


def mark_notification_read(request, pk):
    request.client.mark_notification_read(pk)
    return redirect('notifications')