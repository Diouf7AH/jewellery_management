# e_commerce/views/public/home_views.py

# Swagger
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
# Django REST Framework
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

# Selectors
from e_commerce.selectors.home import (get_active_avantages,
                                       get_active_banners,
                                       get_active_categories,
                                       get_active_header, get_active_top_bar,
                                       get_published_categories)
from e_commerce.selectors.produits import (get_catalogue_historiques_accueil,
                                           get_catalogue_produits_accueil,
                                           get_ecommerce_produits)
# Serializers publics
from e_commerce.serializers.public.home import (
    EcommerceAvantagePublicSerializer, EcommerceBannerPublicSerializer,
    EcommerceCategoriePublicSerializer, EcommerceHeaderPublicSerializer,
    EcommerceHomeQuerySerializer, EcommerceHomeSerializer,
    EcommerceTopBarPublicSerializer)

# ============================================================
# PAGE D'ACCUEIL E-COMMERCE
# ============================================================

# class EcommerceHomeView(APIView):

#     permission_classes = [AllowAny]

#     authentication_classes = []

#     # ========================================================
#     # SWAGGER
#     # ========================================================

#     @swagger_auto_schema(
#         operation_id="ecommerceHome",

#         operation_summary=(
#             "Page d'accueil e-commerce"
#         ),

#         operation_description=(
#             "### Notre sélection de bijoux\n\n"

#             "Retourne au maximum 8 bijoux sélectionnés "
#             "pour la page d'accueil.\n\n"

#             "Les produits doivent être publiés, "
#             "disponibles physiquement et autorisés "
#             "à apparaître sur l'accueil.\n\n"

#             "Les stocks pris en compte sont :\n"

#             "- Stock libre du magasin.\n"
#             "- Stock vitrine des vendeurs.\n"
#             "- Stock dédié e-commerce.\n\n"

#             "Un seul résultat par produit.\n\n"

#             "Les produits épuisés ne sont pas affichés "
#             "dans cette section.\n\n"
            
#             "### Nos anciennes créations et arrivages\n\n"

#             "Retourne au maximum 4 anciennes créations "
#             "publiées dont le stock physique global "
#             "est épuisé.\n\n"

#             "Les prix ne sont pas exposés.\n\n"),

#         tags=["E-commerce - Accueil"],

#         security=[],

#         query_serializer=EcommerceHomeQuerySerializer,

#         responses={
#             200: openapi.Response(
#                 description=(
#                     "Données de la page d'accueil "
#                     "récupérées avec succès."
#                 ),
#                 schema=EcommerceHomeSerializer(),
#             ),

#             400: openapi.Response(
#                 description=(
#                     "Paramètres de requête invalides."
#                 ),
#                 examples={
#                     "application/json": {
#                         "bijouterie_id": [
#                             "Assurez-vous que cette valeur "
#                             "est supérieure ou égale à 1."
#                         ]
#                     }
#                 },
#             ),
#         },
#     )

#     # ========================================================
#     # GET — PAGE D'ACCUEIL
#     # ========================================================

#     def get(self, request):

#         context = {
#             "request": request,
#         }

#         # ====================================================
#         # 1. VALIDATION DES PARAMÈTRES
#         # ====================================================

#         query_serializer = EcommerceHomeQuerySerializer(
#             data=request.query_params,
#         )

#         query_serializer.is_valid(
#             raise_exception=True,
#         )

#         bijouterie_id = (
#             query_serializer.validated_data.get(
#                 "bijouterie_id"
#             )
#         )

#         # ====================================================
#         # 2. TOP BAR ET HEADER
#         # ====================================================

#         top_bar = get_active_top_bar()

#         header = get_active_header()

#         # ====================================================
#         # 3. BANNIÈRES PRINCIPALES
#         # ====================================================

#         banners = get_active_banners()

#         # ====================================================
#         # 4. AVANTAGES
#         # ====================================================

#         avantages = get_active_avantages()

#         # ====================================================
#         # 5. CATÉGORIES DE BIJOUX
#         # ====================================================

#         categories = get_active_categories()

