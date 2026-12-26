# reparation/views.py
# ============================================================
# DJANGO
# ============================================================
from dateutil.relativedelta import relativedelta
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.utils.http import content_disposition_header
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.generics import GenericAPIView
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from backend.bijouteries import get_user_bijouteries
from backend.pagination import StandardPagination
from backend.permissions import (CanCreateReparation,
                                 CanProcessReparationPayment,
                                 CanViewReparation,
                                 CanViewReparationDepositTicket,
                                 CanViewReparationPaymentReceipt,
                                 IsStaffAuthenticated)
from backend.roles import (ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER, ROLE_VENDOR,
                           get_role_name)
from reparation.models import Reparation
from reparation.serializers import (PaiementReparationCreateSerializer,
                                    ReparationCreateSerializer,
                                    ReparationDetailSerializer,
                                    ReparationListSerializer,
                                    get_reparation_create_data)
from reparation.services.paiement_reparation_service import payer_reparation
from reparation.services.recu_paiement import generer_recu_paiement_pdf
from reparation.services.reparation_service import (
    ROLES_CREATION, ROLES_PAIEMENT, ROLES_RECU_PAIEMENT,
    verifier_permission_dossier_reparation, verifier_permission_reparation)
from reparation.services.ticket_reparation_A5 import generer_ticket_depot_pdf
from sale.models import Client, ClientBijouterie
from store.models import Bijouterie

# ============================================================
# LISTE DES PRESTATIONS DE NETTOYAGE ET DE RÉPARATION
# ============================================================

