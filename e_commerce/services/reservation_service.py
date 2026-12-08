# e_commerce/services/reservation_service.py

from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from e_commerce.models import (CommandeEcommerce, CommandeEcommerceLigne,
                               EcommerceStockReservation)
from stock.models import Stock

# ============================================================
# 1. DURÉE DE RÉSERVATION
# ============================================================

def get_duree_reservation() -> timedelta:
    """
    Retourne la durée de réservation configurée
    dans settings.py.
    """

    minutes = getattr(
        settings,
        "ECOMMERCE_RESERVATION_DURATION_MINUTES",
        30,
    )

    if (
        isinstance(minutes, bool)
        or not isinstance(minutes, int)
        or minutes <= 0
    ):
        raise ImproperlyConfigured(
            "ECOMMERCE_RESERVATION_DURATION_MINUTES "
            "doit être un entier strictement positif."
        )

    return timedelta(minutes=minutes)


# ============================================================
# 2. QUANTITÉ RÉSERVÉE
# ============================================================

def get_quantite_reservee(
    *,
    stock_id: int,
    now=None,
) -> int:
    """
    Calcule la quantité actuellement réservée
    sur une ligne de stock magasin.

    Les réservations expirées, consommées ou
    libérées ne sont pas comptabilisées.
    """

    if now is None:
        now = timezone.now()

    resultat = (
        EcommerceStockReservation.objects
        .filter(
            stock_id=stock_id,
            status=(
                EcommerceStockReservation.STATUS_ACTIVE
            ),
            expires_at__gt=now,
        )
        .aggregate(
            total=Sum("quantite"),
        )
    )

    return resultat["total"] or 0


# ============================================================
# 3. QUANTITÉ LIBRE EN MAGASIN
# ============================================================

def get_quantite_stock_libre(
    *,
    stock: Stock,
    now=None,
) -> int:
    """
    Stock libre = stock physique - réservations actives.

    Pour une opération d'écriture, le stock doit
    préalablement être verrouillé avec
    select_for_update().
    """

    quantite_reservee = get_quantite_reservee(
        stock_id=stock.pk,
        now=now,
    )

    return max(
        0,
        stock.en_stock - quantite_reservee,
    )


# ============================================================
# 4. RÉSERVER LE STOCK D'UNE COMMANDE
# ============================================================

