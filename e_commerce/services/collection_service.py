from django.db.models import Q
from django.utils import timezone

from e_commerce.models import EcommerceCollection, EcommerceProduit


def get_collections_actives():

    return EcommerceCollection.objects.filter(
        active=True,
    )


def get_collections_accueil():

    return get_collections_actives().filter(
        afficher_accueil=True,
    )


def get_collections_footer():

    return get_collections_actives().filter(
        afficher_footer=True,
    )


def get_produits_collection(collection):

    return (
        EcommerceProduit.objects
        .filter(
            active=True,
            date_publication__lte=timezone.now(),
        )
        .filter(
            Q(
                produit__categorie__in=(
                    collection.categories.all()
                )
            )
            |
            Q(
                produit__in=(
                    collection.produits.all()
                )
            )
        )
        .select_related(
            "produit",
            "produit__categorie",
            "produit__modele",
            "produit__marque",
            "produit__purete",
        )
        .prefetch_related("bijouteries")
        .distinct()
    )
    