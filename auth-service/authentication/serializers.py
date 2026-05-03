from rest_framework import serializers
from django.contrib.auth import get_user_model

User = get_user_model()


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model  = User
        fields = ['username', 'email', 'password', 'role']

    def validate_role(self, value):
        allowed = ['student', 'teacher']
        if value not in allowed:
            raise serializers.ValidationError(
                f'Role must be one of: {allowed}'
            )
        return value

    def validate_username(self, value):
        value = (value or '').strip()
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError(
                "Ce nom d'utilisateur existe déjà. Utilisez un autre nom ou connectez-vous si vous avez déjà un compte."
            )
        return value

    def validate_email(self, value):
        value = (value or '').strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                "Cette adresse email est déjà utilisée. Utilisez une autre adresse ou connectez-vous si votre compte est déjà activé."
            )
        return value

    def create(self, validated_data):
        role = validated_data.get('role', 'student')
        user = User.objects.create_user(
            username  = validated_data['username'],
            email     = validated_data['email'],
            password  = validated_data['password'],
            role      = role,
            # Students inactive until identity verified by cv-service
            # Teachers active immediately
            is_active = (role == 'teacher'),
        )
        return user


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model  = User
        fields = ['id', 'username', 'email', 'role', 'is_active']