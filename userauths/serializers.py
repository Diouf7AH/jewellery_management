import re

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from administration.services.session_service import is_administrative_account
from backend.roles import SYSTEM_ROLES, get_role_name
from userauths.utils import ensure_non_administrative_account

from .models import Profile, Role

User = get_user_model()


# ============================================================
# SERIALIZER GÉNÉRAL UTILISATEUR
# ============================================================

class UserSerializer(serializers.ModelSerializer):

    role = serializers.SerializerMethodField()

    class Meta:

        model = User

        fields = [
            "id",
            "email",
            "username",
            "telephone",
            "first_name",
            "last_name",
            "role",
            "is_active",
            "is_email_verified",
            "date_joined",
            "last_login",
        ]

        read_only_fields = fields

    def get_role(self, obj):

        return get_role_name(obj)


class UserRegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        min_length=6,
        trim_whitespace=False,
    )

    password2 = serializers.CharField(
        write_only=True,
        min_length=6,
        trim_whitespace=False,
        label="Confirmer le mot de passe",
    )

    class Meta:
        model = User
        fields = [
            "email",
            "username",
            "telephone",
            "password",
            "password2",
        ]
        extra_kwargs = {
            "username": {
                "required": False,
                "allow_blank": True,
                "allow_null": True,
            },
            "telephone": {
                "required": False,
                "allow_blank": True,
                "allow_null": True,
            },
        }

    def validate_email(self, value):
        value = (value or "").strip().lower()

        if not value:
            raise serializers.ValidationError(
                "L'adresse email est obligatoire."
            )

        if User.objects.filter(
            email__iexact=value,
        ).exists():
            raise serializers.ValidationError(
                "Cet email est déjà utilisé."
            )

        return value

    def validate_username(self, value):
        value = (value or "").strip()

        if not value:
            return None

        if User.objects.filter(
            username__iexact=value,
        ).exists():
            raise serializers.ValidationError(
                "Ce nom d'utilisateur est déjà pris."
            )

        return value

    def validate_telephone(self, value):
        value = (
            value or ""
        ).strip().replace(" ", "")

        if not value:
            return None

        if value.startswith("+"):
            value = value[1:]

        if not value.isdigit():
            raise serializers.ValidationError(
                "Le numéro de téléphone doit contenir uniquement des chiffres."
            )

        if not 9 <= len(value) <= 15:
            raise serializers.ValidationError(
                "Le numéro doit contenir entre 9 et 15 chiffres."
            )

        if User.objects.filter(
            telephone=value,
        ).exists():
            raise serializers.ValidationError(
                "Ce numéro de téléphone est déjà utilisé."
            )

        return value

    def validate(self, attrs):
        password = attrs.get("password")
        password2 = attrs.get("password2")

        if password != password2:
            raise serializers.ValidationError(
                {
                    "password2": (
                        "Les mots de passe ne correspondent pas."
                    )
                }
            )

        try:
            validate_password(password)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                {
                    "password": list(exc.messages)
                }
            )

        return attrs

    def _generate_unique_username(self, email):
        base_username = (
            email.split("@")[0]
            .strip()
            .lower()
        )

        base_username = re.sub(
            r"[^a-zA-Z0-9._-]",
            "",
            base_username,
        )

        if not base_username:
            base_username = "user"

        username = base_username
        counter = 1

        while User.objects.filter(
            username__iexact=username,
        ).exists():
            username = f"{base_username}{counter}"
            counter += 1

        return username

    @transaction.atomic
    def create(self, validated_data):

        validated_data.pop("password2", None)

        password = validated_data.pop("password")

        email = validated_data.pop("email")

        username = validated_data.pop(
            "username",
            None,
        )

        telephone = validated_data.pop(
            "telephone",
            None,
        )

        if not username:

            username = self._generate_unique_username(
                email,
            )

        # ========================================================
        # INSCRIPTION PUBLIQUE SANS PRIVILÈGES
        # ========================================================

        user = User.objects.create_user(
            email=email,
            username=username,
            telephone=telephone,
            password=password,

            # Aucun privilège administratif.
            is_superuser=False,
            is_staff=False,
            user_role=None,

            # Activation après confirmation email.
            is_active=False,
            is_email_verified=False,
        )

        return user

