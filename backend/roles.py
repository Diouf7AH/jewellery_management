# backend/roles.py
from __future__ import annotations

from typing import Optional

# ============================================================
# 1. CONSTANTES DES RÔLES
# ============================================================

ROLE_ADMIN = "admin"
ROLE_MANAGER = "manager"
ROLE_VENDOR = "vendor"
ROLE_CASHIER = "cashier"
ROLE_BUYER = "buyer"
ROLE_USER = "user"



ALL_ROLES = frozenset({
    ROLE_ADMIN,
    ROLE_MANAGER,
    ROLE_VENDOR,
    ROLE_CASHIER,
    ROLE_BUYER,
})


SYSTEM_ROLES = ALL_ROLES


ALLOWED_ROLES_ADMIN_MANAGER = frozenset({
    ROLE_ADMIN,
    ROLE_MANAGER,
})


# ============================================================
# CONTEXTES D'AUTHENTIFICATION — STAFF / PUBLIC
# ============================================================

AUTH_SCOPE_STAFF = "staff"

AUTH_SCOPE_PUBLIC = "public"


ALL_AUTH_SCOPES = frozenset({
    AUTH_SCOPE_STAFF,
    AUTH_SCOPE_PUBLIC,
})

# ============================================================
# 2. PROFILS STAFF
# ============================================================

ADMIN_PROFILE_ATTRIBUTE = "staff_admin_profile"


STAFF_ROLE_PROFILES = (
    (
        ROLE_MANAGER,
        "staff_manager_profile",
    ),
    (
        ROLE_CASHIER,
        "staff_cashier_profile",
    ),
    (
        ROLE_VENDOR,
        "staff_vendor_profile",
    ),
    (
        ROLE_BUYER,
        "staff_buyer_profile",
    ),
)


# ============================================================
# 3. HELPERS INTERNES
# ============================================================

def _normalize(
    value: Optional[str],
) -> Optional[str]:

    if value is None:
        return None

    normalized = str(value).strip().lower()

    return normalized or None


def _is_verified_profile(profile) -> bool:

    return bool(
        profile
        and getattr(
            profile,
            "verifie",
            False,
        )
    )


def _is_active_authenticated_user(user) -> bool:

    return bool(
        user
        and getattr(
            user,
            "is_authenticated",
            False,
        )
        and getattr(
            user,
            "is_active",
            False,
        )
    )


# ============================================================
# 4. RÔLE DÉCLARÉ
# ============================================================

def get_declared_role_name(
    user,
) -> Optional[str]:
    """
    Retourne le rôle enregistré dans user_role.

    Cette fonction ne donne aucune permission.

    Elle peut notamment être utilisée lors de la
    réactivation d'un profil professionnel.
    """

    if user is None:
        return None

    user_role = getattr(
        user,
        "user_role",
        None,
    )

    return _normalize(
        getattr(
            user_role,
            "role",
            None,
        )
    )


# ============================================================
# 5. PROFILS STAFF VÉRIFIÉS
# ============================================================

def get_verified_staff_roles(
    user,
) -> list[str]:

    if not _is_active_authenticated_user(user):
        return []

    verified_roles: list[str] = []

    for role_name, profile_attribute in STAFF_ROLE_PROFILES:

        profile = getattr(
            user,
            profile_attribute,
            None,
        )

        if _is_verified_profile(profile):
            verified_roles.append(role_name)

    return verified_roles


def has_multiple_verified_staff_roles(
    user,
) -> bool:

    return len(
        get_verified_staff_roles(user)
    ) > 1


# ============================================================
# 6. PROFIL ADMINISTRATEUR
# ============================================================

