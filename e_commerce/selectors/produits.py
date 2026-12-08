# e_commerce/selectors/produits.py
from decimal import Decimal, InvalidOperation

from django.db.models import (DecimalField, Exists, ExpressionWrapper, F,
                              IntegerField, OuterRef, Q, Subquery, Sum, Value)
from django.db.models.functions import Coalesce, NullIf

from e_commerce.models import EcommerceProduit
from stock.models import EcommerceStock, Stock, VendorStock
from store.models import MarquePurete


def get_ecommerce_produits(
    *,
    bijouterie_id=None,
    prix_min=None,
    prix_max=None,
):
    # ============================================================
    # 1. PRIX DU GRAMME
    # ============================================================

    prix_gramme_subquery = (
        MarquePurete.objects
        .filter(
            marque_id=OuterRef(
                "produit_line__produit__marque_id"
            ),
            purete_id=OuterRef(
                "produit_line__produit__purete_id"
            ),
        )
        .values("prix")[:1]
    )

    # ============================================================
    # 2. CATALOGUE DE BASE
    # ============================================================

    queryset = (
        Stock.objects
        .select_related(
            "bijouterie",
            "produit_line",
            "produit_line__produit",
            "produit_line__produit__categorie",
            "produit_line__produit__marque",
            "produit_line__produit__modele",
            "produit_line__produit__purete",
            "produit_line__produit__ecommerce_publication",
        )

        # 1. Disponibilité et publication
        .filter(
            en_stock__gt=0,
            produit_line__produit__ecommerce_publication__active=True,
        )

        # 2. Prix du gramme
        .annotate(
            prix_gramme=Subquery(
                prix_gramme_subquery,
                output_field=DecimalField(
                    max_digits=14,
                    decimal_places=2,
                ),
            )
        )

        # 3. Calcul du prix du produit
        .annotate(
            prix_produit=ExpressionWrapper(
                F("prix_gramme")
                * F("produit_line__produit__poids"),
                output_field=DecimalField(
                    max_digits=14,
                    decimal_places=2,
                ),
            )
        )

        # 4. Vérification des prix
        .filter(
            prix_gramme__isnull=False,
            prix_gramme__gt=0,
            prix_produit__gt=0,
        )
    )

    # ============================================================
    # 3. BIJOUTERIE
    # ============================================================

    if bijouterie_id:
        queryset = queryset.filter(
            bijouterie_id=bijouterie_id
        )

    # ============================================================
    # 4. BUDGET MINIMUM
    # ============================================================

    if prix_min not in (None, ""):
        try:
            prix_min = Decimal(str(prix_min))

            if prix_min < 0:
                prix_min = Decimal("0.00")

            queryset = queryset.filter(
                prix_produit__gte=prix_min
            )

        except (InvalidOperation, TypeError, ValueError):
            pass

    # ============================================================
    # 5. BUDGET MAXIMUM
    # ============================================================

    if prix_max not in (None, ""):
        try:
            prix_max = Decimal(str(prix_max))

            if prix_max >= 0:
                queryset = queryset.filter(
                    prix_produit__lte=prix_max
                )

        except (InvalidOperation, TypeError, ValueError):
            pass

    # ============================================================
    # 6. PRODUITS LES PLUS RÉCENTS EN PREMIER
    # ============================================================

    return queryset.order_by(
        "-produit_line__produit__created_at"
    )
    

# ============================================================
# NOUVEAU CATALOGUE PUBLIC RIO-GOLD
# ============================================================


# ============================================================
# 1. SOUS-REQUÊTE DES QUANTITÉS PHYSIQUES
# ============================================================

