# e_commerce/views/administration/home_views.py

# Django
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
# Django REST Framework
# Django REST Framework
from rest_framework import generics, serializers
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated

# Pagination
from backend.pagination import StandardPagination
# Permissions centrales
from backend.permissions import HasBijouterieAccess, IsStaffAuthenticated
# Models
# Models
from e_commerce.models import (EcommerceAvantage, EcommerceBanner,
                               EcommerceCategorie, EcommerceHeader,
                               EcommerceTopBar)
# Permissions
# Permissions e-commerce
from e_commerce.permissions import CanManageEcommerceContent
# Serializers
# Serializers
from e_commerce.serializers.administration.home import (
    EcommerceAvantageAdminSerializer, EcommerceBannerAdminSerializer,
    EcommerceCategorieAdminSerializer, EcommerceHeaderAdminSerializer,
    EcommerceTopBarAdminSerializer)

# ============================================================
# TOP BAR — ADMINISTRATION
# ============================================================

class EcommerceTopBarManageView(
    generics.RetrieveUpdateAPIView
):
    """
    Consultation et modification de la configuration
    globale de la Top Bar du site e-commerce.
    """

    permission_classes = [
        IsAuthenticated,
        CanManageEcommerceContent,
    ]

    serializer_class = EcommerceTopBarAdminSerializer

    http_method_names = [
        "get",
        "patch",
        "options",
    ]

    queryset = (
        EcommerceTopBar.objects
        .select_related("bijouterie")
        .all()
    )

    # ========================================================
    # RÉCUPÉRATION DE LA CONFIGURATION UNIQUE
    # ========================================================

    def get_object(self):

        top_bar = get_object_or_404(
            self.get_queryset(),
            singleton_key=1,
        )

        self.check_object_permissions(
            self.request,
            top_bar,
        )

        return top_bar

    # ========================================================
    # GET — CONSULTER LA TOP BAR
    # ========================================================

    @swagger_auto_schema(
        operation_id="ecommerceTopBarManageRetrieve",

        operation_summary=(
            "Consulter la configuration de la Top Bar"
        ),

        operation_description=(
            "Retourne la configuration globale de la "
            "Top Bar du site e-commerce Rio-Gold.\n\n"

            "Accessible à l'administrateur principal "
            "et aux managers autorisés à accéder "
            "à la bijouterie de référence.\n\n"

            "La configuration est retournée même "
            "lorsque la Top Bar est désactivée."
        ),

        tags=[
            "E-commerce - Administration - Accueil"
        ],

        responses={
            200: openapi.Response(
                description=(
                    "Configuration récupérée avec succès."
                ),
                schema=EcommerceTopBarAdminSerializer(),
            ),

            401: "Authentification requise.",

            403: "Accès non autorisé.",

            404: "Configuration Top Bar introuvable.",
        },
    )
    def get(self, request, *args, **kwargs):

        return super().get(
            request,
            *args,
            **kwargs,
        )

    # ========================================================
    # PATCH — MODIFIER LA TOP BAR
    # ========================================================

    @swagger_auto_schema(
        operation_id="ecommerceTopBarManageUpdate",

        operation_summary=(
            "Modifier la configuration de la Top Bar"
        ),

        operation_description=(
            "Permet de modifier partiellement "
            "la configuration de la Top Bar.\n\n"

            "Champs modifiables :\n"
            "- message ;\n"
            "- afficher_boutiques ;\n"
            "- afficher_aide_contact ;\n"
            "- active.\n\n"

            "La bijouterie de référence ne peut "
            "pas être modifiée depuis cette API.\n\n"

            "La création et la suppression définitive "
            "ne sont pas autorisées."
        ),

        tags=[
            "E-commerce - Administration - Accueil"
        ],

        request_body=EcommerceTopBarAdminSerializer,

        responses={
            200: openapi.Response(
                description=(
                    "Top Bar modifiée avec succès."
                ),
                schema=EcommerceTopBarAdminSerializer(),
            ),

            400: "Données invalides.",

            401: "Authentification requise.",

            403: "Accès non autorisé.",

            404: "Configuration Top Bar introuvable.",
        },
    )
    def patch(self, request, *args, **kwargs):

        return super().patch(
            request,
            *args,
            **kwargs,
        )


