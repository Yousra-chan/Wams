import os
import logging
import requests as req
from django.utils import timezone
from django.contrib.auth.hashers import make_password
from django.conf import settings
from django.db import models
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated

from .authentication import RemoteJWTAuthentication
from .permissions import IsStudent, IsTeacher, IsInternalService, IsTeacherOrInternalService
from .models import (
    Department, Groupe, UniversityStudent, PendingStudentRegistration,
    StudentProfile, TeacherProfile
)
from .serializers import (
    DepartmentSerializer, GroupeSerializer,
    StudentProfileSerializer, TeacherProfileSerializer,
    UniversityStudentSerializer, RegisterTeacherSerializer,
)

logger           = logging.getLogger(__name__)
AUTH_SERVICE_URL         = os.getenv('AUTH_SERVICE_URL', 'http://localhost:8001')
NOTIFICATION_SERVICE_URL = os.getenv('NOTIFICATION_SERVICE_URL', 'http://localhost:8005')
INTERNAL_SECRET          = os.getenv('INTERNAL_SECRET', 'wadjabati-internal-2024')


# ─────────────────────────────────────────
# PUBLIC VIEWS
# ─────────────────────────────────────────

class DepartmentListView(APIView):
    """GET /api/users/departments/ — no auth required."""
    permission_classes = [AllowAny]

    def get(self, request):
        depts = Department.objects.all()
        return Response(DepartmentSerializer(depts, many=True).data)


class GroupeListView(APIView):
    """GET /api/users/groups/ — no auth required."""
    permission_classes = [AllowAny]

    def get(self, request):
        groups = Groupe.objects.select_related('department', 'speciality').all()
        return Response(GroupeSerializer(groups, many=True).data)


