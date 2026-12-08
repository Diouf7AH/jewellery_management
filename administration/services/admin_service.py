# administration/services/admin_service.py

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import (NotFound, PermissionDenied,
                                       ValidationError)

from administration.models import AdminAuditLog, Administrator
from administration.services.audit_service import log_security_event
from administration.services.security_service import \
    ensure_normal_security_mode
from administration.services.session_service import (
    revoke_administrator_sessions, validate_admin_session)
from backend.roles import (ROLE_ADMIN, get_declared_role_name,
                           get_verified_administrator_profile,
                           get_verified_staff_roles)
from userauths.models import Role

User = get_user_model()


# ============================================================
# 1. CONFIGURATION
# ============================================================

ADMIN_PERMISSION_FIELDS = frozenset({
    "peut_gerer_bijouteries",
    "peut_gerer_staff",
    "peut_voir_finances",
    "peut_gerer_ecommerce",
    "peut_gerer_referentiel",
})

ALLOWED_USER_UPDATE_FIELDS = frozenset({
    "email",
    "username",
    "telephone",
    "first_name",
    "last_name",
})

ALLOWED_UPDATE_FIELDS = (
    ALLOWED_USER_UPDATE_FIELDS
    | ADMIN_PERMISSION_FIELDS
)

MAX_REASON_LENGTH = 500


# ============================================================
# 2. VÉRIFICATION DE L'ADMINISTRATEUR PRINCIPAL
# ============================================================

def ensure_principal_administrator(
    *,
    actor,
    for_update: bool = False,
    request=None,
) -> Administrator:
    """
    Vérifie que l'utilisateur responsable de l'opération
    est l'administrateur principal actif.

    Pour les opérations de modification, la session JWT
    doit également être contrôlée.
    """

    if (
        not actor
        or not getattr(actor, "is_authenticated", False)
        or not getattr(actor, "pk", None)
    ):
        raise PermissionDenied(
            "Authentification obligatoire."
        )

    if (
        for_update
        and not transaction.get_connection().in_atomic_block
    ):
        raise RuntimeError(
            "Cette vérification nécessite "
            "une transaction atomique."
        )

    queryset = Administrator.objects.filter(
        user_id=actor.pk,
        is_principal=True,
        principal_key=1,
        verifie=True,
    )

    if for_update:
        queryset = queryset.select_for_update()

    administrator = queryset.first()

    if administrator is None:
        raise PermissionDenied(
            "Cette opération est réservée "
            "à l'administrateur principal."
        )

    # ========================================================
    # VÉRIFICATION DU COMPTE UTILISATEUR
    # ========================================================

    user_queryset = User.objects.all()

    if for_update:
        user_queryset = user_queryset.select_for_update()

    current_user = user_queryset.get(
        pk=administrator.user_id,
    )

    profile = get_verified_administrator_profile(
        current_user
    )

    if (
        profile is None
        or not profile.is_principal
        or profile.pk != administrator.pk
    ):
        raise PermissionDenied(
            "Compte administrateur principal inaccessible."
        )

    # ========================================================
    # VÉRIFICATION DE LA SESSION JWT
    # ========================================================

    if for_update or request is not None:

        if request is None:
            raise PermissionDenied(
                "Une session administrative "
                "authentifiée est obligatoire."
            )

        request_user = getattr(
            request,
            "user",
            None,
        )

        if (
            not request_user
            or getattr(request_user, "pk", None)
            != current_user.pk
        ):
            raise PermissionDenied(
                "Utilisateur de session invalide."
            )

        token = getattr(
            request,
            "auth",
            None,
        )

        if (
            token is None
            or not callable(getattr(token, "get", None))
        ):
            raise PermissionDenied(
                "Session JWT administrative obligatoire."
            )

        validate_admin_session(
            user=current_user,
            token=token,
        )

    return administrator


# ============================================================
# 3. RÉCUPÉRATION D'UN ADMINISTRATEUR SECONDAIRE
# ============================================================