def _get_stock_total_subquery(
    model,
    expression,
    *,
    bijouterie_id=None,
):
    """
    Calcule la quantité physique d'un produit
    dans les bijouteries autorisées par sa publication.

    Compatible avec :
    - Stock ;
    - VendorStock ;
    - EcommerceStock.

    Aucun stock physique n'est modifié.
    """

    queryset = model.objects.filter(
        produit_line__produit_id=OuterRef(
            "produit_id"
        ),
        bijouterie__ecommerce_produits=OuterRef(
            "pk"
        ),
    )

    # ========================================================
    # FILTRE PAR BIJOUTERIE
    # ========================================================

    if bijouterie_id is not None:

        queryset = queryset.filter(
            bijouterie_id=bijouterie_id,
        )

    # ========================================================
    # AGRÉGATION PAR PRODUIT
    # ========================================================

    return (
        queryset
        .order_by()
        .values(
            "produit_line__produit_id"
        )
        .annotate(
            total=Sum(
                expression,
                output_field=IntegerField(),
            ),
        )
        .values("total")[:1]
    )


# ============================================================
# 2. ANNOTATION DES STOCKS PHYSIQUES
# ============================================================

def annoter_stocks_catalogue(
    queryset,
    *,
    bijouterie_id=None,
):
    """
    Ajoute les quantités physiques à chaque
    publication EcommerceProduit.

    stock_libre :
        Stock.en_stock

    stock_vitrine :
        VendorStock.quantite_allouee
        - VendorStock.quantite_vendue

    stock_ecommerce :
        EcommerceStock.quantite_allouee
        - EcommerceStock.quantite_vendue

    stock_total :
        stock_libre
        + stock_vitrine
        + stock_ecommerce
    """

    # ========================================================
    # 2.1 STOCK LIBRE
    # ========================================================

    stock_libre_subquery = (
        _get_stock_total_subquery(
            Stock,
            F("en_stock"),
            bijouterie_id=bijouterie_id,
        )
    )

    # ========================================================
    # 2.2 STOCK VITRINE
    # ========================================================

    stock_vitrine_subquery = (
        _get_stock_total_subquery(
            VendorStock,
            F("quantite_allouee")
            - F("quantite_vendue"),
            bijouterie_id=bijouterie_id,
        )
    )

    # ========================================================
    # 2.3 STOCK E-COMMERCE
    # ========================================================

    stock_ecommerce_subquery = (
        _get_stock_total_subquery(
            EcommerceStock,
            F("quantite_allouee")
            - F("quantite_vendue"),
            bijouterie_id=bijouterie_id,
        )
    )

    # ========================================================
    # 2.4 ANNOTATION DES QUANTITÉS
    # ========================================================

    queryset = queryset.annotate(

        stock_libre=Coalesce(
            Subquery(
                stock_libre_subquery,
                output_field=IntegerField(),
            ),
            Value(0),
            output_field=IntegerField(),
        ),

        stock_vitrine=Coalesce(
            Subquery(
                stock_vitrine_subquery,
                output_field=IntegerField(),
            ),
            Value(0),
            output_field=IntegerField(),
        ),

        stock_ecommerce=Coalesce(
            Subquery(
                stock_ecommerce_subquery,
                output_field=IntegerField(),
            ),
            Value(0),
            output_field=IntegerField(),
        ),
    )

    # ========================================================
    # 2.5 STOCK MAGASIN ET STOCK TOTAL
    # ========================================================

    return queryset.annotate(

        stock_magasin=ExpressionWrapper(
            F("stock_libre")
            + F("stock_ecommerce"),
            output_field=IntegerField(),
        ),

        stock_total=ExpressionWrapper(
            F("stock_libre")
            + F("stock_vitrine")
            + F("stock_ecommerce"),
            output_field=IntegerField(),
        ),
    )
    

# ============================================================
# 3. PUBLICATIONS DU CATALOGUE
# ============================================================

