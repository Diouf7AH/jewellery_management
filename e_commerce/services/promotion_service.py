from django.db.models import Q
from django.utils import timezone

from e_commerce.models import EcommercePromotion


def get_promotions_accueil():

    now = timezone.now()

    return (
        EcommercePromotion.objects
        .filter(
            active=True,
            afficher_accueil=True,
        )
        .filter(
            Q(date_debut__isnull=True)
            | Q(date_debut__lte=now)
        )
        .filter(
            Q(date_fin__isnull=True)
            | Q(date_fin__gt=now)
        )
        .order_by(
            "ordre_affichage",
            "-created_at",
            "-pk",
        )
    )