def _get_secondary_administrator(
    *,
    administrator_id: int,
    for_update: bool = False,
) -> Administrator:
    """
    Retourne un administrateur secondaire.

    Le principal ne peut jamais être modifié
    par les services administratifs ordinaires.
    """

    queryset = Administrator.objects.all()

    if for_update:

        if not transaction.get_connection().in_atomic_block:
            raise RuntimeError(
                "Une transaction atomique est obligatoire."
            )

        queryset = queryset.select_for_update()

    try:
        administrator = queryset.get(
            pk=administrator_id,
        )

    except Administrator.DoesNotExist:
        raise NotFound(
            "Administrateur introuvable."
        )

    if (
        administrator.is_principal
        or administrator.principal_key is not None
    ):
        raise PermissionDenied(
            "Cette opération est interdite "
            "sur l'administrateur principal."
        )

    user_queryset = User.objects.all()

    if for_update:
        user_queryset = user_queryset.select_for_update()

    user = user_queryset.get(
        pk=administrator.user_id,
    )

    if user.is_superuser:
        raise PermissionDenied(
            "Configuration administrative incohérente. "
            "Une intervention depuis le VPS est nécessaire."
        )

    return administrator


# ============================================================
# 4. VALIDATION DU MOT DE PASSE
# ============================================================

def _validate_password(
    *,
    password: str,
    user,
) -> None:
    """
    Applique les validateurs de mot de passe Django.
    """

    if not isinstance(password, str) or not password:
        raise ValidationError({
            "password": "Le mot de passe est obligatoire."
        })

    try:
        validate_password(
            password=password,
            user=user,
        )

    except DjangoValidationError as exc:
        raise ValidationError({
            "password": exc.messages,
        }) from exc


# ============================================================
# 5. VALIDATION DU MOTIF
# ============================================================

def _validate_reason(reason: str) -> str:

    if not isinstance(reason, str):
        raise ValidationError({
            "reason": "Motif invalide."
        })

    reason = reason.strip()

    if not reason:
        raise ValidationError({
            "reason": "Le motif est obligatoire."
        })

    if len(reason) > MAX_REASON_LENGTH:
        raise ValidationError({
            "reason": (
                "Le motif ne doit pas dépasser "
                f"{MAX_REASON_LENGTH} caractères."
            )
        })

    return reason


# ============================================================
# 6. VALIDATION DU COMPTE UTILISATEUR
# ============================================================

def _validate_user(user) -> None:
    """
    Applique les contraintes du modèle User.
    """

    try:
        user.full_clean()

    except DjangoValidationError as exc:

        if hasattr(exc, "message_dict"):
            raise ValidationError(
                exc.message_dict
            ) from exc

        raise ValidationError({
            "user": exc.messages,
        }) from exc


# ============================================================
# 7. NORMALISATION DES CHAMPS UTILISATEUR
# ============================================================

def _normalize_user_field(
    *,
    field: str,
    value,
):

    if field == "telephone" and value is None:
        return None

    if not isinstance(value, str):
        raise ValidationError({
            field: "Valeur invalide."
        })

    value = value.strip()

    if field == "email":
        value = value.lower()

    if field == "telephone":

        value = value.replace(" ", "")
        value = value.replace("+", "")

        return value or None

    if field in {"email", "username"} and not value:
        raise ValidationError({
            field: "Ce champ est obligatoire."
        })

    return value


# ============================================================
# 8. VALIDATION DES AUTORISATIONS
# ============================================================

def _validate_admin_permissions(
    permissions: dict,
) -> dict:
    """
    Accepte uniquement les quatre autorisations
    administratives prévues dans Administrator.
    """

    if not isinstance(permissions, dict):
        raise ValidationError({
            "permissions": "Autorisations invalides."
        })

    forbidden_fields = (
        set(permissions.keys())
        - ADMIN_PERMISSION_FIELDS
    )

    if forbidden_fields:
        raise ValidationError({
            "permissions": (
                "Autorisations non reconnues : "
                + ", ".join(sorted(forbidden_fields))
            )
        })

    for field, value in permissions.items():

        if type(value) is not bool:
            raise ValidationError({
                field: (
                    "Une valeur booléenne "
                    "true ou false est obligatoire."
                )
            })

    return permissions


# ============================================================
# 9. VÉRIFICATION DES DOUBLONS
# ============================================================

