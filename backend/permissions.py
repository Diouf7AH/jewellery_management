# backend/permissions.py

from __future__ import annotations

from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework_simplejwt.tokens import AccessToken

from backend.bijouteries import user_has_bijouterie_access
from backend.roles import (ADMIN_PROFILE_ATTRIBUTE, AUTH_SCOPE_PUBLIC,
                           AUTH_SCOPE_STAFF, ROLE_ADMIN, ROLE_BUYER,
                           ROLE_CASHIER, ROLE_MANAGER, ROLE_VENDOR,
                           get_declared_role_name, get_role_name,
                           get_verified_administrator_profile, has_auth_scope,
                           has_role, is_simple_user)

# ============================================================
# CONSTANTES
# ============================================================

ALLOWED_PAYMENT_ROLES = frozenset({
    ROLE_ADMIN,
    ROLE_MANAGER,
    ROLE_CASHIER,
})

# ============================================================
# HELPERS — ADMINISTRATION
# ============================================================

def _admin_profile(user):
    """
    Retourne uniquement un profil administrateur
    valide et autorisé à effectuer des opérations métier.

    En mode d'urgence, les opérations métier
    administratives sont bloquées.
    """

    profile = get_verified_administrator_profile(
        user
    )

    if profile is None:
        return None

    from administration.services.security_service import is_emergency_mode

    if is_emergency_mode():
        return None

    return profile


def _admin_actif(user) -> bool:

    return _admin_profile(user) is not None


def _admin_principal(user) -> bool:

    profile = _admin_profile(user)

    return bool(
        profile
        and profile.is_principal
    )


def _admin_can_manage_bijouteries(user) -> bool:

    profile = _admin_profile(user)

    return bool(
        profile
        and (
            profile.is_principal
            or getattr(
                profile,
                "peut_gerer_bijouteries",
                False,
            )
        )
    )


def _admin_can_view_finances(user) -> bool:

    profile = _admin_profile(user)

    return bool(
        profile
        and (
            profile.is_principal
            or getattr(
                profile,
                "peut_voir_finances",
                False,
            )
        )
    )


def _admin_can_manage_staff(user) -> bool:

    profile = _admin_profile(user)

    return bool(
        profile
        and (
            profile.is_principal
            or getattr(
                profile,
                "peut_gerer_staff",
                False,
            )
        )
    )
    
    
def _admin_can_manage_referentiel(user) -> bool:
    """
    Autorise l'administrateur principal ou un
    administrateur secondaire possédant
    peut_gerer_referentiel=True.

    Les opérations administratives sont interdites
    en mode de protection d'urgence.
    """

    profile = _admin_profile(user)

    return bool(
        profile
        and (
            profile.is_principal
            or getattr(
                profile,
                "peut_gerer_referentiel",
                False,
            )
        )
    )
    
    
# ============================================================
# HELPERS — AUTHENTIFICATION
# ============================================================

def _verified(profile) -> bool:
    """
    Vérifie qu'un profil staff existe
    et possède verifie=True.
    """

    return bool(
        profile
        and getattr(
            profile,
            "verifie",
            False,
        )
    )

def _user_is_authenticated(user) -> bool:
    """
    Vérifie l'authentification, l'état du compte
    et la cohérence du profil professionnel.
    """

    if not (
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
        and getattr(user, "pk", None) is not None
    ):
        return False

    role = get_role_name(user)

    declared_role = get_declared_role_name(user)

    administrator = getattr(
        user,
        ADMIN_PROFILE_ATTRIBUTE,
        None,
    )

    # ========================================================
    # ADMINISTRATEUR
    # ========================================================

    if (
        role == ROLE_ADMIN
        or declared_role == ROLE_ADMIN
        or administrator is not None
        or getattr(user, "is_superuser", False)
    ):
        return _admin_actif(user)

    # ========================================================
    # PERSONNEL PROFESSIONNEL
    # ========================================================

    if role in {
        ROLE_MANAGER,
        ROLE_VENDOR,
        ROLE_CASHIER,
        ROLE_BUYER,
    }:
        return True

    # ========================================================
    # UTILISATEUR SIMPLE
    # ========================================================

    return is_simple_user(user)


