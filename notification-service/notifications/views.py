from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework import status
from django.utils import timezone
from django.conf import settings

from .models import Notification
from .notification_service import (
    notify_new_assignment,
    notify_grade,
    notify_welcome,
    notify_identity_verified,
    notify_identity_failed,
)

from .tasks import send_bulk_assignment_notification


# Internal-key validation helper.
# SendNotificationView is AllowAny (no JWT) because it's called by other
# microservices, not by users. But it must still verify the shared secret
# so random external callers cannot forge notifications.
def _is_internal(request):
    expected = getattr(settings, 'INTERNAL_SECRET', None)
    if not expected:
        return False
    return request.headers.get('X-Internal-Key') == expected


class SendNotificationView(APIView):
    """
    POST /api/notifications/send/
    Internal microservice endpoint — requires X-Internal-Key header.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        if not _is_internal(request):
            return Response(
                {'error': 'Unauthorized — invalid or missing internal key'},
                status=status.HTTP_403_FORBIDDEN
            )

        notif_type = request.data.get('type')

        # ─────────────────────────────
        # NEW ASSIGNMENT
        # ─────────────────────────────
        if notif_type == 'new_assignment':
            department_id   = request.data.get('department_id')
            assignment_data = request.data.get('assignment_data', {})

            if not department_id or not assignment_data:
                return Response(
                    {'error': 'department_id et assignment_data requis'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Async: assignment-service gets an immediate response,
            # emails are sent in background via Celery/RabbitMQ.
            task = send_bulk_assignment_notification.delay(
                department_id,
                assignment_data,
            )

            return Response({
                'message': 'Notifications du devoir mises en file ✅',
                'queued':  True,
                'task_id': task.id,
            }, status=status.HTTP_202_ACCEPTED)

        # ─────────────────────────────
        # SUBMISSION GRADED
        # ─────────────────────────────
        elif notif_type == 'submission_graded':
            student_id = request.data.get('student_auth_id')

            if not student_id:
                return Response(
                    {'error': 'student_auth_id requis'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            notify_grade(
                student_auth_id=student_id,
                student_email=request.data.get('student_email'),
                student_name=request.data.get('student_name'),
                assignment_title=request.data.get('assignment_title'),
                grade=request.data.get('grade'),
                comment=request.data.get('comment', ''),
                assignment_id=request.data.get('assignment_id')
            )

            return Response({'message': 'Notification envoyée ✅'})

        # ─────────────────────────────
        # WELCOME
        # ─────────────────────────────
        elif notif_type == 'welcome':
            notify_welcome(
                auth_user_id=request.data.get('auth_user_id'),
                email=request.data.get('email'),
                name=request.data.get('name')
            )
            return Response({'message': 'Email de bienvenue envoyé ✅'})

        # ─────────────────────────────
        # IDENTITY RESULT
        # FIX: Was only sending email via Celery — never writing to DB.
        # Now calls notify_identity_verified() / notify_identity_failed()
        # which create the Notification record + push realtime + send email.
        # ─────────────────────────────
        elif notif_type == 'identity_result':
            student_auth_id = (
                request.data.get('student_auth_id')
                or request.data.get('pending_registration_id')
                or 0
            )
            student_email = request.data.get('student_email')
            student_name  = request.data.get('student_name', 'Étudiant')
            verified      = request.data.get('verified', False)
            similarity    = float(request.data.get('similarity', 0.0))
            threshold     = float(request.data.get('threshold', 0.65))
            scan_id       = request.data.get('scan_id', '')

            if not student_email:
                return Response(
                    {'error': 'student_email requis'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # ✅ Creates DB record + realtime push + email — all in one call
            if verified:
                notify_identity_verified(
                    auth_user_id=student_auth_id,
                    email=student_email,
                    name=student_name,
                    similarity=similarity,
                    scan_id=scan_id,
                )
            else:
                notify_identity_failed(
                    auth_user_id=student_auth_id,
                    email=student_email,
                    name=student_name,
                    similarity=similarity,
                    threshold=threshold,
                    scan_id=scan_id,
                )

            return Response({
                'message': 'Notification identité envoyée ✅',
                'verified': verified,
            }, status=status.HTTP_200_OK)

        return Response(
            {'error': f'Type inconnu : {notif_type}'},
            status=status.HTTP_400_BAD_REQUEST
        )


# ─────────────────────────────────────────
# MY NOTIFICATIONS
# ─────────────────────────────────────────
class MyNotificationsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        notifications = Notification.objects.filter(
            recipient_id=request.user.id
        ).order_by('-created_at')

        data = [{
            'id':         n.id,
            'type':       n.notification_type,
            'title':      n.title,
            'message':    n.message,
            'is_read':    n.is_read,
            'data':       n.extra_data,
            'created_at': n.created_at,
        } for n in notifications]

        unread_count = notifications.filter(is_read=False).count()

        return Response({
            'notifications': data,
            'unread_count':  unread_count
        })


# ─────────────────────────────────────────
# MARK AS READ
# ─────────────────────────────────────────
class MarkAsReadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        try:
            notification = Notification.objects.get(
                pk=pk,
                recipient_id=request.user.id
            )
            notification.is_read = True
            notification.read_at = timezone.now()
            notification.save()

            return Response({'message': 'Notification lue ✅'})

        except Notification.DoesNotExist:
            return Response(
                {'error': 'Notification non trouvée'},
                status=status.HTTP_404_NOT_FOUND
            )


# ─────────────────────────────────────────
# MARK ALL AS READ
# ─────────────────────────────────────────
class MarkAllAsReadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        updated = Notification.objects.filter(
            recipient_id=request.user.id,
            is_read=False
        ).update(
            is_read=True,
            read_at=timezone.now()
        )

        return Response({
            'message': f'{updated} notifications marquées comme lues ✅'
        })


# ─────────────────────────────────────────
# UNREAD COUNT
# ─────────────────────────────────────────
class UnreadCountView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        count = Notification.objects.filter(
            recipient_id=request.user.id,
            is_read=False
        ).count()

        return Response({'unread_count': count})