# ============================================================
# CONNEXION UTILISATEUR
# ============================================================

class UserLoginSerializer(serializers.Serializer):

    user = serializers.CharField(
        trim_whitespace=True,
    )

    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
    )

    def validate_user(self, value):

        value = value.strip()

        if not value:

            raise serializers.ValidationError(
                "L'identifiant est requis."
            )

        return value

# ============================================================
# MODIFICATION DU MOT DE PASSE
# ============================================================

class UserChangePasswordSerializer(
    serializers.ModelSerializer
):

    password = serializers.CharField(
        write_only=True,
        required=True,
        min_length=8,
        trim_whitespace=False,
    )

    class Meta:

        model = User

        fields = [
            "password",
        ]

    def validate(self, attrs):

        if self.instance is None:

            raise serializers.ValidationError(
                "Utilisateur introuvable."
            )

        ensure_non_administrative_account(
            self.instance,
        )

        return attrs

    def validate_password(self, value):

        try:

            validate_password(
                value,
                self.instance,
            )

        except DjangoValidationError as exc:

            raise serializers.ValidationError(
                list(exc.messages)
            )

        return value

    @transaction.atomic
    def update(self, instance, validated_data):

        # Recharge le compte sous verrou.

        user = (
            User.objects
            .select_for_update()
            .get(pk=instance.pk)
        )

        # Nouvelle vérification avant modification.

        ensure_non_administrative_account(user)

        if not user.is_active:

            raise PermissionDenied(
                "Ce compte est désactivé."
            )

        password = validated_data["password"]

        if user.check_password(password):

            raise serializers.ValidationError({
                "password": (
                    "Le nouveau mot de passe doit être "
                    "différent de l'ancien."
                )
            })

        try:

            validate_password(
                password,
                user,
            )

        except DjangoValidationError as exc:

            raise serializers.ValidationError({
                "password": list(exc.messages)
            })

        user.set_password(password)

        user.save(
            update_fields=["password"]
        )

        return user
    

# class UserMiniSerializer(serializers.ModelSerializer):
#     full_name = serializers.SerializerMethodField()

#     class Meta:
#         model = User
#         fields = [
#             "id",
#             "full_name",
#         ]
#         read_only_fields = fields

#     def get_full_name(self, obj):
#         return (
#             f"{obj.first_name or ''} "
#             f"{obj.last_name or ''}"
#         ).strip()

class UserMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "first_name",
            "last_name",
        ]

        read_only_fields = fields
        

# ============================================================
# CONSULTATION DÉTAILLÉE UTILISATEUR
# ============================================================

class UserDetailSerializer(serializers.ModelSerializer):

    role = serializers.SerializerMethodField(
        read_only=True,
    )

    class Meta:

        model = User

        fields = [
            "id",
            "email",
            "username",
            "telephone",
            "first_name",
            "last_name",
            "role",
            "is_active",
            "is_email_verified",
            "date_joined",
            "last_login",
        ]

        read_only_fields = fields

    def get_role(self, obj):

        return get_role_name(obj)

# ============================================================
# GESTION DES RÔLES
# ============================================================

class RoleSerializer(serializers.ModelSerializer):

    class Meta:

        model = Role

        fields = [
            "id",
            "role",
        ]

        read_only_fields = [
            "id",
        ]

    def validate_role(self, value):

        value = (value or "").strip().lower()

        if not value:

            raise serializers.ValidationError(
                "Le nom du rôle est obligatoire."
            )

        system_roles = {
            str(role).strip().lower()
            for role in SYSTEM_ROLES
        }

        # ====================================================
        # PROTECTION DES RÔLES SYSTÈME EXISTANTS
        # ====================================================

        if self.instance is not None:

            current_role = (
                self.instance.role or ""
            ).strip().lower()

            if current_role in system_roles:

                raise serializers.ValidationError(
                    "Ce rôle système est protégé."
                )

        # ====================================================
        # INTERDICTION DES NOMS RÉSERVÉS
        # ====================================================

        if value in system_roles:

            raise serializers.ValidationError(
                "Ce nom est réservé à un rôle système."
            )

        # ====================================================
        # CONTRÔLE D'UNICITÉ
        # ====================================================

        queryset = Role.objects.filter(
            role__iexact=value,
        )

        if self.instance is not None:

            queryset = queryset.exclude(
                pk=self.instance.pk,
            )

        if queryset.exists():

            raise serializers.ValidationError(
                "Ce rôle existe déjà."
            )

        return value