def _has_authenticated_scope(
    request,
    scope: str,
) -> bool:
    """
    Vérifie simultanément :

    - L'authentification de l'utilisateur.
    - L'état actif du compte.
    - La validité du profil professionnel.
    - Les protections administratives existantes.
    - La présence d'un JWT d'accès.
    - Le contexte inscrit dans le JWT.
    - Le contexte réel de l'utilisateur.
    """

    user = getattr(request, "user", None)

    if not _user_is_authenticated(user):
        return False

    token = getattr(request, "auth", None)

    if not isinstance(token, AccessToken):
        return False

    if token.get("auth_scope") != scope:
        return False

    return has_auth_scope(
        user,
        scope,
    )


def _role_is(user, *roles: str) -> bool:

    if not _user_is_authenticated(user):

        return False

    return has_role(user, *roles)


# ============================================================
# HELPERS — PROFILS STAFF
# ============================================================

def _manager_profile(user):

    profile = getattr(
        user,
        "staff_manager_profile",
        None,
    )

    return profile if _verified(profile) else None


def _vendor_profile(user):

    profile = getattr(
        user,
        "staff_vendor_profile",
        None,
    )

    return profile if _verified(profile) else None


def _cashier_profile(user):

    profile = getattr(
        user,
        "staff_cashier_profile",
        None,
    )

    return profile if _verified(profile) else None


def _buyer_profile(user):

    profile = getattr(
        user,
        "staff_buyer_profile",
        None,
    )

    return profile if _verified(profile) else None


# ============================================================
# HELPERS — VALIDATION DES PROFILS
# ============================================================

def _manager_is_valid(
    user,
    *,
    require_bijouterie=False,
) -> bool:

    manager = _manager_profile(user)

    if manager is None:

        return False

    if require_bijouterie:

        return manager.bijouteries.exists()

    return True


def _vendor_is_valid(user) -> bool:

    vendor = _vendor_profile(user)

    return bool(
        vendor
        and getattr(
            vendor,
            "bijouterie_id",
            None,
        )
    )


def _cashier_is_valid(user) -> bool:

    cashier = _cashier_profile(user)

    return bool(
        cashier
        and getattr(
            cashier,
            "bijouterie_id",
            None,
        )
    )


def _buyer_is_valid(user) -> bool:

    return _buyer_profile(user) is not None


# ============================================================
# HELPER — PERMISSIONS MÉTIER PAR RÔLE
# ============================================================

def _has_business_role(
    user,
    *roles: str,
    admin_checker=None,
    require_manager_bijouterie=False,
) -> bool:
    """
    Vérifie un rôle métier et son profil.

    Par défaut, les permissions métier génériques
    sont réservées à l'administrateur principal
    parmi les administrateurs.

    Une permission spécifique peut fournir
    un autre admin_checker.
    """

    if not _user_is_authenticated(user):

        return False

    role = get_role_name(user)

    if role not in roles:

        return False

    # ========================================================
    # ADMINISTRATEUR
    # ========================================================

    if role == ROLE_ADMIN:

        checker = (
            admin_checker
            if admin_checker is not None
            else _admin_principal
        )

        return checker(user)

    # ========================================================
    # MANAGER
    # ========================================================

    if role == ROLE_MANAGER:

        return _manager_is_valid(
            user,
            require_bijouterie=(
                require_manager_bijouterie
            ),
        )

    # ========================================================
    # VENDEUR
    # ========================================================

    if role == ROLE_VENDOR:

        return _vendor_is_valid(user)

    # ========================================================
    # CAISSIER
    # ========================================================

    if role == ROLE_CASHIER:

        return _cashier_is_valid(user)

    # ========================================================
    # ACHETEUR
    # ========================================================

    if role == ROLE_BUYER:

        return _buyer_is_valid(user)

    return False


# ============================================================
# 0. PERMISSIONS — CONTEXTES D'AUTHENTIFICATION
# ============================================================