#         # ====================================================
#         # 6. NOTRE SÉLECTION DE BIJOUX
#         # ====================================================

#         produits_selection = get_catalogue_produits_accueil(
#             bijouterie_id=bijouterie_id,
#         )
        
#         # ====================================================
#         # NOS ANCIENNES CRÉATIONS ET ARRIVAGES
#         # ====================================================

#         produits_historiques = (
#             get_catalogue_historiques_accueil(
#                 bijouterie_id=bijouterie_id,
#             )
#         )

#         # ====================================================
#         # 7. DONNÉES DE LA PAGE D'ACCUEIL
#         # ====================================================

#         data = {

#             "top_bar": top_bar,

#             "header": header,

#             "banners": banners,

#             "avantages": avantages,

#             "categories": categories,

#             "produits_selection": produits_selection,

#             "produits_historiques": produits_historiques,
#         }

#         # ====================================================
#         # 8. SERIALISATION
#         # ====================================================

#         serializer = EcommerceHomeSerializer(
#             instance=data,
#             context=context,
#         )

#         # ====================================================
#         # 9. RÉPONSE
#         # ====================================================

#         return Response(
#             serializer.data,
#             status=status.HTTP_200_OK,
#         )

# class EcommerceTopBarView(APIView):
#     """
#     Retourne la configuration active de la Top Bar.

#     Accessible sans authentification.
#     """

#     permission_classes = [AllowAny]

#     authentication_classes = []

#     @swagger_auto_schema(
#         operation_id="ecommerceTopBar",

#         operation_summary=(
#             "Consulter la Top Bar publique"
#         ),

#         operation_description=(
#             "Retourne la configuration active de la "
#             "Top Bar du site e-commerce Rio-Gold.\n\n"

#             "Aucune authentification requise.\n\n"

#             "Si la Top Bar est désactivée ou inexistante, "
#             "aucun contenu n'est retourné."
#         ),

#         tags=["E-commerce - Accueil"],

#         security=[],

#         responses={
#             200: openapi.Response(
#                 description="Configuration de la Top Bar.",
#                 schema=EcommerceTopBarPublicSerializer(),
#             ),

#             204: "Top Bar désactivée ou inexistante.",
#         },
#     )
#     def get(self, request):

#         top_bar = get_active_top_bar()

#         if top_bar is None:
#             return Response(
#                 status=status.HTTP_204_NO_CONTENT,
#             )

#         serializer = EcommerceTopBarPublicSerializer(
#             top_bar,
#             context={"request": request},
#         )

#         return Response(
#             serializer.data,
#             status=status.HTTP_200_OK,
#         )
        



# class EcommerceHeaderView(APIView):
#     """
#     Retourne la configuration globale active
#     du Header du site e-commerce Rio-Gold.

#     Accessible sans authentification.
#     """

#     permission_classes = [AllowAny]

#     authentication_classes = []

#     # ========================================================
#     # SWAGGER
#     # ========================================================

#     @swagger_auto_schema(
#         operation_id="ecommerceHeader",

#         operation_summary=(
#             "Consulter le Header public"
#         ),

#         operation_description=(
#             "Retourne la configuration globale active "
#             "du Header du site e-commerce Rio-Gold.\n\n"

#             "Informations retournées :\n"
#             "- informations de la bijouterie de référence ;\n"
#             "- logos de la bijouterie ;\n"
#             "- slogan du site ;\n"
#             "- configuration du menu de navigation ;\n"
#             "- catégories affichées dans le menu ;\n"
#             "- affichage de la recherche ;\n"
#             "- affichage du compte client ;\n"
#             "- affichage des favoris ;\n"
#             "- affichage du panier.\n\n"

#             "Le Header est global pour tout le site.\n\n"

#             "Aucune authentification requise.\n\n"

#             "Si le Header est désactivé ou inexistant, "
#             "aucun contenu n'est retourné."
#         ),

#         tags=["E-commerce - Accueil"],

#         security=[],

#         responses={
#             200: openapi.Response(
#                 description=(
#                     "Configuration du Header "
#                     "récupérée avec succès."
#                 ),
#                 schema=EcommerceHeaderPublicSerializer(),
#             ),