def _ensure_unique_identifiers(
    *,
    email: str,
    username: str,
    telephone=None,
    exclude_user_id=None,
) -> None:

    queryset = User.objects.all()

    if exclude_user_id is not None:
        queryset = queryset.exclude(
            pk=exclude_user_id,
        )

    if queryset.filter(
        email__iexact=email,
    ).exists():
        raise ValidationError({
            "email": "Cette adresse email est déjà utilisée."
        })

    if queryset.filter(
        username__iexact=username,
    ).exists():
        raise ValidationError({
            "username": "Ce nom utilisateur est déjà utilisé."
        })

    if telephone and queryset.filter(
        telephone=telephone,
    ).exists():
        raise ValidationError({
            "telephone": (
                "Ce numéro de téléphone est déjà utilisé."
            )
        })


# ============================================================
# 10. LISTE DES ADMINISTRATEURS
# ============================================================

def list_administrators(
    *,
    actor,
    request=None,
):
    """
    Retourne tous les administrateurs.

    La consultation reste autorisée au principal
    pendant la protection d'urgence.
    """

    ensure_principal_administrator(
        actor=actor,
        request=request,
    )

    return (
        Administrator.objects
        .select_related(
            "user",
            "desactive_par",
        )
        .order_by(
            "-is_principal",
            "-created_at",
            "-pk",
        )
    )


# ============================================================
# 11. CRÉATION D'UN ADMINISTRATEUR SECONDAIRE
# ============================================================

@transaction.atomic
def create_administrator(
    *,
    actor,
    email: str,
    username: str,
    password: str,
    telephone: str | None = None,
    first_name: str = "",
    last_name: str = "",
    peut_gerer_bijouteries: bool = False,
    peut_gerer_staff: bool = False,
    peut_voir_finances: bool = False,
    peut_gerer_ecommerce: bool = False,
    peut_gerer_referentiel: bool = False,
    request=None,
) -> Administrator:
    """
    Crée un administrateur secondaire.

    Configuration :
    - user_role = admin ;
    - is_active = True ;
    - is_staff = True ;
    - is_superuser = False ;
    - is_principal = False ;
    - verifie = True.
    """

    # ========================================================
    # SÉCURITÉ
    # ========================================================

    ensure_normal_security_mode(
        for_update=True,
    )

    ensure_principal_administrator(
        actor=actor,
        for_update=True,
        request=request,
    )

    # ========================================================
    # NORMALISATION
    # ========================================================

    email = _normalize_user_field(
        field="email",
        value=email,
    )

    username = _normalize_user_field(
        field="username",
        value=username,
    )

    telephone = _normalize_user_field(
        field="telephone",
        value=telephone,
    )

    first_name = _normalize_user_field(
        field="first_name",
        value=first_name,
    )

    last_name = _normalize_user_field(
        field="last_name",
        value=last_name,
    )

    # ========================================================
    # AUTORISATIONS ADMINISTRATIVES
    # ========================================================

    permissions = _validate_admin_permissions({
        "peut_gerer_bijouteries": (
            peut_gerer_bijouteries
        ),
        "peut_gerer_staff": (
            peut_gerer_staff
        ),
        "peut_voir_finances": (
            peut_voir_finances
        ),
        "peut_gerer_ecommerce": (
            peut_gerer_ecommerce
        ),
        "peut_gerer_referentiel": (
            peut_gerer_referentiel
        ),
    })

    # ========================================================
    # VÉRIFICATION DES DOUBLONS
    # ========================================================

    _ensure_unique_identifiers(
        email=email,
        username=username,
        telephone=telephone,
    )

    # ========================================================
    # RÉCUPÉRATION DU RÔLE ADMIN
    # ========================================================

    try:
        admin_role = Role.objects.get(
            role=ROLE_ADMIN,
        )

    except Role.DoesNotExist as exc:
        raise ValidationError(
            "Le rôle admin n'est pas initialisé."
        ) from exc

    # ========================================================
    # CRÉATION DU COMPTE UTILISATEUR
    # ========================================================

    user = User(
        email=email,
        username=username,
        telephone=telephone,
        first_name=first_name,
        last_name=last_name,
        user_role=admin_role,
        is_active=True,
        is_staff=True,
        is_superuser=False,
        is_email_verified=False,
    )

    _validate_password(
        password=password,
        user=user,
    )

    user.set_password(password)

    _validate_user(user)

    # ========================================================
    # ENREGISTREMENT DU COMPTE ET DU PROFIL
    # ========================================================

    try:
        with transaction.atomic():

            user.save()

            administrator = Administrator.objects.create(
                user=user,
                is_principal=False,
                verifie=True,
                **permissions,
            )

    except IntegrityError as exc:
        raise ValidationError(
            "Impossible de créer cet administrateur. "
            "Vérifiez l'unicité des identifiants."
        ) from exc

    # ========================================================
    # JOURNAL DE SÉCURITÉ
    # ========================================================

    log_security_event(
        action=AdminAuditLog.Action.ADMIN_CREATED,
        source=AdminAuditLog.Source.API,
        actor=actor,
        target=administrator,
        request=request,
        details={
            "administrator_id": administrator.pk,
            "user_id": user.pk,
            **permissions,
        },
    )

    return administrator


