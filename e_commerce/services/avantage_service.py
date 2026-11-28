from e_commerce.models import EcommerceAvantage


def get_avantages_accueil():
    """
    Retourne uniquement les avantages actifs
    autorisés sur la page d'accueil.
    """

    return (
        EcommerceAvantage.objects
        .filter(
            active=True,
            afficher_accueil=True,
        )
        .order_by(
            "ordre_affichage",
            "-created_at",
            "-pk",
        )
    )


def get_avantages_actifs():
    """
    Retourne tous les avantages actifs.
    """

    return EcommerceAvantage.objects.filter(
        active=True,
    )
    