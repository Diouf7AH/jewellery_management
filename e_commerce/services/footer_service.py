from django.db.models import Prefetch

from e_commerce.models import (EcommerceCollection, EcommerceFooter,
                               EcommerceFooterLien)


def get_footer_actif():
    """
    Retourne la configuration active
    du footer avec ses liens publics.
    """

    liens_actifs = (
        EcommerceFooterLien.objects
        .filter(active=True)
        .order_by(
            "ordre_affichage",
            "pk",
        )
    )

    return (
        EcommerceFooter.objects
        .filter(
            singleton_key=1,
            active=True,
        )
        .select_related("bijouterie")
        .prefetch_related(
            Prefetch(
                "liens",
                queryset=liens_actifs,
                to_attr="liens_actifs",
            )
        )
        .first()
    )


def get_collections_footer():

    return (
        EcommerceCollection.objects
        .filter(
            active=True,
            afficher_footer=True,
        )
        .order_by(
            "ordre_affichage",
            "pk",
        )
    )
    
    