# Profile
class ProfileSerializer(serializers.ModelSerializer):
    """
    Serializer de consultation du profil personnel.

    Regroupe :
    - Les informations User
    - Les informations Profile

    Les informations commerciales de la bijouterie
    ne sont pas incluses.
    """

    user = serializers.SerializerMethodField()

    image_url = serializers.SerializerMethodField()

    class Meta:
        model = Profile

        fields = [
            "id",
            "user",
            "image_url",
            "bio",
            "country",
            "state",
            "city",
            "address",
        ]

        read_only_fields = fields

    def get_user(self, obj):
        user = obj.user

        return {
            "id": user.pk,
            "email": user.email,
            "username": user.username,
            "telephone": user.telephone,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "full_name": user.full_name,
            "display_name": user.display_name,
            "role": get_role_name(user),
            "is_email_verified": user.is_email_verified,
        }

    def get_image_url(self, obj):
        image = obj.image

        if not image:
            return None

        try:
            image_url = image.url
        except (ValueError, AttributeError):
            return None

        request = self.context.get("request")

        if request:
            return request.build_absolute_uri(image_url)

        return image_url

class ProfileUpdateSerializer(serializers.ModelSerializer):
    first_name = serializers.CharField(
        source="user.first_name",
        required=False,
        allow_blank=True,
    )

    last_name = serializers.CharField(
        source="user.last_name",
        required=False,
        allow_blank=True,
    )

    username = serializers.CharField(
        source="user.username",
        required=False,
        allow_blank=True,
        allow_null=True,
    )

    telephone = serializers.CharField(
        source="user.telephone",
        required=False,
        allow_blank=True,
        allow_null=True,
    )

    class Meta:
        model = Profile
        fields = [
            "image",
            "bio",
            "country",
            "state",
            "city",
            "address",
            "first_name",
            "last_name",
            "username",
            "telephone",
        ]

    def validate_username(self, value):
        value = (value or "").strip()

        if not value:
            return None

        user = (
            self.instance.user
            if self.instance
            else None
        )

        queryset = User.objects.filter(
            username__iexact=value,
        )

        if user:
            queryset = queryset.exclude(
                pk=user.pk,
            )

        if queryset.exists():
            raise serializers.ValidationError(
                "Ce nom d'utilisateur est déjà pris."
            )

        return value

    def validate_telephone(self, value):
        value = (
            value or ""
        ).strip().replace(" ", "")

        if not value:
            return None

        if value.startswith("+"):
            value = value[1:]

        if not value.isdigit():
            raise serializers.ValidationError(
                "Le numéro doit contenir uniquement des chiffres."
            )

        if not 9 <= len(value) <= 15:
            raise serializers.ValidationError(
                "Le numéro doit contenir entre 9 et 15 chiffres."
            )

        user = (
            self.instance.user
            if self.instance
            else None
        )

        queryset = User.objects.filter(
            telephone=value,
        )

        if user:
            queryset = queryset.exclude(
                pk=user.pk,
            )

        if queryset.exists():
            raise serializers.ValidationError(
                "Ce numéro de téléphone est déjà utilisé."
            )

        return value
    
    def validate(self, attrs):

        if self.instance is None:

            raise serializers.ValidationError(
                "Profil utilisateur introuvable."
            )

        ensure_non_administrative_account(
            self.instance.user,
        )

        return attrs

    @transaction.atomic
    def update(self, instance, validated_data):

        # ========================================================
        # 1. VERROUILLAGE DE L'UTILISATEUR
        # ========================================================

        user = (
            User.objects
            .select_for_update()
            .get(pk=instance.user_id)
        )

        ensure_non_administrative_account(user)

        if not user.is_active:

            raise PermissionDenied(
                "Ce compte est désactivé."
            )

        # ========================================================
        # 2. VERROUILLAGE DU PROFIL
        # ========================================================

        profile = (
            Profile.objects
            .select_for_update()
            .get(
                pk=instance.pk,
                user_id=user.pk,
            )
        )

        user_data = validated_data.pop(
            "user",
            {},
        )

        # ========================================================
        # 3. MODIFICATION DES INFORMATIONS PERSONNELLES
        # ========================================================

        profile_fields = []

        for attr, value in validated_data.items():

            setattr(profile, attr, value)

            profile_fields.append(attr)

        if profile_fields:

            profile.save(
                update_fields=(
                    profile_fields + ["updated_at"]
                )
            )

        # ========================================================
        # 4. MODIFICATION DES INFORMATIONS UTILISATEUR
        # ========================================================

        user_fields = []

        for field in [
            "first_name",
            "last_name",
            "username",
            "telephone",
        ]:

            if field in user_data:

                setattr(
                    user,
                    field,
                    user_data[field],
                )

                user_fields.append(field)

        if user_fields:

            user.save(
                update_fields=user_fields,
            )

        # ========================================================
        # 5. RECHARGEMENT DU PROFIL
        # ========================================================

        profile.refresh_from_db()

        return profile
    


class UserDetailUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User

        fields = [
            "username",
            "telephone",
            "first_name",
            "last_name",
            "is_active",
        ]

        extra_kwargs = {
            "username": {
                "required": False,
                "allow_blank": True,
                "allow_null": True,
            },
            "telephone": {
                "required": False,
                "allow_blank": True,
                "allow_null": True,
            },
            "first_name": {"required": False},
            "last_name": {"required": False},
            "is_active": {"required": False},
        }

    def validate_username(self, value):
        value = (value or "").strip()

        if not value:
            return None

        queryset = User.objects.filter(
            username__iexact=value,
        )

        if self.instance:
            queryset = queryset.exclude(
                pk=self.instance.pk,
            )

        if queryset.exists():
            raise serializers.ValidationError(
                "Ce nom d'utilisateur est déjà utilisé."
            )

        return value

    def validate_telephone(self, value):
        value = (value or "").strip().replace(" ", "")

        if not value:
            return None

        if value.startswith("+"):
            value = value[1:]

        if not value.isdigit():
            raise serializers.ValidationError(
                "Le téléphone doit contenir uniquement des chiffres."
            )

        if not 9 <= len(value) <= 15:
            raise serializers.ValidationError(
                "Le téléphone doit contenir entre 9 et 15 chiffres."
            )

        queryset = User.objects.filter(
            telephone=value,
        )

        if self.instance:
            queryset = queryset.exclude(
                pk=self.instance.pk,
            )

        if queryset.exists():
            raise serializers.ValidationError(
                "Ce numéro de téléphone est déjà utilisé."
            )

        return value
    
    
    # ============================================================
    # VALIDATION GÉNÉRALE
    # ============================================================

    def validate(self, attrs):

        if self.instance is None:

            raise serializers.ValidationError(
                "Utilisateur introuvable."
            )

        ensure_non_administrative_account(
            self.instance,
        )

        return attrs


    # ============================================================
    # MODIFICATION SÉCURISÉE
    # ============================================================

    @transaction.atomic
    def update(self, instance, validated_data):

        user = (
            User.objects
            .select_for_update()
            .get(pk=instance.pk)
        )

        # Interdit toute modification administrative
        # depuis ce serializer.

        ensure_non_administrative_account(user)

        allowed_fields = {
            "username",
            "telephone",
            "first_name",
            "last_name",
            "is_active",
        }

        updated_fields = []

        for field, value in validated_data.items():

            if field not in allowed_fields:

                raise serializers.ValidationError({
                    field: "Ce champ n'est pas modifiable."
                })

            setattr(user, field, value)

            updated_fields.append(field)

        if updated_fields:

            user.save(
                update_fields=updated_fields,
            )

        return user
# end profile