# e_commerce/selectors/home.py

from django.db.models import Q
from django.utils import timezone

from e_commerce.models import (EcommerceAvantage, EcommerceBanner,
                               EcommerceCategorie, EcommerceHeader,
                               EcommerceTopBar)

# ============================================================
# TOP BAR ACTIVE
# ============================================================

def get_active_top_bar():

    return (
        EcommerceTopBar.objects
        .select_related("bijouterie")
        .filter(
            singleton_key=1,
            active=True,
        )
        .first()
    )


# ============================================================
# HEADER ACTIF
# ============================================================

def get_active_header():

    return (
        EcommerceHeader.objects
        .select_related("bijouterie")
        .prefetch_related("categories")
        .filter(
            singleton_key=1,
            active=True,
        )
        .first()
    )


# ============================================================
# BANNIÈRES ACTIVES
# ============================================================

def get_active_banners():
    """
    Retourne les bannières actuellement visibles
    sur la page d'accueil e-commerce.
    """

    now = timezone.now()

    return (
        EcommerceBanner.objects
        .filter(active=True)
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
    


# ============================================================
# AVANTAGES ACTIFS DE LA PAGE D'ACCUEIL
# ============================================================

def get_active_avantages():
    """
    Retourne les avantages actifs autorisés
    à être affichés sur la page d'accueil
    du site e-commerce Rio-Gold.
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
    
    

# ============================================================
# CATÉGORIES ACTIVES DE LA PAGE D'ACCUEIL
# ============================================================

def get_active_categories():
    """
    Retourne les catégories e-commerce actives
    autorisées à être affichées sur la page
    d'accueil du site Rio-Gold.
    """

    return (
        EcommerceCategorie.objects
        .select_related("categorie")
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
    


# ============================================================
# CATÉGORIES PUBLIÉES DANS LE CATALOGUE
# ============================================================

def get_published_categories():
    """
    Retourne toutes les catégories e-commerce actives,
    indépendamment de leur affichage sur la page d'accueil.
    """

    return (
        EcommerceCategorie.objects
        .select_related("categorie")
        .filter(active=True)
        .order_by(
            "ordre_affichage",
            "-created_at",
            "-pk",
        )
    )
    
    