def get_verified_administrator_profile(user):
    """
    Retourne un profil administrateur valide.

    Principal :
        is_superuser=True
        is_staff=True
        user_role=admin
        is_principal=True

    Secondaire :
        is_superuser=False
        is_staff=True
        user_role=admin
        is_principal=False
    """

    if not _is_active_authenticated_user(user):
        return None

    if not getattr(user, "is_staff", False):
        return None

    if get_declared_role_name(user) != ROLE_ADMIN:
        return None

    administrator = getattr(
        user,
        ADMIN_PROFILE_ATTRIBUTE,
        None,
    )

    if not _is_verified_profile(administrator):
        return None

    # Aucun cumul de rôles professionnels vérifiés.
    if get_verified_staff_roles(user):
        return None

    is_superuser = bool(
        getattr(user, "is_superuser", False)
    )

    is_principal = bool(
        getattr(administrator, "is_principal", False)
    )

    # Les deux valeurs doivent correspondre.
    if is_superuser != is_principal:
        return None

    return administrator


# ============================================================
# 7. RÉSOLUTION DU RÔLE EFFECTIF
# ============================================================

def get_role_name(
    user,
) -> Optional[str]:
    """
    Retourne le rôle effectif de l'utilisateur.

    Un compte désactivé ne possède aucun rôle actif.

    Un administrateur doit avoir un profil
    Administrator vérifié.

    Les autres rôles professionnels restent
    déterminés par les profils staff vérifiés.
    """

    if not _is_active_authenticated_user(user):
        return None

    declared_role = get_declared_role_name(user)

    administrator = getattr(
        user,
        ADMIN_PROFILE_ATTRIBUTE,
        None,
    )

    # --------------------------------------------------------
    # ADMINISTRATEUR
    # --------------------------------------------------------

    if (
        getattr(user, "is_superuser", False)
        or declared_role == ROLE_ADMIN
        or administrator is not None
    ):

        if get_verified_administrator_profile(user):
            return ROLE_ADMIN

        # Aucun retour vers un autre rôle si le
        # compte administrateur est invalide.
        return None

    # --------------------------------------------------------
    # PROFILS STAFF
    # --------------------------------------------------------

    verified_staff_roles = get_verified_staff_roles(
        user
    )

    # Refuser les profils multiples incohérents.
    if len(verified_staff_roles) > 1:
        return None

    if len(verified_staff_roles) == 1:

        effective_role = verified_staff_roles[0]

        # Compatibilité avec les anciens comptes
        # dont user_role est encore NULL.
        if declared_role not in {
            None,
            effective_role,
        }:
            return None

        return effective_role

    return None


# ============================================================
# 8. VÉRIFICATION DES RÔLES
# ============================================================

def has_role(
    user,
    *roles: str,
) -> bool:

    if not roles:
        return False

    normalized_roles = {
        normalized_role
        for role in roles
        if (
            normalized_role := _normalize(role)
        ) in ALL_ROLES
    }

    if not normalized_roles:
        return False

    return get_role_name(user) in normalized_roles


# ============================================================
# 9. ADMINISTRATEURS
# ============================================================

def is_admin(user) -> bool:

    return has_role(
        user,
        ROLE_ADMIN,
    )


def is_principal_admin(user) -> bool:
    """
    Vérifie si l'utilisateur est
    l'administrateur principal.
    """

    administrator = get_verified_administrator_profile(
        user
    )

    return bool(
        administrator
        and administrator.is_principal
    )


def is_secondary_admin(user) -> bool:
    """
    Vérifie si l'utilisateur est
    un administrateur secondaire.
    """

    administrator = get_verified_administrator_profile(
        user
    )

    return bool(
        administrator
        and not administrator.is_principal
    )


# ============================================================
# 10. AUTRES RÔLES PROFESSIONNELS
# ============================================================

def is_manager(user) -> bool:

    return has_role(
        user,
        ROLE_MANAGER,
    )


def is_vendor(user) -> bool:

    return has_role(
        user,
        ROLE_VENDOR,
    )


def is_cashier(user) -> bool:

    return has_role(
        user,
        ROLE_CASHIER,
    )


def is_buyer(user) -> bool:

    return has_role(
        user,
        ROLE_BUYER,
    )


def is_admin_or_manager(user) -> bool:

    return has_role(
        user,
        ROLE_ADMIN,
        ROLE_MANAGER,
    )


# ============================================================
# 11. UTILISATEUR SIMPLE
# ============================================================

