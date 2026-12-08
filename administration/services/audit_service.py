# administration/services/audit_service.py

from __future__ import annotations

import ipaddress
import re
from typing import Any, Optional

from django.core.exceptions import ValidationError

from administration.models import AdminAuditLog, Administrator

# ============================================================
# 1. CONFIGURATION
# ============================================================

# Autorisations spécifiques des administrateurs secondaires.

ADMIN_PERMISSION_FIELDS = frozenset({
    "peut_gerer_bijouteries",
    "peut_gerer_staff",
    "peut_voir_finances",
    "peut_gerer_referentiel",
})


# Champs pouvant apparaître dans changed_fields.
# Seuls les noms des champs sont enregistrés,
# jamais leurs valeurs sensibles.

ALLOWED_CHANGED_FIELDS = frozenset({
    "email",
    "username",
    "telephone",
    "first_name",
    "last_name",
    "password",
    "verifie",
    "is_active",
    "is_email_verified",
    "is_staff",
    "is_superuser",
    "user_role",
}) | ADMIN_PERMISSION_FIELDS


# Champs contenant uniquement des booléens.

BOOLEAN_DETAIL_FIELDS = frozenset({
    "email_changed",
    "password_changed",
    "permissions_changed",
    "emergency_mode",
    "previous_status",
    "new_status",
}) | ADMIN_PERMISSION_FIELDS


# Champs contenant uniquement des entiers.

INTEGER_DETAIL_FIELDS = frozenset({
    "previous_session_version",
    "new_session_version",
    "revoked_count",
    "administrator_id",
    "user_id",
})


# Codes techniques contrôlés.
# Ne jamais transmettre de messages d'erreur bruts.

CODE_DETAIL_FIELDS = frozenset({
    "reason_code",
    "recovery_method",
    "error_code",
})


# Dictionnaires contenant les anciennes
# et nouvelles autorisations.

PERMISSION_DETAIL_FIELDS = frozenset({
    "previous_permissions",
    "new_permissions",
})


# Ensemble des champs autorisés.

ALLOWED_DETAIL_FIELDS = (
    BOOLEAN_DETAIL_FIELDS
    | INTEGER_DETAIL_FIELDS
    | CODE_DETAIL_FIELDS
    | PERMISSION_DETAIL_FIELDS
    | {"changed_fields"}
)


MAX_USER_AGENT_LENGTH = 512
MAX_DETAIL_LENGTH = 255

SAFE_CODE_PATTERN = re.compile(
    r"^[A-Z][A-Z0-9_]{0,63}$"
)


# ============================================================
# 2. ADRESSE IP
# ============================================================

def get_client_ip(request=None) -> Optional[str]:
    """
    Retourne une adresse IP valide.

    REMOTE_ADDR est utilisé afin de ne pas
    faire confiance directement aux en-têtes
    HTTP falsifiables.
    """

    if request is None:
        return None

    ip = request.META.get("REMOTE_ADDR")

    if not ip:
        return None

    try:
        return str(ipaddress.ip_address(ip))

    except ValueError:
        return None


# ============================================================
# 3. NAVIGATEUR ET APPAREIL
# ============================================================

def get_user_agent(request=None) -> str:
    """
    Retourne le User-Agent de la requête.

    Sa longueur est limitée pour éviter
    l'enregistrement de données excessives.
    """

    if request is None:
        return ""

    user_agent = request.META.get(
        "HTTP_USER_AGENT",
        "",
    )

    user_agent = str(user_agent)

    # Suppression des caractères de contrôle.

    user_agent = "".join(
        character
        for character in user_agent
        if character.isprintable()
    )

    return user_agent[:MAX_USER_AGENT_LENGTH]


# ============================================================
# 4. IDENTIFICATION DU RESPONSABLE
# ============================================================

def _get_actor(request=None, actor=None):
    """
    Identifie l'utilisateur responsable.

    Pour une opération depuis le VPS,
    actor peut être None.
    """

    if actor is None and request is not None:

        actor = getattr(
            request,
            "user",
            None,
        )

    if actor is None:
        return None

    if not getattr(
        actor,
        "is_authenticated",
        False,
    ):
        return None

    if getattr(actor, "pk", None) is None:
        return None

    return actor


