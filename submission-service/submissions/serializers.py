from rest_framework import serializers
from django.utils import timezone
from .models import Submission


class SubmissionSerializer(serializers.ModelSerializer):
    """Full read serializer — used for GET responses everywhere."""
    is_graded = serializers.BooleanField(read_only=True)

    class Meta:
        model  = Submission
        fields = [
            'id', 'student_id', 'assignment_id',
            'file', 'original_filename',   # original_filename was missing → caused 500 on GET
            'status', 'grade', 'comment',
            'graded_by', 'is_graded',
            'submitted_at', 'updated_at', 'graded_at',
        ]
        read_only_fields = [
            'status', 'grade', 'comment',
            'graded_by', 'graded_at',
            'submitted_at', 'updated_at',
        ]


class SubmissionCreateSerializer(serializers.ModelSerializer):
    """
    Validates the uploaded file only (size + MIME type).

    All cross-service logic (assignment lookup, deadline check, DB save)
    is intentionally kept in the view so this serializer stays stateless.

    REMOVED: the broken validate() that tried self.context['request']
    without context being passed → KeyError: 'request' → 500 on POST.
    """
    class Meta:
        model  = Submission
        fields = ['file']

    def validate_file(self, value):
        # Size check: 10 MB max
        if value.size > 10 * 1024 * 1024:
            raise serializers.ValidationError('Fichier trop grand (Max 10MB)')

        allowed_types = [
            'application/pdf',
            'image/jpeg',
            'image/png',
            'application/zip',
            'application/x-zip-compressed',
        ]
        if value.content_type not in allowed_types:
            raise serializers.ValidationError(
                'Format non supporté (PDF, JPG, PNG, ZIP uniquement)'
            )
        return value


class GradeSerializer(serializers.ModelSerializer):
    """Used by teachers to grade a submission."""

    class Meta:
        model  = Submission
        fields = ['grade', 'comment']

    def validate_grade(self, value):
        if not (0 <= value <= 20):
            raise serializers.ValidationError('La note doit être entre 0 et 20.')
        return value

    def update(self, instance, validated_data):
        instance.grade     = validated_data.get('grade', instance.grade)
        instance.comment   = validated_data.get('comment', instance.comment)
        instance.status    = 'graded'
        instance.graded_at = timezone.now()
        instance.graded_by = self.context['request'].user.user_service_id
        instance.save()
        return instance