class ReparationListAPIView(generics.ListAPIView):
    """
    Liste paginée des prestations de nettoyage
    et de réparation Rio-Gold.

    Permissions :
    - Admin : toutes les bijouteries autorisées.
    - Manager : uniquement ses bijouteries.
    - Vendeur : uniquement ses propres dossiers
                dans sa bijouterie.
    - Caissier : tous les dossiers de sa bijouterie.

    Filtres :
    - periode : 1_mois, 3_mois, 1_an, tout.
    - statut : en_cours, pret_paye, tout.
    - type_prestation : nettoyage, reparation, tout.
    - bijouterie_id.
    - search : numéro du dossier.

    Pagination :
    - 20 résultats par défaut.
    - 100 résultats maximum par page.
    """

    serializer_class = ReparationListSerializer

    permission_classes = [
        IsStaffAuthenticated,
        CanViewReparation,
    ]

    pagination_class = StandardPagination

    http_method_names = [
        "get",
        "head",
        "options",
    ]

    ALLOWED_ROLES = {
        ROLE_ADMIN,
        ROLE_MANAGER,
        ROLE_VENDOR,
        ROLE_CASHIER,
    }

    # ========================================================
    # SWAGGER
    # ========================================================

    @swagger_auto_schema(
        operation_id="reparationList",

        operation_summary=(
            "Lister les nettoyages et réparations"
        ),

        operation_description=(
            "Retourne la liste paginée des prestations "
            "accessibles à l'utilisateur connecté.\n\n"

            "### Rôles autorisés\n"
            "- Administrateur : toutes les bijouteries "
            "autorisées.\n"
            "- Manager : uniquement ses bijouteries.\n"
            "- Vendeur : uniquement ses propres dossiers "
            "dans sa bijouterie.\n"
            "- Caissier : tous les dossiers "
            "de sa bijouterie.\n"
            "- Acheteur : accès interdit.\n\n"

            "### Types de prestations\n"
            "- nettoyage : nettoyage de bijoux.\n"
            "- reparation : réparation de bijoux.\n\n"

            "### Statuts\n"
            "- en_cours : prestation enregistrée "
            "et non payée.\n"
            "- pret_paye : prestation terminée "
            "et intégralement payée.\n\n"

            "### Filtres disponibles\n"
            "- Période.\n"
            "- Statut.\n"
            "- Type de prestation.\n"
            "- Bijouterie.\n"
            "- Numéro du dossier.\n\n"

            "Par défaut, seules les prestations "
            "du dernier mois sont retournées."
        ),

        manual_parameters=[

            openapi.Parameter(
                "periode",
                openapi.IN_QUERY,
                description="Période de consultation.",
                type=openapi.TYPE_STRING,
                enum=[
                    "1_mois",
                    "3_mois",
                    "1_an",
                    "tout",
                ],
                default="1_mois",
                required=False,
            ),

            openapi.Parameter(
                "statut",
                openapi.IN_QUERY,
                description="Statut de la prestation.",
                type=openapi.TYPE_STRING,
                enum=[
                    "tout",
                    *Reparation.Statut.values,
                ],
                default="tout",
                required=False,
            ),

            openapi.Parameter(
                "type_prestation",
                openapi.IN_QUERY,
                description="Type de prestation.",
                type=openapi.TYPE_STRING,
                enum=[
                    "tout",
                    *Reparation.TypePrestation.values,
                ],
                default="tout",
                required=False,
            ),

            openapi.Parameter(
                "bijouterie_id",
                openapi.IN_QUERY,
                description="Identifiant de la bijouterie.",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),

            openapi.Parameter(
                "search",
                openapi.IN_QUERY,
                description="Numéro du dossier.",
                type=openapi.TYPE_STRING,
                required=False,
            ),

            openapi.Parameter(
                "page",
                openapi.IN_QUERY,
                description="Numéro de page.",
                type=openapi.TYPE_INTEGER,
                default=1,
                required=False,
            ),

            openapi.Parameter(
                "page_size",
                openapi.IN_QUERY,
                description=(
                    "Nombre de résultats par page. "
                    "Par défaut : 20. Maximum : 100."
                ),
                type=openapi.TYPE_INTEGER,
                default=20,
                required=False,
            ),
        ],

        responses={

            200: openapi.Response(
                description=(
                    "Liste paginée des prestations."
                ),

                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,

                    properties={

                        "count": openapi.Schema(
                            type=openapi.TYPE_INTEGER,
                        ),

                        "next": openapi.Schema(
                            type=openapi.TYPE_STRING,
                            x_nullable=True,
                        ),

                        "previous": openapi.Schema(
                            type=openapi.TYPE_STRING,
                            x_nullable=True,
                        ),

                        "results": openapi.Schema(
                            type=openapi.TYPE_ARRAY,
                            items=openapi.Schema(
                                type=openapi.TYPE_OBJECT,
                            ),
                        ),
                    },
                ),
            ),

            400: "Paramètres invalides.",

            401: "Authentification obligatoire.",

            403: "Accès refusé.",

            404: "Page introuvable.",
        },

        tags=["Gestion des Réparations"],
    )
    def get(self, request, *args, **kwargs):

        response = super().get(
            request,
            *args,
            **kwargs,
        )

        # ====================================================
        # PROTECTION DES DONNÉES
        # ====================================================

        response["Cache-Control"] = (
            "private, no-store, max-age=0"
        )

        return response

    # ========================================================
    # QUERYSET
    # ========================================================

    def get_queryset(self):

        # ====================================================
        # 1. SWAGGER
        # ====================================================

        if getattr(self, "swagger_fake_view", False):

            return Reparation.objects.none()

        user = self.request.user

        params = self.request.query_params

        # ====================================================
        # 2. VÉRIFIER LE RÔLE
        # ====================================================

        role = (
            get_role_name(user) or ""
        ).strip().lower()

        if (
            not user.is_active
            or role not in self.ALLOWED_ROLES
        ):

            raise PermissionDenied(
                "Vous n'êtes pas autorisé à consulter "
                "les prestations."
            )

        # ====================================================
        # 3. DÉTERMINER LES BIJOUTERIES ACCESSIBLES
        # ====================================================

        vendor = None

        # ----------------------------------------------------
        # 3.1 ADMINISTRATEUR
        # ----------------------------------------------------

        if role == ROLE_ADMIN:

            bijouteries = get_user_bijouteries(user)

        # ----------------------------------------------------
        # 3.2 MANAGER
        # ----------------------------------------------------

        elif role == ROLE_MANAGER:

            manager = getattr(
                user,
                "staff_manager_profile",
                None,
            )

            if not (
                manager
                and manager.verifie
            ):

                raise PermissionDenied(
                    "Profil manager introuvable "
                    "ou désactivé."
                )

            bijouteries = manager.bijouteries.all()

        # ----------------------------------------------------
        # 3.3 VENDEUR
        # ----------------------------------------------------

        elif role == ROLE_VENDOR:

            vendor = getattr(
                user,
                "staff_vendor_profile",
                None,
            )

            if not (
                vendor
                and vendor.verifie
                and vendor.bijouterie_id
            ):

                raise PermissionDenied(
                    "Profil vendeur introuvable, "
                    "désactivé ou sans bijouterie."
                )

            bijouteries = Bijouterie.objects.filter(
                pk=vendor.bijouterie_id,
            )

        # ----------------------------------------------------
        # 3.4 CAISSIER
        # ----------------------------------------------------

        elif role == ROLE_CASHIER:

            cashier = getattr(
                user,
                "staff_cashier_profile",
                None,
            )

            if not (
                cashier
                and cashier.verifie
                and cashier.bijouterie_id
            ):

                raise PermissionDenied(
                    "Profil caissier introuvable, "
                    "désactivé ou sans bijouterie."
                )

            bijouteries = Bijouterie.objects.filter(
                pk=cashier.bijouterie_id,
            )

        # ----------------------------------------------------
        # 3.5 AUTRES RÔLES
        # ----------------------------------------------------

        else:

            raise PermissionDenied(
                "Accès refusé."
            )

        # ====================================================
        # 4. VÉRIFIER LES BIJOUTERIES ACCESSIBLES
        # ====================================================

        if not bijouteries.exists():

            raise PermissionDenied(
                "Aucune bijouterie accessible."
            )

        # ====================================================
        # 5. QUERYSET OPTIMISÉ
        # ====================================================

        queryset = (
            Reparation.objects
            .select_related(
                "bijouterie",
                "client",
                "vendeur",
                "paiement",
            )
            .prefetch_related(
                "bijoux",
            )
            .filter(
                bijouterie__in=bijouteries,
            )
        )

        # ====================================================
        # 6. PÉRIMÈTRE VENDEUR
        # ====================================================

        if vendor is not None:

            queryset = queryset.filter(
                vendeur_id=vendor.pk,
                bijouterie_id=vendor.bijouterie_id,
            )

        # ====================================================
        # 7. FILTRE BIJOUTERIE
        # ====================================================

        bijouterie_id = (
            params.get("bijouterie_id") or ""
        ).strip()

        if bijouterie_id:

            try:

                bijouterie_id = int(bijouterie_id)

                if bijouterie_id <= 0:

                    raise ValueError

            except (TypeError, ValueError):

                raise ValidationError({
                    "bijouterie_id": (
                        "Identifiant de bijouterie invalide."
                    )
                })

            if not bijouteries.filter(
                pk=bijouterie_id,
            ).exists():

                raise PermissionDenied(
                    "Vous n'avez pas accès "
                    "à cette bijouterie."
                )

            queryset = queryset.filter(
                bijouterie_id=bijouterie_id,
            )

        # ====================================================
        # 8. FILTRE PÉRIODE
        # ====================================================

        periode = (
            params.get("periode", "1_mois")
            or "1_mois"
        ).strip().lower()

        periodes = {
            "1_mois": relativedelta(months=1),
            "3_mois": relativedelta(months=3),
            "1_an": relativedelta(years=1),
        }

        if periode != "tout":

            if periode not in periodes:

                raise ValidationError({
                    "periode": (
                        "Valeurs autorisées : "
                        "1_mois, 3_mois, 1_an, tout."
                    )
                })

            maintenant = timezone.now()

            date_debut = (
                maintenant - periodes[periode]
            )

            queryset = queryset.filter(
                date_depot__gte=date_debut,
                date_depot__lte=maintenant,
            )

        # ====================================================
        # 9. FILTRE STATUT
        # ====================================================

        statut = (
            params.get("statut", "tout")
            or "tout"
        ).strip().lower()

        if statut != "tout":

            if statut not in Reparation.Statut.values:

                raise ValidationError({
                    "statut": (
                        "Valeurs autorisées : "
                        "en_cours, pret_paye, tout."
                    )
                })

            queryset = queryset.filter(
                statut=statut,
            )

        # ====================================================
        # 10. FILTRE TYPE DE PRESTATION
        # ====================================================

        type_prestation = (
            params.get("type_prestation", "tout")
            or "tout"
        ).strip().lower()

        if type_prestation != "tout":

            if (
                type_prestation
                not in Reparation.TypePrestation.values
            ):

                raise ValidationError({
                    "type_prestation": (
                        "Valeurs autorisées : "
                        "nettoyage, reparation, tout."
                    )
                })

            queryset = queryset.filter(
                type_prestation=type_prestation,
            )

        # ====================================================
        # 11. RECHERCHE PAR NUMÉRO DE DOSSIER
        # ====================================================

        search = (
            params.get("search") or ""
        ).strip()

        if search:

            queryset = queryset.filter(
                numero_reparation__icontains=search,
            )

        # ====================================================
        # 12. TRI FINAL
        # ====================================================

        return queryset.order_by(
            "-date_depot",
            "-pk",
        )


# ============================================================
# CRÉATION D'UNE PRESTATION DE NETTOYAGE OU DE RÉPARATION
# ============================================================
# ============================================================
# RECHERCHE D'UN CLIENT PAR TÉLÉPHONE
# ============================================================

