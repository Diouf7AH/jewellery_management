# e_commerce/views/administration/catalogue_views.py

from django.db.models import Q
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import generics, serializers
from rest_framework.parsers import JSONParser
from rest_framework.permissions import IsAuthenticated

from backend.pagination import StandardPagination
from e_commerce.models import EcommerceProduit
from e_commerce.permissions import CanManageEcommerceContent
from e_commerce.serializers.administration.catalogue import \
    EcommerceProduitAdminSerializer

# ============================================================
# PARAMÈTRES DE RECHERCHE ET DE FILTRAGE
# ============================================================

class EcommerceProduitAdminQuerySerializer(
    serializers.Serializer
):

    recherche = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=150,
    )

    produit_id = serializers.IntegerField(
        required=False,
        min_value=1,
    )

    bijouterie_id = serializers.IntegerField(
        required=False,
        min_value=1,
    )

    categorie_id = serializers.IntegerField(
        required=False,
        min_value=1,
    )

    active = serializers.BooleanField(
        required=False,
    )

    nouveaute = serializers.BooleanField(
        required=False,
    )

    vedette = serializers.BooleanField(
        required=False,
    )

    afficher_accueil = serializers.BooleanField(
        required=False,
    )

    afficher_historique = serializers.BooleanField(
        required=False,
    )


# ============================================================
# QUERYSET COMMUN
# ============================================================

def get_publications_queryset():

    return (
        EcommerceProduit.objects
        .select_related(
            "produit",
            "produit__categorie",
            "produit__modele",
            "produit__marque",
            "produit__purete",
        )
        .prefetch_related(
            "bijouteries",
        )
        .order_by(
            "ordre_affichage",
            "-date_publication",
            "-pk",
        )
    )


# ============================================================
# 1. LISTE ET CRÉATION DES PUBLICATIONS
# ============================================================

class EcommerceProduitListCreateView(
    generics.ListCreateAPIView
):
    """
    Gestion administrative des publications
    commerciales des produits Rio-Gold.

    GET :
        Liste les publications existantes.

    POST :
        Crée une configuration e-commerce.
    """

    permission_classes = [
        IsAuthenticated,
        CanManageEcommerceContent,
    ]

    serializer_class = EcommerceProduitAdminSerializer

    pagination_class = StandardPagination

    parser_classes = [
        JSONParser,
    ]

    http_method_names = [
        "get",
        "post",
        "options",
    ]

    # ========================================================
    # QUERYSET ET FILTRES
    # ========================================================

    def get_queryset(self):

        queryset = get_publications_queryset()

        if getattr(self, "swagger_fake_view", False):
            return queryset.none()

        query_serializer = (
            EcommerceProduitAdminQuerySerializer(
                data=self.request.query_params,
            )
        )

        query_serializer.is_valid(
            raise_exception=True,
        )

        filtres = query_serializer.validated_data

        # Recherche par nom, SKU ou slug.

        recherche = filtres.get(
            "recherche",
            "",
        ).strip()

        if recherche:

            queryset = queryset.filter(
                Q(
                    produit__nom__icontains=recherche
                )
                | Q(
                    produit__sku__icontains=recherche
                )
                | Q(
                    produit__slug__icontains=recherche
                )
                | Q(
                    nom_commercial__icontains=recherche
                )
            )

        # Produit de référence.

        if "produit_id" in filtres:

            queryset = queryset.filter(
                produit_id=filtres["produit_id"],
            )

        # Bijouterie autorisée.

        if "bijouterie_id" in filtres:

            queryset = queryset.filter(
                bijouteries__id=filtres[
                    "bijouterie_id"
                ],
            )

        # Catégorie.

        if "categorie_id" in filtres:

            queryset = queryset.filter(
                produit__categorie_id=filtres[
                    "categorie_id"
                ],
            )

        # Filtres booléens.

        champs_booleens = [
            "active",
            "nouveaute",
            "vedette",
            "afficher_accueil",
            "afficher_historique",
        ]

        for champ in champs_booleens:

            if champ in filtres:

                queryset = queryset.filter(
                    **{
                        champ: filtres[champ],
                    }
                )

        return queryset.distinct()

    # ========================================================
    # GET — LISTE ADMINISTRATIVE
    # ========================================================

    @swagger_auto_schema(
        operation_id="ecommerceProduitManageList",

        operation_summary=(
            "Lister les publications des produits"
        ),

        operation_description=(
            "Retourne les publications e-commerce "
            "actives et désactivées.\n\n"

            "Les résultats comprennent :\n"
            "- les informations du produit original ;\n"
            "- les informations commerciales ;\n"
            "- les bijouteries autorisées ;\n"
            "- le statut de publication ;\n"
            "- le stock magasin ;\n"
            "- le stock libre ;\n"
            "- le stock e-commerce réservé ;\n"
            "- le stock vitrine ;\n"
            "- le stock total ;\n"
            "- les informations historiques.\n\n"

            "Les résultats sont paginés.\n\n"

            "La gestion du contenu est globale."
        ),

        query_serializer=(
            EcommerceProduitAdminQuerySerializer
        ),

        tags=[
            "E-commerce - Administration - Catalogue",
        ],

        responses={
            400: "Filtres invalides.",
            401: "Authentification requise.",
            403: "Permission refusée.",
        },
    )

    def get(self, request, *args, **kwargs):

        return super().get(
            request,
            *args,
            **kwargs,
        )

    # ========================================================
    # POST — CRÉATION
    # ========================================================

    @swagger_auto_schema(
        operation_id="ecommerceProduitManageCreate",

        operation_summary=(
            "Créer une publication e-commerce"
        ),

        operation_description=(
            "Crée une configuration commerciale "
            "pour un produit existant.\n\n"

            "Une seule publication est autorisée "
            "par produit.\n\n"

            "La publication est désactivée "
            "par défaut.\n\n"

            "Pour créer et publier simultanément, "
            "transmettre active=true et sélectionner "
            "les bijouteries autorisées.\n\n"

            "Aucune quantité de stock n'est modifiée."
        ),

        tags=[
            "E-commerce - Administration - Catalogue",
        ],

        request_body=EcommerceProduitAdminSerializer,

        responses={
            201: openapi.Response(
                description=(
                    "Publication créée avec succès."
                ),
                schema=EcommerceProduitAdminSerializer(),
            ),

            400: (
                "Données invalides, publication "
                "existante ou activation impossible."
            ),

            401: "Authentification requise.",
            403: "Permission refusée.",
        },
    )

    def post(self, request, *args, **kwargs):

        return super().post(
            request,
            *args,
            **kwargs,
        )


