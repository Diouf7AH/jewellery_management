# administration/services/security_service.py

from __future__ import annotations

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from administration.models import AdminAuditLog, AdminSecurityState
from administration.services.audit_service import log_security_event
from administration.services.session_service import \
    revoke_all_administrator_sessions

# ============================================================
# 1. CONFIGURATION
# ============================================================

SECURITY_STATE_ID = 1

MAX_REASON_LENGTH = 500


# ============================================================
# 2. RÉCUPÉRATION DE L'ÉTAT DE SÉCURITÉ
# ============================================================

def get_security_state(
    *,
    for_update: bool = False,
) -> AdminSecurityState:
    """
    Retourne l'état global de sécurité de Rio-Gold.

    Une seule ligne doit exister :
    id = 1.
    """

    queryset = AdminSecurityState.objects.all()

    if for_update:

        if not transaction.get_connection().in_atomic_block:
            raise RuntimeError(
                "Le verrouillage de l'état de sécurité "
                "nécessite une transaction atomique."
            )

        queryset = queryset.select_for_update()

    try:
        return queryset.get(
            pk=SECURITY_STATE_ID,
        )

    except AdminSecurityState.DoesNotExist:
        raise PermissionDenied(
            "L'état de sécurité du système "
            "n'est pas initialisé.",
            code="security_state_missing",
        )


# ============================================================
# 3. VÉRIFICATION DU MODE D'URGENCE
# ============================================================

def is_emergency_mode() -> bool:
    """
    Retourne True lorsque la protection
    d'urgence est active.

    En l'absence d'un état de sécurité,
    les opérations administratives sont
    bloquées par précaution.
    """

    try:
        security_state = (
            AdminSecurityState.objects
            .only("emergency_mode")
            .get(pk=SECURITY_STATE_ID)
        )

    except AdminSecurityState.DoesNotExist:
        return True

    return security_state.emergency_mode


# ============================================================
# 4. PROTECTION DES OPÉRATIONS SENSIBLES
# ============================================================

def ensure_normal_security_mode(
    *,
    for_update: bool = False,
) -> None:
    """
    Bloque les opérations sensibles pendant
    la protection d'urgence.

    Dans un service transactionnel,
    utiliser for_update=True.
    """

    security_state = get_security_state(
        for_update=for_update,
    )

    if security_state.emergency_mode:
        raise PermissionDenied(
            "Cette opération est temporairement "
            "bloquée par la protection d'urgence "
            "du système.",
            code="emergency_mode_active",
        )


# ============================================================
# 5. VALIDATION DU MOTIF
# ============================================================

def _validate_reason(reason: str) -> str:
    """
    Vérifie le motif d'activation.
    """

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
# 6. ACTIVATION DE LA PROTECTION D'URGENCE
# ============================================================

@transaction.atomic
def activate_emergency_mode(
    *,
    reason: str,
    reason_code: str = "ACCOUNT_COMPROMISED",
    force_revoke: bool = False,
) -> AdminSecurityState:
    """
    Active la protection d'urgence depuis le VPS.

    Cette opération :
    - verrouille l'état global de sécurité ;
    - active la protection d'urgence ;
    - révoque les sessions administratives ;
    - journalise les événements.

    force_revoke=True permet une nouvelle
    révocation lorsque la protection est
    déjà active.

    Ne jamais exposer cette fonction
    directement dans une API REST.
    """

    reason = _validate_reason(reason)

    if type(force_revoke) is not bool:
        raise ValidationError({
            "force_revoke": (
                "Une valeur booléenne est obligatoire."
            )
        })

    security_state = get_security_state(
        for_update=True,
    )

    # ========================================================
    # PROTECTION DÉJÀ ACTIVE
    # ========================================================

    if security_state.emergency_mode:

        if force_revoke:

            revoke_all_administrator_sessions(
                source=AdminAuditLog.Source.VPS,
                reason_code=reason_code,
            )

        return security_state

    # ========================================================
    # ACTIVATION
    # ========================================================

    security_state.emergency_mode = True

    security_state.reason = reason

    security_state.activated_at = timezone.now()

    security_state.activated_by = None

    security_state.deactivated_at = None

    security_state.deactivated_by = None

    security_state.save(
        update_fields=[
            "emergency_mode",
            "reason",
            "activated_at",
            "activated_by",
            "deactivated_at",
            "deactivated_by",
            "updated_at",
        ]
    )

    # ========================================================
    # RÉVOCATION GLOBALE DES JWT
    # ========================================================

    revoked_count = (
        revoke_all_administrator_sessions(
            source=AdminAuditLog.Source.VPS,
            reason_code=reason_code,
        )
    )

    # ========================================================
    # JOURNAL DE SÉCURITÉ
    # ========================================================

    log_security_event(
        action=(
            AdminAuditLog.Action.EMERGENCY_ACTIVATED
        ),
        source=AdminAuditLog.Source.VPS,
        severity=AdminAuditLog.Severity.CRITICAL,
        details={
            "reason_code": reason_code,
            "emergency_mode": True,
            "revoked_count": revoked_count,
        },
    )

    return security_state


# ============================================================
# 7. DÉSACTIVATION DE LA PROTECTION D'URGENCE
# ============================================================

@transaction.atomic
def deactivate_emergency_mode() -> AdminSecurityState:
    """
    Désactive la protection d'urgence.

    Cette fonction doit uniquement être appelée
    par une commande Django autorisée sur le VPS.

    Aucun endpoint REST ne doit permettre
    le déverrouillage du système.
    """

    security_state = get_security_state(
        for_update=True,
    )

    # ========================================================
    # PROTECTION DÉJÀ DÉSACTIVÉE
    # ========================================================

    if not security_state.emergency_mode:
        return security_state

    # ========================================================
    # RÉVOCATION AVANT LE RETOUR AU MODE NORMAL
    # ========================================================

    revoked_count = (
        revoke_all_administrator_sessions(
            source=AdminAuditLog.Source.VPS,
            reason_code="EMERGENCY_UNLOCK",
        )
    )

    # ========================================================
    # DÉSACTIVATION
    # ========================================================

    security_state.emergency_mode = False

    security_state.deactivated_at = timezone.now()

    security_state.deactivated_by = None

    security_state.save(
        update_fields=[
            "emergency_mode",
            "deactivated_at",
            "deactivated_by",
            "updated_at",
        ]
    )

    # ========================================================
    # JOURNAL DE SÉCURITÉ
    # ========================================================

    log_security_event(
        action=(
            AdminAuditLog.Action.EMERGENCY_DEACTIVATED
        ),
        source=AdminAuditLog.Source.VPS,
        severity=AdminAuditLog.Severity.WARNING,
        details={
            "reason_code": "EMERGENCY_UNLOCK",
            "emergency_mode": False,
            "revoked_count": revoked_count,
        },
    )

    return security_state


