# administration/serializers.py

from __future__ import annotations

from collections.abc import Mapping

from rest_framework import serializers

from administration.models import (AdminAuditLog, Administrator,
                                   AdminSecurityState)
from administration.services.admin_service import (
    change_administrator_password, create_administrator,
    deactivate_administrator, reactivate_administrator, update_administrator)

# ============================================================
# 1. SERIALIZERS DE BASE
# ============================================================

class StrictSerializer(serializers.Serializer):
    """
    Refuse les champs inconnus ou non modifiables
    transmis par le frontend.
    """

    def to_internal_value(self, data):

        if isinstance(data, Mapping):

            allowed_fields = {
                name
                for name, field in self.fields.items()
                if not field.read_only
            }

            unknown_fields = (
                set(data.keys()) - allowed_fields
            )

            if unknown_fields:

                raise serializers.ValidationError({
                    field: "Ce champ n'est pas autorisé."
                    for field in sorted(unknown_fields)
                })

        return super().to_internal_value(data)


class StrictBooleanField(serializers.BooleanField):
    """
    Accepte uniquement les véritables valeurs
    booléennes JSON : true ou false.
    """

    def to_internal_value(self, data):

        if type(data) is not bool:

            raise serializers.ValidationError(
                "Une valeur booléenne "
                "true ou false est obligatoire."
            )

        return data


# ============================================================
# 2. CONSULTATION DES ADMINISTRATEURS
# ============================================================

class AdministratorSerializer(
    serializers.ModelSerializer
):

    user_id = serializers.IntegerField(
        read_only=True,
    )

    email = serializers.EmailField(
        source="user.email",
        read_only=True,
    )

    username = serializers.CharField(
        source="user.username",
        read_only=True,
        allow_null=True,
    )

    telephone = serializers.CharField(
        source="user.telephone",
        read_only=True,
        allow_null=True,
    )

    first_name = serializers.CharField(
        source="user.first_name",
        read_only=True,
    )

    last_name = serializers.CharField(
        source="user.last_name",
        read_only=True,
    )

    full_name = serializers.SerializerMethodField()

    # ========================================================
    # ÉTAT DU COMPTE UTILISATEUR
    # ========================================================

    is_active = serializers.BooleanField(
        source="user.is_active",
        read_only=True,
    )

    is_staff = serializers.BooleanField(
        source="user.is_staff",
        read_only=True,
    )

    is_superuser = serializers.BooleanField(
        source="user.is_superuser",
        read_only=True,
    )

    is_email_verified = serializers.BooleanField(
        source="user.is_email_verified",
        read_only=True,
    )

    # ========================================================
    # TYPE D'ADMINISTRATEUR
    # ========================================================

    type_administrateur = (
        serializers.SerializerMethodField()
    )

    statut = serializers.SerializerMethodField()

    # ========================================================
    # AUTORISATIONS ADMINISTRATIVES
    # ========================================================

    peut_gerer_bijouteries = (
        serializers.SerializerMethodField()
    )

    peut_gerer_staff = (
        serializers.SerializerMethodField()
    )

    peut_voir_finances = (
        serializers.SerializerMethodField()
    )
    
    peut_gerer_ecommerce = (
        serializers.SerializerMethodField()
    )
    
    peut_gerer_referentiel = (
        serializers.SerializerMethodField()
    )

    # ========================================================
    # INFORMATIONS DE DÉSACTIVATION
    # ========================================================

    desactive_par_email = serializers.EmailField(
        source="desactive_par.email",
        read_only=True,
        allow_null=True,
        default=None,
    )

    class Meta:

        model = Administrator

        fields = [
            "id",
            "user_id",
            "email",
            "username",
            "telephone",
            "first_name",
            "last_name",
            "full_name",

            # Type d'administrateur
            "is_principal",
            "type_administrateur",

            # État du compte
            "is_active",
            "is_staff",
            "is_superuser",
            "is_email_verified",
            "verifie",
            "statut",

            # Autorisations
            "peut_gerer_bijouteries",
            "peut_gerer_staff",
            "peut_voir_finances",
            "peut_gerer_ecommerce",
            "peut_gerer_referentiel",

            # Désactivation
            "raison_desactivation",
            "date_desactivation",
            "desactive_par_email",

            # Historique
            "last_recovery_at",
            "created_at",
            "updated_at",
        ]

        read_only_fields = fields

    # ========================================================
    # NOM COMPLET
    # ========================================================

    def get_full_name(self, obj):

        full_name = (
            f"{obj.user.first_name} "
            f"{obj.user.last_name}"
        ).strip()

        return (
            full_name
            or obj.user.username
            or obj.user.email
        )

    # ========================================================
    # TYPE D'ADMINISTRATEUR
    # ========================================================

    def get_type_administrateur(self, obj):

        if obj.is_principal:
            return "principal"

        return "secondaire"

    # ========================================================
    # STATUT ADMINISTRATIF
    # ========================================================

    def get_statut(self, obj):

        if not obj.user.is_active:
            return "compte_bloque"

        if not obj.verifie:
            return "desactive"

        return "actif"

    # ========================================================
    # AUTORISATIONS ATTRIBUÉES
    # ========================================================

    def get_peut_gerer_bijouteries(self, obj):

        return bool(
            obj.is_principal
            or obj.peut_gerer_bijouteries
        )

    def get_peut_gerer_staff(self, obj):

        return bool(
            obj.is_principal
            or obj.peut_gerer_staff
        )

    def get_peut_voir_finances(self, obj):

        return bool(
            obj.is_principal
            or obj.peut_voir_finances
        )
        
    def get_peut_gerer_ecommerce(self, obj):

        return bool(
            obj.is_principal
            or obj.peut_gerer_ecommerce
        )

    def get_peut_gerer_referentiel(self, obj):

        return bool(
            obj.is_principal
            or obj.peut_gerer_referentiel
        )

