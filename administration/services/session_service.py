# administration/services/session_service.py

from __future__ import annotations

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed

from administration.models import (AdminAuditLog, Administrator,
                                   AdminSecurityState)
from administration.services.audit_service import log_security_event
from backend.roles import (ADMIN_PROFILE_ATTRIBUTE, ROLE_ADMIN,
                           get_declared_role_name,
                           get_verified_administrator_profile)

# ============================================================
# 1. CONFIGURATION JWT
# ============================================================

ADMINISTRATOR_ID_CLAIM = "administrator_id"

SESSION_VERSION_CLAIM = "session_version"

ADMIN_SESSION_CLAIMS = frozenset({
    ADMINISTRATOR_ID_CLAIM,
    SESSION_VERSION_CLAIM,
})


# ============================================================
# 2. IDENTIFICATION D'UN COMPTE ADMINISTRATIF
# ============================================================

def is_administrative_account(user) -> bool:
    """
    Identifie un compte administratif, même lorsque
    son profil est désactivé ou incohérent.

    Cette fonction ne donne aucune permission.

    Elle permet de déterminer si les contrôles
    de sécurité administrative sont obligatoires.
    """

    if not user or not getattr(user, "pk", None):
        return False

    if getattr(user, "is_superuser", False):
        return True

    if get_declared_role_name(user) == ROLE_ADMIN:
        return True

    administrator = getattr(
        user,
        ADMIN_PROFILE_ATTRIBUTE,
        None,
    )

    return administrator is not None


# ============================================================
# 3. IDENTIFICATION D'UN JWT ADMINISTRATIF
# ============================================================

def has_admin_session_claims(token) -> bool:
    """
    Détecte la présence d'au moins un claim administratif.

    Un JWT incomplet ne doit pas être considéré
    comme un JWT utilisateur ordinaire.
    """

    return any(
        claim in token
        for claim in ADMIN_SESSION_CLAIMS
    )


# ============================================================
# 4. RÉCUPÉRATION DU PROFIL ADMINISTRATEUR ACTIF
# ============================================================

def _get_active_administrator(user) -> Administrator:
    """
    Retourne un profil administrateur valide.

    Les vérifications sont centralisées
    dans backend/roles.py.
    """

    if (
        not user
        or not getattr(user, "is_authenticated", False)
        or not getattr(user, "is_active", False)
        or not getattr(user, "pk", None)
    ):
        raise AuthenticationFailed(
            "Compte utilisateur inaccessible.",
            code="inactive_user",
        )

    profile = get_verified_administrator_profile(
        user
    )

    if profile is None:
        raise AuthenticationFailed(
            "Profil administrateur inaccessible.",
            code="inactive_administrator",
        )

    # Lecture de la version actuelle en base de données.
    # Ne pas utiliser une ancienne instance en cache.

    administrator = Administrator.objects.filter(
        pk=profile.pk,
        user_id=user.pk,
        verifie=True,
    ).first()

    if administrator is None:
        raise AuthenticationFailed(
            "Profil administrateur inaccessible.",
            code="inactive_administrator",
        )

    if (
        administrator.is_principal
        != user.is_superuser
    ):
        raise AuthenticationFailed(
            "Privilèges administratifs incohérents.",
            code="invalid_administrator",
        )

    return administrator


# ============================================================
# 5. CONTRÔLE DE LA PROTECTION D'URGENCE
# ============================================================

def _ensure_admin_session_allowed(
    administrator: Administrator,
) -> None:
    """
    En mode d'urgence :

    - le principal peut ouvrir une session restreinte ;
    - les administrateurs secondaires sont bloqués.

    Les permissions des vues déterminent ensuite
    les opérations accessibles au principal.
    """

    # Import local pour éviter une dépendance circulaire :
    # security_service importe session_service.

    from administration.services.security_service import is_emergency_mode

    # Un état de sécurité absent constitue
    # une erreur d'initialisation.

    if not AdminSecurityState.objects.filter(
        pk=1,
    ).exists():
        raise AuthenticationFailed(
            "Le système de sécurité n'est pas initialisé.",
            code="security_state_missing",
        )

    if (
        is_emergency_mode()
        and not administrator.is_principal
    ):
        raise AuthenticationFailed(
            "Les sessions des administrateurs "
            "secondaires sont temporairement bloquées.",
            code="emergency_mode_active",
        )


# ============================================================
# 6. INFORMATIONS À INTÉGRER DANS LES JWT
# ============================================================

def get_admin_session_claims(user) -> dict:
    """
    Prépare les claims administratifs lors
    de l'émission initiale des JWT.

    Ne jamais utiliser cette fonction pour remplacer
    la version d'un ancien refresh token.
    """

    administrator = _get_active_administrator(user)

    _ensure_admin_session_allowed(
        administrator
    )

    return {
        ADMINISTRATOR_ID_CLAIM: administrator.pk,
        SESSION_VERSION_CLAIM: (
            administrator.session_version
        ),
    }


# ============================================================
# 7. VALIDATION D'UNE SESSION ADMINISTRATEUR
# ============================================================

