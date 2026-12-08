# inventory/services/inventory_adjustment_service.py

from __future__ import annotations

from functools import partial

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from backend.bijouteries import get_user_bijouteries
from backend.roles import ROLE_ADMIN, ROLE_MANAGER, get_role_name
from e_commerce.services.disponibilite_service import \
    synchroniser_disponibilite_produit
from inventory.models import Bucket, MovementType
from inventory.services.inventory_movement_service import log_move
from stock.models import Stock

# ============================================================
# TYPES D'AJUSTEMENT
# ============================================================

ADJUSTMENT_POSITIVE = "positive"
ADJUSTMENT_NEGATIVE = "negative"

# ============================================================
# VÉRIFICATION DES AUTORISATIONS D'AJUSTEMENT
# ============================================================

def verifier_autorisations_ajustement(
    *,
    user,
    bijouterie_id: int,
) -> None:
    """
    Vérifie les autorisations d'ajustement du stock.

    Cette fonction est utilisée pour :
    - Une nouvelle opération d'ajustement.
    - La répétition d'une requête idempotente.
    """

    # ========================================================
    # 1. AUTHENTIFICATION
    # ========================================================

    if (
        not user
        or not user.is_authenticated
        or not user.is_active
    ):
        raise PermissionDenied(
            "Utilisateur non autorisé."
        )

    # ========================================================
    # 2. CONTRÔLE DU RÔLE
    # ========================================================

    role = get_role_name(user)

    if role not in (
        ROLE_ADMIN,
        ROLE_MANAGER,
    ):
        raise PermissionDenied(
            "Vous ne pouvez pas ajuster le stock."
        )

    # ========================================================
    # 3. VÉRIFICATION DU MANAGER
    # ========================================================

    if role == ROLE_MANAGER:

        manager = getattr(
            user,
            "staff_manager_profile",
            None,
        )

        if not manager or not manager.verifie:
            raise PermissionDenied(
                "Profil manager non vérifié."
            )

    # ========================================================
    # 4. ACCÈS À LA BIJOUTERIE
    # ========================================================

    bijouteries = get_user_bijouteries(user)

    if not bijouteries.filter(
        pk=bijouterie_id,
    ).exists():
        raise PermissionDenied(
            "Vous n'avez pas accès à cette bijouterie."
        )

# ============================================================
# SERVICE D'AJUSTEMENT DU STOCK MAGASIN
# ============================================================