@transaction.atomic
def reserver_stock_commande(
    *,
    commande_id: int,
) -> dict:
    """
    Réserve toutes les lignes d'une commande e-commerce.

    Garanties recherchées :
    - Verrouillage de la commande.
    - Verrouillage des stocks magasin.
    - Contrôle des quantités disponibles.
    - Aucune double réservation.
    - Aucun renouvellement automatique.
    - Réservation atomique de toute la commande.
    - Aucune modification du stock physique.
    """

    # ========================================================
    # 4.1. VERROUILLER LA COMMANDE
    # ========================================================

    commande = (
        CommandeEcommerce.objects
        .select_for_update()
        .filter(
            pk=commande_id,
        )
        .first()
    )

    if commande is None:
        raise ValidationError(
            "Commande e-commerce introuvable."
        )

    if (
        commande.status
        != CommandeEcommerce.STATUS_PENDING
    ):
        raise ValidationError(
            "Seule une commande en attente "
            "peut réserver du stock."
        )

    # ========================================================
    # 4.2. RÉCUPÉRER LES LIGNES DE COMMANDE
    # ========================================================

    lignes = list(
        CommandeEcommerceLigne.objects
        .select_for_update()
        .filter(
            commande_id=commande.pk,
        )
        .order_by("pk")
    )

    if not lignes:
        raise ValidationError(
            "La commande ne contient aucun produit."
        )

    # ========================================================
    # 4.3. REGROUPER LES QUANTITÉS PAR LIGNE DE LOT
    # ========================================================

    quantites_demandees = defaultdict(int)

    for ligne in lignes:

        if (
            isinstance(ligne.quantite, bool)
            or not isinstance(ligne.quantite, int)
            or ligne.quantite <= 0
        ):
            raise ValidationError(
                "La quantité commandée doit être "
                "strictement positive."
            )

        quantites_demandees[
            ligne.produit_line_id
        ] += ligne.quantite

    produit_line_ids = sorted(
        quantites_demandees.keys()
    )

    # ========================================================
    # 4.4. VERROUILLER LES STOCKS MAGASIN
    # ========================================================

    stocks = list(
        Stock.objects
        .select_for_update()
        .filter(
            bijouterie_id=commande.bijouterie_id,
            produit_line_id__in=produit_line_ids,
        )
        .order_by("pk")
    )

    stocks_map = {
        stock.produit_line_id: stock
        for stock in stocks
    }

    # ========================================================
    # 4.5. VÉRIFIER L'EXISTENCE DES STOCKS
    # ========================================================

    for produit_line_id in produit_line_ids:

        if produit_line_id not in stocks_map:
            raise ValidationError(
                {
                    "stock": (
                        "Aucun stock magasin pour "
                        f"la ligne {produit_line_id}."
                    ),
                }
            )

    # ========================================================
    # 4.6. VÉRIFIER LA COHÉRENCE DES PRODUITS
    # ========================================================

    for ligne in lignes:

        stock = stocks_map[
            ligne.produit_line_id
        ]

        if (
            stock.produit_line.produit_id
            != ligne.produit_id
        ):
            raise ValidationError(
                "Le produit commandé ne correspond "
                "pas à la ligne de lot."
            )

    # ========================================================
    # 4.7. RECHERCHER LES RÉSERVATIONS EXISTANTES
    # ========================================================

    reservations_existantes = list(
        EcommerceStockReservation.objects
        .select_for_update()
        .filter(
            commande_ligne_id__in=[
                ligne.pk
                for ligne in lignes
            ],
        )
        .order_by("pk")
    )

    now = timezone.now()

    # ========================================================
    # 4.8. PROTECTION CONTRE LES DOUBLES RÉSERVATIONS
    # ========================================================

    if reservations_existantes:

        reservations_map = {
            reservation.commande_ligne_id: reservation
            for reservation in reservations_existantes
        }

        reservations_valides = (
            len(reservations_existantes)
            == len(lignes)
        )

        if reservations_valides:

            for ligne in lignes:

                reservation = reservations_map.get(
                    ligne.pk
                )

                stock = stocks_map[
                    ligne.produit_line_id
                ]

                if (
                    reservation is None
                    or reservation.status
                    != EcommerceStockReservation.STATUS_ACTIVE
                    or reservation.expires_at <= now
                    or reservation.stock_id != stock.pk
                    or reservation.quantite != ligne.quantite
                ):
                    reservations_valides = False
                    break

        dates_expiration = {
            reservation.expires_at
            for reservation in reservations_existantes
        }

        if (
            reservations_valides
            and len(dates_expiration) == 1
        ):
            return {
                "status": "success",
                "commande_id": commande.pk,
                "commande_uuid": str(commande.uuid),
                "reservations_creees": 0,
                "reservations_existantes": len(
                    reservations_existantes
                ),
                "quantite_totale_reservee": sum(
                    reservation.quantite
                    for reservation
                    in reservations_existantes
                ),
                "expires_at": (
                    reservations_existantes[0]
                    .expires_at
                ),
                "replayed": True,
            }

        raise ValidationError(
            "Cette commande possède déjà des "
            "réservations expirées, terminées "
            "ou incohérentes. "
            "Une nouvelle réservation automatique "
            "n'est pas autorisée."
        )

    # ========================================================
    # 4.9. VÉRIFIER TOUTES LES QUANTITÉS DISPONIBLES
    # ========================================================

    for produit_line_id in produit_line_ids:

        stock = stocks_map[
            produit_line_id
        ]

        quantite_demandee = quantites_demandees[
            produit_line_id
        ]

        stock_libre = get_quantite_stock_libre(
            stock=stock,
            now=now,
        )

        if quantite_demandee > stock_libre:

            raise ValidationError(
                {
                    "stock": (
                        "Stock libre insuffisant pour "
                        f"la ligne {produit_line_id}. "
                        f"Disponible : {stock_libre}, "
                        f"demandé : {quantite_demandee}."
                    ),
                }
            )

    # ========================================================
    # 4.10. CALCULER LA DATE D'EXPIRATION
    # ========================================================

    expires_at = (
        now + get_duree_reservation()
    )

    # ========================================================
    # 4.11. CRÉER LES RÉSERVATIONS
    # ========================================================

    reservations = []

    for ligne in lignes:

        stock = stocks_map[
            ligne.produit_line_id
        ]

        reservation = (
            EcommerceStockReservation.objects.create(
                commande_ligne=ligne,
                stock=stock,
                quantite=ligne.quantite,
                status=(
                    EcommerceStockReservation.STATUS_ACTIVE
                ),
                expires_at=expires_at,
            )
        )

        reservations.append(reservation)

    # ========================================================
    # 4.12. RÉSULTAT
    # ========================================================

    return {
        "status": "success",
        "commande_id": commande.pk,
        "commande_uuid": str(commande.uuid),
        "reservations_creees": len(
            reservations
        ),
        "reservations_existantes": 0,
        "quantite_totale_reservee": sum(
            reservation.quantite
            for reservation in reservations
        ),
        "expires_at": expires_at,
        "replayed": False,
    }
    
    