# ============================================================
# HEADER — ADMINISTRATION
# ============================================================

class EcommerceHeaderManageView(
    generics.RetrieveUpdateAPIView
):
    """
    Consultation et modification de la configuration
    globale du Header du site e-commerce.
    """

    permission_classes = [
        IsStaffAuthenticated,
        CanManageEcommerceContent,
        HasBijouterieAccess,
    ]

    bijouterie_field = "bijouterie_id"

    serializer_class = EcommerceHeaderAdminSerializer

    http_method_names = [
        "get",
        "patch",
        "options",
    ]

    queryset = (
        EcommerceHeader.objects
        .select_related("bijouterie")
        .prefetch_related("categories")
        .all()
    )

    # ========================================================
    # RÉCUPÉRATION DE LA CONFIGURATION UNIQUE
    # ========================================================

    def get_object(self):

        header = get_object_or_404(
            self.get_queryset(),
            singleton_key=1,
        )

        self.check_object_permissions(
            self.request,
            header,
        )

        return header

    # ========================================================
    # GET — CONSULTER LE HEADER
    # ========================================================

    @swagger_auto_schema(
        operation_id="ecommerceHeaderManageRetrieve",

        operation_summary=(
            "Consulter la configuration du Header"
        ),

        operation_description=(
            "Retourne la configuration globale du "
            "Header du site e-commerce Rio-Gold.\n\n"

            "Informations retournées :\n"
            "- bijouterie de référence ;\n"
            "- slogan ;\n"
            "- menu de navigation ;\n"
            "- catégories sélectionnées ;\n"
            "- affichage de la recherche ;\n"
            "- affichage du compte client ;\n"
            "- affichage des favoris ;\n"
            "- affichage du panier ;\n"
            "- état d'activation.\n\n"

            "Accessible à l'administrateur principal "
            "et aux managers autorisés.\n\n"

            "Le Header est retourné même lorsqu'il "
            "est désactivé."
        ),

        tags=[
            "E-commerce - Administration - Accueil"
        ],

        responses={
            200: openapi.Response(
                description=(
                    "Configuration du Header "
                    "récupérée avec succès."
                ),
                schema=EcommerceHeaderAdminSerializer(),
            ),

            401: "Authentification requise.",

            403: "Accès non autorisé.",

            404: "Configuration Header introuvable.",
        },
    )
    def get(self, request, *args, **kwargs):

        return super().get(
            request,
            *args,
            **kwargs,
        )

    # ========================================================
    # PATCH — MODIFIER LE HEADER
    # ========================================================

    @swagger_auto_schema(
        operation_id="ecommerceHeaderManageUpdate",

        operation_summary=(
            "Modifier la configuration du Header"
        ),

        operation_description=(
            "Permet de modifier partiellement "
            "la configuration globale du Header.\n\n"

            "Éléments modifiables :\n"
            "- slogan du site ;\n"
            "- liens du menu de navigation ;\n"
            "- catégories affichées ;\n"
            "- recherche ;\n"
            "- compte client ;\n"
            "- favoris ;\n"
            "- panier ;\n"
            "- état d'activation.\n\n"

            "Le champ categories accepte une liste "
            "d'identifiants de catégories existantes.\n\n"

            "Une liste vide supprime toutes les "
            "catégories du menu sans supprimer "
            "les catégories de la base de données.\n\n"

            "Si le champ categories est absent, "
            "la sélection actuelle est conservée.\n\n"

            "La bijouterie de référence ne peut "
            "pas être modifiée depuis cette API.\n\n"

            "La création et la suppression définitive "
            "du Header ne sont pas autorisées."
        ),

        tags=[
            "E-commerce - Administration - Accueil"
        ],

        request_body=EcommerceHeaderAdminSerializer,

        responses={
            200: openapi.Response(
                description=(
                    "Header modifié avec succès."
                ),
                schema=EcommerceHeaderAdminSerializer(),
            ),

            400: "Données invalides.",

            401: "Authentification requise.",

            403: "Accès non autorisé.",

            404: "Configuration Header introuvable.",
        },
    )
    def patch(self, request, *args, **kwargs):

        return super().patch(
            request,
            *args,
            **kwargs,
        )

    # ========================================================
    # SAUVEGARDE ATOMIQUE
    # ========================================================

    @transaction.atomic
    def perform_update(self, serializer):

        serializer.save()
        


