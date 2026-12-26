# store/services/produit_stock_service.py

from __future__ import annotations

from django.db.models import (BigIntegerField, F, OuterRef, Q, Subquery, Sum,
                              Value)
from django.db.models.functions import Coalesce
from django.utils import timezone

from inventory.models import Bucket, InventoryMovement, MovementType
from stock.models import EcommerceStock, Stock, VendorStock

# ============================================================
# UTILITAIRE — CALCUL DES QUANTITÉS
# ============================================================

def _total_quantite(
    queryset,
    group_field,
    expression,
):
    """
    Calcule une quantité totale par produit.

    Les sous-requêtes indépendantes évitent
    les doubles comptages liés aux jointures SQL.
    """

    subquery = (
        queryset
        .order_by()
        .values(group_field)
        .annotate(
            total=Sum(
                expression,
                output_field=BigIntegerField(),
            ),
        )
        .values("total")[:1]
    )

    return Coalesce(
        Subquery(
            subquery,
            output_field=BigIntegerField(),
        ),
        Value(0),
        output_field=BigIntegerField(),
    )


# ============================================================
# CALCUL DES VENTES ANNUELLES
# ============================================================

def _ventes_annuelles(
    *,
    bijouterie_ids,
    annee,
    vendor_id=None,
):
    """
    Calcule les quantités vendues pendant une année.

    Seules les sorties définitives SALE_OUT
    avec stock consommé sont comptabilisées.
    """

    mouvements = InventoryMovement.objects.filter(
        produit_id=OuterRef("pk"),
        movement_type=MovementType.SALE_OUT,
        stock_consumed=True,
        src_bijouterie_id__in=bijouterie_ids,
        occurred_at__year=annee,
    )

    if vendor_id is not None:

        mouvements = mouvements.filter(
            vendor_id=vendor_id,
            src_bucket=Bucket.VENDOR,
        )

    return _total_quantite(
        mouvements,
        "produit_id",
        "qty",
    )


# ============================================================
# STOCKS ADMINISTRATEUR ET MANAGER
# ============================================================

def annoter_stocks_produits(
    queryset,
    *,
    bijouterie_ids,
    annee=None,
):
    """
    Ajoute dynamiquement les stocks et les ventes
    annuelles à un queryset Produit.

    Stocks :
        - stock_magasin
        - stock_vendeur
        - stock_ecommerce
        - stock_total

    Ventes :
        - quantite_vendue_annee
        - annee

    Les stocks restent actuels quelle que soit
    l'année sélectionnée.

    Les bijouteries autorisées sont déterminées
    préalablement par la vue.
    """

    if annee is None:
        annee = timezone.localdate().year

    # ========================================================
    # 1. STOCK MAGASIN
    # ========================================================

    stock_magasin = Stock.objects.filter(
        produit_line__produit_id=OuterRef("pk"),
        bijouterie_id__in=bijouterie_ids,
    )

    # ========================================================
    # 2. STOCK VENDEURS
    # ========================================================

    stock_vendeur = VendorStock.objects.filter(
        produit_line__produit_id=OuterRef("pk"),
        bijouterie_id__in=bijouterie_ids,
    )

    # ========================================================
    # 3. STOCK E-COMMERCE
    # ========================================================

    stock_ecommerce = EcommerceStock.objects.filter(
        produit_line__produit_id=OuterRef("pk"),
        bijouterie_id__in=bijouterie_ids,
    )

    # ========================================================
    # 4. ANNOTATION DES STOCKS ET VENTES
    # ========================================================

    queryset = queryset.annotate(

        stock_magasin=_total_quantite(
            stock_magasin,
            "produit_line__produit_id",
            "en_stock",
        ),

        stock_vendeur=_total_quantite(
            stock_vendeur,
            "produit_line__produit_id",
            F("quantite_allouee")
            - F("quantite_vendue"),
        ),

        stock_ecommerce=_total_quantite(
            stock_ecommerce,
            "produit_line__produit_id",
            F("quantite_allouee")
            - F("quantite_vendue"),
        ),

        quantite_vendue_annee=_ventes_annuelles(
            bijouterie_ids=bijouterie_ids,
            annee=annee,
        ),

        annee=Value(annee),
    )

    # ========================================================
    # 5. CALCUL DU STOCK TOTAL
    # ========================================================

    return queryset.annotate(
        stock_total=(
            F("stock_magasin")
            + F("stock_vendeur")
            + F("stock_ecommerce")
        ),
    )


# ============================================================
# STOCK PERSONNEL DU VENDEUR
# ============================================================

def annoter_stocks_vendeur(
    queryset,
    *,
    vendor_id,
    bijouterie_id,
    annee=None,
):
    """
    Ajoute uniquement le stock personnel du vendeur
    et ses ventes de l'année en cours.

    VendorStock.quantite_vendue reste inchangé
    dans la base de données.
    """

    # ========================================================
    # 1. ANNÉE EN COURS
    # ========================================================

    annee_actuelle = timezone.localdate().year

    if annee is not None and annee != annee_actuelle:
        raise ValueError(
            "Le vendeur ne peut consulter que "
            "les ventes de l'année en cours."
        )

    annee = annee_actuelle

    # ========================================================
    # 2. STOCK PERSONNEL DU VENDEUR
    # ========================================================

    stock_vendeur = VendorStock.objects.filter(
        produit_line__produit_id=OuterRef("pk"),
        vendor_id=vendor_id,
        bijouterie_id=bijouterie_id,
    )

    # ========================================================
    # 3. ANNOTATION DU STOCK ET DES VENTES
    # ========================================================

    queryset = queryset.annotate(

        stock_disponible=_total_quantite(
            stock_vendeur,
            "produit_line__produit_id",
            F("quantite_allouee")
            - F("quantite_vendue"),
        ),

        quantite_vendue_annee=_ventes_annuelles(
            bijouterie_ids=[bijouterie_id],
            annee=annee,
            vendor_id=vendor_id,
        ),

        annee=Value(annee),
    )

    # ========================================================
    # 4. PRODUITS VISIBLES PAR LE VENDEUR
    # ========================================================

    return queryset.filter(
        Q(stock_disponible__gt=0)
        | Q(quantite_vendue_annee__gt=0)
    )

# ============================================================
# CALCUL DES TOTAUX AVANT PAGINATION
# ============================================================

def calculer_totaux_produits(
    queryset,
    *,
    is_vendor=False,
):
    """
    Calcule les totaux des produits filtrés
    avant pagination.

    Utilise des alias distincts pour éviter
    les conflits avec les annotations SQL.
    """

    if is_vendor:

        champs = (
            "stock_disponible",
            "quantite_vendue_annee",
        )

    else:

        champs = (
            "stock_magasin",
            "stock_vendeur",
            "stock_ecommerce",
            "stock_total",
            "quantite_vendue_annee",
        )

    aggregations = {
        f"total_{champ}": Coalesce(
            Sum(
                champ,
                output_field=BigIntegerField(),
            ),
            Value(0),
            output_field=BigIntegerField(),
        )
        for champ in champs
    }

    resultats = queryset.aggregate(
        **aggregations,
    )

    return {
        champ: resultats[f"total_{champ}"]
        for champ in champs
    }