# ============================================================
# 12. MODIFICATION D'UN ADMINISTRATEUR SECONDAIRE
# ============================================================

@transaction.atomic
def update_administrator(
    *,
    administrator_id: int,
    actor,
    data: dict,
    request=None,
) -> Administrator:
    """
    Modifie les informations personnelles et les
    autorisations d'un administrateur secondaire.

    Les privilèges fondamentaux restent protégés.
    """

    # ========================================================
    # SÉCURITÉ
    # ========================================================

    ensure_normal_security_mode(
        for_update=True,
    )

    ensure_principal_administrator(
        actor=actor,
        for_update=True,
        request=request,
    )

    administrator = _get_secondary_administrator(
        administrator_id=administrator_id,
        for_update=True,
    )

    user = User.objects.select_for_update().get(
        pk=administrator.user_id,
    )

    # ========================================================
    # VALIDATION DES CHAMPS
    # ========================================================

    if not isinstance(data, dict):
        raise ValidationError(
            "Données de modification invalides."
        )

    forbidden_fields = (
        set(data.keys()) - ALLOWED_UPDATE_FIELDS
    )

    if forbidden_fields:
        raise ValidationError({
            "fields": (
                "Champs non autorisés : "
                + ", ".join(sorted(forbidden_fields))
            )
        })

    changed_user_fields = []

    changed_permission_fields = []

    previous_permissions = {}

    new_permissions = {}

    # ========================================================
    # MODIFICATION DES INFORMATIONS PERSONNELLES
    # ========================================================

    for field, value in data.items():

        if field not in ALLOWED_USER_UPDATE_FIELDS:
            continue

        value = _normalize_user_field(
            field=field,
            value=value,
        )

        if getattr(user, field) != value:

            setattr(user, field, value)

            changed_user_fields.append(field)

    # ========================================================
    # MODIFICATION DES AUTORISATIONS
    # ========================================================

    permission_data = {
        field: value
        for field, value in data.items()
        if field in ADMIN_PERMISSION_FIELDS
    }

    _validate_admin_permissions(
        permission_data
    )

    for field, value in permission_data.items():

        previous_value = getattr(
            administrator,
            field,
        )

        if previous_value != value:

            previous_permissions[field] = (
                previous_value
            )

            new_permissions[field] = value

            setattr(
                administrator,
                field,
                value,
            )

            changed_permission_fields.append(field)

    # ========================================================
    # ABSENCE DE MODIFICATION
    # ========================================================

    if (
        not changed_user_fields
        and not changed_permission_fields
    ):
        return administrator

    # ========================================================
    # IDENTIFICATION DES MODIFICATIONS SENSIBLES
    # ========================================================

    email_changed = (
        "email" in changed_user_fields
    )

    identity_changed = bool(
        {"email", "username", "telephone"}
        .intersection(changed_user_fields)
    )

    permissions_changed = bool(
        changed_permission_fields
    )

    # ========================================================
    # VALIDATION DU COMPTE UTILISATEUR
    # ========================================================

    if changed_user_fields:

        _ensure_unique_identifiers(
            email=user.email,
            username=user.username,
            telephone=user.telephone,
            exclude_user_id=user.pk,
        )

        if email_changed:

            if user.is_email_verified:
                changed_user_fields.append(
                    "is_email_verified"
                )

            user.is_email_verified = False

        _validate_user(user)

    # ========================================================
    # ENREGISTREMENT
    # ========================================================

    try:
        with transaction.atomic():

            if changed_user_fields:
                user.save()

            administrator.save(
                update_fields=[
                    *changed_permission_fields,
                    "updated_at",
                ],
            )

    except IntegrityError as exc:
        raise ValidationError(
            "Ces informations ne respectent pas "
            "les contraintes de la base de données."
        ) from exc

    # ========================================================
    # RÉVOCATION DES SESSIONS JWT
    # ========================================================

    if identity_changed or permissions_changed:

        reason_code = (
            "ADMIN_PERMISSIONS_CHANGED"
            if permissions_changed
            else "LOGIN_IDENTITY_CHANGED"
        )

        administrator = revoke_administrator_sessions(
            administrator_id=administrator.pk,
            actor=actor,
            request=request,
            source=AdminAuditLog.Source.API,
            reason_code=reason_code,
        )

    # ========================================================
    # JOURNAL DE SÉCURITÉ
    # ========================================================

    log_security_event(
        action=AdminAuditLog.Action.ADMIN_UPDATED,
        source=AdminAuditLog.Source.API,
        severity=(
            AdminAuditLog.Severity.WARNING
            if identity_changed or permissions_changed
            else AdminAuditLog.Severity.INFO
        ),
        actor=actor,
        target=administrator,
        request=request,
        details={
            "changed_fields": [
                *changed_user_fields,
                *changed_permission_fields,
            ],
            "email_changed": email_changed,
            "permissions_changed": permissions_changed,
            "previous_permissions": previous_permissions,
            "new_permissions": new_permissions,
        },
    )

    # ========================================================
    # JOURNAL : MODIFICATION EMAIL
    # ========================================================

    if email_changed:

        log_security_event(
            action=AdminAuditLog.Action.EMAIL_CHANGED,
            source=AdminAuditLog.Source.API,
            severity=AdminAuditLog.Severity.WARNING,
            actor=actor,
            target=administrator,
            request=request,
            details={
                "email_changed": True,
            },
        )

    return administrator