# ============================================================
# 5. FILTRAGE DES AUTORISATIONS
# ============================================================

def _sanitize_permissions(
    permissions: Any,
) -> dict[str, bool]:
    """
    Autorise uniquement les permissions
    administratives déclarées dans
    ADMIN_PERMISSION_FIELDS et leurs
    valeurs booléennes.

    Aucun autre champ ne peut être enregistré
    dans ces dictionnaires.
    """

    if not isinstance(permissions, dict):
        return {}

    sanitized = {}

    for field, value in permissions.items():

        if field not in ADMIN_PERMISSION_FIELDS:
            continue

        if type(value) is not bool:
            continue

        sanitized[field] = value

    return sanitized


# ============================================================
# 6. FILTRAGE DES INFORMATIONS
# ============================================================

def _sanitize_details(
    details: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """
    Filtre strictement les informations complémentaires.

    Chaque champ doit respecter son type attendu.

    Ne jamais transmettre de mot de passe,
    de token JWT ou de secret à ce service.
    """

    if details is None:
        return {}

    if not isinstance(details, dict):
        raise ValidationError(
            "Les détails doivent être un dictionnaire."
        )

    sanitized = {}

    for key, value in details.items():

        if key not in ALLOWED_DETAIL_FIELDS:
            continue

        # ====================================================
        # VALEURS BOOLÉENNES
        # ====================================================

        if key in BOOLEAN_DETAIL_FIELDS:

            if type(value) is bool:
                sanitized[key] = value

            continue

        # ====================================================
        # VALEURS NUMÉRIQUES
        # ====================================================

        if key in INTEGER_DETAIL_FIELDS:

            if (
                type(value) is int
                and value >= 0
            ):
                sanitized[key] = value

            continue

        # ====================================================
        # CODES TECHNIQUES
        # ====================================================

        if key in CODE_DETAIL_FIELDS:

            if isinstance(value, str):

                value = value.strip()

                if (
                    len(value) <= MAX_DETAIL_LENGTH
                    and SAFE_CODE_PATTERN.fullmatch(value)
                ):
                    sanitized[key] = value

            continue

        # ====================================================
        # CHAMPS MODIFIÉS
        # ====================================================

        if key == "changed_fields":

            if isinstance(value, (list, tuple)):

                sanitized[key] = sorted({
                    field
                    for field in value
                    if (
                        isinstance(field, str)
                        and field in ALLOWED_CHANGED_FIELDS
                    )
                })

            continue

        # ====================================================
        # ANCIENNES ET NOUVELLES AUTORISATIONS
        # ====================================================

        if key in PERMISSION_DETAIL_FIELDS:

            if isinstance(value, dict):

                sanitized[key] = _sanitize_permissions(
                    value
                )

            continue

    return sanitized


# ============================================================
# 7. ENREGISTREMENT D'UN ÉVÉNEMENT
# ============================================================

def log_security_event(
    *,
    action: str,
    source: str = AdminAuditLog.Source.API,
    severity: str = AdminAuditLog.Severity.INFO,
    actor=None,
    target: Optional[Administrator] = None,
    request=None,
    details: Optional[dict[str, Any]] = None,
) -> AdminAuditLog:
    """
    Enregistre un événement dans le journal de sécurité.

    Point d'entrée central de la journalisation
    administrative.

    Sources possibles :
    - API REST ;
    - service métier ;
    - commande Django sur le VPS ;
    - opération système.
    """

    # ========================================================
    # VALIDATION
    # ========================================================

    if action not in AdminAuditLog.Action.values:
        raise ValidationError(
            "Action de sécurité invalide."
        )

    if source not in AdminAuditLog.Source.values:
        raise ValidationError(
            "Source de sécurité invalide."
        )

    if severity not in AdminAuditLog.Severity.values:
        raise ValidationError(
            "Niveau de sécurité invalide."
        )

    # ========================================================
    # IDENTIFICATION
    # ========================================================

    actor = _get_actor(
        request=request,
        actor=actor,
    )

    # ========================================================
    # ENREGISTREMENT
    # ========================================================

    return AdminAuditLog.objects.create(
        actor=actor,
        target=target,
        action=action,
        source=source,
        severity=severity,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
        message=AdminAuditLog.Action(action).label,
        details=_sanitize_details(details),
    )
    