#             204: (
#                 "Header désactivé ou inexistant."
#             ),
#         },
#     )

#     # ========================================================
#     # GET — RÉCUPÉRER LE HEADER
#     # ========================================================

#     def get(self, request):

#         header = get_active_header()

#         if header is None:

#             return Response(
#                 status=status.HTTP_204_NO_CONTENT,
#             )

#         serializer = EcommerceHeaderPublicSerializer(
#             header,
#             context={
#                 "request": request,
#             },
#         )

#         return Response(
#             serializer.data,
#             status=status.HTTP_200_OK,
#         )
        


# ============================================================
# BANNIÈRES PRINCIPALES PUBLIQUES
# ============================================================

# class EcommerceBannerListView(APIView):
#     """
#     Retourne les bannières principales actuellement
#     visibles sur le site e-commerce Rio-Gold.

#     Accessible sans authentification.
#     """

#     permission_classes = [AllowAny]

#     authentication_classes = []

#     # ========================================================
#     # SWAGGER
#     # ========================================================

#     @swagger_auto_schema(
#         operation_id="ecommerceBannerList",

#         operation_summary=(
#             "Consulter les bannières principales"
#         ),

#         operation_description=(
#             "Retourne la liste des bannières principales "
#             "actuellement visibles sur le site "
#             "e-commerce Rio-Gold.\n\n"

#             "Conditions de publication :\n"
#             "- la bannière doit être active ;\n"
#             "- la date de début doit être atteinte "
#             "ou non renseignée ;\n"
#             "- la date de fin ne doit pas être atteinte "
#             "ou doit être non renseignée.\n\n"

#             "Informations retournées :\n"
#             "- titre et sous-titre ;\n"
#             "- description ;\n"
#             "- image principale ;\n"
#             "- image mobile facultative ;\n"
#             "- texte alternatif ;\n"
#             "- bouton et lien d'action ;\n"
#             "- position du texte ;\n"
#             "- ordre d'affichage.\n\n"

#             "Les bannières sont globales pour tout "
#             "le site e-commerce.\n\n"

#             "Elles sont triées par ordre d'affichage "
#             "croissant, puis de la plus récente "
#             "à la plus ancienne.\n\n"

#             "Si aucune bannière n'est disponible, "
#             "une liste vide est retournée.\n\n"

#             "Aucune authentification requise."
#         ),

#         tags=["E-commerce - Accueil"],

#         security=[],

#         responses={
#             200: openapi.Response(
#                 description=(
#                     "Liste des bannières principales "
#                     "récupérée avec succès."
#                 ),
#                 schema=EcommerceBannerPublicSerializer(
#                     many=True,
#                 ),
#             ),
#         },
#     )

#     # ========================================================
#     # GET — LISTER LES BANNIÈRES
#     # ========================================================

#     def get(self, request):

#         banners = get_active_banners()

#         serializer = EcommerceBannerPublicSerializer(
#             banners,
#             many=True,
#             context={
#                 "request": request,
#             },
#         )

#         return Response(
#             serializer.data,
#             status=status.HTTP_200_OK,
#         )
        

# ============================================================
# AVANTAGES — LISTE PUBLIQUE
# ============================================================

# class EcommerceAvantageListView(APIView):
#     """
#     Liste publique des avantages et engagements
#     du site e-commerce Rio-Gold.
#     """

#     permission_classes = [AllowAny]

#     authentication_classes = []

#     @swagger_auto_schema(
#         operation_id="ecommerceAvantageList",

#         operation_summary=(
#             "Consulter les avantages"
#         ),

#         operation_description=(
#             "Retourne les avantages et engagements "
#             "du site e-commerce Rio-Gold.\n\n"

#             "Conditions de publication :\n"
#             "- active=True ;\n"
#             "- afficher_accueil=True.\n\n"

#             "Les avantages sont globaux pour "
#             "tout le site e-commerce.\n\n"

#             "Les résultats sont classés par "
#             "ordre d'affichage croissant.\n\n"

#             "Si aucun avantage n'est disponible, "
#             "une liste vide est retournée.\n\n"