class IsStaffAuthenticated(BasePermission):
    """
    Autorise uniquement les utilisateurs professionnels
    authentifiés avec un JWT de contexte staff.

    Profils concernés :

    - Administrateur principal.
    - Administrateur secondaire.
    - Manager.
    - Vendeur.
    - Caissier.
    - Acheteur.

    Cette permission ne remplace pas les permissions
    métier ni les restrictions par bijouterie.
    """

    message = (
        "Vous devez être authentifié "
        "dans l'espace professionnel."
    )

    def has_permission(self, request, view):

        return _has_authenticated_scope(
            request,
            AUTH_SCOPE_STAFF,
        )


class IsPublicAuthenticated(BasePermission):
    """
    Autorise uniquement les utilisateurs simples
    authentifiés avec un JWT de contexte public.

    Les professionnels, les comptes désactivés
    et les profils incohérents sont exclus.

    Cette permission ne remplace pas les contrôles
    de propriété des données du client.
    """

    message = (
        "Vous devez être authentifié "
        "dans l'espace client."
    )

    def has_permission(self, request, view):

        return _has_authenticated_scope(
            request,
            AUTH_SCOPE_PUBLIC,
        )

# ============================================================
# 1. PERMISSIONS SIMPLES
# ============================================================

class IsAdmin(BasePermission):
    """
    Permission administrative métier générique.

    Réservée à l'administrateur principal.

    Pour autoriser également les secondaires,
    utiliser une permission spécifique de
    administration/permissions.py.
    """

    message = (
        "Accès réservé à "
        "l'administrateur principal."
    )

    def has_permission(self, request, view):

        return _admin_principal(
            request.user
        )


class IsManager(BasePermission):
    """
    Manager actif et vérifié.
    """

    message = (
        "Accès réservé au rôle manager."
    )

    def has_permission(self, request, view):

        return _has_business_role(
            request.user,
            ROLE_MANAGER,
        )


class IsVendor(BasePermission):
    """
    Vendeur actif, vérifié et rattaché
    à une bijouterie.
    """

    message = (
        "Accès réservé au rôle vendeur."
    )

    def has_permission(self, request, view):

        return _has_business_role(
            request.user,
            ROLE_VENDOR,
        )


class IsCashierOnly(BasePermission):
    """
    Caissier actif, vérifié et rattaché
    à une bijouterie.
    """

    message = (
        "Accès réservé au rôle caissier."
    )

    def has_permission(self, request, view):

        return _has_business_role(
            request.user,
            ROLE_CASHIER,
        )


class IsBuyer(BasePermission):
    """
    Responsable des rachats actif et vérifié.
    """

    message = (
        "Accès réservé au responsable des rachats."
    )

    def has_permission(self, request, view):

        return _has_business_role(
            request.user,
            ROLE_BUYER,
        )


# ============================================================
# 2. PERMISSIONS COMBINÉES
# ============================================================

class IsAdminOrManager(BasePermission):
    """
    Administrateur principal ou manager vérifié.
    """

    message = (
        "Accès réservé aux administrateurs "
        "principaux ou managers autorisés."
    )

    def has_permission(self, request, view):

        return _has_business_role(
            request.user,
            ROLE_ADMIN,
            ROLE_MANAGER,
        )


class IsAdminManagerVendor(BasePermission):
    """
    Administrateur principal, manager ou vendeur.
    """

    message = (
        "Accès réservé aux administrateurs principaux, "
        "managers ou vendeurs autorisés."
    )

    def has_permission(self, request, view):

        return _has_business_role(
            request.user,
            ROLE_ADMIN,
            ROLE_MANAGER,
            ROLE_VENDOR,
        )


class IsAdminOrManagerOrVendor(
    IsAdminManagerVendor
):
    """
    Alias historique.

    Conservé pour garantir la compatibilité
    avec les anciennes vues.
    """

    pass


class IsAdminManagerVendorCashier(BasePermission):
    """
    Administrateur principal, manager,
    vendeur ou caissier.
    """

    message = (
        "Accès réservé aux administrateurs principaux, "
        "managers, vendeurs ou caissiers autorisés."
    )

    def has_permission(self, request, view):

        return _has_business_role(
            request.user,
            ROLE_ADMIN,
            ROLE_MANAGER,
            ROLE_VENDOR,
            ROLE_CASHIER,
        )