# ============================================================
# 2. CONSULTATION ET MODIFICATION
# ============================================================

class EcommerceProduitManageView(
    generics.RetrieveUpdateAPIView
):
    """
    Consultation et modification d'une
    publication commerciale.

    GET :
        Consulte une publication.

    PATCH :
        Modifie, active ou désactive la publication.

    La suppression définitive n'est pas autorisée.
    """

    permission_classes = [
        IsAuthenticated,
        CanManageEcommerceContent,
    ]

    serializer_class = EcommerceProduitAdminSerializer

    parser_classes = [
        JSONParser,
    ]

    lookup_field = "pk"

    http_method_names = [
        "get",
        "patch",
        "options",
    ]

    def get_queryset(self):

        return get_publications_queryset()

    # ========================================================
    # GET — CONSULTATION
    # ========================================================

    @swagger_auto_schema(
        operation_id="ecommerceProduitManageRetrieve",

        operation_summary=(
            "Consulter une publication e-commerce"
        ),

        operation_description=(
            "Retourne les informations complètes "
            "d'une publication commerciale.\n\n"

            "Les informations techniques du produit "
            "et les indicateurs de disponibilité "
            "sont également retournés."
        ),

        tags=[
            "E-commerce - Administration - Catalogue",
        ],

        responses={
            200: openapi.Response(
                description=(
                    "Publication récupérée avec succès."
                ),
                schema=EcommerceProduitAdminSerializer(),
            ),

            401: "Authentification requise.",
            403: "Permission refusée.",
            404: "Publication introuvable.",
        },
    )

    def get(self, request, *args, **kwargs):

        return super().get(
            request,
            *args,
            **kwargs,
        )

    # ========================================================
    # PATCH — MODIFICATION
    # ========================================================

    @swagger_auto_schema(
        operation_id="ecommerceProduitManageUpdate",

        operation_summary=(
            "Modifier une publication e-commerce"
        ),

        operation_description=(
            "Modifie partiellement une publication "
            "commerciale.\n\n"

            "Champs modifiables :\n"
            "- nom_commercial ;\n"
            "- description_courte ;\n"
            "- description ;\n"
            "- bijouteries ;\n"
            "- nouveaute ;\n"
            "- vedette ;\n"
            "- afficher_accueil ;\n"
            "- ordre_affichage ;\n"
            "- afficher_historique ;\n"
            "- meta_title ;\n"
            "- meta_description ;\n"
            "- active.\n\n"

            "Pour publier : active=true.\n\n"

            "Pour dépublier : active=false.\n\n"

            "Les champs non transmis conservent "
            "leurs valeurs existantes.\n\n"

            "Le produit de référence ne peut "
            "pas être modifié.\n\n"

            "Les réservations existantes "
            "sont conservées.\n\n"

            "Aucun mouvement de stock "
            "n'est effectué."
        ),

        tags=[
            "E-commerce - Administration - Catalogue",
        ],

        request_body=EcommerceProduitAdminSerializer(
            partial=True,
        ),

        responses={
            200: openapi.Response(
                description=(
                    "Publication modifiée avec succès."
                ),
                schema=EcommerceProduitAdminSerializer(),
            ),

            400: "Données invalides.",
            401: "Authentification requise.",
            403: "Permission refusée.",
            404: "Publication introuvable.",
        },
    )

    def patch(self, request, *args, **kwargs):

        return super().patch(
            request,
            *args,
            **kwargs,
        )
        
    