def get_catalogue_base(
    *,
    bijouterie_id=None,
):
    """
    Retourne les publications actives avec leurs
    quantités physiques et leurs prix.

    Un seul résultat par produit.

    Cette fonction ne filtre pas encore les produits
    disponibles ou historiques.
    """

    # ========================================================
    # 3.1 PUBLICATIONS ACTIVES
    # ========================================================

    queryset = (
        EcommerceProduit.objects
        .select_related(
            "produit",
            "produit__categorie",
            "produit__marque",
            "produit__modele",
            "produit__purete",
        )
        .filter(
            active=True,
        )
    )

    # ========================================================
    # 3.2 BIJOUTERIES AUTORISÉES
    # ========================================================

    publication_bijouteries = (
        EcommerceProduit.objects
        .filter(
            pk=OuterRef("pk"),
            bijouteries__isnull=False,
        )
    )

    if bijouterie_id is not None:

        publication_bijouteries = (
            publication_bijouteries.filter(
                bijouteries__id=bijouterie_id,
            )
        )

    queryset = queryset.filter(
        Exists(publication_bijouteries),
    )

    # ========================================================
    # 3.3 CALCUL DES STOCKS
    # ========================================================

    queryset = annoter_stocks_catalogue(
        queryset,
        bijouterie_id=bijouterie_id,
    )

    # ========================================================
    # 3.4 PRIX DU GRAMME
    # ========================================================

    prix_gramme_subquery = (
        MarquePurete.objects
        .filter(
            marque_id=OuterRef(
                "produit__marque_id"
            ),
            purete_id=OuterRef(
                "produit__purete_id"
            ),
        )
        .order_by("pk")
        .values("prix")[:1]
    )

    queryset = queryset.annotate(

        prix_gramme=Subquery(
            prix_gramme_subquery,
            output_field=DecimalField(
                max_digits=14,
                decimal_places=2,
            ),
        ),
    )

    # ========================================================
    # 3.5 CALCUL DU PRIX DU BIJOU
    # ========================================================

    queryset = queryset.annotate(

        prix_produit=ExpressionWrapper(
            F("prix_gramme")
            * F("produit__poids"),
            output_field=DecimalField(
                max_digits=14,
                decimal_places=2,
            ),
        ),
    )

    # ========================================================
    # 3.6 ORDRE D'AFFICHAGE
    # ========================================================

    return queryset.order_by(
        "ordre_affichage",
        "-date_publication",
        "-pk",
    )
    
    


# ============================================================
# FILTRAGE DU CATALOGUE PUBLIC
# ============================================================

def filtrer_catalogue_produits(
    queryset,
    *,
    recherche=None,
    categorie_id=None,
    marque_id=None,
    modele_id=None,
    purete_id=None,
    prix_min=None,
    prix_max=None,
    nouveaute=None,
    vedette=None,
):
    """
    Applique les filtres au catalogue public Rio-Gold.

    Fonction commune au catalogue disponible
    et au catalogue historique.

    Tous les filtres sont facultatifs
    et peuvent être combinés.
    """

    # ========================================================
    # 1. RECHERCHE
    # ========================================================

    if recherche:

        recherche = recherche.strip()

        if recherche:

            queryset = queryset.filter(

                Q(
                    produit__nom__icontains=recherche
                )

                | Q(
                    nom_commercial__icontains=recherche
                )

                | Q(
                    produit__sku__icontains=recherche
                ),
            )

    # ========================================================
    # 2. CATÉGORIE
    # ========================================================

    if categorie_id is not None:

        queryset = queryset.filter(
            produit__categorie_id=categorie_id,
        )

    # ========================================================
    # 3. MARQUE
    # ========================================================

    if marque_id is not None:

        queryset = queryset.filter(
            produit__marque_id=marque_id,
        )

    # ========================================================
    # 4. MODÈLE
    # ========================================================

    if modele_id is not None:

        queryset = queryset.filter(
            produit__modele_id=modele_id,
        )

    # ========================================================
    # 5. PURETÉ
    # ========================================================

    if purete_id is not None:

        queryset = queryset.filter(
            produit__purete_id=purete_id,
        )

    # ========================================================
    # 6. PRIX MINIMUM
    # ========================================================

    if prix_min is not None:

        queryset = queryset.filter(
            prix_produit__gte=prix_min,
        )

    # ========================================================
    # 7. PRIX MAXIMUM
    # ========================================================

    if prix_max is not None:

        queryset = queryset.filter(
            prix_produit__lte=prix_max,
        )

    # ========================================================
    # 8. NOUVEAUTÉS
    # ========================================================

    if nouveaute is not None:

        queryset = queryset.filter(
            nouveaute=nouveaute,
        )

    # ========================================================
    # 9. PRODUITS VEDETTES
    # ========================================================

    if vedette is not None:

        queryset = queryset.filter(
            vedette=vedette,
        )

    # ========================================================
    # 10. RÉSULTAT
    # ========================================================

    return queryset