class ReparationClientRechercheAPIView(APIView):
    """
    Recherche un client avant la création d'une prestation
    de nettoyage ou de réparation.

    Cette opération est exclusivement en lecture seule.

    Rôles autorisés :
    - Administrateur.
    - Manager.
    - Vendeur.

    Aucun client et aucune association ne sont créés.
    """

    permission_classes = [
        IsStaffAuthenticated,
        CanCreateReparation,
    ]

    http_method_names = [
        "get",
        "head",
        "options",
    ]

    # ========================================================
    # SWAGGER
    # ========================================================

    @swagger_auto_schema(
        operation_id="reparationClientRecherche",

        operation_summary=(
            "Rechercher un client par téléphone"
        ),

        operation_description=(
            "Recherche un client avant l'enregistrement "
            "d'un nettoyage ou d'une réparation.\n\n"

            "Le téléphone et la bijouterie sont obligatoires.\n\n"

            "### Résultats possibles\n"
            "- Client existant et associé à la bijouterie.\n"
            "- Client existant nécessitant une vérification.\n"
            "- Nouveau client.\n\n"

            "Aucune création ou modification "
            "n'est effectuée par cette API."
        ),

        manual_parameters=[
            openapi.Parameter(
                "telephone",
                openapi.IN_QUERY,
                type=openapi.TYPE_STRING,
                required=True,
                description="Numéro de téléphone du client.",
            ),

            openapi.Parameter(
                "bijouterie_id",
                openapi.IN_QUERY,
                type=openapi.TYPE_INTEGER,
                required=True,
                description="Identifiant de la bijouterie.",
            ),
        ],

        responses={
            200: "Résultat de la recherche.",
            400: "Paramètres invalides.",
            401: "Authentification obligatoire.",
            403: "Accès refusé.",
            404: "Bijouterie introuvable.",
        },

        tags=["Gestion des Réparations"],
    )
    def get(self, request):

        # ====================================================
        # 1. RÉCUPÉRER LES PARAMÈTRES
        # ====================================================

        telephone = (
            request.query_params.get("telephone") or ""
        ).strip()

        bijouterie_id = (
            request.query_params.get("bijouterie_id") or ""
        ).strip()

        # ====================================================
        # 2. VALIDATION DES PARAMÈTRES
        # ====================================================

        if not telephone:

            raise ValidationError({
                "telephone": (
                    "Le numéro de téléphone est obligatoire."
                )
            })

        try:

            bijouterie_id = int(bijouterie_id)

            if bijouterie_id <= 0:

                raise ValueError

        except (TypeError, ValueError):

            raise ValidationError({
                "bijouterie_id": (
                    "Identifiant de bijouterie invalide."
                )
            })

        # ====================================================
        # 3. RÉCUPÉRER LA BIJOUTERIE
        # ====================================================

        bijouterie = get_object_or_404(
            Bijouterie,
            pk=bijouterie_id,
        )

        # ====================================================
        # 4. VÉRIFIER LES PERMISSIONS
        # ====================================================

        try:

            verifier_permission_reparation(
                user=request.user,
                bijouterie=bijouterie,
                roles_autorises=ROLES_CREATION,
            )

        except DjangoValidationError as exc:

            if hasattr(exc, "message_dict"):

                raise PermissionDenied(
                    exc.message_dict,
                ) from exc

            raise PermissionDenied(
                exc.messages,
            ) from exc

        # ====================================================
        # 5. NORMALISER LE TÉLÉPHONE
        # ====================================================

        try:

            client_temporaire = Client(
                telephone=telephone,
            )

            client_temporaire.clean()

            telephone = client_temporaire.telephone

        except DjangoValidationError as exc:

            raise ValidationError({
                "telephone": exc.messages,
            }) from exc

        if not telephone:

            raise ValidationError({
                "telephone": "Numéro de téléphone invalide."
            })

        # ====================================================
        # 6. RECHERCHER LE CLIENT
        # ====================================================

        client = (
            Client.objects
            .filter(telephone=telephone)
            .first()
        )

        # ====================================================
        # 7. NOUVEAU CLIENT
        # ====================================================

        if client is None:

            resultat = {
                "success": True,
                "existe": False,
                "telephone": telephone,
                "client": None,
                "verification_requise": False,
                "message": (
                    "Client introuvable. "
                    "Veuillez renseigner ses informations."
                ),
            }

        else:

            # ================================================
            # 8. VÉRIFIER L'ASSOCIATION CLIENT / BIJOUTERIE
            # ================================================

            est_associe = (
                ClientBijouterie.objects.filter(
                    client_id=client.pk,
                    bijouterie_id=bijouterie.pk,
                ).exists()
            )

            if est_associe:

                resultat = {
                    "success": True,
                    "existe": True,
                    "telephone": telephone,
                    "verification_requise": False,

                    "client": {
                        "id": client.pk,
                        "prenom": client.prenom,
                        "nom": client.nom,
                        "telephone": client.telephone,
                        "full_name": client.full_name,
                    },

                    "message": "Client retrouvé avec succès.",
                }

            else:

                resultat = {
                    "success": True,
                    "existe": True,
                    "telephone": telephone,
                    "client": None,
                    "verification_requise": True,

                    "message": (
                        "Ce client existe déjà. "
                        "Veuillez vérifier son identité."
                    ),
                }

        # ====================================================
        # 9. PRÉPARER LA RÉPONSE
        # ====================================================

        response = Response(
            resultat,
            status=status.HTTP_200_OK,
        )

        # ====================================================
        # 10. PROTECTION DES DONNÉES PERSONNELLES
        # ====================================================

        response["Cache-Control"] = (
            "private, no-store, max-age=0"
        )

        return response
    

# ============================================================
# CRÉATION D'UN NETTOYAGE OU D'UNE RÉPARATION
# ============================================================