# ============================================================
# 5. TERMINER LES RÉSERVATIONS D'UNE COMMANDE
# ============================================================

@transaction.atomic
def _terminer_reservations_commande(
    *,
    commande_id: int,
    nouveau_statut: str,
) -> dict:
    """
    Termine les réservations actives d'une commande.

    Ne modifie jamais le stock physique.
    Ne libère jamais une réservation consommée.
    """

    # ========================================================
    # 5.1. VÉRIFIER LE STATUT DEMANDÉ
    # ========================================================

    if nouveau_statut not in (
        EcommerceStockReservation.STATUS_RELEASED,
        EcommerceStockReservation.STATUS_EXPIRED,
    ):
        raise ValidationError(
            "Statut de réservation non autorisé."
        )

    # ========================================================
    # 5.2. VERROUILLER LA COMMANDE
    # ========================================================

    commande = (
        CommandeEcommerce.objects
        .select_for_update()
        .filter(pk=commande_id)
        .first()
    )

    if commande is None:
        raise ValidationError(
            "Commande e-commerce introuvable."
        )

    if commande.status == CommandeEcommerce.STATUS_PAID:
        raise ValidationError(
            "Impossible de libérer les réservations "
            "d'une commande payée."
        )

    # ========================================================
    # 5.3. VÉRIFIER LE STATUT DE LA COMMANDE
    # ========================================================

    if (
        nouveau_statut
        == EcommerceStockReservation.STATUS_RELEASED
        and commande.status not in (
            CommandeEcommerce.STATUS_CANCELLED,
            CommandeEcommerce.STATUS_FAILED,
        )
    ):
        raise ValidationError(
            "La commande doit être annulée ou échouée "
            "avant la libération de ses réservations."
        )

    # ========================================================
    # 5.4. VERROUILLER LES LIGNES DE COMMANDE
    # ========================================================

    lignes = list(
        CommandeEcommerceLigne.objects
        .select_for_update()
        .filter(
            commande_id=commande.pk,
        )
        .order_by("pk")
    )

    ligne_ids = [
        ligne.pk
        for ligne in lignes
    ]

    # ========================================================
    # 5.5. IDENTIFIER LES STOCKS CONCERNÉS
    # ========================================================

    stock_ids = list(
        EcommerceStockReservation.objects
        .filter(
            commande_ligne_id__in=ligne_ids,
        )
        .order_by()
        .values_list(
            "stock_id",
            flat=True,
        )
        .distinct()
    )

    # ========================================================
    # 5.6. VERROUILLER LES STOCKS MAGASIN
    # ========================================================

    list(
        Stock.objects
        .select_for_update()
        .filter(
            pk__in=stock_ids,
        )
        .order_by("pk")
    )

    # ========================================================
    # 5.7. VERROUILLER LES RÉSERVATIONS
    # ========================================================

    reservations = list(
        EcommerceStockReservation.objects
        .select_for_update()
        .filter(
            commande_ligne_id__in=ligne_ids,
        )
        .order_by("pk")
    )

    now = timezone.now()

    # ========================================================
    # 5.8. PROTECTION DES RÉSERVATIONS CONSOMMÉES
    # ========================================================

    if any(
        reservation.status
        == EcommerceStockReservation.STATUS_CONSUMED
        for reservation in reservations
    ):
        raise ValidationError(
            "Cette commande possède une réservation "
            "déjà consommée."
        )

    # ========================================================
    # 5.9. SÉLECTIONNER LES RÉSERVATIONS ACTIVES
    # ========================================================

    reservations_actives = [
        reservation
        for reservation in reservations
        if reservation.status
        == EcommerceStockReservation.STATUS_ACTIVE
    ]

    # ========================================================
    # 5.10. CONTRÔLER L'EXPIRATION
    # ========================================================

    if (
        nouveau_statut
        == EcommerceStockReservation.STATUS_EXPIRED
    ):
        if any(
            reservation.expires_at > now
            for reservation in reservations_actives
        ):
            return {
                "status": "success",
                "commande_id": commande.pk,
                "reservations_modifiees": 0,
                "quantite_liberee": 0,
                "motif": "RESERVATION_NON_EXPIREE",
            }

    # ========================================================
    # 5.11. TERMINER LES RÉSERVATIONS
    # ========================================================

    quantite_liberee = 0

    for reservation in reservations_actives:

        reservation.status = nouveau_statut

        reservation.released_at = now

        reservation.save(
            update_fields=[
                "status",
                "released_at",
                "updated_at",
            ],
        )

        quantite_liberee += reservation.quantite

    # ========================================================
    # 5.12. RÉSULTAT
    # ========================================================

    return {
        "status": "success",
        "commande_id": commande.pk,
        "commande_uuid": str(commande.uuid),
        "statut_reservation": nouveau_statut,
        "reservations_modifiees": len(
            reservations_actives
        ),
        "quantite_liberee": quantite_liberee,
        "stock_physique_modifie": False,
    }
    
    


# ============================================================
# 6. LIBÉRER LES RÉSERVATIONS D'UNE COMMANDE
# ============================================================

def liberer_reservations_commande(
    *,
    commande_id: int,
) -> dict:
    """
    Libère les réservations d'une commande
    annulée ou définitivement échouée.

    Une deuxième exécution ne modifie pas
    les réservations déjà terminées.
    """

    return _terminer_reservations_commande(
        commande_id=commande_id,
        nouveau_statut=(
            EcommerceStockReservation.STATUS_RELEASED
        ),
    )
    


# ============================================================
# 7. EXPIRER LES RÉSERVATIONS D'UNE COMMANDE
# ============================================================

def expirer_reservations_commande(
    *,
    commande_id: int,
) -> dict:
    """
    Marque les réservations expirées d'une commande.

    Ne renouvelle jamais le délai.
    Ne modifie jamais le stock physique.
    """

    return _terminer_reservations_commande(
        commande_id=commande_id,
        nouveau_statut=(
            EcommerceStockReservation.STATUS_EXPIRED
        ),
    )
    
    