class PendingStudentRegistrationView(APIView):
    authentication_classes = []
    """
    POST /api/users/pending-register/

    Internal endpoint called by web-service during student registration.
    It stores only a temporary pending request. It does NOT create:
      - an auth-service account
      - a StudentProfile

    The final account/profile are created only if the asynchronous CV identity
    verification succeeds.
    """
    permission_classes = [IsInternalService]

    def post(self, request):
        username = str(request.data.get('username', '')).strip()
        email    = str(request.data.get('email', '')).strip().lower()
        password = str(request.data.get('password', ''))

        if not username or not email or not password:
            return Response(
                {'error': 'username, email et password sont requis'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if len(password) < 8:
            return Response(
                {'error': 'Le mot de passe doit contenir au moins 8 caractères.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Prevent duplicate pending requests with the same login information.
        duplicate_pending = PendingStudentRegistration.objects.filter(
            status=PendingStudentRegistration.STATUS_PENDING,
        ).filter(
            models.Q(username__iexact=username) | models.Q(email__iexact=email)
        ).first()
        if duplicate_pending:
            return Response(
                {'error': "Une demande d'inscription est déjà en attente avec ce nom d'utilisateur ou cet email."},
                status=status.HTTP_409_CONFLICT,
            )

        availability = self._check_auth_availability(username, email)
        if not availability.get('available', False):
            return Response(
                {'error': availability.get('error') or "Nom d'utilisateur ou email déjà utilisé."},
                status=status.HTTP_409_CONFLICT,
            )

        pending = PendingStudentRegistration.objects.create(
            username=username,
            email=email,
            password_hash=make_password(password),
            status=PendingStudentRegistration.STATUS_PENDING,
        )

        return Response({
            'pending_registration_id': pending.id,
            'username': pending.username,
            'email': pending.email,
            'status': pending.status,
            'message': "Demande d'inscription enregistrée en attente de vérification d'identité.",
        }, status=status.HTTP_201_CREATED)

    def _check_auth_availability(self, username, email):
        try:
            response = req.get(
                f"{AUTH_SERVICE_URL}/api/auth/check-availability/",
                params={'username': username, 'email': email},
                headers={'X-Internal-Key': INTERNAL_SECRET},
                timeout=5,
            )
            if response.status_code == 200:
                return response.json()
            logger.warning("auth availability returned %s: %s", response.status_code, response.text[:300])
            return {'available': False, 'error': "Impossible de vérifier la disponibilité du compte."}
        except Exception as exc:
            logger.error("Could not check auth availability: %s", exc)
            return {'available': False, 'error': "Service d'authentification indisponible."}


class VerifyAndRegisterView(APIView):
    authentication_classes = []
    """
    POST /api/users/verify-register/

    Called by cv-identity-worker after asynchronous CV scan.

    Final registration rule:
      - if identity is verified: create auth user + StudentProfile
      - if identity is rejected: do NOT create auth user and do NOT create StudentProfile

    Backward compatibility: if an old payload contains auth_user_id but no
    pending_registration_id, the previous inactive-account flow is still handled.
    """
    permission_classes = [IsInternalService]

    def post(self, request):
        data = request.data
        logger.debug("verify-register payload: %s", data)

        pending_id   = data.get('pending_registration_id')
        auth_user_id = data.get('auth_user_id')
        username     = str(data.get('username', '')).strip()
        email        = str(data.get('email', '')).strip().lower()

        pending = None
        if pending_id:
            try:
                pending = PendingStudentRegistration.objects.get(id=pending_id)
            except PendingStudentRegistration.DoesNotExist:
                return Response(
                    {'error': f'Pending registration {pending_id} not found'},
                    status=status.HTTP_404_NOT_FOUND,
                )

            if pending.status in (
                PendingStudentRegistration.STATUS_APPROVED,
                PendingStudentRegistration.STATUS_REJECTED,
            ):
                return Response({
                    'verified': pending.status == PendingStudentRegistration.STATUS_APPROVED,
                    'status': pending.status,
                    'message': 'Pending registration already processed.',
                    'auth_user_id': pending.auth_user_id,
                })

            username = pending.username
            email    = pending.email

        elif not auth_user_id:
            return Response(
                {'error': 'pending_registration_id is required'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        scan                = data.get('scan_result', {})
        extracted_matricule = str(scan.get('matricule', '')).strip()
        face_similarity     = float(scan.get('face_similarity', 0) or 0)
        face_match          = bool(scan.get('face_match', False))
        selfie_embedding    = scan.get('selfie_embedding')

        university_student = None
        matricule_match = False
        if extracted_matricule:
            try:
                university_student = UniversityStudent.objects.get(
                    matricule=extracted_matricule,
                    is_active=True,
                )
                matricule_match = True
            except UniversityStudent.DoesNotExist:
                logger.warning(
                    "No active UniversityStudent found for matricule='%s'",
                    extracted_matricule,
                )

        both_match = face_match and matricule_match
        rejection_reason = ''
        if not both_match:
            reasons = []
            if not face_match:
                reasons.append(f'Face similarity {face_similarity:.0%} did not meet threshold')
            if not matricule_match:
                if not extracted_matricule:
                    reasons.append('Matricule could not be read from card')
                else:
                    reasons.append(f'Matricule "{extracted_matricule}" absent ou inactif dans la base UniversityStudent')
            rejection_reason = ' | '.join(reasons)

        if pending:
            return self._finalize_pending_registration(
                pending=pending,
                username=username,
                email=email,
                university_student=university_student,
                extracted_matricule=extracted_matricule,
                face_similarity=face_similarity,
                face_match=face_match,
                matricule_match=matricule_match,
                selfie_embedding=selfie_embedding,
                both_match=both_match,
                rejection_reason=rejection_reason,
            )

        # Legacy path: old versions created an inactive auth account before CV.
        return self._finalize_legacy_auth_registration(
            auth_user_id=auth_user_id,
            username=username,
            email=email,
            university_student=university_student,
            extracted_matricule=extracted_matricule,
            face_similarity=face_similarity,
            face_match=face_match,
            matricule_match=matricule_match,
            selfie_embedding=selfie_embedding,
            both_match=both_match,
            rejection_reason=rejection_reason,
        )

    def _finalize_pending_registration(self, pending, username, email, university_student,
                                       extracted_matricule, face_similarity, face_match,
                                       matricule_match, selfie_embedding, both_match,
                                       rejection_reason):
        pending.matricule_extracted = extracted_matricule
        pending.face_similarity     = face_similarity
        pending.face_match          = face_match
        pending.matricule_match     = matricule_match
        pending.university_student  = university_student
        pending.processed_at        = timezone.now()

        if not both_match:
            pending.status = PendingStudentRegistration.STATUS_REJECTED
            pending.rejection_reason = rejection_reason
            pending.password_hash = ''
            pending.save()

            self._queue_identity_result_email(
                student_auth_id=0,
                pending_registration_id=pending.id,
                email=email,
                username=username,
                verified=False,
                face_similarity=face_similarity,
            )

            return Response({
                'verified': False,
                'status': PendingStudentRegistration.STATUS_REJECTED,
                'face_match': face_match,
                'matricule_match': matricule_match,
                'face_similarity': round(face_similarity, 4),
                'extracted_matricule': extracted_matricule,
                'university_student': None,
                'rejection_reason': rejection_reason,
                'auth_created': False,
                'profile_created': False,
                'message': f'Verification failed — {rejection_reason}',
            })

        if StudentProfile.objects.filter(university_student=university_student).exists():
            rejection_reason = 'Cet étudiant universitaire possède déjà un profil applicatif.'
            pending.status = PendingStudentRegistration.STATUS_REJECTED
            pending.rejection_reason = rejection_reason
            pending.password_hash = ''
            pending.save()
            self._queue_identity_result_email(
                student_auth_id=0,
                pending_registration_id=pending.id,
                email=email,
                username=username,
                verified=False,
                face_similarity=face_similarity,
            )
            return Response({
                'verified': False,
                'status': PendingStudentRegistration.STATUS_REJECTED,
                'rejection_reason': rejection_reason,
                'auth_created': False,
                'profile_created': False,
            }, status=status.HTTP_409_CONFLICT)

        auth_data, auth_code = self._create_verified_auth_student(
            username=username,
            email=email,
            password_hash=pending.password_hash,
        )
        if auth_code not in (200, 201):
            pending.status = PendingStudentRegistration.STATUS_ERROR
            pending.error_message = str(auth_data.get('error') if isinstance(auth_data, dict) else auth_data)
            pending.save()
            return Response({
                'verified': True,
                'status': PendingStudentRegistration.STATUS_ERROR,
                'error': 'Identity verified but auth account creation failed.',
                'details': auth_data,
                'auth_created': False,
                'profile_created': False,
            }, status=status.HTTP_502_BAD_GATEWAY)

        auth_user_id = auth_data['user_id']
        profile = StudentProfile.objects.create(
            auth_user_id=auth_user_id,
            username=username,
            email=email,
            university_student=university_student,
            status=StudentProfile.STATUS_VERIFIED,
            face_similarity=face_similarity,
            face_match=face_match,
            matricule_match=matricule_match,
            matricule_extracted=extracted_matricule,
            face_embedding=selfie_embedding,
            rejection_reason='',
            verified_at=timezone.now(),
        )

        pending.status = PendingStudentRegistration.STATUS_APPROVED
        pending.auth_user_id = auth_user_id
        pending.password_hash = ''
        pending.save()

        display_email = university_student.email if university_student and university_student.email else email
        display_name = (
            f"{university_student.first_name} {university_student.last_name}".strip()
            if university_student else username
        )
        self._queue_identity_result_email(
            student_auth_id=auth_user_id,
            pending_registration_id=pending.id,
            email=display_email,
            username=display_name,
            verified=True,
            face_similarity=face_similarity,
        )

        return Response({
            'verified': True,
            'status': StudentProfile.STATUS_VERIFIED,
            'auth_user_id': auth_user_id,
            'student_profile_id': profile.id,
            'face_match': face_match,
            'matricule_match': matricule_match,
            'face_similarity': round(face_similarity, 4),
            'extracted_matricule': extracted_matricule,
            'university_student': UniversityStudentSerializer(university_student).data,
            'auth_created': True,
            'profile_created': True,
            'message': 'Account and StudentProfile created after identity confirmation ✅',
        }, status=status.HTTP_201_CREATED)

    def _finalize_legacy_auth_registration(self, auth_user_id, username, email, university_student,
                                           extracted_matricule, face_similarity, face_match,
                                           matricule_match, selfie_embedding, both_match,
                                           rejection_reason):
        profile, created = StudentProfile.objects.get_or_create(
            auth_user_id=auth_user_id,
            defaults={'username': username, 'email': email, 'status': StudentProfile.STATUS_PENDING},
        )
        profile.username = username or profile.username
        profile.email = email or profile.email
        profile.status = StudentProfile.STATUS_VERIFIED if both_match else StudentProfile.STATUS_REJECTED
        profile.university_student = university_student if both_match else None
        profile.face_similarity = face_similarity
        profile.matricule_extracted = extracted_matricule
        profile.face_match = face_match
        profile.matricule_match = matricule_match
        profile.rejection_reason = rejection_reason
        profile.face_embedding = selfie_embedding
        profile.verified_at = timezone.now() if both_match else None
        profile.save()

        auth_activated = self._update_auth_account(auth_user_id, both_match)
        if not both_match:
            # Old flow cleanup: rejected inactive account should not remain as a final user.
            self._delete_auth_account(auth_user_id)

        self._queue_identity_result_email(
            student_auth_id=auth_user_id,
            pending_registration_id=None,
            email=email,
            username=username,
            verified=both_match,
            face_similarity=face_similarity,
        )

        return Response({
            'verified': both_match,
            'status': profile.status,
            'auth_activated': auth_activated,
            'message': 'Legacy verification processed.',
        })

    def _create_verified_auth_student(self, username, email, password_hash):
        try:
            response = req.post(
                f"{AUTH_SERVICE_URL}/api/auth/users/create-verified-student/",
                json={
                    'username': username,
                    'email': email,
                    'password_hash': password_hash,
                },
                headers={'X-Internal-Key': INTERNAL_SECRET},
                timeout=10,
            )
            try:
                data = response.json()
            except ValueError:
                data = {'error': response.text[:500]}
            return data, response.status_code
        except Exception as exc:
            logger.error("Could not create verified auth student: %s", exc)
            return {'error': 'auth service unavailable'}, 503

    def _update_auth_account(self, user_id, is_active):
        try:
            r = req.patch(
                f"{AUTH_SERVICE_URL}/api/auth/users/{user_id}/activate/",
                json={'is_active': is_active},
                headers={'X-Internal-Key': INTERNAL_SECRET},
                timeout=5,
            )
            success = r.status_code == 200
            if not success:
                logger.error("auth-service returned %s activating user_id=%s", r.status_code, user_id)
            return success
        except Exception as e:
            logger.error("Could not reach auth-service for user_id=%s: %s", user_id, e)
            return False

    def _delete_auth_account(self, user_id):
        try:
            r = req.delete(
                f"{AUTH_SERVICE_URL}/api/auth/users/{user_id}/",
                headers={'X-Internal-Key': INTERNAL_SECRET},
                timeout=5,
            )
            return r.status_code in (200, 204)
        except Exception as exc:
            logger.warning("Could not delete rejected inactive auth user %s: %s", user_id, exc)
            return False

    def _queue_identity_result_email(self, student_auth_id, pending_registration_id, email, username, verified, face_similarity):
        if not email:
            logger.warning("Identity result email skipped: missing email")
            return False

        try:
            response = req.post(
                f"{NOTIFICATION_SERVICE_URL}/api/notifications/send/",
                json={
                    'type': 'identity_result',
                    'student_auth_id': student_auth_id,
                    'pending_registration_id': pending_registration_id,
                    'student_email': email,
                    'student_name': username or 'Étudiant',
                    'verified': bool(verified),
                    'similarity': float(face_similarity or 0.0),
                    'threshold': 0.65,
                    'scan_id': f"register-{student_auth_id or pending_registration_id}",
                },
                headers={'X-Internal-Key': INTERNAL_SECRET},
                timeout=5,
            )
            if response.status_code not in (200, 201, 202):
                logger.error(
                    "notification-service returned %s for identity email: %s",
                    response.status_code,
                    response.text[:500],
                )
                return False
            return True
        except Exception as exc:
            logger.warning("Could not enqueue identity result email: %s", exc)
            return False


class RegisterTeacherView(APIView):
    """POST /api/users/register-teacher/ — Internal only."""
    authentication_classes = []
    permission_classes = [IsInternalService]

    def post(self, request):
        serializer = RegisterTeacherSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        d = serializer.validated_data
        profile, created = TeacherProfile.objects.update_or_create(
            auth_user_id=d['auth_user_id'],
            defaults={
                'username':      d['username'],
                'email':         d['email'],
                'first_name':    d.get('first_name', ''),
                'last_name':     d.get('last_name', ''),
                'employee_id':   d.get('employee_id', ''),
                'department_id': d.get('department_id'),
            }
        )

        speciality_ids = d.get('speciality_ids', [])
        groupe_ids     = d.get('groupe_ids', [])
        if speciality_ids is not None:
            profile.specialities.set(speciality_ids)
        if groupe_ids is not None:
            profile.groupes.set(groupe_ids)

        return Response(
            TeacherProfileSerializer(profile).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK
        )


class ProfileStatusView(APIView):
    """
    GET /api/users/profile-status/<auth_user_id>/
    Called by web-service with the student's own JWT.
    Students can only read their own profile; teachers can read any.
    """
    authentication_classes = [RemoteJWTAuthentication]
    permission_classes     = [IsAuthenticated]

    def get(self, request, auth_user_id):
        if request.user.is_student and request.user.id != auth_user_id:
            return Response(
                {'error': 'Accès refusé'},
                status=status.HTTP_403_FORBIDDEN
            )

        try:
            profile = StudentProfile.objects.select_related(
                'university_student'
            ).get(auth_user_id=auth_user_id)
            return Response(StudentProfileSerializer(profile).data)
        except StudentProfile.DoesNotExist:
            return Response(
                {'error': 'Profile not found'},
                status=status.HTTP_404_NOT_FOUND
            )


# ─────────────────────────────────────────
# AUTHENTICATED VIEWS
# ─────────────────────────────────────────

class MyProfileView(APIView):
    """GET /api/users/students/me/ — current user's own profile."""
    authentication_classes = [RemoteJWTAuthentication]
    permission_classes     = [IsAuthenticated]

    def get(self, request):
        user = request.user

        if user.is_student:
            try:
                profile = StudentProfile.objects.select_related(
                    'university_student'
                ).get(auth_user_id=user.id)
                return Response(StudentProfileSerializer(profile).data)
            except StudentProfile.DoesNotExist:
                return Response({'error': 'Student profile not found'}, status=404)

        elif user.is_teacher:
            try:
                profile = TeacherProfile.objects.select_related(
                    'department'
                ).prefetch_related(
                    'specialities', 'groupes'
                ).get(auth_user_id=user.id)
                return Response(TeacherProfileSerializer(profile).data)
            except TeacherProfile.DoesNotExist:
                return Response({'error': 'Teacher profile not found'}, status=404)

        return Response({'error': 'Role not recognized'}, status=403)


class StudentListView(APIView):
    """
    GET /api/users/students/

    FIX: changed from IsTeacher → IsTeacherOrInternalService.

    Two callers need this endpoint:
      1. Teachers browsing students from the web dashboard  (Bearer JWT)
      2. notification-service fetching a department's student list
         to send assignment emails                          (X-Internal-Key)

    The old IsTeacher permission rejected every internal call with 403
    because there is no authenticated user when the key is used.

    Filtering:
      ?department_id=<id>  → filter by department (used by notification-service)
      ?speciality_id=<id>  → filter by speciality (students concerned by a devoir)
      ?groupe_id=<id>      → filter by group/class (students concerned by a devoir)
      No params            → return all verified students (used by teachers)
    """
    # Internal calls carry no JWT so we must not run JWT authentication —
    # it would raise AuthenticationFailed before the permission check.
    # Setting authentication_classes=[] means unauthenticated requests pass
    # through to the permission layer which then checks the internal key.
    authentication_classes = []
    permission_classes     = [IsTeacherOrInternalService]

    def get(self, request):
        profiles = StudentProfile.objects.filter(
            status=StudentProfile.STATUS_VERIFIED
        ).select_related('university_student__department',
                         'university_student__speciality',
                         'university_student__groupe')

        # FIX: support filters used by notification-service.
        # A devoir may target a department, and optionally a speciality and/or
        # a group. This ensures only the concerned verified students are
        # returned for email notification.
        department_id = request.query_params.get('department_id')
        speciality_id = request.query_params.get('speciality_id')
        groupe_id     = request.query_params.get('groupe_id')

        if department_id:
            profiles = profiles.filter(
                university_student__department_id=department_id
            )
        if speciality_id:
            profiles = profiles.filter(
                university_student__speciality_id=speciality_id
            )
        if groupe_id:
            profiles = profiles.filter(
                university_student__groupe_id=groupe_id
            )

        return Response(StudentProfileSerializer(profiles, many=True).data)


class TeacherListView(APIView):
    """GET /api/users/teachers/ — authenticated users only."""
    authentication_classes = [RemoteJWTAuthentication]
    permission_classes     = [IsAuthenticated]

    def get(self, request):
        profiles = TeacherProfile.objects.select_related(
            'department'
        ).prefetch_related('specialities', 'groupes').all()
        return Response(TeacherProfileSerializer(profiles, many=True).data)