class ReparationCreateAPIView(GenericAPIView):
    """
    Enregistre une prestation de nettoyage ou de réparation.

    Nettoyage :
        Une seule ligne descriptive avec un prix global.

    Réparation :
        Une ou plusieurs lignes descriptives.

    Une seule photo globale facultative par dossier.

    Aucun paiement, aucune vente et aucune facture
    ne sont créés lors du dépôt.
    """

    permission_classes = [
        IsStaffAuthenticated,
        CanCreateReparation,
    ]

    serializer_class = ReparationCreateSerializer

    parser_classes = [
        JSONParser,
        MultiPartParser,
    ]

    http_method_names = [
        "post",
        "options",
    ]

    # ========================================================
    # SWAGGER
    # ========================================================

    @swagger_auto_schema(

        operation_id="reparationCreate",

        operation_summary=(
            "Enregistrer un nettoyage ou une réparation"
        ),

        operation_description=(

            "Enregistre une prestation de nettoyage "
            "ou de réparation.\n\n"

            "### Types de prestations\n"

            "- Nettoyage : une seule ligne descriptive "
            "avec un prix global.\n"

            "- Réparation : une ou plusieurs lignes "
            "avec description et prix.\n\n"

            "### Photo globale\n"

            "- Une seule photo pour tous les bijoux.\n"

            "- Photo facultative.\n"

            "- Formats JPEG, PNG et WebP.\n"

            "- Taille maximale : 5 Mo.\n\n"

            "### Formats de requête\n"

            "- application/json : création sans photo.\n"

            "- multipart/form-data : champ texte data "
            "contenant le JSON et fichier photo.\n\n"

            "### Rôles autorisés\n"

            "- Administrateur : accès global.\n"

            "- Manager : ses bijouteries.\n"

            "- Vendeur : sa bijouterie.\n"

            "- Caissier et acheteur : accès interdit.\n\n"

            "### Client\n"

            "- Téléphone obligatoire.\n"

            "- Client existant via client_id.\n"

            "- Recherche ou création via l'objet client.\n"

            "- Association à la bijouterie.\n\n"

            "### Fonctionnement\n"

            "- Création atomique du dossier.\n"

            "- Calcul automatique du montant total.\n"

            "- Statut initial en_cours.\n"

            "- Aucun paiement à la création.\n"

            "- Bon de dépôt PDF A5 disponible."
        ),

        # Documentation JSON sans fichier.
        # Le multipart est expliqué dans la description.

        request_body=openapi.Schema(

            type=openapi.TYPE_OBJECT,

            required=[
                "type_prestation",
                "bijouterie_id",
                "bijoux",
            ],

            properties={

                "type_prestation": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    enum=Reparation.TypePrestation.values,
                    example="reparation",
                ),

                "bijouterie_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    example=1,
                ),

                "vendeur_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description=(
                        "Obligatoire pour un administrateur ou un manager. "
                        "Automatiquement récupéré pour un vendeur connecté."
                    ),
                    example=2,
                ),

                "client_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Client existant associé à la bijouterie.",
                    example=5,
                ),

                "client": openapi.Schema(

                    type=openapi.TYPE_OBJECT,

                    description=(
                        "À utiliser à la place de client_id."
                    ),

                    required=[
                        "prenom",
                        "nom",
                        "telephone",
                    ],

                    properties={

                        "prenom": openapi.Schema(
                            type=openapi.TYPE_STRING,
                        ),

                        "nom": openapi.Schema(
                            type=openapi.TYPE_STRING,
                        ),

                        "telephone": openapi.Schema(
                            type=openapi.TYPE_STRING,
                        ),
                    },
                ),

                "date_prevue": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    format="date",
                    x_nullable=True,
                ),

                "bijoux": openapi.Schema(

                    type=openapi.TYPE_ARRAY,

                    items=openapi.Items(

                        type=openapi.TYPE_OBJECT,

                        properties={

                            "description_bijou": openapi.Schema(
                                type=openapi.TYPE_STRING,
                                example=(
                                    "Réparation du fermoir "
                                    "du collier"
                                ),
                            ),

                            "prix_reparation": openapi.Schema(
                                type=openapi.TYPE_STRING,
                                example="5000.00",
                            ),
                        },

                        required=[
                            "description_bijou",
                            "prix_reparation",
                        ],
                    ),
                ),
            },
        ),

        responses={

            201: openapi.Response(

                description=(
                    "Prestation enregistrée avec succès."
                ),

                schema=openapi.Schema(

                    type=openapi.TYPE_OBJECT,

                    properties={

                        "success": openapi.Schema(
                            type=openapi.TYPE_BOOLEAN,
                            example=True,
                        ),

                        "message": openapi.Schema(
                            type=openapi.TYPE_STRING,
                        ),

                        "reparation": openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            description=(
                                "Dossier complet avec bijoux "
                                "et photo globale."
                            ),
                        ),

                        "ticket": openapi.Schema(

                            type=openapi.TYPE_OBJECT,

                            properties={

                                "format": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                    example="A5",
                                ),

                                "type": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                    example="application/pdf",
                                ),

                                "type_prestation": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                    enum=(
                                        Reparation
                                        .TypePrestation
                                        .values
                                    ),
                                ),

                                "url": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                    format="uri",
                                ),

                                "numero_reparation": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                ),
                            },
                        ),
                    },
                ),
            ),

            400: "Données invalides.",

            401: "Authentification obligatoire.",

            403: "Accès refusé.",
        },

        tags=["Gestion des Réparations"],
    )
    def post(self, request, *args, **kwargs):

        # ====================================================
        # 1. RÉCUPÉRATION DES DONNÉES
        # ====================================================

        data = get_reparation_create_data(
            request,
        )

        # ====================================================
        # 2. VALIDATION
        # ====================================================

        serializer = self.get_serializer(
            data=data,
        )

        serializer.is_valid(
            raise_exception=True,
        )

        # ====================================================
        # 3. CRÉATION DU DOSSIER
        # ====================================================

        try:

            reparation = serializer.save()

        except DjangoValidationError as exc:

            if hasattr(exc, "message_dict"):

                raise ValidationError(
                    exc.message_dict,
                ) from exc

            raise ValidationError(
                exc.messages,
            ) from exc

        # ====================================================
        # 4. URL DU BON DE DÉPÔT PDF
        # ====================================================

        ticket_url = request.build_absolute_uri(
            reverse(
                "reparation_ticket_depot",

                kwargs={
                    "pk": reparation.pk,
                },
            )
        )

        # ====================================================
        # 5. SÉRIALISATION DU DOSSIER
        # ====================================================

        resultat = ReparationDetailSerializer(

            reparation,

            context=self.get_serializer_context(),
        )

        # ====================================================
        # 6. MESSAGE DE CONFIRMATION
        # ====================================================

        if (
            reparation.type_prestation
            == Reparation.TypePrestation.NETTOYAGE
        ):

            message = (
                "Nettoyage enregistré avec succès. "
                "Le bon de nettoyage PDF A5 est disponible."
            )

        else:

            message = (
                "Réparation enregistrée avec succès. "
                "Le bon de réparation PDF A5 est disponible."
            )

        # ====================================================
        # 7. RÉPONSE ANGULAR
        # ====================================================

        response = Response(

            {
                "success": True,

                "message": message,

                "reparation": resultat.data,

                "ticket": {

                    "format": "A5",

                    "type": "application/pdf",

                    "type_prestation": (
                        reparation.type_prestation
                    ),

                    "url": ticket_url,

                    "numero_reparation": (
                        reparation.numero_reparation
                    ),
                },
            },

            status=status.HTTP_201_CREATED,
        )

        # ====================================================
        # 8. PROTECTION DES DONNÉES
        # ====================================================

        response["Cache-Control"] = (
            "private, no-store, max-age=0"
        )

        response["X-Content-Type-Options"] = (
            "nosniff"
        )

        return response
    
# ============================================================
# DÉTAIL D'UNE PRESTATION DE NETTOYAGE OU DE RÉPARATION
# ============================================================