# ============================================================
# 3. CRÉATION D'UN ADMINISTRATEUR SECONDAIRE
# ============================================================

class AdministratorCreateSerializer(
    StrictSerializer
):

    # ========================================================
    # INFORMATIONS PERSONNELLES
    # ========================================================

    email = serializers.EmailField(
        required=True,
        max_length=254,
    )

    username = serializers.CharField(
        required=True,
        max_length=150,
    )

    telephone = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        max_length=20,
        default=None,
    )

    first_name = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=150,
        default="",
    )

    last_name = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=150,
        default="",
    )

    # ========================================================
    # MOT DE PASSE
    # ========================================================

    password = serializers.CharField(
        required=True,
        write_only=True,
        trim_whitespace=False,
        max_length=128,
        style={
            "input_type": "password",
        },
    )

    confirm_password = serializers.CharField(
        required=True,
        write_only=True,
        trim_whitespace=False,
        max_length=128,
        style={
            "input_type": "password",
        },
    )

    # ========================================================
    # AUTORISATIONS ADMINISTRATIVES
    # ========================================================

    peut_gerer_bijouteries = StrictBooleanField(
        required=False,
        default=False,
    )

    peut_gerer_staff = StrictBooleanField(
        required=False,
        default=False,
    )

    
    peut_gerer_referentiel = StrictBooleanField(
        required=False,
        default=False,
        help_text=(
            "Autorise la gestion du référentiel "
            "des produits."
        ),
    )
    
    peut_gerer_ecommerce = StrictBooleanField(
        required=False,
        default=False,
        help_text=(
            "Autorise la gestion du contenu global "
            "du site e-commerce."
        ),
        
    
    
    )

    # ========================================================
    # VALIDATION DES IDENTIFIANTS
    # ========================================================

    def validate_email(self, value):

        return value.strip().lower()

    def validate_username(self, value):

        return value.strip()

    # ========================================================
    # CONFIRMATION DU MOT DE PASSE
    # ========================================================

    def validate(self, attrs):

        if (
            attrs["password"]
            != attrs["confirm_password"]
        ):

            raise serializers.ValidationError({
                "confirm_password": (
                    "Les mots de passe "
                    "ne correspondent pas."
                )
            })

        return attrs

    # ========================================================
    # CRÉATION
    # ========================================================

    def create(self, validated_data):

        request = self.context["request"]

        validated_data.pop(
            "confirm_password",
            None,
        )

        return create_administrator(
            actor=request.user,
            request=request,
            **validated_data,
        )


# ============================================================
# 4. MODIFICATION D'UN ADMINISTRATEUR SECONDAIRE
# ============================================================

class AdministratorUpdateSerializer(
    StrictSerializer
):

    # ========================================================
    # INFORMATIONS PERSONNELLES
    # ========================================================

    email = serializers.EmailField(
        required=False,
        max_length=254,
    )

    username = serializers.CharField(
        required=False,
        max_length=150,
    )

    telephone = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        max_length=20,
    )

    first_name = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=150,
    )

    last_name = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=150,
    )

    # ========================================================
    # AUTORISATIONS ADMINISTRATIVES
    # ========================================================

    peut_gerer_bijouteries = StrictBooleanField(
        required=False,
    )

    peut_gerer_staff = StrictBooleanField(
        required=False,
    )

    peut_voir_finances = StrictBooleanField(
        required=False,
    )
    
    peut_gerer_referentiel = StrictBooleanField(
        required=False,
        help_text=(
            "Accorde ou retire l'autorisation "
            "de gérer le référentiel des produits."
        ),
    )
    
    peut_gerer_ecommerce = StrictBooleanField(
        required=False,
        help_text=(
            "Accorde ou retire l'autorisation "
            "de gérer le contenu global "
            "du site e-commerce."
        ),
    )

    # ========================================================
    # VALIDATION
    # ========================================================

    def validate_email(self, value):

        return value.strip().lower()

    def validate_username(self, value):

        return value.strip()

    def validate(self, attrs):

        if not attrs:

            raise serializers.ValidationError(
                "Aucune information à modifier."
            )

        return attrs

    # ========================================================
    # MODIFICATION
    # ========================================================

    def update(self, instance, validated_data):

        request = self.context["request"]

        return update_administrator(
            administrator_id=instance.pk,
            actor=request.user,
            data=validated_data,
            request=request,
        )


