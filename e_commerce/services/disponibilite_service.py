# e_commerce/services/disponibilite_service.py

from __future__ import annotations

from functools import partial

from django.db import transaction
from django.db.models import (BooleanField, Case, F, IntegerField, OuterRef,
                              Subquery, Sum, Value, When)
from django.db.models.functions import Coalesce
from django.utils import timezone

from e_commerce.models import EcommerceProduit, EcommerceStockReservation
from e_commerce.selectors.produits import annoter_stocks_catalogue
from stock.models import Stock, VendorStock

# ============================================================
# 0. COMPATIBILITÉ AVEC LES ANCIENNES RÉSERVATIONS
# ============================================================

def annoter_stock_ecommerce(
    queryset,
    *,
    now=None,
):
    """
    Ancienne architecture des réservations.

    Ajoute la quantité réservée à chaque Stock.

    Seules les réservations actives et non expirées
    sont comptabilisées.

    Attention :
    L'annotation stock_ecommerce représente ici
    les anciennes réservations, et non le nouveau
    modèle EcommerceStock.

    Fonction conservée temporairement pour
    la compatibilité avec les anciens services.
    """

    if now is None:
        now = timezone.now()

    reservations = (
        EcommerceStockReservation.objects
        .filter(
            stock_id=OuterRef("pk"),
            status=(
                EcommerceStockReservation.STATUS_ACTIVE
            ),
            expires_at__gt=now,
        )
        .order_by()
        .values("stock_id")
        .annotate(
            total=Sum("quantite"),
        )
        .values("total")[:1]
    )

    return queryset.annotate(

        stock_ecommerce=Coalesce(

            Subquery(
                reservations,
                output_field=IntegerField(),
            ),

            Value(0),

            output_field=IntegerField(),
        ),
    )


# ============================================================
# 0.1 ANNOTATION DES ANCIENNES QUANTITÉS LIBRES
# ============================================================

def annoter_stock_libre(
    queryset,
    *,
    now=None,
):
    """
    Calcule le stock non réservé selon
    l'ancienne architecture.

    Fonction conservée pour compatibilité.

    Ne doit pas être utilisée pour calculer
    les trois nouveaux stocks physiques.
    """

    queryset = annoter_stock_ecommerce(
        queryset,
        now=now,
    )

    return queryset.annotate(

        stock_libre=(
            F("en_stock")
            - F("stock_ecommerce")
        ),

        anomalie_stock_ecommerce=Case(

            When(
                stock_ecommerce__gt=F("en_stock"),
                then=Value(True),
            ),

            default=Value(False),

            output_field=BooleanField(),
        ),
    )


# ============================================================
# 1. ANCIEN SÉLECTEUR DE STOCK MAGASIN
# ============================================================