# ============================================================
# 13. DÉSACTIVATION D'UN ADMINISTRATEUR SECONDAIRE
# ============================================================

@transaction.atomic
def deactivate_administrator(
    *,
    administrator_id: int,
    actor,
    reason: str,
    request=None,
) -> Administrator:
    """
    Désactive uniquement le profil Administrator.

    Le compte User reste actif.
    Toutes les sessions JWT administratives
    sont révoquées.
    """

    # ========================================================
    # SÉCURITÉ
    # ========================================================

    ensure_normal_security_mode(
        for_update=True,
    )

    ensure_principal_administrator(
        actor=actor,
        for_update=True,
        request=request,
    )

    administrator = _get_secondary_administrator(
        administrator_id=administrator_id,
        for_update=True,
    )

    reason = _validate_reason(reason)

    # ========================================================
    # PROFIL DÉJÀ DÉSACTIVÉ
    # ========================================================

    if not administrator.verifie:
        return administrator

    # ========================================================
    # DÉSACTIVATION DU PROFIL
    # ========================================================

    administrator.verifie = False

    administrator.raison_desactivation = reason

    administrator.date_desactivation = timezone.now()

    administrator.desactive_par = actor

    administrator.save(
        update_fields=[
            "verifie",
            "raison_desactivation",
            "date_desactivation",
            "desactive_par",
            "updated_at",
        ],
    )

    # ========================================================
    # RÉVOCATION DES SESSIONS JWT
    # ========================================================

    administrator = revoke_administrator_sessions(
        administrator_id=administrator.pk,
        actor=actor,
        request=request,
        source=AdminAuditLog.Source.API,
        reason_code="ADMIN_DEACTIVATED",
    )

    # ========================================================
    # JOURNAL DE SÉCURITÉ
    # ========================================================

    log_security_event(
        action=AdminAuditLog.Action.ADMIN_DEACTIVATED,
        source=AdminAuditLog.Source.API,
        severity=AdminAuditLog.Severity.WARNING,
        actor=actor,
        target=administrator,
        request=request,
        details={
            "previous_status": True,
            "new_status": False,
        },
    )

    return administrator


# ============================================================
# 14. RÉACTIVATION D'UN ADMINISTRATEUR SECONDAIRE
# ============================================================

