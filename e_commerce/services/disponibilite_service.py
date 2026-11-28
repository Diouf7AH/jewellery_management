from django.db.models import Sum

from stock.models import Stock


def get_stocks_ecommerce(ecommerce_produit):
    """
    Retourne uniquement les stocks magasin
    autorisés à la vente en ligne.

    Les stocks affectés aux vendeurs sont exclus.
    """

    return (
        Stock.objects
        .filter(
            produit_line__produit_id=(
                ecommerce_produit.produit_id
            ),
            bijouterie__in=(
                ecommerce_produit.bijouteries.all()
            ),
            en_stock__gt=0,
        )
        .select_related(
            "produit_line",
            "bijouterie",
        )
    )


def get_quantite_stock_magasin(ecommerce_produit):
    """
    Calcule la quantité totale en magasin
    avant déduction des réservations éventuelles.
    """

    resultat = get_stocks_ecommerce(
        ecommerce_produit
    ).aggregate(
        total=Sum("en_stock")
    )

    return resultat["total"] or 0