@transaction.atomic
def adjust_stock(
    *,
    bijouterie_id: int,
    produit_line_id: int,
    type_ajustement: str,
    quantite: int,
    reason: str,
    user,
) -> dict:
    """
    Ajuste le stock physique d'une bijouterie.

    Ajustement positif :
        EXTERNAL -> BIJOUTERIE

    Ajustement négatif :
        BIJOUTERIE -> EXTERNAL

    Garanties :
    - Stock magasin uniquement.
    - ProduitLine.quantite reste immuable.
    - VendorStock reste inchangé.
    - Aucun stock négatif.
    - Mouvement ADJUSTMENT verrouillé.
    - Synchronisation e-commerce après commit.
    """

    # ========================================================
    # 1. AUTORISATIONS
    # ========================================================

    verifier_autorisations_ajustement(
        user=user,
        bijouterie_id=bijouterie_id,
    )

    if (
        not user
        or not user.is_authenticated
        or not user.is_active
    ):
        raise PermissionDenied(
            "Utilisateur non autorisé."
        )

    role = get_role_name(user)

    if role not in (
        ROLE_ADMIN,
        ROLE_MANAGER,
    ):
        raise PermissionDenied(
            "Vous ne pouvez pas ajuster le stock."
        )

    if role == ROLE_MANAGER:
        manager = getattr(
            user,
            "staff_manager_profile",
            None,
        )

        if not manager or not manager.verifie:
            raise PermissionDenied(
                "Profil manager non vérifié."
            )

    bijouteries = get_user_bijouteries(user)

    if not bijouteries.filter(
        pk=bijouterie_id,
    ).exists():
        raise PermissionDenied(
            "Vous n'avez pas accès à cette bijouterie."
        )

    # ========================================================
    # 2. VALIDATION DES DONNÉES
    # ========================================================

    if type_ajustement not in (
        ADJUSTMENT_POSITIVE,
        ADJUSTMENT_NEGATIVE,
    ):
        raise ValidationError({
            "type_ajustement": (
                "Le type doit être positive ou negative."
            )
        })

    if (
        isinstance(quantite, bool)
        or not isinstance(quantite, int)
        or quantite <= 0
    ):
        raise ValidationError({
            "quantite": (
                "La quantité doit être un entier "
                "strictement positif."
            )
        })

    if not isinstance(reason, str) or not reason.strip():
        raise ValidationError({
            "reason": (
                "La justification est obligatoire."
            )
        })

    reason = reason.strip()

    # ========================================================
    # 3. VERROUILLAGE DU STOCK MAGASIN
    # ========================================================

    stock = (
        Stock.objects
        .select_for_update()
        .select_related(
            "bijouterie",
            "produit_line",
            "produit_line__produit",
            "produit_line__lot",
            "produit_line__lot__achat",
        )
        .filter(
            bijouterie_id=bijouterie_id,
            produit_line_id=produit_line_id,
        )
        .first()
    )

    if stock is None:
        raise ValidationError({
            "stock": (
                "Aucun stock correspondant à cette "
                "ProduitLine dans cette bijouterie."
            )
        })

    produit_line = stock.produit_line
    produit = produit_line.produit
    lot = produit_line.lot

    stock_avant = stock.en_stock

    # ========================================================
    # 4. CALCUL DE L'AJUSTEMENT
    # ========================================================

    if type_ajustement == ADJUSTMENT_POSITIVE:

        variation = quantite

        src_bucket = Bucket.EXTERNAL
        dst_bucket = Bucket.BIJOUTERIE

        src_bijouterie_id = None
        dst_bijouterie_id = bijouterie_id

    else:

        if quantite > stock_avant:
            raise ValidationError({
                "quantite": (
                    "Stock magasin insuffisant. "
                    f"Disponible : {stock_avant}."
                )
            })

        variation = -quantite

        src_bucket = Bucket.BIJOUTERIE
        dst_bucket = Bucket.EXTERNAL

        src_bijouterie_id = bijouterie_id
        dst_bijouterie_id = None

    stock_apres = stock_avant + variation

    # ========================================================
    # 5. MISE À JOUR DU STOCK MAGASIN
    # ========================================================

    updated = (
        Stock.objects
        .filter(pk=stock.pk)
        .update(
            en_stock=F("en_stock") + variation,
            updated_at=timezone.now(),
        )
    )

    if updated != 1:
        raise ValidationError({
            "stock": (
                "Impossible de modifier le stock."
            )
        })

    # ========================================================
    # 6. ENREGISTREMENT DU MOUVEMENT
    # ========================================================

    movement = log_move(
        produit=produit,
        produit_line=produit_line,
        lot=lot,
        achat=lot.achat,

        qty=quantite,

        movement_type=MovementType.ADJUSTMENT,

        src_bucket=src_bucket,
        dst_bucket=dst_bucket,

        src_bijouterie_id=src_bijouterie_id,
        dst_bijouterie_id=dst_bijouterie_id,

        reason=reason,
        user=user,
        lock=True,
    )

    # ========================================================
    # 7. SYNCHRONISATION E-COMMERCE
    # ========================================================

    transaction.on_commit(
        partial(
            synchroniser_disponibilite_produit,
            produit_id=produit.pk,
        ),
        robust=True,
    )

    # ========================================================
    # 8. RÉSULTAT
    # ========================================================

    return {
        "movement_id": movement.pk,
        "movement_type": movement.movement_type,

        "bijouterie_id": bijouterie_id,
        "bijouterie_nom": stock.bijouterie.nom,

        "produit_id": produit.pk,
        "produit_nom": produit.nom,
        "produit_line_id": produit_line.pk,

        "type_ajustement": type_ajustement,
        "quantite": quantite,
        "variation": variation,

        "stock_initial": produit_line.quantite,
        "stock_magasin_avant": stock_avant,
        "stock_magasin_apres": stock_apres,

        "reason": reason,
        "is_locked": movement.is_locked,
        "occurred_at": movement.occurred_at,
    }
    