class IsAdminManagerBuyer(BasePermission):
    """
    Administrateur principal, manager
    ou responsable des rachats.
    """

    message = (
        "Accès réservé aux administrateurs principaux, "
        "managers ou responsables des rachats."
    )

    def has_permission(self, request, view):

        return _has_business_role(
            request.user,
            ROLE_ADMIN,
            ROLE_MANAGER,
            ROLE_BUYER,
        )


# ============================================================
# 3. PERMISSIONS ADMINISTRATIVES SPÉCIFIQUES
# ============================================================

class CanManageBijouteries(BasePermission):
    """
    Administrateur principal ou secondaire
    possédant peut_gerer_bijouteries=True.

    Ne donne pas automatiquement accès
    aux opérations financières.
    """

    message = (
        "Vous n'êtes pas autorisé "
        "à gérer les bijouteries."
    )

    def has_permission(self, request, view):

        return _admin_can_manage_bijouteries(
            request.user
        )


class CanManageStaff(BasePermission):
    """
    Administrateur principal ou secondaire
    possédant peut_gerer_staff=True.

    Cette permission concerne uniquement
    les profils staff non administrateurs.
    """

    message = (
        "Vous n'êtes pas autorisé "
        "à gérer le personnel."
    )

    def has_permission(self, request, view):

        return _admin_can_manage_staff(
            request.user
        )


class CanManageReferentiel(BasePermission):
    """
    Administrateur principal ou secondaire
    possédant peut_gerer_referentiel=True.

    Cette permission concerne uniquement
    la gestion du référentiel des produits.

    Elle ne donne pas automatiquement accès
    aux stocks, aux achats, aux ventes,
    aux finances ou à l'e-commerce.
    """

    message = (
        "Vous n'êtes pas autorisé "
        "à gérer le référentiel."
    )

    def has_permission(self, request, view):

        return _admin_can_manage_referentiel(
            request.user
        )


class CanViewFinances(BasePermission):
    """
    Administrateur principal ou secondaire
    possédant peut_voir_finances=True.

    Lecture uniquement.
    """

    message = (
        "Vous n'êtes pas autorisé "
        "à consulter les finances."
    )

    def has_permission(self, request, view):

        if request.method not in SAFE_METHODS:

            return False

        return _admin_can_view_finances(
            request.user
        )


# ============================================================
# 4. PERMISSION — CRÉATION D'UNE VENTE
# ============================================================

class CanCreateSale(BasePermission):
    """
    Autorise :

    - Administrateur principal.
    - Manager actif/vérifié.
    - Vendeur actif/vérifié.

    Refuse :

    - Administrateur secondaire.
    - Caissier.
    - Acheteur.
    """

    message = (
        "Vous n'êtes pas autorisé "
        "à créer une vente."
    )

    def has_permission(self, request, view):

        return _has_business_role(
            request.user,
            ROLE_ADMIN,
            ROLE_MANAGER,
            ROLE_VENDOR,
        )


# ============================================================
# 5. PERMISSION — PAIEMENT D'UNE FACTURE
# ============================================================

class CanProcessInvoicePayment(BasePermission):
    """
    Autorise l'encaissement d'une facture :

    - Administrateur principal.
    - Manager actif/vérifié.
    - Caissier actif/vérifié.

    L'autorisation de consultation financière
    d'un administrateur secondaire ne permet
    pas d'encaisser une facture.
    """

    message = (
        "Vous n'êtes pas autorisé "
        "à enregistrer un paiement."
    )

    def has_permission(self, request, view):

        return _has_business_role(
            request.user,
            *ALLOWED_PAYMENT_ROLES,
        )


# ============================================================
# 6. HELPER — BIJOUTERIE D'UN OBJET
# ============================================================

def _get_object_bijouterie(
    view,
    obj,
):
    """
    Récupère la bijouterie portée par un objet.

    Exemples :

        bijouterie_field = "bijouterie_id"

        bijouterie_field = "bijouterie"

        bijouterie_field = "vente.bijouterie_id"

        bijouterie_field = "stock.bijouterie_id"
    """

    field = getattr(
        view,
        "bijouterie_field",
        "bijouterie_id",
    )

    if (
        not isinstance(field, str)
        or not field.strip()
    ):

        return None

    value = obj

    for part in field.split("."):

        if not part:

            return None

        value = getattr(
            value,
            part,
            None,
        )

        if value is None:

            return None

    bijouterie_id = getattr(
        value,
        "pk",
        value,
    )

    if bijouterie_id is None:

        return None

    return bijouterie_id


