# e_commerce/permissions.py

from rest_framework.permissions import BasePermission

from backend.permissions import _admin_profile, _has_business_role
from backend.roles import ROLE_ADMIN, ROLE_MANAGER

# ============================================================
# HELPER — AUTORISATION ADMINISTRATEUR E-COMMERCE
# ============================================================

def _admin_can_manage_ecommerce(user) -> bool:
    """
    Vérifie si un administrateur est autorisé
    à gérer le contenu du site e-commerce.

    - Administrateur principal : autorisé.
    - Administrateur secondaire : autorisation requise.
    - Administrateur désactivé : refusé.
    - Protection d'urgence active : refusé.
    """

    profile = _admin_profile(user)

    return bool(
        profile
        and (
            profile.is_principal
            or getattr(
                profile,
                "peut_gerer_ecommerce",
                False,
            )
        )
    )


# ============================================================
# GESTION DU CONTENU GLOBAL E-COMMERCE
# ============================================================

class CanManageEcommerceContent(BasePermission):
    """
    Autorise la gestion du contenu global
    du site e-commerce Rio-Gold.

    Utilisateurs autorisés :

    - Administrateur principal actif et vérifié.
    - Administrateur secondaire actif, vérifié
      et autorisé.
    - Tout manager actif et vérifié.

    Aucun contrôle de la bijouterie de référence
    n'est nécessaire pour le contenu global.

    Les protections de sécurité du backend
    restent applicables.
    """

    message = (
        "Vous n'êtes pas autorisé à gérer "
        "le contenu du site e-commerce."
    )

    def has_permission(self, request, view):

        return _has_business_role(
            request.user,
            ROLE_ADMIN,
            ROLE_MANAGER,
            admin_checker=_admin_can_manage_ecommerce,
            require_manager_bijouterie=True,
        )
        