# ============================================================
# 5. DÉSACTIVATION D'UN ADMINISTRATEUR
# ============================================================

class AdministratorDeactivateSerializer(
    StrictSerializer
):

    reason = serializers.CharField(
        required=True,
        allow_blank=False,
        max_length=500,
        trim_whitespace=True,
    )

    def update(self, instance, validated_data):

        request = self.context["request"]

        return deactivate_administrator(
            administrator_id=instance.pk,
            actor=request.user,
            reason=validated_data["reason"],
            request=request,
        )


# ============================================================
# 6. RÉACTIVATION D'UN ADMINISTRATEUR
# ============================================================

class AdministratorReactivateSerializer(
    StrictSerializer
):

    def update(self, instance, validated_data):

        request = self.context["request"]

        return reactivate_administrator(
            administrator_id=instance.pk,
            actor=request.user,
            request=request,
        )


# ============================================================
# 7. RÉINITIALISATION DU MOT DE PASSE
# ============================================================

class AdministratorPasswordSerializer(
    StrictSerializer
):

    new_password = serializers.CharField(
        required=True,
        write_only=True,
        trim_whitespace=False,
        max_length=128,
        style={
            "input_type": "password",
        },
    )

    confirm_password = serializers.CharField(
        required=True,
        write_only=True,
        trim_whitespace=False,
        max_length=128,
        style={
            "input_type": "password",
        },
    )

    # ========================================================
    # VALIDATION
    # ========================================================

    def validate(self, attrs):

        if (
            attrs["new_password"]
            != attrs["confirm_password"]
        ):

            raise serializers.ValidationError({
                "confirm_password": (
                    "Les mots de passe "
                    "ne correspondent pas."
                )
            })

        return attrs

    # ========================================================
    # MODIFICATION DU MOT DE PASSE
    # ========================================================

    def update(self, instance, validated_data):

        request = self.context["request"]

        return change_administrator_password(
            administrator_id=instance.pk,
            actor=request.user,
            new_password=validated_data[
                "new_password"
            ],
            request=request,
        )


# ============================================================
# 8. CONSULTATION DE L'ÉTAT DE SÉCURITÉ
# ============================================================

class AdminSecurityStateSerializer(
    serializers.ModelSerializer
):

    statut = serializers.SerializerMethodField()

    activated_by_email = serializers.EmailField(
        source="activated_by.email",
        read_only=True,
        allow_null=True,
        default=None,
    )

    deactivated_by_email = serializers.EmailField(
        source="deactivated_by.email",
        read_only=True,
        allow_null=True,
        default=None,
    )

    class Meta:

        model = AdminSecurityState

        fields = [
            "emergency_mode",
            "statut",
            "reason",
            "activated_at",
            "activated_by_email",
            "deactivated_at",
            "deactivated_by_email",
            "updated_at",
        ]

        read_only_fields = fields

    def get_statut(self, obj):

        if obj.emergency_mode:
            return "urgence"

        return "normal"


# ============================================================
# 9. CONSULTATION DU JOURNAL DE SÉCURITÉ
# ============================================================

class AdminAuditLogSerializer(
    serializers.ModelSerializer
):

    # ========================================================
    # AUTEUR DE L'OPÉRATION
    # ========================================================

    actor_email = serializers.EmailField(
        source="actor.email",
        read_only=True,
        allow_null=True,
        default=None,
    )

    actor_username = serializers.CharField(
        source="actor.username",
        read_only=True,
        allow_null=True,
        default=None,
    )

    # ========================================================
    # ADMINISTRATEUR CONCERNÉ
    # ========================================================

    target_id = serializers.IntegerField(
        read_only=True,
        allow_null=True,
    )

    target_email = serializers.EmailField(
        source="target.user.email",
        read_only=True,
        allow_null=True,
        default=None,
    )

    target_is_principal = serializers.BooleanField(
        source="target.is_principal",
        read_only=True,
        allow_null=True,
        default=None,
    )

    # ========================================================
    # LIBELLÉS DES ÉVÉNEMENTS
    # ========================================================

    action_label = serializers.CharField(
        source="get_action_display",
        read_only=True,
    )

    source_label = serializers.CharField(
        source="get_source_display",
        read_only=True,
    )

    severity_label = serializers.CharField(
        source="get_severity_display",
        read_only=True,
    )

    class Meta:

        model = AdminAuditLog

        fields = [
            "id",

            # Auteur
            "actor_email",
            "actor_username",

            # Administrateur concerné
            "target_id",
            "target_email",
            "target_is_principal",

            # Événement
            "action",
            "action_label",
            "source",
            "source_label",
            "severity",
            "severity_label",

            # Informations techniques
            "ip_address",
            "user_agent",
            "message",
            "details",

            # Date
            "created_at",
        ]

        read_only_fields = fields
        