# ============================================================
# 7. PERMISSION OBJET — ACCÈS BIJOUTERIE
# ============================================================

class HasBijouterieAccess(BasePermission):
    """
    Vérifie qu'un objet appartient à une
    bijouterie accessible à l'utilisateur.

    La source du périmètre est :

        user_has_bijouterie_access()

    Cette permission doit être associée
    à une permission métier.
    """

    message = (
        "Vous n'avez pas accès "
        "à cette bijouterie."
    )

    def has_permission(self, request, view):

        return _user_is_authenticated(
            request.user
        )

    def has_object_permission(
        self,
        request,
        view,
        obj,
    ):

        user = request.user

        if not _user_is_authenticated(user):

            return False

        bijouterie_id = _get_object_bijouterie(
            view,
            obj,
        )

        if bijouterie_id is None:

            return False

        return user_has_bijouterie_access(
            user,
            bijouterie_id,
        )


# ============================================================
# 8. PERMISSION OBJET — MÊME BIJOUTERIE
# ============================================================

class IsSameBijouterieOrAdmin(
    HasBijouterieAccess
):
    """
    Alias historique de la permission objet.

    Aucun contournement automatique
    pour ROLE_ADMIN.

    Les administrateurs sont également soumis
    au périmètre défini dans backend/bijouteries.py.
    """

    message = (
        "Vous n'êtes pas autorisé à accéder "
        "aux données de cette bijouterie."
    )


# ============================================================
# 9. PERMISSIONS — COMPTE DÉPÔT
# ============================================================

class IsManagerOrCashier(BasePermission):
    """
    Manager actif/vérifié ou caissier
    actif/vérifié.
    """

    message = (
        "Accès réservé aux managers "
        "et aux caissiers autorisés."
    )

    def has_permission(self, request, view):

        return _has_business_role(
            request.user,
            ROLE_MANAGER,
            ROLE_CASHIER,
        )


class IsAdminOrManagerOrCashier(BasePermission):
    """
    Autorise :

    - Administrateur principal.
    - Manager actif/vérifié.
    - Caissier actif/vérifié.

    Utilisable pour les opérations de
    compte dépôt et d'encaissement.
    """

    message = (
        "Accès réservé aux administrateurs principaux, "
        "managers et caissiers autorisés."
    )

    def has_permission(self, request, view):

        return _has_business_role(
            request.user,
            ROLE_ADMIN,
            ROLE_MANAGER,
            ROLE_CASHIER,
        )


# ============================================================
# 10. CONSULTATION DES OPÉRATIONS FINANCIÈRES
# ============================================================

class CanViewPaymentOperations(BasePermission):
    """
    Autorise la consultation financière :

    - Administrateur principal.
    - Administrateur secondaire autorisé.
    - Manager actif/vérifié.
    - Caissier actif/vérifié.
    - Vendeur actif/vérifié.

    Lecture uniquement.

    Les vues doivent filtrer les opérations
    selon le périmètre réel de l'utilisateur.
    """

    message = (
        "Vous n'êtes pas autorisé à consulter "
        "les opérations financières."
    )

    def has_permission(self, request, view):

        if request.method not in SAFE_METHODS:

            return False

        return _has_business_role(
            request.user,
            ROLE_ADMIN,
            ROLE_MANAGER,
            ROLE_CASHIER,
            ROLE_VENDOR,
            admin_checker=(
                _admin_can_view_finances
            ),
        )


# ============================================================
# 11. CRÉATION D'UNE RÉPARATION
# ============================================================

class CanCreateReparation(BasePermission):
    """
    Autorise :

    - Administrateur principal.
    - Manager vérifié avec bijouterie.
    - Vendeur vérifié avec bijouterie.

    Les caissiers, acheteurs et administrateurs
    secondaires sont exclus.
    """

    message = (
        "Vous n'êtes pas autorisé "
        "à créer une réparation."
    )

    def has_permission(self, request, view):

        return _has_business_role(
            request.user,
            ROLE_ADMIN,
            ROLE_MANAGER,
            ROLE_VENDOR,
            require_manager_bijouterie=True,
        )