@transaction.atomic
def reactivate_administrator(
    *,
    administrator_id: int,
    actor,
    request=None,
) -> Administrator:
    """
    Réactive un administrateur secondaire.

    Vérifie la configuration réelle du compte
    sans dépendre de son rôle effectif désactivé.
    """

    # ========================================================
    # SÉCURITÉ
    # ========================================================

    ensure_normal_security_mode(
        for_update=True,
    )

    ensure_principal_administrator(
        actor=actor,
        for_update=True,
        request=request,
    )

    administrator = _get_secondary_administrator(
        administrator_id=administrator_id,
        for_update=True,
    )

    user = User.objects.select_for_update().get(
        pk=administrator.user_id,
    )

    # ========================================================
    # VÉRIFICATION DU COMPTE UTILISATEUR
    # ========================================================

    if not user.is_active:
        raise ValidationError(
            "Le compte utilisateur est désactivé."
        )

    if get_declared_role_name(user) != ROLE_ADMIN:
        raise ValidationError(
            "Le compte ne possède plus le rôle admin."
        )

    if not user.is_staff:
        raise ValidationError(
            "Le compte ne possède pas le statut staff."
        )

    if user.is_superuser:
        raise PermissionDenied(
            "Un administrateur secondaire "
            "ne peut pas être superutilisateur."
        )

    if get_verified_staff_roles(user):
        raise ValidationError(
            "Le compte possède un autre profil "
            "professionnel actif."
        )

    # ========================================================
    # PROFIL DÉJÀ ACTIF
    # ========================================================

    if administrator.verifie:
        return administrator

    # ========================================================
    # RÉACTIVATION
    # ========================================================

    administrator.verifie = True

    administrator.raison_desactivation = None

    administrator.date_desactivation = None

    administrator.desactive_par = None

    administrator.save(
        update_fields=[
            "verifie",
            "raison_desactivation",
            "date_desactivation",
            "desactive_par",
            "updated_at",
        ],
    )

    # ========================================================
    # RÉVOCATION PRÉVENTIVE DES JWT
    # ========================================================

    administrator = revoke_administrator_sessions(
        administrator_id=administrator.pk,
        actor=actor,
        request=request,
        source=AdminAuditLog.Source.API,
        reason_code="ADMIN_REACTIVATED",
    )

    # ========================================================
    # JOURNAL DE SÉCURITÉ
    # ========================================================

    log_security_event(
        action=AdminAuditLog.Action.ADMIN_REACTIVATED,
        source=AdminAuditLog.Source.API,
        actor=actor,
        target=administrator,
        request=request,
        details={
            "previous_status": False,
            "new_status": True,
        },
    )

    return administrator


# ============================================================
# 15. RÉINITIALISATION DU MOT DE PASSE D'UN SECONDAIRE
# ============================================================

@transaction.atomic
def change_administrator_password(
    *,
    administrator_id: int,
    actor,
    new_password: str,
    request=None,
) -> Administrator:
    """
    Permet au principal de réinitialiser le mot de passe
    d'un administrateur secondaire.

    La récupération du principal reste exclusivement
    réservée au VPS.
    """

    # ========================================================
    # SÉCURITÉ
    # ========================================================

    ensure_normal_security_mode(
        for_update=True,
    )

    ensure_principal_administrator(
        actor=actor,
        for_update=True,
        request=request,
    )

    administrator = _get_secondary_administrator(
        administrator_id=administrator_id,
        for_update=True,
    )

    user = User.objects.select_for_update().get(
        pk=administrator.user_id,
    )

    # ========================================================
    # VALIDATION DU NOUVEAU MOT DE PASSE
    # ========================================================

    _validate_password(
        password=new_password,
        user=user,
    )

    if user.check_password(new_password):
        raise ValidationError({
            "new_password": (
                "Le nouveau mot de passe "
                "doit être différent."
            )
        })

    # ========================================================
    # MODIFICATION DU MOT DE PASSE
    # ========================================================

    user.set_password(new_password)

    user.save(
        update_fields=["password"],
    )

    # ========================================================
    # RÉVOCATION DES SESSIONS JWT
    # ========================================================

    administrator = revoke_administrator_sessions(
        administrator_id=administrator.pk,
        actor=actor,
        request=request,
        source=AdminAuditLog.Source.API,
        reason_code="PASSWORD_CHANGED",
    )

    # ========================================================
    # JOURNAL DE SÉCURITÉ
    # ========================================================

    log_security_event(
        action=AdminAuditLog.Action.PASSWORD_CHANGED,
        source=AdminAuditLog.Source.API,
        severity=AdminAuditLog.Severity.WARNING,
        actor=actor,
        target=administrator,
        request=request,
        details={
            "password_changed": True,
        },
    )

    return administrator

