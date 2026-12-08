# backend/bijouteries.py

from __future__ import annotations

from django.shortcuts import get_object_or_404

from backend.roles import (ROLE_ADMIN, ROLE_BUYER, ROLE_CASHIER, ROLE_MANAGER,
                           ROLE_VENDOR, get_role_name,
                           get_verified_administrator_profile)
from store.models import Bijouterie

# ============================================================
# 1. RÉCUPÉRATION DES BIJOUTERIES ACCESSIBLES
# ============================================================

def get_user_bijouteries(user):
    """
    Retourne les bijouteries accessibles par l'utilisateur.

    - Administrateur principal : toutes les bijouteries.
    - Administrateur secondaire : toutes les bijouteries,
      selon les permissions de l'opération concernée.
    - Manager : ses bijouteries.
    - Cashier : sa bijouterie.
    - Vendor : sa bijouterie.
    - Buyer : sa bijouterie.
    - Utilisateur simple : aucune bijouterie interne.

    Pendant la protection d'urgence, les administrateurs
    ne disposent d'aucun accès métier aux bijouteries.

    Les autres profils staff conservent leurs accès habituels.
    """

    # ========================================================
    # VÉRIFICATION DU COMPTE UTILISATEUR
    # ========================================================

    if (
        not user
        or not getattr(user, "is_authenticated", False)
        or not getattr(user, "is_active", False)
        or getattr(user, "pk", None) is None
    ):
        return Bijouterie.objects.none()

    role = get_role_name(user)

    # ========================================================
    # ADMINISTRATEURS
    # ========================================================

    if role == ROLE_ADMIN:

        administrator = (
            get_verified_administrator_profile(user)
        )

        if administrator is None:
            return Bijouterie.objects.none()

        # Import local pour limiter les dépendances
        # circulaires entre les modules.

        from administration.services.security_service import is_emergency_mode

        if is_emergency_mode():
            return Bijouterie.objects.none()

        return Bijouterie.objects.all().order_by(
            "nom",
            "pk",
        )

    # ========================================================
    # MANAGER
    # ========================================================

    if role == ROLE_MANAGER:

        manager = getattr(
            user,
            "staff_manager_profile",
            None,
        )

        if (
            not manager
            or not getattr(manager, "verifie", False)
        ):
            return Bijouterie.objects.none()

        return manager.bijouteries.all().order_by(
            "nom",
            "pk",
        )

    # ========================================================
    # CAISSIER
    # ========================================================

    if role == ROLE_CASHIER:

        cashier = getattr(
            user,
            "staff_cashier_profile",
            None,
        )

        if (
            not cashier
            or not getattr(cashier, "verifie", False)
            or not cashier.bijouterie_id
        ):
            return Bijouterie.objects.none()

        return Bijouterie.objects.filter(
            pk=cashier.bijouterie_id,
        )

    # ========================================================
    # VENDEUR
    # ========================================================

    if role == ROLE_VENDOR:

        vendor = getattr(
            user,
            "staff_vendor_profile",
            None,
        )

        if (
            not vendor
            or not getattr(vendor, "verifie", False)
            or not vendor.bijouterie_id
        ):
            return Bijouterie.objects.none()

        return Bijouterie.objects.filter(
            pk=vendor.bijouterie_id,
        )

    # ========================================================
    # BUYER
    # ========================================================

    if role == ROLE_BUYER:

        buyer = getattr(
            user,
            "staff_buyer_profile",
            None,
        )

        if (
            not buyer
            or not getattr(buyer, "verifie", False)
            or not buyer.bijouterie_id
        ):
            return Bijouterie.objects.none()

        return Bijouterie.objects.filter(
            pk=buyer.bijouterie_id,
        )

    # ========================================================
    # UTILISATEURS SIMPLES ET RÔLES NON AUTORISÉS
    # ========================================================

    return Bijouterie.objects.none()


# ============================================================
# 2. VÉRIFICATION DE L'ACCÈS À UNE BIJOUTERIE
# ============================================================

def user_has_bijouterie_access(
    user,
    bijouterie_id,
) -> bool:
    """
    Vérifie si l'utilisateur dispose d'un accès
    à une bijouterie déterminée.

    Cette fonction ne vérifie pas les permissions
    spécifiques de l'opération métier.
    """

    if bijouterie_id is None:
        return False

    if type(bijouterie_id) is bool:
        return False

    if isinstance(bijouterie_id, str):

        if not bijouterie_id.isdecimal():
            return False

        try:
            bijouterie_id = int(bijouterie_id)
        except ValueError:
            return False

    if type(bijouterie_id) is not int:
        return False

    if bijouterie_id <= 0:
        return False

    return get_user_bijouteries(user).filter(
        pk=bijouterie_id,
    ).exists()

# ============================================================
# RÉCUPÉRATION D'UNE BIJOUTERIE ACCESSIBLE
# ============================================================

def get_accessible_bijouterie(user, bijouterie_id):
    """
    Retourne une bijouterie accessible à l'utilisateur.

    Respecte les restrictions liées aux rôles,
    aux affectations et au mode d'urgence.
    """

    return get_object_or_404(
        get_user_bijouteries(user),
        pk=bijouterie_id,
    )