def validate_admin_session(
    *,
    user,
    token,
) -> Administrator:
    """
    Vérifie un JWT administratif.

    Le JWT doit avoir été préalablement validé
    cryptographiquement par SimpleJWT.

    Cette vérification concerne :
    - les access tokens ;
    - les refresh tokens.
    """

    administrator = _get_active_administrator(user)

    token_administrator_id = token.get(
        ADMINISTRATOR_ID_CLAIM
    )

    token_session_version = token.get(
        SESSION_VERSION_CLAIM
    )

    # ========================================================
    # VALIDATION DES CLAIMS
    # ========================================================

    if (
        type(token_administrator_id) is not int
        or token_administrator_id < 1
        or type(token_session_version) is not int
        or token_session_version < 1
    ):
        raise AuthenticationFailed(
            "Session administrateur invalide.",
            code="invalid_admin_session",
        )

    # ========================================================
    # VALIDATION DU PROFIL
    # ========================================================

    if token_administrator_id != administrator.pk:
        raise AuthenticationFailed(
            "Session administrateur invalide.",
            code="invalid_admin_session",
        )

    # ========================================================
    # VALIDATION DE LA VERSION
    # ========================================================

    if (
        token_session_version
        != administrator.session_version
    ):
        raise AuthenticationFailed(
            "Votre session a été révoquée. "
            "Veuillez vous reconnecter.",
            code="session_revoked",
        )

    # ========================================================
    # PROTECTION D'URGENCE
    # ========================================================

    _ensure_admin_session_allowed(
        administrator
    )

    return administrator


# ============================================================
# 8. CONTRÔLE ADMINISTRATIF D'UN JWT
# ============================================================

def validate_token_admin_security(
    *,
    user,
    token,
) -> Administrator | None:
    """
    Point d'entrée pour l'authentification JWT.

    Vérifie les sessions administratives sans imposer
    les claims administratifs aux autres utilisateurs.

    Le JWT doit déjà avoir été validé par SimpleJWT.
    """

    administrative_account = (
        is_administrative_account(user)
    )

    administrative_token = (
        has_admin_session_claims(token)
    )

    # Un ancien JWT administratif ne doit jamais
    # devenir un JWT utilisateur ordinaire.

    if (
        administrative_token
        and not administrative_account
    ):
        raise AuthenticationFailed(
            "Les privilèges de cette session "
            "ne sont plus valides.",
            code="admin_role_changed",
        )

    # Utilisateur non administrateur.
    # Les autres contrôles d'authentification
    # restent à la charge du système existant.

    if not administrative_account:
        return None

    # Un administrateur doit obligatoirement
    # disposer des claims de sécurité.

    return validate_admin_session(
        user=user,
        token=token,
    )


# ============================================================
# 9. RÉVOCATION DES SESSIONS D'UN ADMINISTRATEUR
# ============================================================

@transaction.atomic
def revoke_administrator_sessions(
    *,
    administrator_id: int,
    actor=None,
    request=None,
    source: str = AdminAuditLog.Source.SYSTEM,
    reason_code: str = "MANUAL_REVOCATION",
) -> Administrator:
    """
    Révoque toutes les sessions JWT
    d'un administrateur.

    L'opération prend effet après validation
    de la transaction.
    """

    administrator = (
        Administrator.objects
        .select_for_update()
        .get(pk=administrator_id)
    )

    previous_version = administrator.session_version

    # ========================================================
    # INCRÉMENTATION ATOMIQUE
    # ========================================================

    Administrator.objects.filter(
        pk=administrator.pk,
    ).update(
        session_version=F("session_version") + 1,
        updated_at=timezone.now(),
    )

    administrator.refresh_from_db(
        fields=[
            "session_version",
            "updated_at",
        ]
    )

    # ========================================================
    # JOURNAL DE SÉCURITÉ
    # ========================================================

    log_security_event(
        action=AdminAuditLog.Action.SESSIONS_REVOKED,
        source=source,
        severity=AdminAuditLog.Severity.WARNING,
        actor=actor,
        target=administrator,
        request=request,
        details={
            "reason_code": reason_code,
            "previous_session_version": previous_version,
            "new_session_version": (
                administrator.session_version
            ),
        },
    )

    return administrator


# ============================================================
# 10. RÉVOCATION GLOBALE DES SESSIONS ADMINISTRATIVES
# ============================================================

@transaction.atomic
def revoke_all_administrator_sessions(
    *,
    actor=None,
    request=None,
    source: str = AdminAuditLog.Source.SYSTEM,
    reason_code: str = "GLOBAL_REVOCATION",
) -> int:
    """
    Révoque les sessions de tous les administrateurs.

    Concerne :
    - l'administrateur principal ;
    - les administrateurs secondaires ;
    - les profils actifs et désactivés.

    Retourne le nombre de profils concernés.

    Cette fonction doit être appelée sous le verrou
    de l'état global de sécurité lorsqu'elle intervient
    dans une opération globale de protection.
    """

    # ========================================================
    # VERROUILLAGE DES PROFILS
    # ========================================================

    administrator_ids = list(
        Administrator.objects
        .select_for_update()
        .order_by("pk")
        .values_list("pk", flat=True)
    )

    # ========================================================
    # RÉVOCATION GLOBALE
    # ========================================================

    revoked_count = Administrator.objects.filter(
        pk__in=administrator_ids,
    ).update(
        session_version=F("session_version") + 1,
        updated_at=timezone.now(),
    )

    # ========================================================
    # JOURNAL DE SÉCURITÉ
    # ========================================================

    log_security_event(
        action=AdminAuditLog.Action.ALL_SESSIONS_REVOKED,
        source=source,
        severity=AdminAuditLog.Severity.CRITICAL,
        actor=actor,
        request=request,
        details={
            "reason_code": reason_code,
            "revoked_count": revoked_count,
        },
    )

    return revoked_count

