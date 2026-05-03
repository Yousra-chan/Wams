from rest_framework import serializers
from django.utils import timezone
from .models import Assignment

class AssignmentSerializer(serializers.ModelSerializer):
    """
    Full serializer for reading assignment data.
    Includes targeting info (Speciality/Groupe) and computed properties.
    """
    is_past_deadline = serializers.BooleanField(read_only=True)
    is_editable      = serializers.BooleanField(read_only=True)

    class Meta:
        model  = Assignment
        fields = [
            'id', 'teacher_id', 'department_id',
            'speciality_id', 'groupe_id',  # Included new targeting fields
            'title', 'description', 'file',
            'deadline', 'status',
            'is_past_deadline', 'is_editable',
            'created_at', 'updated_at', 'published_at'
        ]
        read_only_fields = ['created_at', 'updated_at', 'published_at']


class AssignmentCreateUpdateSerializer(serializers.ModelSerializer):
    """
    Serializer used for both Creating and Updating.
    Automatically handles the teacher_id from the context.
    """
    class Meta:
        model  = Assignment
        fields = [
            'title', 'description', 'file', 
            'deadline', 'department_id', 
            'speciality_id', 'groupe_id'
        ]

    def validate_deadline(self, value):
        """Ensure the deadline is in the future."""
        if value <= timezone.now():
            raise serializers.ValidationError("La deadline doit être dans le futur.")
        return value

    def validate(self, data):
        """
        Object-level validation.
        If updating, ensure the assignment is still in 'draft' mode.
        """
        if self.instance and not self.instance.is_editable:
            raise serializers.ValidationError(
                "Ce devoir a déjà été publié ou clôturé et ne peut plus être modifié."
            )
        return data

    def create(self, validated_data):
        """
        Set the teacher_id automatically based on the authenticated user.
        """
        request = self.context.get('request')
        if request and hasattr(request, 'user'):
            validated_data['teacher_id'] = request.user.id
        
        return super().create(validated_data)