def get_stocks_ecommerce(
    ecommerce_produit,
):
    """
    Ancien sélecteur conservé pour compatibilité.

    Retourne les lignes du modèle Stock
    appartenant aux bijouteries autorisées.

    Ne retourne pas les lignes du nouveau
    modèle EcommerceStock.

    Ne constitue pas une autorisation de vente.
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
        )
        .select_related(
            "produit_line",
            "bijouterie",
        )
    )


# ============================================================
# 2. CALCUL CENTRALISÉ DES TROIS STOCKS PHYSIQUES
# ============================================================

def _get_quantites_stocks_physiques(
    ecommerce_produit,
    *,
    bijouterie_id=None,
):
    """
    Calcule les quantités physiques du produit
    dans les bijouteries autorisées.

    Utilise la même logique que le catalogue public.

    Les trois stocks physiques sont :

    - Stock libre ;
    - Stock vitrine ;
    - Stock dédié e-commerce.

    Les réservations ne constituent pas
    un stock physique supplémentaire.

    Fonctionne également pour les publications
    inactives, notamment dans l'administration.
    """

    queryset = EcommerceProduit.objects.filter(
        pk=ecommerce_produit.pk,
    )

    queryset = annoter_stocks_catalogue(
        queryset,
        bijouterie_id=bijouterie_id,
    )

    return queryset.values(
        "stock_libre",
        "stock_vitrine",
        "stock_ecommerce",
        "stock_magasin",
        "stock_total",
    ).get()


# ============================================================
# 3. CALCUL DES QUANTITÉS MAGASIN
# ============================================================

def get_quantites_stock_magasin(
    ecommerce_produit,
    bijouterie_id=None,
    *,
    now=None,
):
    """
    Calcule les quantités physiques du magasin.

    Stock magasin =
        stock libre + stock dédié e-commerce.

    Le paramètre now est conservé temporairement
    pour la compatibilité des anciens appels.
    """

    quantites = _get_quantites_stocks_physiques(
        ecommerce_produit,
        bijouterie_id=bijouterie_id,
    )

    return {

        "stock_magasin": (
            quantites["stock_magasin"]
        ),

        "stock_libre": (
            quantites["stock_libre"]
        ),

        "stock_ecommerce": (
            quantites["stock_ecommerce"]
        ),
    }


# ============================================================
# 3.1 QUANTITÉ PHYSIQUE MAGASIN
# ============================================================

def get_quantite_stock_magasin(
    ecommerce_produit,
    bijouterie_id=None,
):
    """
    Stock libre + stock dédié e-commerce.
    """

    return get_quantites_stock_magasin(
        ecommerce_produit,
        bijouterie_id=bijouterie_id,
    )["stock_magasin"]


# ============================================================
# 3.2 QUANTITÉ PHYSIQUE E-COMMERCE
# ============================================================

def get_quantite_stock_ecommerce(
    ecommerce_produit,
    bijouterie_id=None,
):
    """
    Quantité physique affectée à l'e-commerce.

    EcommerceStock.quantite_allouee
    - EcommerceStock.quantite_vendue.

    Ne représente plus les réservations.
    """

    return get_quantites_stock_magasin(
        ecommerce_produit,
        bijouterie_id=bijouterie_id,
    )["stock_ecommerce"]


# ============================================================
# 3.3 QUANTITÉ PHYSIQUE LIBRE
# ============================================================

def get_quantite_stock_libre(
    ecommerce_produit,
    bijouterie_id=None,
):
    """
    Quantité physique non affectée aux vendeurs
    ni au stock dédié e-commerce.

    Correspond à Stock.en_stock.

    Ne constitue pas une autorisation de transfert
    en présence d'anciennes réservations actives.
    """

    return get_quantites_stock_magasin(
        ecommerce_produit,
        bijouterie_id=bijouterie_id,
    )["stock_libre"]


# ============================================================
# 4. STOCK VITRINE
# ============================================================

def get_stocks_vitrine(
    ecommerce_produit,
):
    """
    Retourne les lignes de stock disponibles
    chez les vendeurs des bijouteries autorisées.
    """

    return (
        VendorStock.objects
        .filter(

            produit_line__produit_id=(
                ecommerce_produit.produit_id
            ),

            bijouterie__in=(
                ecommerce_produit.bijouteries.all()
            ),

            quantite_allouee__gt=(
                F("quantite_vendue")
            ),
        )
        .select_related(
            "produit_line",
            "bijouterie",
            "vendor",
        )
    )


# ============================================================
# 4.1 QUANTITÉ PHYSIQUE EN VITRINE
# ============================================================

def get_quantite_stock_vitrine(
    ecommerce_produit,
    bijouterie_id=None,
):
    """
    Quantité physique disponible chez les vendeurs.

    VendorStock.quantite_allouee
    - VendorStock.quantite_vendue.
    """

    quantites = _get_quantites_stocks_physiques(
        ecommerce_produit,
        bijouterie_id=bijouterie_id,
    )

    return quantites["stock_vitrine"]


# ============================================================
# 5. DISPONIBILITÉ GLOBALE DU PRODUIT
# ============================================================

def get_disponibilite_produit(
    ecommerce_produit,
    bijouterie_id=None,
):
    """
    Calcule la disponibilité physique du produit
    dans les bijouteries autorisées.

    Nouvelle architecture :

    - Stock libre : Stock.
    - Stock vitrine : VendorStock.
    - Stock e-commerce : EcommerceStock.

    Le site fonctionne actuellement en mode vitrine.

    La disponibilité commerciale en ligne
    est désactivée dans ce service.

    Le statut de publication et le prix sont
    contrôlés séparément par le catalogue public.
    """

    # ========================================================
    # 5.1 QUANTITÉS PHYSIQUES
    # ========================================================

    quantites = _get_quantites_stocks_physiques(
        ecommerce_produit,
        bijouterie_id=bijouterie_id,
    )

    # ========================================================
    # 5.2 RÉSULTAT
    # ========================================================

    return {

        "stock_magasin": (
            quantites["stock_magasin"]
        ),

        "stock_libre": (
            quantites["stock_libre"]
        ),

        "stock_vitrine": (
            quantites["stock_vitrine"]
        ),

        "stock_ecommerce": (
            quantites["stock_ecommerce"]
        ),

        "stock_total": (
            quantites["stock_total"]
        ),

        "disponible_en_boutique": (
            quantites["stock_total"] > 0
        ),

        "disponible_en_ligne": False,
    }


# ============================================================
# 6. SYNCHRONISATION DU CATALOGUE HISTORIQUE
# ============================================================

@transaction.atomic
def synchroniser_disponibilite_produit(
    produit_id: int,
):
    """
    Synchronise la disponibilité physique globale
    d'un produit publié sur Rio-Gold.

    Actualise uniquement :

    - date_premiere_disponibilite ;
    - date_epuisement ;
    - updated_at.

    Ne modifie jamais les quantités de stock.

    Ne crée aucune publication.

    Ne réactive aucune publication inactive.

    Ne déclenche aucune vente ni réservation.
    """

    # ========================================================
    # 6.1 VERROUILLAGE DE LA PUBLICATION
    # ========================================================

    publication = (
        EcommerceProduit.objects
        .select_for_update()
        .filter(
            produit_id=produit_id,
        )
        .first()
    )

    # ========================================================
    # 6.2 PUBLICATION INEXISTANTE
    # ========================================================

    if publication is None:

        return None

    # ========================================================
    # 6.3 PUBLICATION INACTIVE
    # ========================================================

    if not publication.active:

        return None

    # ========================================================
    # 6.4 DISPONIBILITÉ PHYSIQUE GLOBALE
    # ========================================================

    disponibilite = get_disponibilite_produit(
        publication,
    )

    stock_total = disponibilite["stock_total"]

    # ========================================================
    # 6.5 PRÉPARATION DES MODIFICATIONS
    # ========================================================

    now = timezone.now()

    modifications = {}

    # ========================================================
    # 6.6 PRODUIT DISPONIBLE
    # ========================================================

    if stock_total > 0:

        # Première disponibilité constatée.

        if publication.date_premiere_disponibilite is None:

            modifications[
                "date_premiere_disponibilite"
            ] = now

        # Réapprovisionnement d'un produit épuisé.

        if publication.date_epuisement is not None:

            modifications[
                "date_epuisement"
            ] = None

    # ========================================================
    # 6.7 PRODUIT ÉPUISÉ
    # ========================================================

    elif stock_total == 0:

        # Le produit doit avoir été
        # précédemment disponible.

        if (
            publication.date_premiere_disponibilite
            is not None
        ):

            # Conservation de la date
            # d'épuisement existante.

            if publication.date_epuisement is None:

                modifications[
                    "date_epuisement"
                ] = now

    # ========================================================
    # 6.8 ENREGISTREMENT DES MODIFICATIONS
    # ========================================================

    if modifications:

        modifications["updated_at"] = now

        EcommerceProduit.objects.filter(
            pk=publication.pk,
        ).update(
            **modifications,
        )

    # ========================================================
    # 6.9 RÉSULTAT
    # ========================================================

    return disponibilite


# ============================================================
# 7. SYNCHRONISATION DE PLUSIEURS PRODUITS
# ============================================================

def synchroniser_disponibilites_produits(
    produit_ids,
):
    """
    Synchronise plusieurs produits.

    Élimine les identifiants en double.

    Chaque appel utilise une transaction atomique.
    En l'absence de transaction englobante,
    les produits sont traités indépendamment.
    """

    ids = sorted(
        {
            produit_id
            for produit_id in produit_ids
            if produit_id is not None
        }
    )

    resultats = {}

    for produit_id in ids:

        resultats[produit_id] = (
            synchroniser_disponibilite_produit(
                produit_id,
            )
        )

    return resultats


# ============================================================
# 8. PROGRAMMATION DE LA SYNCHRONISATION
# ============================================================

def programmer_synchronisation_disponibilites(
    produit_ids,
):
    """
    Programme la synchronisation après validation
    de la transaction principale.

    Si la transaction est annulée, la synchronisation
    ne sera pas exécutée.

    Chaque produit possède son propre callback.

    Une erreur de synchronisation ne remet pas
    en cause une transaction déjà validée.

    En dehors d'une transaction atomique,
    les callbacks sont exécutés immédiatement.
    """

    ids = sorted(
        {
            produit_id
            for produit_id in produit_ids
            if produit_id is not None
        }
    )

    for produit_id in ids:

        transaction.on_commit(

            partial(
                synchroniser_disponibilite_produit,
                produit_id,
            ),

            robust=True,
        )
        

