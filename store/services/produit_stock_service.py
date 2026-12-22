from __future__ import annotations

from django.db.models import F, IntegerField, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce

from stock.models import EcommerceStock, Stock, VendorStock

# ============================================================
# ANNOTATION DES STOCKS PAR PRODUIT
# ============================================================

def annoter_stocks_produits(
    queryset,
    *,
    bijouterie_ids,
):
    """
    Ajoute dynamiquement les stocks à un queryset Produit.

    Stocks calculés :
        - stock_magasin
        - stock_vendeur
        - stock_ecommerce
        - stock_total

    Les quantités sont limitées aux bijouteries
    autorisées, déterminées préalablement par la vue.

    Les sous-requêtes indépendantes évitent
    les doubles comptages liés aux jointures SQL.
    """

    # ========================================================
    # 1. STOCK MAGASIN
    # ========================================================

    stock_magasin = (
        Stock.objects
        .filter(
            produit_line__produit_id=OuterRef("pk"),
            bijouterie_id__in=bijouterie_ids,
        )
        .order_by()
        .values("produit_line__produit_id")
        .annotate(
            total=Sum("en_stock"),
        )
        .values("total")[:1]
    )

    # ========================================================
    # 2. STOCK VENDEURS
    # ========================================================

    stock_vendeur = (
        VendorStock.objects
        .filter(
            produit_line__produit_id=OuterRef("pk"),
            bijouterie_id__in=bijouterie_ids,
        )
        .order_by()
        .values("produit_line__produit_id")
        .annotate(
            total=Sum(
                F("quantite_allouee")
                - F("quantite_vendue"),
                output_field=IntegerField(),
            ),
        )
        .values("total")[:1]
    )

    # ========================================================
    # 3. STOCK E-COMMERCE
    # ========================================================

    stock_ecommerce = (
        EcommerceStock.objects
        .filter(
            produit_line__produit_id=OuterRef("pk"),
            bijouterie_id__in=bijouterie_ids,
        )
        .order_by()
        .values("produit_line__produit_id")
        .annotate(
            total=Sum(
                F("quantite_allouee")
                - F("quantite_vendue"),
                output_field=IntegerField(),
            ),
        )
        .values("total")[:1]
    )

    # ========================================================
    # 4. ANNOTATION DES TROIS STOCKS
    # ========================================================

    queryset = queryset.annotate(

        stock_magasin=Coalesce(
            Subquery(
                stock_magasin,
                output_field=IntegerField(),
            ),
            Value(0),
            output_field=IntegerField(),
        ),

        stock_vendeur=Coalesce(
            Subquery(
                stock_vendeur,
                output_field=IntegerField(),
            ),
            Value(0),
            output_field=IntegerField(),
        ),

        stock_ecommerce=Coalesce(
            Subquery(
                stock_ecommerce,
                output_field=IntegerField(),
            ),
            Value(0),
            output_field=IntegerField(),
        ),
    )

    # ========================================================
    # 5. CALCUL DU STOCK TOTAL
    # ========================================================

    queryset = queryset.annotate(
        stock_total=(
            F("stock_magasin")
            + F("stock_vendeur")
            + F("stock_ecommerce")
        ),
    )

    return queryset