# ============================================================
# TRI DU CATALOGUE PUBLIC
# ============================================================

def trier_catalogue_produits(
    queryset,
    *,
    tri="defaut",
):
    """
    Applique l'ordre d'affichage des produits
    du catalogue public Rio-Gold.

    Tris disponibles :

    - Ordre par défaut.
    - Prix croissant.
    - Prix décroissant.
    - Publications les plus récentes.
    - Publications les plus anciennes.
    - Nom de A à Z.
    - Nom de Z à A.
    """

    # ========================================================
    # 1. PRIX CROISSANT
    # ========================================================

    if tri == "prix_croissant":

        return queryset.order_by(
            F("prix_produit").asc(
                nulls_last=True,
            ),
            "pk",
        )

    # ========================================================
    # 2. PRIX DÉCROISSANT
    # ========================================================

    if tri == "prix_decroissant":

        return queryset.order_by(
            F("prix_produit").desc(
                nulls_last=True,
            ),
            "pk",
        )

    # ========================================================
    # 3. PUBLICATIONS LES PLUS RÉCENTES
    # ========================================================

    if tri == "plus_recents":

        return queryset.order_by(
            F("date_publication").desc(
                nulls_last=True,
            ),
            "-pk",
        )

    # ========================================================
    # 4. PUBLICATIONS LES PLUS ANCIENNES
    # ========================================================

    if tri == "plus_anciens":

        return queryset.order_by(
            F("date_publication").asc(
                nulls_last=True,
            ),
            "pk",
        )

    # ========================================================
    # 5. TRI PAR NOM
    # ========================================================

    if tri in (
        "nom_croissant",
        "nom_decroissant",
    ):

        queryset = queryset.annotate(

            nom_tri=Coalesce(

                NullIf(
                    F("nom_commercial"),
                    Value(""),
                ),

                F("produit__nom"),
            ),
        )

        # ----------------------------------------------------
        # NOM DE A À Z
        # ----------------------------------------------------

        if tri == "nom_croissant":

            return queryset.order_by(
                "nom_tri",
                "pk",
            )

        # ----------------------------------------------------
        # NOM DE Z À A
        # ----------------------------------------------------

        return queryset.order_by(
            "-nom_tri",
            "pk",
        )

    # ========================================================
    # 6. ORDRE PAR DÉFAUT
    # ========================================================

    return queryset.order_by(

        "ordre_affichage",

        F("date_publication").desc(
            nulls_last=True,
        ),

        "-pk",
    )


# ============================================================
# 4. CATALOGUE DES PRODUITS DISPONIBLES
# ============================================================

def get_catalogue_produits(
    *,
    bijouterie_id=None,
    recherche=None,
    categorie_id=None,
    marque_id=None,
    modele_id=None,
    purete_id=None,
    prix_min=None,
    prix_max=None,
    nouveaute=None,
    vedette=None,
    tri="defaut",
):
    """
    Retourne les produits publiés et disponibles
    dans les bijouteries autorisées.

    Prend en charge la recherche, les filtres
    et le tri du catalogue public.
    """

    # ========================================================
    # 4.1 PRODUITS PUBLIÉS ET DISPONIBLES
    # ========================================================

    queryset = (
        get_catalogue_base(
            bijouterie_id=bijouterie_id,
        )
        .filter(
            stock_total__gt=0,
            prix_gramme__isnull=False,
            prix_gramme__gt=0,
            prix_produit__gt=0,
        )
    )

    # ========================================================
    # 4.2 RECHERCHE ET FILTRES
    # ========================================================

    queryset = filtrer_catalogue_produits(

        queryset,

        recherche=recherche,

        categorie_id=categorie_id,

        marque_id=marque_id,

        modele_id=modele_id,

        purete_id=purete_id,

        prix_min=prix_min,

        prix_max=prix_max,

        nouveaute=nouveaute,

        vedette=vedette,
    )

    # ========================================================
    # 4.3 TRI
    # ========================================================

    return trier_catalogue_produits(
        queryset,
        tri=tri,
    )

