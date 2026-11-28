# e_commerce/services/top_bar_service.py

from __future__ import annotations

from django.db.models import QuerySet

from e_commerce.models import EcommerceTopBar

# ============================================================
# QUERYSET DE BASE
# ============================================================

def get_top_bars_queryset() -> QuerySet:
    """
    Retourne le queryset de base des Top Bars.

    Le périmètre administratif est appliqué
    par BijouterieScopedQuerysetMixin.
    """

    return (
        EcommerceTopBar.objects
        .select_related("bijouterie")
        .all()
    )


# ============================================================
# TOP BAR PUBLIC
# ============================================================

def get_top_bar_actif(
    bijouterie_id: int,
) -> EcommerceTopBar | None:
    """
    Retourne le Top Bar actif de la bijouterie.

    Retourne None si aucune configuration
    active n'existe.
    """

    return (
        get_top_bars_queryset()
        .filter(
            bijouterie_id=bijouterie_id,
            active=True,
        )
        .first()
    )
    
    