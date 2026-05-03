from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, JSONParser
from rest_framework import status
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .models import Submission
from .serializers import (
    SubmissionSerializer,
    SubmissionCreateSerializer,
    GradeSerializer,
)
from .services import get_assignment_details, notify_grade


class SubmissionListView(APIView):
    """
    GET  /api/submissions/  → list submissions
                              Student : own submissions, optional ?assignment_id=
                              Teacher : requires ?assignment_id=
    POST /api/submissions/  → submit or re-submit (students only)
    """
    permission_classes = [IsAuthenticated]
    parser_classes     = [MultiPartParser, JSONParser]

    # ── GET ──────────────────────────────────────────────────────────────────
    def get(self, request):
        user_id = request.user.user_service_id

        if request.user.is_student:
            submissions   = Submission.objects.filter(student_id=user_id)
            assignment_id = request.query_params.get('assignment_id')
            if assignment_id:
                submissions = submissions.filter(assignment_id=assignment_id)

        else:
            assignment_id = request.query_params.get('assignment_id')
            if not assignment_id:
                return Response(
                    {'error': 'assignment_id requis pour les enseignants'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            submissions = Submission.objects.filter(assignment_id=assignment_id)

        return Response(SubmissionSerializer(submissions, many=True).data)

    # ── POST ─────────────────────────────────────────────────────────────────
    def post(self, request):
        if not request.user.is_student:
            return Response(
                {'error': 'Seuls les étudiants peuvent soumettre des travaux'},
                status=status.HTTP_403_FORBIDDEN,
            )

        # 1. assignment_id is required
        assignment_id = request.data.get('assignment_id')
        if not assignment_id:
            return Response(
                {'error': 'assignment_id requis'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 2. Verify assignment exists and is published
        token      = request.auth
        assignment = get_assignment_details(assignment_id, token)

        if not assignment:
            return Response(
                {'error': 'Devoir introuvable ou service indisponible'},
                status=status.HTTP_404_NOT_FOUND,
            )

        asgn_status = assignment.get('status')
        if asgn_status == 'closed':
            return Response(
                {'error': 'Ce devoir est clôturé. Fin des soumissions.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if asgn_status != 'published':
            return Response(
                {'error': "Ce devoir n'est pas encore ouvert aux soumissions."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 3. Block re-submission of already-graded work
        user_id  = request.user.user_service_id
        existing = Submission.objects.filter(
            student_id=user_id,
            assignment_id=assignment_id,
        ).first()

        if existing and existing.status == 'graded':
            return Response(
                {'error': 'Impossible de modifier : le devoir est déjà noté.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 4. Validate file — serializer does size + MIME only, no context needed
        serializer = SubmissionCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        validated_file    = serializer.validated_data['file']
        original_filename = getattr(validated_file, 'name', '') or ''

        # 5. Determine on-time vs late
        deadline_str = assignment.get('deadline')
        sub_status   = 'submitted'
        if deadline_str:
            deadline = parse_datetime(deadline_str)
            if deadline and timezone.now() > deadline:
                sub_status = 'late'

        # 6. Persist — update if a previous submission exists, else create
        if existing:
            existing.file              = validated_file
            existing.original_filename = original_filename
            existing.status            = sub_status
            existing.submitted_at      = timezone.now()
            existing.save()
            submission = existing
        else:
            submission = Submission.objects.create(
                student_id        = user_id,
                assignment_id     = assignment_id,
                file              = validated_file,
                original_filename = original_filename,
                status            = sub_status,
            )

        return Response(
            SubmissionSerializer(submission).data,
            status=status.HTTP_201_CREATED,
        )


class GradeSubmissionView(APIView):
    """POST /api/submissions/<pk>/grade/"""
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        if not request.user.is_teacher:
            return Response(
                {'error': 'Permission refusée'},
                status=status.HTTP_403_FORBIDDEN,
            )

        submission = get_object_or_404(Submission, pk=pk)
        serializer = GradeSerializer(
            submission,
            data=request.data,
            partial=True,
            context={'request': request},
        )
        if serializer.is_valid():
            submission = serializer.save()
            notify_grade(submission, request.auth)
            return Response({
                'message':    'Notation enregistrée ✅',
                'submission': SubmissionSerializer(submission).data,
            })

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class SubmissionStatsView(APIView):
    """GET /api/submissions/stats/?assignment_id=X"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not request.user.is_teacher:
            return Response(
                {'error': 'Accès restreint'},
                status=status.HTTP_403_FORBIDDEN,
            )

        assignment_id = request.query_params.get('assignment_id')
        if not assignment_id:
            return Response(
                {'error': 'assignment_id manquant'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        subs  = Submission.objects.filter(assignment_id=assignment_id)
        total = subs.count()

        if total == 0:
            return Response({
                'assignment_id': assignment_id,
                'total':         0,
                'message':       'Aucune soumission pour ce devoir',
            })

        graded_subs = subs.filter(status='graded')
        grades      = [s.grade for s in graded_subs if s.grade is not None]
        avg         = round(sum(grades) / len(grades), 2) if grades else 0

        return Response({
            'total':         total,
            'graded':        graded_subs.count(),
            'pending':       total - graded_subs.count(),
            'late':          subs.filter(status='late').count(),
            'average_grade': avg,
        })


class SubmissionDetailView(APIView):
    """GET /api/submissions/<pk>/"""
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        submission = get_object_or_404(Submission, pk=pk)
        user_id    = request.user.user_service_id

        if request.user.is_student and submission.student_id != user_id:
            return Response(
                {'error': 'Accès refusé à cette soumission'},
                status=status.HTTP_403_FORBIDDEN,
            )

        return Response(SubmissionSerializer(submission).data)