# ============================================================
# 12. CONSULTATION DES RÉPARATIONS
# ============================================================

class CanViewReparation(BasePermission):
    """
    Autorise :

    - Administrateur principal.
    - Manager vérifié avec bijouterie.
    - Vendeur vérifié avec bijouterie.
    - Caissier vérifié avec bijouterie.

    Lecture uniquement.
    """

    message = (
        "Vous n'êtes pas autorisé "
        "à consulter les réparations."
    )

    def has_permission(self, request, view):

        if request.method not in SAFE_METHODS:

            return False

        return _has_business_role(
            request.user,
            ROLE_ADMIN,
            ROLE_MANAGER,
            ROLE_VENDOR,
            ROLE_CASHIER,
            require_manager_bijouterie=True,
        )


# ============================================================
# 13. TICKET DE DÉPÔT DE RÉPARATION
# ============================================================

class CanViewReparationDepositTicket(
    CanViewReparation
):
    """
    Autorise la consultation du ticket
    de dépôt PDF A5.

    - Administrateur principal.
    - Manager vérifié.
    - Vendeur vérifié.

    Caissier et acheteur exclus.
    """

    message = (
        "Vous n'êtes pas autorisé à consulter "
        "le ticket de dépôt de cette réparation."
    )

    def has_permission(self, request, view):

        if not super().has_permission(
            request,
            view,
        ):

            return False

        return get_role_name(
            request.user
        ) in {
            ROLE_ADMIN,
            ROLE_MANAGER,
            ROLE_VENDOR,
        }


# ============================================================
# 14. ENCAISSEMENT D'UNE RÉPARATION
# ============================================================

class CanProcessReparationPayment(BasePermission):
    """
    Autorise :

    - Administrateur principal.
    - Manager vérifié avec bijouterie.
    - Caissier vérifié avec bijouterie.

    Les vendeurs, acheteurs et administrateurs
    secondaires sont exclus.
    """

    message = (
        "Vous n'êtes pas autorisé à encaisser "
        "le paiement d'une réparation."
    )

    def has_permission(self, request, view):

        if request.method not in {
            "POST",
            "OPTIONS",
        }:

            return False

        return _has_business_role(
            request.user,
            ROLE_ADMIN,
            ROLE_MANAGER,
            ROLE_CASHIER,
            require_manager_bijouterie=True,
        )


# ============================================================
# 15. REÇU DE PAIEMENT D'UNE RÉPARATION
# ============================================================

class CanViewReparationPaymentReceipt(
    BasePermission
):
    """
    Autorise la consultation du reçu :

    - Administrateur principal.
    - Administrateur secondaire autorisé
      à consulter les finances.
    - Manager vérifié avec bijouterie.
    - Caissier vérifié avec bijouterie.

    Lecture uniquement.
    """

    message = (
        "Vous n'êtes pas autorisé à consulter "
        "le reçu de paiement de cette réparation."
    )

    def has_permission(self, request, view):

        if request.method not in SAFE_METHODS:

            return False

        return _has_business_role(
            request.user,
            ROLE_ADMIN,
            ROLE_MANAGER,
            ROLE_CASHIER,
            admin_checker=(
                _admin_can_view_finances
            ),
            require_manager_bijouterie=True,
        )
        

# ============================================================
# CONSULTATION DU SOLDE COMPTE DÉPÔT
# ============================================================

class CanViewCompteDepotSolde(BasePermission):
    """
    Autorise la consultation du solde d'un compte dépôt.

    Rôles autorisés :
    - Administrateur principal.
    - Administrateur secondaire.
    - Manager.
    - Vendeur.
    - Caissier.

    Les restrictions par bijouterie sont vérifiées
    dans la vue.
    """

    message = (
        "Vous n'êtes pas autorisé à consulter "
        "le solde d'un compte dépôt."
    )

    def has_permission(self, request, view):

        return _has_business_role(
            request.user,
            ROLE_ADMIN,
            ROLE_MANAGER,
            ROLE_VENDOR,
            ROLE_CASHIER,
            admin_checker=_admin_actif,
        )
        
    
    