class ReparationDetailAPIView(generics.RetrieveAPIView):
    """
    Retourne les informations détaillées d'un dossier
    de nettoyage ou de réparation.

    Permissions :
    - Administrateur : toutes les bijouteries autorisées.
    - Manager : uniquement ses bijouteries.
    - Vendeur : uniquement ses propres dossiers
                dans sa bijouterie.
    - Caissier : tous les dossiers de sa bijouterie.

    Cette opération est exclusivement en lecture seule.

    Elle ne modifie :
    - ni le dossier ;
    - ni le statut ;
    - ni le paiement ;
    - ni la restitution.
    """

    serializer_class = ReparationDetailSerializer

    permission_classes = [
        IsStaffAuthenticated,
        CanViewReparation,
    ]

    http_method_names = [
        "get",
        "head",
        "options",
    ]

    lookup_field = "pk"

    ALLOWED_ROLES = {
        ROLE_ADMIN,
        ROLE_MANAGER,
        ROLE_VENDOR,
        ROLE_CASHIER,
    }

    # ========================================================
    # SWAGGER
    # ========================================================

    @swagger_auto_schema(
        operation_id="reparationDetail",

        operation_summary=(
            "Consulter le détail d'un nettoyage "
            "ou d'une réparation"
        ),

        operation_description=(
            "Retourne les informations complètes "
            "d'un dossier de prestation.\n\n"

            "### Rôles autorisés\n"
            "- Administrateur : toutes les bijouteries "
            "autorisées.\n"
            "- Manager : uniquement ses bijouteries.\n"
            "- Vendeur : uniquement ses propres dossiers "
            "dans sa bijouterie.\n"
            "- Caissier : tous les dossiers "
            "de sa bijouterie.\n"
            "- Acheteur : accès interdit.\n\n"

            "### Informations retournées\n"
            "- Numéro et UUID du dossier.\n"
            "- Type de prestation.\n"
            "- Bijouterie.\n"
            "- Client.\n"
            "- Vendeur.\n"
            "- Lignes de la prestation.\n"
            "- Nombre de lignes.\n"
            "- Nombre de bijoux pour une réparation.\n"
            "- Montant total convenu.\n"
            "- Date de dépôt et date prévue.\n"
            "- Statut technique.\n"
            "- Statut simplifié pour Angular.\n"
            "- État d'avancement des travaux.\n"
            "- Informations de paiement.\n"
            "- Informations de restitution.\n"
            "- Disponibilité du bon de dépôt PDF A5.\n"
            "- Disponibilité du reçu de paiement PDF 80 mm.\n\n"

            "Cette opération est exclusivement "
            "en lecture seule."
        ),

        manual_parameters=[
            openapi.Parameter(
                "pk",
                openapi.IN_PATH,
                description=(
                    "Identifiant du dossier "
                    "de nettoyage ou de réparation."
                ),
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
        ],

        responses={
            200: ReparationDetailSerializer,

            401: "Authentification obligatoire.",

            403: "Accès refusé.",

            404: (
                "Dossier introuvable ou inaccessible."
            ),
        },

        tags=["Gestion des Réparations"],
    )
    def get(self, request, *args, **kwargs):

        response = super().get(
            request,
            *args,
            **kwargs,
        )

        # ====================================================
        # PROTECTION DES DONNÉES DU CLIENT
        # ====================================================

        response["Cache-Control"] = (
            "private, no-store, max-age=0"
        )

        return response

    # ========================================================
    # QUERYSET
    # ========================================================

    def get_queryset(self):

        # ====================================================
        # 1. SWAGGER
        # ====================================================

        if getattr(self, "swagger_fake_view", False):

            return Reparation.objects.none()

        user = self.request.user

        # ====================================================
        # 2. VÉRIFIER LE RÔLE
        # ====================================================

        role = (
            get_role_name(user) or ""
        ).strip().lower()

        if (
            not user.is_active
            or role not in self.ALLOWED_ROLES
        ):

            raise PermissionDenied(
                "Vous n'êtes pas autorisé à consulter "
                "ce dossier."
            )

        # ====================================================
        # 3. QUERYSET OPTIMISÉ
        # ====================================================

        queryset = (
            Reparation.objects
            .select_related(
                "bijouterie",
                "client",
                "vendeur",
                "restitue_par",
                "paiement__mode_paiement",
                "paiement__compte_depot",
                "paiement__created_by",
            )
            .prefetch_related(
                "bijoux",
            )
        )

        # ====================================================
        # 4. PÉRIMÈTRE D'ACCÈS
        # ====================================================

        # ----------------------------------------------------
        # 4.1 ADMINISTRATEUR
        # ----------------------------------------------------

        if role == ROLE_ADMIN:

            bijouteries = get_user_bijouteries(user)

            queryset = queryset.filter(
                bijouterie__in=bijouteries,
            )

        # ----------------------------------------------------
        # 4.2 MANAGER — SES BIJOUTERIES
        # ----------------------------------------------------

        elif role == ROLE_MANAGER:

            manager = getattr(
                user,
                "staff_manager_profile",
                None,
            )

            if not (
                manager
                and manager.verifie
            ):

                raise PermissionDenied(
                    "Profil manager introuvable "
                    "ou désactivé."
                )

            queryset = queryset.filter(
                bijouterie__in=(
                    manager.bijouteries.all()
                ),
            )

        # ----------------------------------------------------
        # 4.3 VENDEUR — SES PROPRES DOSSIERS
        # ----------------------------------------------------

        elif role == ROLE_VENDOR:

            vendor = getattr(
                user,
                "staff_vendor_profile",
                None,
            )

            if not (
                vendor
                and vendor.verifie
                and vendor.bijouterie_id
            ):

                raise PermissionDenied(
                    "Profil vendeur introuvable, "
                    "désactivé ou sans bijouterie."
                )

            queryset = queryset.filter(
                vendeur_id=vendor.pk,
                bijouterie_id=vendor.bijouterie_id,
            )

        # ----------------------------------------------------
        # 4.4 CAISSIER — SA BIJOUTERIE
        # ----------------------------------------------------

        elif role == ROLE_CASHIER:

            cashier = getattr(
                user,
                "staff_cashier_profile",
                None,
            )

            if not (
                cashier
                and cashier.verifie
                and cashier.bijouterie_id
            ):

                raise PermissionDenied(
                    "Profil caissier introuvable, "
                    "désactivé ou sans bijouterie."
                )

            queryset = queryset.filter(
                bijouterie_id=cashier.bijouterie_id,
            )

        # ----------------------------------------------------
        # 4.5 AUTRES RÔLES
        # ----------------------------------------------------

        else:

            raise PermissionDenied(
                "Accès refusé."
            )

        # ====================================================
        # 5. RETOURNER LE QUERYSET AUTORISÉ
        # ====================================================

        return queryset

    # ========================================================
    # RÉCUPÉRATION ET VÉRIFICATION DU DOSSIER
    # ========================================================

    def get_object(self):

        # ====================================================
        # 1. RÉCUPÉRER LE DOSSIER AUTORISÉ
        # ====================================================

        reparation = super().get_object()

        # ====================================================
        # 2. VÉRIFIER LES PERMISSIONS MÉTIER
        # ====================================================

        try:

            verifier_permission_dossier_reparation(
                user=self.request.user,
                reparation=reparation,
                roles_autorises=self.ALLOWED_ROLES,
            )

        except DjangoValidationError as exc:

            if hasattr(exc, "message_dict"):

                raise PermissionDenied(
                    exc.message_dict,
                ) from exc

            raise PermissionDenied(
                exc.messages,
            ) from exc

        # ====================================================
        # 3. RETOURNER LE DOSSIER
        # ====================================================

        return reparation


# ============================================================
# BON DE DÉPÔT — NETTOYAGE OU RÉPARATION — PDF A5
# ============================================================

class TicketDepotReparationAPIView(APIView):
    """
    Génère le bon de dépôt PDF A5 d'une prestation
    de nettoyage ou de réparation.

    Documents :
    - Nettoyage : BON DE NETTOYAGE.
    - Réparation : BON DE RÉPARATION.

    Permissions :
    - Administrateur : toutes les bijouteries autorisées.
    - Manager : uniquement ses bijouteries.
    - Vendeur : uniquement ses propres dossiers
                dans sa bijouterie.

    Le caissier et l'acheteur ne sont pas autorisés.

    Le PDF est généré à la demande.

    Cette opération ne crée aucun paiement et ne modifie
    ni le statut ni la restitution de la prestation.
    """

    permission_classes = [
        IsStaffAuthenticated,
        CanViewReparationDepositTicket,
    ]

    http_method_names = [
        "get",
        "head",
        "options",
    ]

    ALLOWED_ROLES = {
        ROLE_ADMIN,
        ROLE_MANAGER,
        ROLE_VENDOR,
    }

    # ========================================================
    # SWAGGER
    # ========================================================

    @swagger_auto_schema(
        operation_id="reparationTicketDepot",

        operation_summary=(
            "Consulter le bon de nettoyage "
            "ou de réparation — PDF A5"
        ),

        operation_description=(
            "Génère le bon de dépôt d'une prestation "
            "de nettoyage ou de réparation "
            "au format PDF A5.\n\n"

            "### Documents disponibles\n"
            "- Nettoyage : bon de nettoyage PDF A5.\n"
            "- Réparation : bon de réparation PDF A5.\n\n"

            "### Rôles autorisés\n"
            "- Administrateur : toutes les bijouteries "
            "autorisées.\n"
            "- Manager : uniquement ses bijouteries.\n"
            "- Vendeur : uniquement ses propres dossiers "
            "dans sa bijouterie.\n"
            "- Caissier : accès interdit.\n"
            "- Acheteur : accès interdit.\n\n"

            "### Fonctionnement\n"
            "- Vérification des permissions utilisateur.\n"
            "- Vérification de la bijouterie.\n"
            "- Vérification de l'accès au dossier.\n"
            "- Récupération du client et des lignes.\n"
            "- Identification du type de prestation.\n"
            "- Génération du bon PDF A5 à la demande.\n"
            "- Affichage du PDF dans le navigateur.\n"
            "- Possibilité d'impression et de réimpression.\n\n"

            "### Règles métier\n"
            "- Aucun paiement obligatoire pour obtenir "
            "le bon de dépôt.\n"
            "- Aucun nouvel encaissement.\n"
            "- Aucune modification du statut.\n"
            "- Aucune restitution physique.\n"
            "- Aucune création de facture.\n\n"

            "Le bon de dépôt ne constitue pas "
            "une preuve de paiement."
        ),

        manual_parameters=[
            openapi.Parameter(
                "pk",
                openapi.IN_PATH,
                description=(
                    "Identifiant du dossier de nettoyage "
                    "ou de réparation."
                ),
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
        ],

        produces=["application/pdf"],

        responses={
            200: openapi.Response(
                description=(
                    "Bon de nettoyage ou de réparation "
                    "au format PDF A5."
                ),
                schema=openapi.Schema(
                    type=openapi.TYPE_FILE,
                ),
            ),

            400: (
                "Données de la prestation invalides "
                "ou document indisponible."
            ),

            401: "Authentification obligatoire.",

            403: "Accès refusé.",

            404: "Dossier introuvable ou inaccessible.",
        },

        tags=["Gestion des Réparations"],
    )
    def get(self, request, pk):

        # ====================================================
        # 1. VÉRIFIER L'UTILISATEUR CONNECTÉ
        # ====================================================

        user = request.user

        role = (
            get_role_name(user) or ""
        ).strip().lower()

        if (
            not user.is_active
            or role not in self.ALLOWED_ROLES
        ):

            raise PermissionDenied(
                "Vous n'êtes pas autorisé à consulter "
                "ce bon de dépôt."
            )

        # ====================================================
        # 2. QUERYSET OPTIMISÉ
        # ====================================================

        queryset = (
            Reparation.objects
            .select_related(
                "bijouterie",
                "client",
                "vendeur",
            )
            .prefetch_related(
                "bijoux",
            )
        )

        # ====================================================
        # 3. PÉRIMÈTRE D'ACCÈS
        # ====================================================

        # ----------------------------------------------------
        # 3.1 ADMINISTRATEUR
        # ----------------------------------------------------

        if role == ROLE_ADMIN:

            bijouteries = get_user_bijouteries(user)

            queryset = queryset.filter(
                bijouterie__in=bijouteries,
            )

        # ----------------------------------------------------
        # 3.2 MANAGER — UNIQUEMENT SES BIJOUTERIES
        # ----------------------------------------------------

        elif role == ROLE_MANAGER:

            manager = getattr(
                user,
                "staff_manager_profile",
                None,
            )

            if not (
                manager
                and manager.verifie
            ):

                raise PermissionDenied(
                    "Profil manager introuvable "
                    "ou désactivé."
                )

            queryset = queryset.filter(
                bijouterie__in=(
                    manager.bijouteries.all()
                ),
            )

        # ----------------------------------------------------
        # 3.3 VENDEUR — UNIQUEMENT SES PROPRES DOSSIERS
        # ----------------------------------------------------

        elif role == ROLE_VENDOR:

            vendor = getattr(
                user,
                "staff_vendor_profile",
                None,
            )

            if not (
                vendor
                and vendor.verifie
                and vendor.bijouterie_id
            ):

                raise PermissionDenied(
                    "Profil vendeur introuvable, "
                    "désactivé ou sans bijouterie."
                )

            queryset = queryset.filter(
                vendeur_id=vendor.pk,
                bijouterie_id=vendor.bijouterie_id,
            )

        # ----------------------------------------------------
        # 3.4 AUTRES RÔLES
        # ----------------------------------------------------

        else:

            raise PermissionDenied(
                "Accès refusé."
            )

        # ====================================================
        # 4. RÉCUPÉRER LE DOSSIER AUTORISÉ
        # ====================================================

        reparation = get_object_or_404(
            queryset,
            pk=pk,
        )

        self.check_object_permissions(
            request,
            reparation,
        )

        # ====================================================
        # 5. VÉRIFIER LES PERMISSIONS MÉTIER
        # ====================================================

        try:

            verifier_permission_dossier_reparation(
                user=user,
                reparation=reparation,
                roles_autorises=self.ALLOWED_ROLES,
            )

        except DjangoValidationError as exc:

            if hasattr(exc, "message_dict"):

                raise PermissionDenied(
                    exc.message_dict,
                ) from exc

            raise PermissionDenied(
                exc.messages,
            ) from exc

        # ====================================================
        # 6. IDENTIFIER LE TYPE DE DOCUMENT
        # ====================================================

        if (
            reparation.type_prestation
            == Reparation.TypePrestation.NETTOYAGE
        ):

            prefixe_document = "bon-nettoyage"

        elif (
            reparation.type_prestation
            == Reparation.TypePrestation.REPARATION
        ):

            prefixe_document = "bon-reparation"

        else:

            raise ValidationError({
                "type_prestation": (
                    "Type de prestation invalide."
                )
            })

        # ====================================================
        # 7. GÉNÉRER LE BON DE DÉPÔT PDF A5
        # ====================================================

        try:

            pdf = generer_ticket_depot_pdf(
                reparation,
            )

        except DjangoValidationError as exc:

            if hasattr(exc, "message_dict"):

                raise ValidationError(
                    exc.message_dict,
                ) from exc

            raise ValidationError(
                exc.messages,
            ) from exc

        # ====================================================
        # 8. PRÉPARER LE NOM DU DOCUMENT
        # ====================================================

        nom_document = (
            f"{prefixe_document}-"
            f"{reparation.numero_reparation}.pdf"
        )

        # ====================================================
        # 9. PRÉPARER LA RÉPONSE PDF
        # ====================================================

        response = HttpResponse(
            pdf,
            content_type="application/pdf",
        )

        response["Content-Disposition"] = (
            content_disposition_header(
                as_attachment=False,
                filename=nom_document,
            )
        )

        # ====================================================
        # 10. PROTECTION DU DOCUMENT
        # ====================================================

        response["Cache-Control"] = (
            "private, no-store, max-age=0"
        )

        response["X-Content-Type-Options"] = (
            "nosniff"
        )

        # ====================================================
        # 11. RETOURNER LE DOCUMENT PDF
        # ====================================================

        return response


# ============================================================
# ENCAISSEMENT DU PAIEMENT D'UNE RÉPARATION
# ============================================================

class PaiementReparationAPIView(APIView):
    """
    Encaisse le paiement intégral d'une réparation.

    Permissions :
    - Administrateur : toutes les bijouteries.
    - Manager : uniquement ses bijouteries.
    - Caissier : uniquement sa bijouterie.

    Règles métier :
    - Réparation au statut PRET.
    - Un seul mode de paiement.
    - Paiement intégral obligatoire.
    - Aucun paiement en double.
    - Contrôle des permissions et de la bijouterie.
    - Idempotence de l'encaissement.
    - Aucun objet Vente, VenteAutre ou Facture créé.

    La restitution des bijoux reste une opération séparée.
    """

    permission_classes = [
        IsStaffAuthenticated,
        CanProcessReparationPayment,
    ]

    http_method_names = [
        "post",
        "options",
    ]

    ALLOWED_ROLES = ROLES_PAIEMENT

    # ========================================================
    # SWAGGER
    # ========================================================

    @swagger_auto_schema(
        operation_id="paiementReparation",

        operation_summary=(
            "Encaisser le paiement d'une réparation"
        ),

        operation_description=(
            "Permet d'encaisser intégralement "
            "le paiement d'une réparation.\n\n"

            "### Rôles autorisés\n"
            "- Administrateur : toutes les bijouteries.\n"
            "- Manager : uniquement ses bijouteries.\n"
            "- Caissier : uniquement sa bijouterie.\n"
            "- Vendeur : accès interdit.\n"
            "- Acheteur : accès interdit.\n\n"

            "### Règles métier\n"
            "- La réparation doit être au statut PRET "
            "pour un nouvel encaissement.\n"
            "- Un seul mode de paiement est autorisé.\n"
            "- Le paiement doit être intégral.\n"
            "- Aucun paiement en double.\n"
            "- Clé d'idempotence obligatoire.\n"
            "- Aucun objet Vente, VenteAutre ou Facture "
            "n'est créé.\n\n"

            "### Paiement par compte dépôt\n"
            "- Le compte doit appartenir au client "
            "de la réparation.\n"
            "- Le compte doit appartenir à la même "
            "bijouterie.\n"
            "- Le solde doit être suffisant.\n\n"

            "### Restitution\n"
            "Le paiement ne déclenche pas automatiquement "
            "la restitution des bijoux. "
            "La restitution reste une opération séparée."
        ),

        manual_parameters=[
            openapi.Parameter(
                "pk",
                openapi.IN_PATH,
                description=(
                    "Identifiant de la réparation "
                    "à encaisser."
                ),
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
        ],

        request_body=PaiementReparationCreateSerializer,

        responses={
            200: openapi.Response(
                description=(
                    "Paiement enregistré avec succès "
                    "ou réponse initiale retournée "
                    "grâce à l'idempotence."
                ),

                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,

                    properties={

                        "success": openapi.Schema(
                            type=openapi.TYPE_BOOLEAN,
                            example=True,
                        ),

                        "paiement_id": openapi.Schema(
                            type=openapi.TYPE_INTEGER,
                        ),

                        "numero_reparation": openapi.Schema(
                            type=openapi.TYPE_STRING,
                        ),

                        "reparation_uuid": openapi.Schema(
                            type=openapi.TYPE_STRING,
                            format="uuid",
                        ),

                        "montant_paiement": openapi.Schema(
                            type=openapi.TYPE_STRING,
                            example="15000.00",
                        ),

                        "mode_paiement": openapi.Schema(
                            type=openapi.TYPE_STRING,
                            example="cash",
                        ),

                        "paiement_complet": openapi.Schema(
                            type=openapi.TYPE_BOOLEAN,
                            example=True,
                        ),

                        "reste_a_payer": openapi.Schema(
                            type=openapi.TYPE_STRING,
                            example="0.00",
                        ),

                        "statut_reparation": openapi.Schema(
                            type=openapi.TYPE_STRING,
                            example=Reparation.Statut.PRET_PAYE,
                        ),

                        "restitution_effectuee": openapi.Schema(
                            type=openapi.TYPE_BOOLEAN,
                            example=False,
                        ),

                        "transaction_depot_id": openapi.Schema(
                            type=openapi.TYPE_INTEGER,
                            x_nullable=True,
                        ),
                    },
                ),
            ),

            400: (
                "Données invalides ou règles métier "
                "non respectées."
            ),

            401: "Authentification obligatoire.",

            403: "Accès refusé.",

            404: (
                "Réparation introuvable ou inaccessible."
            ),
        },

        tags=["Gestion des Réparations"],
    )
    def post(self, request, pk):

        # ====================================================
        # 1. VÉRIFIER L'UTILISATEUR CONNECTÉ
        # ====================================================

        user = request.user

        role = (
            get_role_name(user) or ""
        ).strip().lower()

        if (
            not user.is_active
            or role not in self.ALLOWED_ROLES
        ):

            raise PermissionDenied(
                "Vous n'êtes pas autorisé à encaisser "
                "le paiement d'une réparation."
            )

        # ====================================================
        # 2. QUERYSET DES RÉPARATIONS
        # ====================================================

        queryset = Reparation.objects.only(
            "id",
            "bijouterie_id",
        )

        # ====================================================
        # 3. PÉRIMÈTRE D'ACCÈS
        # ====================================================

        # ----------------------------------------------------
        # ADMINISTRATEUR — TOUTES LES BIJOUTERIES
        # ----------------------------------------------------

        if role == ROLE_ADMIN:

            # Aucun filtre supplémentaire.
            pass

        # ----------------------------------------------------
        # MANAGER — UNIQUEMENT SES BIJOUTERIES
        # ----------------------------------------------------

        elif role == ROLE_MANAGER:

            manager = getattr(
                user,
                "staff_manager_profile",
                None,
            )

            if not (
                manager
                and manager.verifie
            ):

                raise PermissionDenied(
                    "Profil manager introuvable "
                    "ou désactivé."
                )

            queryset = queryset.filter(
                bijouterie__in=(
                    manager.bijouteries.all()
                ),
            )

        # ----------------------------------------------------
        # CAISSIER — UNIQUEMENT SA BIJOUTERIE
        # ----------------------------------------------------

        elif role == ROLE_CASHIER:

            cashier = getattr(
                user,
                "staff_cashier_profile",
                None,
            )

            if not (
                cashier
                and cashier.verifie
                and cashier.bijouterie_id
            ):

                raise PermissionDenied(
                    "Profil caissier introuvable, "
                    "désactivé ou sans bijouterie."
                )

            queryset = queryset.filter(
                bijouterie_id=cashier.bijouterie_id,
            )

        # ----------------------------------------------------
        # AUTRES RÔLES
        # ----------------------------------------------------

        else:

            raise PermissionDenied(
                "Accès refusé."
            )

        # ====================================================
        # 4. RÉCUPÉRER LA RÉPARATION AUTORISÉE
        # ====================================================

        reparation = get_object_or_404(
            queryset,
            pk=pk,
        )

        # ====================================================
        # 5. VALIDER LES DONNÉES REÇUES
        # ====================================================

        serializer = PaiementReparationCreateSerializer(
            data=request.data,
            context={
                "request": request,
            },
        )

        serializer.is_valid(
            raise_exception=True,
        )

        donnees = serializer.validated_data

        # ====================================================
        # 6. ENCAISSER VIA LE SERVICE MÉTIER
        # ====================================================

        try:

            resultat = payer_reparation(
                reparation_id=reparation.pk,

                bijouterie_id=(
                    reparation.bijouterie_id
                ),

                user=user,

                lignes_data=(
                    donnees["lignes"]
                ),

                idempotency_key=(
                    donnees["idempotency_key"]
                ),
            )

        except DjangoValidationError as exc:

            if hasattr(exc, "message_dict"):

                raise ValidationError(
                    exc.message_dict,
                ) from exc

            raise ValidationError(
                exc.messages,
            ) from exc

        # ====================================================
        # 7. RETOURNER LE RÉSULTAT DE L'ENCAISSEMENT
        # ====================================================

        response = Response(
            resultat,
            status=status.HTTP_200_OK,
        )

        # ====================================================
        # 8. PROTECTION DES DONNÉES FINANCIÈRES
        # ====================================================

        response["Cache-Control"] = (
            "private, no-store, max-age=0"
        )

        return response
    

# ============================================================
# REÇU DE PAIEMENT D'UNE RÉPARATION — PDF 80 MM
# ============================================================

class RecuPaiementReparationAPIView(APIView):
    """
    Génère le reçu thermique PDF 80 mm
    après paiement intégral.

    Autorisations :
    - Administrateur : toutes les bijouteries.
    - Manager : ses bijouteries.
    - Caissier : sa bijouterie.

    Aucun nouveau paiement n'est créé.
    Aucune restitution n'est effectuée.
    Aucune facture n'est créée.
    """

    permission_classes = [
        IsStaffAuthenticated,
        CanViewReparationPaymentReceipt,
    ]

    http_method_names = [
        "get",
        "head",
        "options",
    ]

    ALLOWED_ROLES = ROLES_RECU_PAIEMENT

    @swagger_auto_schema(
        operation_id="reparationRecuPaiement",

        operation_summary=(
            "Consulter le reçu de paiement "
            "d'une réparation — PDF 80 mm"
        ),

        operation_description=(
            "Génère le reçu thermique PDF 80 mm "
            "d'une réparation intégralement payée.\n\n"

            "**Autorisations :**\n"
            "- Administrateur : toutes les bijouteries.\n"
            "- Manager : ses bijouteries.\n"
            "- Caissier : sa bijouterie.\n\n"

            "**Règles métier :**\n"
            "- Paiement intégral obligatoire.\n"
            "- Aucun nouvel encaissement.\n"
            "- Aucune modification du statut.\n"
            "- Aucune création de facture.\n"
            "- Réimpression possible."
        ),

        manual_parameters=[
            openapi.Parameter(
                name="pk",
                in_=openapi.IN_PATH,
                description="Identifiant de la réparation.",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
        ],

        responses={
            200: openapi.Response(
                description="Reçu thermique PDF 80 mm.",
                schema=openapi.Schema(
                    type=openapi.TYPE_FILE,
                ),
            ),

            400: openapi.Response(
                description=(
                    "Paiement incomplet ou reçu indisponible."
                ),
            ),

            401: openapi.Response(
                description="Authentification obligatoire.",
            ),

            403: openapi.Response(
                description="Accès interdit.",
            ),

            404: openapi.Response(
                description=(
                    "Réparation introuvable "
                    "ou inaccessible."
                ),
            ),
        },

        tags=["Gestion des Réparations"],
    )

    def get(self, request, pk):

        user = request.user

        # ====================================================
        # 1. VÉRIFIER LE RÔLE
        # ====================================================

        role = (
            get_role_name(user) or ""
        ).strip().lower()

        if (
            not user.is_active
            or role not in self.ALLOWED_ROLES
        ):

            raise PermissionDenied(
                "Vous n'êtes pas autorisé "
                "à consulter ce reçu."
            )

        # ====================================================
        # 2. PRÉPARER LE QUERYSET
        # ====================================================

        queryset = (
            Reparation.objects
            .select_related(
                "bijouterie",
                "client",
                "vendeur",
                "restitue_par",
                "paiement__mode_paiement",
                "paiement__compte_depot",
            )
            .prefetch_related(
                "bijoux",
            )
        )

        # ====================================================
        # 3. FILTRER SELON LE RÔLE
        # ====================================================

        # ----------------------------------------------------
        # 3.1 Administrateur
        # ----------------------------------------------------

        if role == ROLE_ADMIN:

            pass

        # ----------------------------------------------------
        # 3.2 Manager
        # ----------------------------------------------------

        elif role == ROLE_MANAGER:

            manager = getattr(
                user,
                "staff_manager_profile",
                None,
            )

            if not manager or not manager.verifie:

                raise PermissionDenied(
                    "Profil manager introuvable "
                    "ou désactivé."
                )

            queryset = queryset.filter(
                bijouterie__in=manager.bijouteries.all(),
            )

        # ----------------------------------------------------
        # 3.3 Caissier
        # ----------------------------------------------------

        elif role == ROLE_CASHIER:

            cashier = getattr(
                user,
                "staff_cashier_profile",
                None,
            )

            if not (
                cashier
                and cashier.verifie
                and cashier.bijouterie_id
            ):

                raise PermissionDenied(
                    "Profil caissier introuvable, "
                    "désactivé ou sans bijouterie."
                )

            queryset = queryset.filter(
                bijouterie_id=cashier.bijouterie_id,
            )

        else:

            raise PermissionDenied(
                "Accès interdit."
            )

        # ====================================================
        # 4. RÉCUPÉRER LA RÉPARATION
        # ====================================================

        reparation = get_object_or_404(
            queryset,
            pk=pk,
        )

        # ====================================================
        # 5. VÉRIFIER LES PERMISSIONS SUR LE DOSSIER
        # ====================================================

        try:

            verifier_permission_dossier_reparation(
                user=user,
                reparation=reparation,
                roles_autorises=self.ALLOWED_ROLES,
            )

        except DjangoValidationError as exc:

            if hasattr(exc, "message_dict"):

                raise PermissionDenied(
                    exc.message_dict
                ) from exc

            raise PermissionDenied(
                exc.messages
            ) from exc

        # ====================================================
        # 6. GÉNÉRER LE REÇU PDF
        # ====================================================

        try:

            pdf = generer_recu_paiement_pdf(
                reparation
            )

        except DjangoValidationError as exc:

            if hasattr(exc, "message_dict"):

                raise ValidationError(
                    exc.message_dict
                ) from exc

            raise ValidationError(
                exc.messages
            ) from exc

        # ====================================================
        # 7. PRÉPARER LA RÉPONSE PDF
        # ====================================================

        response = HttpResponse(
            pdf,
            content_type="application/pdf",
        )

        response["Content-Disposition"] = (
            'inline; filename="recu-reparation-'
            f'{reparation.numero_reparation}.pdf"'
        )

        # ====================================================
        # 8. SÉCURISER LA RÉPONSE
        # ====================================================

        response["Cache-Control"] = (
            "private, no-store, max-age=0"
        )

        response["X-Content-Type-Options"] = (
            "nosniff"
        )

        return response
    