#             "Cette API est accessible "
#             "sans authentification."
#         ),

#         tags=[
#             "E-commerce - Accueil",
#         ],

#         security=[],

#         responses={
#             200: openapi.Response(
#                 description=(
#                     "Liste des avantages actifs."
#                 ),
#                 schema=(
#                     EcommerceAvantagePublicSerializer(
#                         many=True,
#                     )
#                 ),
#             ),
#         },
#     )
#     def get(self, request):

#         avantages = get_active_avantages()

#         serializer = EcommerceAvantagePublicSerializer(
#             avantages,
#             many=True,
#             context={
#                 "request": request,
#             },
#         )

#         return Response(
#             serializer.data,
#             status=status.HTTP_200_OK,
#         )
        
        

# ============================================================
# CATÉGORIES E-COMMERCE — LISTE PUBLIQUE
# ============================================================

# class EcommerceCategorieListView(APIView):
#     """
#     Liste publique des catégories de bijoux
#     publiées sur le site e-commerce Rio-Gold.
#     """

#     permission_classes = [AllowAny]

#     authentication_classes = []

#     # ========================================================
#     # SWAGGER
#     # ========================================================

#     @swagger_auto_schema(
#         operation_id="ecommerceCategorieList",

#         operation_summary=(
#             "Consulter les catégories de bijoux"
#         ),

#         operation_description=(
#             "Retourne toutes les catégories de bijoux "
#             "actives sur le site e-commerce Rio-Gold.\n\n"

#             "Les catégories sont globales et ne "
#             "dépendent pas d'une bijouterie.\n\n"

#             "Par défaut, toutes les catégories "
#             "actives sont retournées, même celles "
#             "qui ne sont pas affichées sur l'accueil.\n\n"

#             "Le paramètre accueil=true permet "
#             "de retourner uniquement les catégories "
#             "visibles sur la page d'accueil.\n\n"

#             "Les résultats sont classés par "
#             "ordre d'affichage croissant.\n\n"

#             "En l'absence de titre ou d'image "
#             "commerciale, les informations de "
#             "la catégorie originale sont utilisées.\n\n"

#             "Cette API est accessible "
#             "sans authentification."
#         ),

#         tags=[
#             "E-commerce - Accueil",
#         ],

#         security=[],

#         manual_parameters=[
#             openapi.Parameter(
#                 name="accueil",
#                 in_=openapi.IN_QUERY,
#                 description=(
#                     "Retourner uniquement les catégories "
#                     "visibles sur la page d'accueil."
#                 ),
#                 type=openapi.TYPE_BOOLEAN,
#                 required=False,
#                 default=False,
#             ),
#         ],

#         responses={
#             200: openapi.Response(
#                 description=(
#                     "Liste des catégories publiées."
#                 ),
#                 schema=EcommerceCategoriePublicSerializer(
#                     many=True,
#                 ),
#             ),

#             400: "Paramètre accueil invalide.",
#         },
#     )

#     # ========================================================
#     # GET — CATÉGORIES PUBLIQUES
#     # ========================================================

#     def get(self, request):

#         accueil = request.query_params.get(
#             "accueil",
#             "false",
#         ).strip().lower()

#         # ====================================================
#         # 1. VALIDATION DU PARAMÈTRE
#         # ====================================================

#         if accueil not in ("true", "false"):

#             return Response(
#                 {
#                     "accueil": [
#                         "Utilisez true ou false."
#                     ],
#                 },
#                 status=status.HTTP_400_BAD_REQUEST,
#             )

#         # ====================================================
#         # 2. RÉCUPÉRATION DES CATÉGORIES
#         # ====================================================

#         if accueil == "true":

#             categories = get_active_categories()

#         else:

#             categories = get_published_categories()

#         # ====================================================
#         # 3. SERIALISATION
#         # ====================================================

#         serializer = EcommerceCategoriePublicSerializer(
#             categories,
#             many=True,
#             context={
#                 "request": request,
#             },
#         )

#         # ====================================================
#         # 4. RÉPONSE
#         # ====================================================

#         return Response(
#             serializer.data,
#             status=status.HTTP_200_OK,
#         )