# ============================================================
# BANNIÈRES — LISTE ET CRÉATION ADMINISTRATIVE
# ============================================================

class EcommerceBannerListCreateView(
    generics.ListCreateAPIView
):
    """
    Gestion administrative des bannières principales.

    GET :
        Liste toutes les bannières.

    POST :
        Crée une nouvelle bannière.
    """

    permission_classes = [
        IsAuthenticated,
        CanManageEcommerceContent,
    ]

    serializer_class = EcommerceBannerAdminSerializer

    parser_classes = [
        MultiPartParser,
        FormParser,
    ]

    pagination_class = StandardPagination

    http_method_names = [
        "get",
        "post",
        "options",
    ]

    queryset = EcommerceBanner.objects.all().order_by(
        "ordre_affichage",
        "-created_at",
        "-pk",
    )

    # ========================================================
    # GET — LISTE DES BANNIÈRES
    # ========================================================

    @swagger_auto_schema(
        operation_id="ecommerceBannerManageList",

        operation_summary=(
            "Lister les bannières principales"
        ),

        operation_description=(
            "Retourne la liste administrative de toutes "
            "les bannières principales du site "
            "e-commerce Rio-Gold.\n\n"

            "La liste comprend :\n"
            "- les bannières actives ;\n"
            "- les bannières désactivées ;\n"
            "- les bannières programmées ;\n"
            "- les bannières expirées.\n\n"

            "Le champ est_en_cours indique si la "
            "bannière est actuellement publiée "
            "sur le site public.\n\n"

            "Les résultats sont paginés.\n\n"

            "Accessible aux administrateurs autorisés "
            "et aux managers actifs et vérifiés."
        ),

        tags=[
            "E-commerce - Administration - Accueil",
        ],

        responses={
            200: "Liste paginée des bannières.",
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
    # POST — CRÉER UNE BANNIÈRE
    # ========================================================

    @swagger_auto_schema(
        operation_id="ecommerceBannerManageCreate",

        operation_summary=(
            "Créer une bannière principale"
        ),

        operation_description=(
            "Crée une nouvelle bannière principale "
            "du site e-commerce Rio-Gold.\n\n"

            "Les données doivent être envoyées "
            "en multipart/form-data.\n\n"

            "Règles de création :\n"
            "- image principale obligatoire ;\n"
            "- image mobile facultative ;\n"
            "- taille maximale de 5 Mo par image ;\n"
            "- titre et description facultatifs ;\n"
            "- texte du bouton et lien associés ;\n"
            "- chemin interne ou URL HTTPS valide ;\n"
            "- date de fin postérieure à la date "
            "de début si les deux sont renseignées.\n\n"

            "Une bannière active est automatiquement "
            "visible pendant sa période de publication.\n\n"

            "Les bannières sont globales pour "
            "tout le site e-commerce."
        ),

        tags=[
            "E-commerce - Administration - Accueil",
        ],

        request_body=EcommerceBannerAdminSerializer,

        responses={
            201: openapi.Response(
                description=(
                    "Bannière créée avec succès."
                ),
                schema=EcommerceBannerAdminSerializer(),
            ),

            400: "Données invalides.",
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
# BANNIÈRES — CONSULTATION ET MODIFICATION
# ============================================================

class EcommerceBannerManageView(
    generics.RetrieveUpdateAPIView
):
    """
    Gestion administrative d'une bannière principale.

    GET :
        Consulte une bannière.

    PATCH :
        Modifie partiellement une bannière.

    La suppression définitive n'est pas autorisée.
    """

    permission_classes = [
        IsAuthenticated,
        CanManageEcommerceContent,
    ]

    serializer_class = EcommerceBannerAdminSerializer

    parser_classes = [
        MultiPartParser,
        FormParser,
    ]

    queryset = EcommerceBanner.objects.all()

    lookup_field = "pk"

    http_method_names = [
        "get",
        "patch",
        "options",
    ]

    # ========================================================
    # GET — CONSULTER UNE BANNIÈRE
    # ========================================================

    @swagger_auto_schema(
        operation_id="ecommerceBannerManageRetrieve",

        operation_summary=(
            "Consulter une bannière principale"
        ),

        operation_description=(
            "Retourne toutes les informations "
            "administratives d'une bannière principale.\n\n"

            "La bannière peut être active, désactivée, "
            "programmée ou expirée.\n\n"

            "Le champ est_en_cours indique son état "
            "de publication sur le site public."
        ),

        tags=[
            "E-commerce - Administration - Accueil",
        ],

        responses={
            200: openapi.Response(
                description=(
                    "Bannière récupérée avec succès."
                ),
                schema=EcommerceBannerAdminSerializer(),
            ),

            401: "Authentification requise.",
            403: "Permission refusée.",
            404: "Bannière introuvable.",
        },
    )
    def get(self, request, *args, **kwargs):

        return super().get(
            request,
            *args,
            **kwargs,
        )

    # ========================================================
    # PATCH — MODIFIER UNE BANNIÈRE
    # ========================================================

    @swagger_auto_schema(
        operation_id="ecommerceBannerManageUpdate",

        operation_summary=(
            "Modifier une bannière principale"
        ),

        operation_description=(
            "Modifie partiellement une bannière "
            "principale du site e-commerce Rio-Gold.\n\n"

            "Les données doivent être envoyées "
            "en multipart/form-data.\n\n"

            "Modifications possibles :\n"
            "- titre et sous-titre ;\n"
            "- description ;\n"
            "- image principale ;\n"
            "- image mobile ;\n"
            "- texte alternatif ;\n"
            "- bouton et lien d'action ;\n"
            "- position du texte ;\n"
            "- période de publication ;\n"
            "- ordre d'affichage ;\n"
            "- activation ou désactivation.\n\n"

            "Les champs non transmis conservent "
            "leurs valeurs existantes.\n\n"

            "Pour désactiver une bannière, "
            "transmettre active=false.\n\n"

            "Pour réactiver une bannière, "
            "transmettre active=true.\n\n"

            "La suppression définitive "
            "n'est pas autorisée."
        ),

        tags=[
            "E-commerce - Administration - Accueil",
        ],

        request_body=EcommerceBannerAdminSerializer,

        responses={
            200: openapi.Response(
                description=(
                    "Bannière modifiée avec succès."
                ),
                schema=EcommerceBannerAdminSerializer(),
            ),

            400: "Données invalides.",
            401: "Authentification requise.",
            403: "Permission refusée.",
            404: "Bannière introuvable.",
        },
    )
    def patch(self, request, *args, **kwargs):

        return super().patch(
            request,
            *args,
            **kwargs,
        )
        
        

# ============================================================
# AVANTAGES — LISTE ET CRÉATION ADMINISTRATIVE
# ============================================================

class EcommerceAvantageListCreateView(
    generics.ListCreateAPIView
):
    """
    Gestion administrative des avantages
    du site e-commerce Rio-Gold.

    GET :
        Liste tous les avantages.

    POST :
        Crée un nouvel avantage.
    """

    permission_classes = [
        IsAuthenticated,
        CanManageEcommerceContent,
    ]

    serializer_class = EcommerceAvantageAdminSerializer

    parser_classes = [
        JSONParser,
    ]

    pagination_class = StandardPagination

    http_method_names = [
        "get",
        "post",
        "options",
    ]

    queryset = EcommerceAvantage.objects.all().order_by(
        "ordre_affichage",
        "-created_at",
        "-pk",
    )

    # ========================================================
    # GET — LISTE ADMINISTRATIVE
    # ========================================================

    @swagger_auto_schema(
        operation_id="ecommerceAvantageManageList",

        operation_summary=(
            "Lister les avantages"
        ),

        operation_description=(
            "Retourne tous les avantages du "
            "site e-commerce Rio-Gold.\n\n"

            "La liste comprend :\n"
            "- les avantages actifs ;\n"
            "- les avantages désactivés ;\n"
            "- les avantages affichés sur l'accueil ;\n"
            "- les avantages masqués sur l'accueil.\n\n"

            "Les résultats sont paginés.\n\n"

            "Accessible aux administrateurs autorisés "
            "et aux managers actifs et vérifiés."
        ),

        tags=[
            "E-commerce - Administration - Accueil",
        ],

        responses={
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
        operation_id="ecommerceAvantageManageCreate",

        operation_summary=(
            "Créer un avantage"
        ),

        operation_description=(
            "Crée un nouvel avantage commercial "
            "pour le site e-commerce Rio-Gold.\n\n"

            "Les données doivent être envoyées "
            "au format JSON.\n\n"

            "Champs obligatoires :\n"
            "- titre ;\n"
            "- icone.\n\n"

            "Icônes autorisées :\n"
            "- gem ;\n"
            "- shield-check ;\n"
            "- truck ;\n"
            "- headset ;\n"
            "- award ;\n"
            "- gift ;\n"
            "- credit-card ;\n"
            "- package-check.\n\n"

            "L'avantage sera visible sur la page "
            "d'accueil si active=True et "
            "afficher_accueil=True.\n\n"

            "Les avantages sont globaux pour "
            "tout le site e-commerce."
        ),

        tags=[
            "E-commerce - Administration - Accueil",
        ],

        request_body=EcommerceAvantageAdminSerializer,

        responses={
            201: openapi.Response(
                description=(
                    "Avantage créé avec succès."
                ),
                schema=EcommerceAvantageAdminSerializer(),
            ),

            400: "Données invalides.",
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
# AVANTAGES — CONSULTATION ET MODIFICATION
# ============================================================

class EcommerceAvantageManageView(
    generics.RetrieveUpdateAPIView
):
    """
    Gestion administrative d'un avantage.

    GET :
        Consulte un avantage.

    PATCH :
        Modifie partiellement un avantage.

    La suppression définitive n'est pas autorisée.
    """

    permission_classes = [
        IsAuthenticated,
        CanManageEcommerceContent,
    ]

    serializer_class = EcommerceAvantageAdminSerializer

    parser_classes = [
        JSONParser,
    ]

    queryset = EcommerceAvantage.objects.all()

    lookup_field = "pk"

    http_method_names = [
        "get",
        "patch",
        "options",
    ]

    # ========================================================
    # GET — CONSULTATION
    # ========================================================

    @swagger_auto_schema(
        operation_id="ecommerceAvantageManageRetrieve",

        operation_summary=(
            "Consulter un avantage"
        ),

        operation_description=(
            "Retourne toutes les informations "
            "administratives d'un avantage.\n\n"

            "L'avantage peut être actif, "
            "désactivé ou masqué sur l'accueil."
        ),

        tags=[
            "E-commerce - Administration - Accueil",
        ],

        responses={
            200: openapi.Response(
                description=(
                    "Avantage récupéré avec succès."
                ),
                schema=EcommerceAvantageAdminSerializer(),
            ),

            401: "Authentification requise.",
            403: "Permission refusée.",
            404: "Avantage introuvable.",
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
        operation_id="ecommerceAvantageManageUpdate",

        operation_summary=(
            "Modifier un avantage"
        ),

        operation_description=(
            "Modifie partiellement un avantage "
            "du site e-commerce Rio-Gold.\n\n"

            "Modifications possibles :\n"
            "- titre ;\n"
            "- description ;\n"
            "- icone ;\n"
            "- ordre_affichage ;\n"
            "- afficher_accueil ;\n"
            "- active.\n\n"

            "Les champs non transmis conservent "
            "leurs valeurs existantes.\n\n"

            "Pour désactiver un avantage, "
            "transmettre active=false.\n\n"

            "Pour masquer un avantage sur l'accueil, "
            "transmettre afficher_accueil=false.\n\n"

            "La suppression définitive "
            "n'est pas autorisée."
        ),

        tags=[
            "E-commerce - Administration - Accueil",
        ],

        request_body=EcommerceAvantageAdminSerializer,

        responses={
            200: openapi.Response(
                description=(
                    "Avantage modifié avec succès."
                ),
                schema=EcommerceAvantageAdminSerializer(),
            ),

            400: "Données invalides.",
            401: "Authentification requise.",
            403: "Permission refusée.",
            404: "Avantage introuvable.",
        },
    )
    def patch(self, request, *args, **kwargs):

        return super().patch(
            request,
            *args,
            **kwargs,
        )
        


# ============================================================
# CATÉGORIES — LISTE ET CRÉATION ADMINISTRATIVE
# ============================================================

class EcommerceCategorieListCreateView(
    generics.ListCreateAPIView
):
    """
    Gestion administrative des publications
    commerciales des catégories de bijoux.

    GET :
        Liste toutes les publications.

    POST :
        Crée une publication e-commerce.
    """

    permission_classes = [
        IsAuthenticated,
        CanManageEcommerceContent,
    ]

    serializer_class = EcommerceCategorieAdminSerializer

    parser_classes = [
        MultiPartParser,
        FormParser,
    ]

    pagination_class = StandardPagination

    http_method_names = [
        "get",
        "post",
        "options",
    ]

    queryset = (
        EcommerceCategorie.objects
        .select_related("categorie")
        .all()
        .order_by(
            "ordre_affichage",
            "-created_at",
            "-pk",
        )
    )

    # ========================================================
    # GET — LISTE ADMINISTRATIVE
    # ========================================================

    @swagger_auto_schema(
        operation_id="ecommerceCategorieManageList",

        operation_summary=(
            "Lister les catégories e-commerce"
        ),

        operation_description=(
            "Retourne toutes les publications "
            "commerciales des catégories de bijoux.\n\n"

            "La liste comprend :\n"
            "- les catégories actives ;\n"
            "- les catégories désactivées ;\n"
            "- les catégories affichées sur l'accueil ;\n"
            "- les catégories masquées sur l'accueil.\n\n"

            "Les informations de la catégorie "
            "originale sont également retournées.\n\n"

            "Les résultats sont paginés.\n\n"

            "Accessible aux administrateurs autorisés "
            "et aux managers actifs et vérifiés."
        ),

        tags=[
            "E-commerce - Administration - Accueil",
        ],

        responses={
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
        operation_id="ecommerceCategorieManageCreate",

        operation_summary=(
            "Créer une catégorie e-commerce"
        ),

        operation_description=(
            "Crée une publication commerciale "
            "à partir d'une catégorie existante "
            "dans l'application store.\n\n"

            "Le champ categorie est obligatoire.\n\n"

            "Une catégorie originale ne peut "
            "posséder qu'une seule publication "
            "e-commerce.\n\n"

            "Le titre, la description et "
            "l'image commerciale sont facultatifs.\n\n"

            "En l'absence de titre ou d'image "
            "commerciale, les informations "
            "originales sont utilisées.\n\n"

            "Les données doivent être envoyées "
            "au format multipart/form-data.\n\n"

            "La taille maximale de l'image "
            "est de 5 Mo.\n\n"

            "La publication est désactivée "
            "par défaut."
        ),

        tags=[
            "E-commerce - Administration - Accueil",
        ],

        request_body=EcommerceCategorieAdminSerializer,

        responses={
            201: openapi.Response(
                description=(
                    "Catégorie e-commerce créée "
                    "avec succès."
                ),
                schema=EcommerceCategorieAdminSerializer(),
            ),

            400: (
                "Données invalides ou catégorie "
                "déjà publiée."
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

    # ========================================================
    # ENREGISTREMENT SÉCURISÉ
    # ========================================================

    def perform_create(self, serializer):

        categorie = serializer.validated_data[
            "categorie"
        ]

        try:

            with transaction.atomic():

                serializer.save()

        except IntegrityError:

            if EcommerceCategorie.objects.filter(
                categorie=categorie,
            ).exists():

                raise serializers.ValidationError(
                    {
                        "categorie": [
                            "Cette catégorie possède déjà "
                            "une publication e-commerce."
                        ],
                    }
                )

            raise
        
        

# ============================================================
# CATÉGORIES — CONSULTATION ET MODIFICATION
# ============================================================

class EcommerceCategorieManageView(
    generics.RetrieveUpdateAPIView
):
    """
    Gestion administrative d'une publication
    commerciale de catégorie.

    GET :
        Consulte une publication.

    PATCH :
        Modifie partiellement une publication.

    La suppression définitive n'est pas autorisée.
    """

    permission_classes = [
        IsAuthenticated,
        CanManageEcommerceContent,
    ]

    serializer_class = EcommerceCategorieAdminSerializer

    parser_classes = [
        MultiPartParser,
        FormParser,
    ]

    queryset = (
        EcommerceCategorie.objects
        .select_related("categorie")
        .all()
    )

    lookup_field = "pk"

    http_method_names = [
        "get",
        "patch",
        "options",
    ]

    # ========================================================
    # GET — CONSULTATION
    # ========================================================

    @swagger_auto_schema(
        operation_id="ecommerceCategorieManageRetrieve",

        operation_summary=(
            "Consulter une catégorie e-commerce"
        ),

        operation_description=(
            "Retourne les informations administratives "
            "d'une publication commerciale.\n\n"

            "La catégorie peut être active, "
            "désactivée ou masquée sur l'accueil.\n\n"

            "Les informations de la catégorie "
            "originale sont également retournées."
        ),

        tags=[
            "E-commerce - Administration - Accueil",
        ],

        responses={
            200: openapi.Response(
                description=(
                    "Catégorie récupérée avec succès."
                ),
                schema=EcommerceCategorieAdminSerializer(),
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
        operation_id="ecommerceCategorieManageUpdate",

        operation_summary=(
            "Modifier une catégorie e-commerce"
        ),

        operation_description=(
            "Modifie partiellement une publication "
            "commerciale de catégorie.\n\n"

            "Champs modifiables :\n"
            "- titre ;\n"
            "- description ;\n"
            "- image ;\n"
            "- texte_alternatif ;\n"
            "- ordre_affichage ;\n"
            "- afficher_accueil ;\n"
            "- active.\n\n"

            "La catégorie de référence "
            "ne peut pas être modifiée.\n\n"

            "Les champs non transmis conservent "
            "leurs valeurs existantes.\n\n"

            "Pour désactiver une publication, "
            "transmettre active=false.\n\n"

            "Pour masquer une catégorie uniquement "
            "sur l'accueil, transmettre "
            "afficher_accueil=false.\n\n"

            "Les données doivent être envoyées "
            "au format multipart/form-data.\n\n"

            "La suppression définitive "
            "n'est pas autorisée."
        ),

        tags=[
            "E-commerce - Administration - Accueil",
        ],

        request_body=EcommerceCategorieAdminSerializer(
            partial=True,
        ),

        responses={
            200: openapi.Response(
                description=(
                    "Catégorie modifiée avec succès."
                ),
                schema=EcommerceCategorieAdminSerializer(),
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

    # ========================================================
    # MODIFICATION ATOMIQUE
    # ========================================================

    @transaction.atomic
    def perform_update(self, serializer):

        serializer.save()
        
        