# ============================================================
# 5. DÉTAIL PUBLIC D'UN PRODUIT
# ============================================================

def get_catalogue_produit_detail():
    """
    Retourne le queryset des produits accessibles
    depuis une fiche publique.

    Deux situations sont autorisées :

    1. Produit publié et disponible physiquement,
       avec un prix valide.

    2. Produit publié, épuisé et autorisé
       dans le catalogue historique.

    Aucun stock physique n'est modifié.
    """

    return (
        get_catalogue_base()
        .filter(

            # =================================================
            # PRODUITS ACTUELLEMENT DISPONIBLES
            # =================================================

            Q(
                stock_total__gt=0,
                prix_gramme__isnull=False,
                prix_gramme__gt=0,
                prix_produit__gt=0,
            )

            |

            # =================================================
            # PRODUITS HISTORIQUES
            # =================================================

            Q(
                stock_total=0,
                afficher_historique=True,
                date_premiere_disponibilite__isnull=False,
            )
        )
    )
    

# ============================================================
# 8. SÉLECTION DES BIJOUX — PAGE D'ACCUEIL
# ============================================================

def get_catalogue_produits_accueil(
    *,
    bijouterie_id=None,
):
    """
    Retourne les bijoux sélectionnés pour
    la page d'accueil publique de Rio-Gold.

    Conditions :

    - Publication active.
    - Affichage sur l'accueil autorisé.
    - Stock physique disponible.
    - Prix valide.
    - Bijouterie autorisée.

    Maximum : 8 produits.
    """

    return (
        get_catalogue_produits(
            bijouterie_id=bijouterie_id,
            tri="defaut",
        )
        .filter(
            afficher_accueil=True,
        )[:8]
    )
    

# ============================================================
# 9. CATALOGUE HISTORIQUE
# ============================================================

def get_catalogue_produits_historiques(
    *,
    bijouterie_id=None,
    recherche=None,
    categorie_id=None,
    marque_id=None,
    modele_id=None,
    purete_id=None,
):
    """
    Retourne les anciennes créations et arrivages
    publiés sur le site Rio-Gold.

    Conditions :

    - Publication active.
    - Historique autorisé.
    - Produit précédemment disponible.
    - Stock physique global égal à zéro.

    Aucun nouveau produit n'est créé.
    """

    # ========================================================
    # 9.1 DISPONIBILITÉ GLOBALE
    # ========================================================

    queryset = (
        get_catalogue_base()
        .filter(
            stock_total=0,
            afficher_historique=True,
            date_premiere_disponibilite__isnull=False,
        )
    )

    # ========================================================
    # 9.2 BIJOUTERIE FACULTATIVE
    # ========================================================

    if bijouterie_id is not None:

        queryset = queryset.filter(
            bijouteries__id=bijouterie_id,
        )

    # ========================================================
    # 9.3 RECHERCHE ET FILTRES
    # ========================================================

    queryset = filtrer_catalogue_produits(

        queryset,

        recherche=recherche,

        categorie_id=categorie_id,

        marque_id=marque_id,

        modele_id=modele_id,

        purete_id=purete_id,
    )

    # ========================================================
    # 9.4 ORDRE D'AFFICHAGE
    # ========================================================

    return queryset.order_by(

        F("date_epuisement").desc(
            nulls_last=True,
        ),

        F("date_publication").desc(
            nulls_last=True,
        ),

        "-pk",
    )
    

# ============================================================
# 10. ANCIENNES CRÉATIONS — PAGE D'ACCUEIL
# ============================================================

def get_catalogue_historiques_accueil(
    *,
    bijouterie_id=None,
):
    """
    Retourne les quatre anciennes créations
    les plus récemment épuisées.
    """

    return get_catalogue_produits_historiques(
        bijouterie_id=bijouterie_id,
    )[:4]
    
    