def is_simple_user(user) -> bool:
    """
    Un utilisateur simple :

    - possède un compte actif ;
    - est authentifié ;
    - n'est pas superuser ;
    - n'est pas staff ;
    - ne possède aucun profil administrateur ;
    - ne possède aucun profil professionnel ;
    - ne possède aucun rôle professionnel.
    """

    if not _is_active_authenticated_user(user):
        return False

    if getattr(user, "is_superuser", False):
        return False

    if getattr(user, "is_staff", False):
        return False

    # Profil administrateur actif ou désactivé.
    if getattr(
        user,
        ADMIN_PROFILE_ATTRIBUTE,
        None,
    ) is not None:
        return False

    # Profils professionnels actifs ou désactivés.
    for _, profile_attribute in STAFF_ROLE_PROFILES:

        profile = getattr(
            user,
            profile_attribute,
            None,
        )

        if profile is not None:
            return False

    declared_role = get_declared_role_name(user)

    return declared_role in {
        None,
        ROLE_USER,
    }


# ============================================================
# 12. RÉSOLUTION DU RÔLE POUR LES JWT
# ============================================================

def get_jwt_role_name(
    user,
) -> Optional[str]:
    """
    Retourne le rôle utilisé pour déterminer
    les durées de validité des JWT.

    Ne donne aucune permission supplémentaire.
    """

    if not _is_active_authenticated_user(user):
        return None

    role_name = get_role_name(user)

    if role_name in ALL_ROLES:
        return role_name

    if is_simple_user(user):
        return ROLE_USER

    return None



# ============================================================
# 13. SÉPARATION DES ESPACES STAFF ET PUBLIC
# ============================================================

def is_staff_user(user) -> bool:
    """
    Vérifie si le compte possède un rôle
    professionnel valide.

    Ne pas confondre avec user.is_staff,
    utilisé notamment par Django Admin.
    """

    return get_role_name(user) in ALL_ROLES


def is_public_user(user) -> bool:
    """
    Vérifie si le compte est un utilisateur simple.

    Un profil professionnel désactivé ne peut
    pas devenir automatiquement un compte public.
    """

    return is_simple_user(user)


# ============================================================
# DÉTERMINATION DU CONTEXTE D'AUTHENTIFICATION
# ============================================================

def get_auth_scope(user) -> Optional[str]:
    """
    Détermine l'espace d'authentification
    auquel le compte est éligible.

    Retourne :

        staff  : compte professionnel valide.
        public : utilisateur simple valide.
        None   : compte non autorisé.

    Cette fonction ne délivre aucun token et
    ne remplace pas les contrôles de sécurité.
    """

    if not _is_active_authenticated_user(user):
        return None

    if getattr(user, "pk", None) is None:
        return None

    if is_staff_user(user):
        return AUTH_SCOPE_STAFF

    if is_public_user(user):
        return AUTH_SCOPE_PUBLIC

    return None


# ============================================================
# VÉRIFICATION DU CONTEXTE D'AUTHENTIFICATION
# ============================================================

def has_auth_scope(
    user,
    scope: str,
) -> bool:
    """
    Vérifie si le compte appartient
    au contexte demandé.
    """

    if (
        not isinstance(scope, str)
        or scope not in ALL_AUTH_SCOPES
    ):
        return False

    return get_auth_scope(user) == scope


# ============================================================
# ÉLIGIBILITÉ À L'ESPACE PRIVÉ — STAFF
# ============================================================

def can_authenticate_staff(user) -> bool:
    """
    Vérifie l'éligibilité du compte
    à l'espace professionnel.

    Les contrôles du mot de passe, du mode
    d'urgence et de la session administrative
    restent obligatoires.
    """

    return has_auth_scope(
        user,
        AUTH_SCOPE_STAFF,
    )


# ============================================================
# ÉLIGIBILITÉ À L'ESPACE PUBLIC — CLIENT
# ============================================================

def can_authenticate_public(user) -> bool:
    """
    Vérifie l'éligibilité du compte
    à l'espace client authentifié.
    """

    return has_auth_scope(
        user,
        AUTH_SCOPE_PUBLIC,
    )
