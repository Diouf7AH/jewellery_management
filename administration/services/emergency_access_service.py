from __future__ import annotations

from rest_framework.exceptions import PermissionDenied

from administration.services.security_service import is_emergency_mode
from administration.services.session_service import is_administrative_account
from backend.roles import get_verified_administrator_profile

# ============================================================
# ROUTES AUTORISÉES EN MODE D'URGENCE
# ============================================================

EMERGENCY_ALLOWED_GET_PATHS = frozenset({
    "/api/security/status/",
    "/api/security/logs/",
    "/api/administrateurs/list/",
})


# ============================================================
# CONTRÔLE CENTRALISÉ DES ACCÈS
# ============================================================

def ensure_emergency_access_allowed(*, request, user):
    """
    Contrôle les accès administratifs en mode d'urgence.

    - Utilisateurs non administratifs : fonctionnement normal.
    - Mode normal : permissions habituelles.
    - Administrateur secondaire : accès bloqué.
    - Administrateur principal : consultations de sécurité
      explicitement autorisées.
    """

    # ========================================================
    # 1. UTILISATEUR NON ADMINISTRATIF
    # ========================================================

    if not is_administrative_account(user):
        return

    # ========================================================
    # 2. MODE NORMAL
    # ========================================================

    if not is_emergency_mode():
        return

    # ========================================================
    # 3. VÉRIFIER LE PROFIL ADMINISTRATIF
    # ========================================================

    administrator = get_verified_administrator_profile(
        user
    )

    if administrator is None:
        raise PermissionDenied(
            "Profil administrateur inaccessible."
        )

    # ========================================================
    # 4. BLOQUER LES ADMINISTRATEURS SECONDAIRES
    # ========================================================

    if not administrator.is_principal:
        raise PermissionDenied(
            "Les accès administratifs secondaires "
            "sont temporairement bloqués."
        )

    # ========================================================
    # 5. VÉRIFIER LA ROUTE ET LA MÉTHODE HTTP
    # ========================================================

    method = request.method.upper()
    path = request.path_info

    if (
        method == "GET"
        and path in EMERGENCY_ALLOWED_GET_PATHS
    ):
        return

    # ========================================================
    # 6. CONSULTATION DU DÉTAIL D'UN ADMINISTRATEUR
    # ========================================================

    resolver_match = request.resolver_match

    if (
        method == "GET"
        and resolver_match is not None
        and path.startswith(
            "/api/administrateurs/detail/"
        )
        and path == (
            "/api/administrateurs/detail/"
            f"{resolver_match.kwargs.get('pk')}/"
        )
        and type(
            resolver_match.kwargs.get("pk")
        ) is int
    ):
        return

    # ========================================================
    # 7. REFUSER TOUT AUTRE ACCÈS ADMINISTRATIF
    # ========================================================

    raise PermissionDenied(
        "Cette opération est temporairement bloquée "
        "par la protection d'urgence du système."
    )

