# administration/permissions.py

from __future__ import annotations

from typing import Optional

from rest_framework.permissions import BasePermission

from administration.models import Administrator
from administration.services.security_service import is_emergency_mode
from backend.roles import get_verified_administrator_profile

# ============================================================
# 1. HELPERS INTERNES
# ============================================================

def get_administrator_profile(
    user,
) -> Optional[Administrator]:
    """
    Retourne un profil administrateur valide.

    Les vérifications sont centralisées
    dans backend/roles.py.

    Conditions :
    - utilisateur authentifié ;
    - compte utilisateur actif ;
    - is_staff=True ;
    - user_role=admin ;
    - profil Administrator existant ;
    - profil administrateur vérifié ;
    - cohérence entre is_superuser et is_principal ;
    - absence de cumul de profils staff vérifiés.

    Cette fonction ne bloque pas le principal
    pendant la protection d'urgence.
    """

    return get_verified_administrator_profile(user)


# ============================================================
# 2. ADMINISTRATEUR ACTIF
# ============================================================

class IsAdministrator(BasePermission):
    """
    Autorise les administrateurs principaux
    et secondaires actifs.

    En mode d'urgence :
    - administrateur principal autorisé ;
    - administrateurs secondaires bloqués.

    Pour les opérations sensibles, combiner
    avec IsNormalSecurityMode.
    """

    message = (
        "Vous devez disposer d'un profil "
        "administrateur actif et autorisé."
    )

    code = "administrator_required"

    def has_permission(self, request, view):

        administrator = get_administrator_profile(
            request.user,
        )

        if administrator is None:
            return False

        if is_emergency_mode():

            return administrator.is_principal

        return True


# ============================================================
# 3. ADMINISTRATEUR PRINCIPAL
# ============================================================

class IsPrincipalAdministrator(BasePermission):
    """
    Autorise uniquement l'administrateur principal
    actif et vérifié.

    Cette permission reste utilisable pendant
    la protection d'urgence pour les consultations
    de sécurité.

    Les opérations sensibles doivent également
    utiliser IsNormalSecurityMode.
    """

    message = (
        "Cette opération est réservée "
        "à l'administrateur principal."
    )

    code = "principal_administrator_required"

    def has_permission(self, request, view):

        administrator = get_administrator_profile(
            request.user,
        )

        return bool(
            administrator
            and administrator.is_principal
        )


# ============================================================
# 4. ADMINISTRATEUR SECONDAIRE
# ============================================================

class IsSecondaryAdministrator(BasePermission):
    """
    Autorise uniquement les administrateurs
    secondaires actifs et vérifiés.

    Les administrateurs secondaires sont bloqués
    pendant la protection d'urgence.
    """

    message = (
        "Cette opération est réservée "
        "aux administrateurs secondaires autorisés."
    )

    code = "secondary_administrator_required"

    def has_permission(self, request, view):

        administrator = get_administrator_profile(
            request.user,
        )

        if administrator is None:
            return False

        if administrator.is_principal:
            return False

        if is_emergency_mode():
            return False

        return True


# ============================================================
# 5. MODE NORMAL DE SÉCURITÉ
# ============================================================

class IsNormalSecurityMode(BasePermission):
    """
    Autorise une opération uniquement lorsque
    la protection d'urgence est désactivée.

    Cette permission doit être combinée avec
    une permission d'authentification et de rôle.

    Elle ne donne aucune autorisation à elle seule.
    """

    message = (
        "Cette opération est temporairement bloquée "
        "par la protection d'urgence du système."
    )

    code = "emergency_mode_active"

    def has_permission(self, request, view):

        return not is_emergency_mode()

