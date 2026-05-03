from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, JSONParser
from rest_framework import status
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.db.models import Q

from .models import Assignment
from .serializers import (
    AssignmentSerializer,
    AssignmentCreateUpdateSerializer,
)
from .permissions import IsTeacher, IsTeacherOrStudent, IsAssignmentOwner
from .services import notify_students


class AssignmentListView(APIView):
    """
    GET  /api/assignments/  → List assignments
    POST /api/assignments/  → Create a new draft (teacher only)

    GET behaviour by role:
      Teacher → returns all assignments they created (no params needed).
      Student → returns published assignments scoped to their dept/spec/group.
                Requires department_id query param.
                If department_id is missing the view now returns an empty list
                instead of a 400 so the web-service dashboard doesn't break
                when it hasn't fetched the student profile yet.

    FIX: previously a missing department_id from a student caused a hard 400
    which surfaced as an error on every dashboard load. Changed to return []
    with a warning header so the web-service can handle it gracefully, and
    the student sees an empty state rather than a crash.
    """
    permission_classes = [IsAuthenticated]
    parser_classes     = [MultiPartParser, JSONParser]

    def get(self, request):
        if request.user.is_teacher:
            # Teachers always see their own assignments — no params required
            assignments = Assignment.objects.filter(teacher_id=request.user.id)

        else:
            # Students must supply department_id (comes from their user-service profile)
            dept_id = request.query_params.get('department_id')
            spec_id = request.query_params.get('speciality_id')
            grp_id  = request.query_params.get('groupe_id')

            if not dept_id:
                # FIX: was returning 400 which broke the web-service dashboard.
                # Return empty list + warning header so the caller can display
                # an empty state and retry once it has fetched the student profile.
                response = Response([], status=status.HTTP_200_OK)
                response['X-Warning'] = 'department_id missing — no assignments returned'
                return response

            assignments = Assignment.objects.filter(
                status='published',
                department_id=dept_id,
            ).filter(
                Q(speciality_id__isnull=True) | Q(speciality_id=spec_id)
            ).filter(
                Q(groupe_id__isnull=True) | Q(groupe_id=grp_id)
            )

        # Optional status filter (teachers only — students always see published)
        status_filter = request.query_params.get('status')
        if status_filter:
            assignments = assignments.filter(status=status_filter)

        return Response(AssignmentSerializer(assignments, many=True).data)

    def post(self, request):
        if not request.user.is_teacher:
            return Response(
                {'error': 'Role Enseignant requis'},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = AssignmentCreateUpdateSerializer(
            data=request.data,
            context={'request': request},
        )
        if serializer.is_valid():
            assignment = serializer.save()
            return Response(
                AssignmentSerializer(assignment).data,
                status=status.HTTP_201_CREATED,
            )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class AssignmentDetailView(APIView):
    """
    GET    /api/assignments/<pk>/  → retrieve
    PUT    /api/assignments/<pk>/  → update (owner teacher only)
    DELETE /api/assignments/<pk>/  → delete (owner teacher, draft only)
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        assignment = get_object_or_404(Assignment, pk=pk)

        # Students cannot see drafts
        if not request.user.is_teacher and assignment.status == 'draft':
            return Response(
                {'error': 'Non disponible'},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(AssignmentSerializer(assignment).data)

    def put(self, request, pk):
        assignment = get_object_or_404(Assignment, pk=pk, teacher_id=request.user.id)
        serializer = AssignmentCreateUpdateSerializer(
            assignment, data=request.data, partial=True
        )
        if serializer.is_valid():
            serializer.save()
            return Response(AssignmentSerializer(assignment).data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        assignment = get_object_or_404(Assignment, pk=pk, teacher_id=request.user.id)
        if not assignment.is_editable:
            return Response(
                {'error': 'Suppression impossible après publication'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        assignment.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PublishAssignmentView(APIView):
    """POST /api/assignments/<pk>/publish/"""
    permission_classes = [IsAuthenticated, IsTeacher]

    def post(self, request, pk):
        assignment = get_object_or_404(Assignment, pk=pk, teacher_id=request.user.id)

        if assignment.status != 'draft':
            return Response(
                {'error': 'Déjà publié ou clôturé'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        assignment.status       = 'published'
        assignment.published_at = timezone.now()
        assignment.save()

        notify_students(assignment)

        return Response({'message': 'Devoir publié et notifications envoyées ✅'})


class CloseAssignmentView(APIView):
    """POST /api/assignments/<pk>/close/"""
    permission_classes = [IsAuthenticated, IsTeacher]

    def post(self, request, pk):
        assignment = get_object_or_404(Assignment, pk=pk, teacher_id=request.user.id)

        if assignment.status != 'published':
            return Response(
                {'error': 'Seul un devoir publié peut être clôturé'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        assignment.status = 'closed'
        assignment.save()

        return Response({
            'message':    'Devoir clôturé ✅',
            'assignment': AssignmentSerializer(assignment).data,
        })


class AssignmentStatsView(APIView):
    """GET /api/assignments/<pk>/stats/"""
    permission_classes = [IsAuthenticated, IsTeacher]

    def get(self, request, pk):
        assignment = get_object_or_404(Assignment, pk=pk, teacher_id=request.user.id)

        return Response({
            'assignment_id': assignment.id,
            'title':         assignment.title,
            'status':        assignment.status,
            'deadline':      assignment.deadline,
            'is_expired':    assignment.is_past_deadline,
        })