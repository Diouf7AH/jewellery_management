# compte_depot/views.py

# ============================================================
# compte_depot/views.py
# ============================================================

# ============================================================
# PYTHON
# ============================================================

import json
import uuid
from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, DecimalField, Max, Q, Sum
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_date
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from rest_framework import status
from rest_framework.exceptions import (NotFound, PermissionDenied,
                                       ValidationError)
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from backend.bijouteries import get_user_bijouteries
from backend.pagination import (ClientRechercheDepotPagination,
                                CompteDepotPagination)
from backend.permissions import (CanViewCompteDepotSolde,
                                 IsAdminOrManagerOrCashier,
                                 IsStaffAuthenticated)
from backend.renderers import UserRenderer
from backend.roles import (ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER, ROLE_VENDOR,
                           get_role_name)
from backend.swagger_parameters import IDEMPOTENCY_KEY_PARAMETER
from backend.utils.helpers import user_can_access_bijouterie
from compte_depot.models import (ClientDepot, CompteDepot,
                                 CompteDepotTransaction)
from compte_depot.notifications import (send_compte_created_notification,
                                        send_compte_depot_notification)
from compte_depot.serializers import (
    ClientDepotSerializer, CompteDepotSerializer,
    CompteDepotTelephoneTransactionSerializer,
    CompteDepotTransactionSerializer, CreateOrDepotCompteSerializer)
from compte_depot.services.client_depot_service import \
    creer_profil_depot_client_existant
from compte_depot.services.depot_retrait_services import (effectuer_depot,
                                                          effectuer_retrait)
from compte_depot.services.idempotence_services import executer_une_seule_fois
from sale.models import Client, ClientBijouterie
from sale.services.montant_service import money_strict

# ============================================================
# DJANGO
# ============================================================








# ============================================================
# DJANGO REST FRAMEWORK
# ============================================================





# ============================================================
# SWAGGER
# ============================================================



# ============================================================
# OPENPYXL — EXPORT EXCEL
# ============================================================






# ============================================================
# BACKEND — BIJOUTERIES
# ============================================================




# ============================================================
# BACKEND — PERMISSIONS ET RÔLES
# ============================================================




# ============================================================
# BACKEND — RENDERERS
# ============================================================



# ============================================================
# SALE — MODÈLES
# ============================================================



# ============================================================
# SALE — SERVICES FINANCIERS
# ============================================================



# ============================================================
# COMPTE DÉPÔT — MODÈLES
# ============================================================



# ============================================================
# COMPTE DÉPÔT — SERIALIZERS
# ============================================================



# ============================================================
# COMPTE DÉPÔT — PAGINATION
# ============================================================



# ============================================================
# COMPTE DÉPÔT — SERVICE CLIENT
# ============================================================



# ============================================================
# COMPTE DÉPÔT — SERVICES FINANCIERS
# ============================================================



# ============================================================
# COMPTE DÉPÔT — IDEMPOTENCE
# ============================================================



# ============================================================
# COMPTE DÉPÔT — NOTIFICATIONS
# ============================================================


# ============================================================
# RATTACHER UN CLIENT COMMERCIAL À CLIENTDEPOT
# ============================================================
# def creer_profil_depot_client_existant(
#     client,
#     bijouterie,
# ):
#     """
#     Crée uniquement le profil ClientDepot
#     d'un client commercial existant.

#     Ne modifie pas les données du parent Client.
#     """

#     with transaction.atomic():

#         # Verrouiller le client commercial
#         client = (
#             Client.objects
#             .select_for_update()
#             .get(pk=client.pk)
#         )

#         # Vérifier si le profil existe déjà
#         profil = (
#             ClientDepot.objects
#             .filter(pk=client.pk)
#             .first()
#         )

#         if profil is not None:

#             if profil.bijouterie_id != bijouterie.pk:
#                 raise ValidationError({
#                     "bijouterie": (
#                         "Ce client possède déjà un profil "
#                         "dépôt dans une autre bijouterie."
#                     )
#                 })

#             return profil

#         # Récupérer le lien d'héritage Django
#         parent_link = (
#             ClientDepot._meta.get_ancestor_link(Client)
#         )

#         if parent_link is None:
#             raise ValidationError({
#                 "client": (
#                     "ClientDepot ne possède pas de lien "
#                     "d'héritage avec Client."
#                 )
#             })

#         quote = connection.ops.quote_name

#         table = quote(
#             ClientDepot._meta.db_table
#         )

#         parent_col = quote(
#             parent_link.column
#         )

#         bijouterie_col = quote(
#             ClientDepot._meta.get_field(
#                 "bijouterie"
#             ).column
#         )

#         photo_field = (
#             ClientDepot._meta.get_field("photo")
#         )

#         photo_col = quote(
#             photo_field.column
#         )

#         photo_default = photo_field.get_default()

#         # Insérer uniquement dans la table enfant
#         with connection.cursor() as cursor:
#             cursor.execute(
#                 f"""
#                 INSERT INTO {table}
#                     (
#                         {parent_col},
#                         {bijouterie_col},
#                         {photo_col}
#                     )
#                 VALUES (%s, %s, %s)
#                 """,
#                 [
#                     client.pk,
#                     bijouterie.pk,
#                     photo_default,
#                 ],
#             )

#         return ClientDepot.objects.get(
#             pk=client.pk
#         )

# ============================================================
# EXÉCUTION IDEMPOTENTE DES OPÉRATIONS DE COMPTE DÉPÔT
# ============================================================

def executer_operation_depot(
    *,
    request,
    donnees,
    traitement,
):
    """
    Exécute une opération de compte dépôt
    avec protection contre les doubles exécutions.

    Utilisé pour :
    - Création de compte dépôt.
    - Dépôt d'argent.
    - Retrait d'argent.
    """

    # ========================================================
    # 1. RÉCUPÉRER LA CLÉ D'IDEMPOTENCE
    # ========================================================

    cle = request.headers.get(
        "Idempotency-Key"
    )

    if not cle:

        raise ValidationError({
            "idempotency_key": (
                "L'en-tête Idempotency-Key "
                "est obligatoire."
            )
        })

    # ========================================================
    # 2. EXÉCUTER L'OPÉRATION
    # ========================================================

    try:

        reponse, code_http = executer_une_seule_fois(
            cle=cle,
            donnees=donnees,
            user=request.user,
            traitement=traitement,
        )

    except DjangoValidationError as exc:

        if hasattr(exc, "message_dict"):

            raise ValidationError(
                exc.message_dict
            ) from exc

        raise ValidationError(
            exc.messages
        ) from exc

    # ========================================================
    # 3. CONSTRUIRE LA RÉPONSE HTTP
    # ========================================================

    response = Response(
        reponse,
        status=code_http,
    )

    response["Cache-Control"] = (
        "private, no-store, max-age=0"
    )

    return response


# ============================================================
# rechercher un compte dépôt par téléphone
# ==========================================================
# ============================================================
# RECHERCHER LES COMPTES DÉPÔT PAR TÉLÉPHONE
# ============================================================

class ClientRechercheDepotAPIView(APIView):

    permission_classes = [
        IsStaffAuthenticated,
        IsAdminOrManagerOrCashier,
    ]

    http_method_names = [
        "get",
        "head",
        "options",
    ]

    pagination_class = ClientRechercheDepotPagination

    ALLOWED_ROLES = {
        ROLE_ADMIN,
        ROLE_MANAGER,
        ROLE_CASHIER,
    }

    @swagger_auto_schema(
        operation_summary=(
            "Rechercher les comptes dépôt par téléphone"
        ),
        operation_description="""
        Recherche paginée des comptes dépôt par téléphone.

        Règles d'accès :
        - Admin : tous les comptes accessibles.
        - Manager : uniquement ses bijouteries.
        - Caissier : uniquement sa bijouterie.
        - Vendeur : non autorisé.
        - Acheteur : non autorisé.

        Pagination :
        - 20 comptes par page par défaut.
        - Maximum 100 comptes par page.

        Paramètres :
        - telephone : obligatoire.
        - page : facultatif.
        - page_size : facultatif.

        La recherche accepte un numéro de téléphone
        partiel ou complet.

        Le résultat utilise CompteDepotSerializer,
        comme ListerTousComptesAPIView.
        """,
        manual_parameters=[
            openapi.Parameter(
                "telephone",
                openapi.IN_QUERY,
                description=(
                    "Numéro de téléphone partiel ou complet"
                ),
                type=openapi.TYPE_STRING,
                required=True,
            ),
            openapi.Parameter(
                "page",
                openapi.IN_QUERY,
                description="Numéro de la page",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
            openapi.Parameter(
                "page_size",
                openapi.IN_QUERY,
                description=(
                    "Nombre de résultats par page "
                    "(maximum 100)"
                ),
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
        ],
        responses={
            200: openapi.Response(
                description=(
                    "Liste paginée des comptes dépôt"
                ),
            ),
            400: openapi.Response(
                description="Paramètres invalides",
            ),
            401: openapi.Response(
                description="Authentification obligatoire",
            ),
            403: openapi.Response(
                description="Accès refusé",
            ),
            404: openapi.Response(
                description="Page introuvable",
            ),
        },
        tags=["Gestion des comptes dépôt"],
    )
    def get(self, request):

        # ====================================================
        # 1. VÉRIFICATION DE L'UTILISATEUR
        # ====================================================

        user = request.user

        if not user.is_active:

            return Response(
                {
                    "detail": "Ce compte utilisateur est désactivé."
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # ====================================================
        # 2. VÉRIFICATION DU RÔLE
        # ====================================================

        role = (
            get_role_name(user) or ""
        ).strip().lower()

        if role not in self.ALLOWED_ROLES:

            return Response(
                {
                    "detail": "Accès refusé."
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # ====================================================
        # 3. VALIDATION DU TÉLÉPHONE
        # ====================================================

        telephone = (
            request.query_params.get("telephone") or ""
        ).strip()

        if not telephone:

            return Response(
                {
                    "detail": "Le téléphone est obligatoire."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ====================================================
        # 4. BIJOUTERIES ACCESSIBLES
        # ====================================================

        bijouteries = get_user_bijouteries(user)

        if not bijouteries.exists():

            return Response(
                {
                    "detail": (
                        "Aucune bijouterie accessible "
                        "pour cet utilisateur."
                    )
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # ====================================================
        # 5. RECHERCHE DES COMPTES DÉPÔT
        # ====================================================

        comptes = (
            CompteDepot.objects
            .select_related(
                "client",
                "client__bijouterie",
                "created_by",
            )
            .filter(
                client__bijouterie__in=bijouteries,
                client__telephone__icontains=telephone,
            )
            .order_by(
                "-created_at",
                "-pk",
            )
        )

        # ====================================================
        # 6. PAGINATION
        # ====================================================

        paginator = self.pagination_class()

        page = paginator.paginate_queryset(
            comptes,
            request,
            view=self,
        )

        # ====================================================
        # 7. SÉRIALISATION
        # ====================================================

        serializer = CompteDepotSerializer(
            page,
            many=True,
            context={
                "request": request,
            },
        )

        # ====================================================
        # 8. RÉPONSE PAGINÉE
        # ====================================================

        return paginator.get_paginated_response(
            serializer.data
        )
        
        
# ============================================================
# CRÉER OU ALIMENTER UN COMPTE DÉPÔT
# ============================================================

class CreateOrDepotCompteView(APIView):

    permission_classes = [
        IsStaffAuthenticated,
        IsAdminOrManagerOrCashier,
    ]

    http_method_names = [
        "post",
        "options",
    ]

    ALLOWED_ROLES = {
        ROLE_ADMIN,
        ROLE_MANAGER,
        ROLE_CASHIER,
    }

    @swagger_auto_schema(
        operation_id="createOrDepotCompte",
        operation_summary=(
            "Créer ou alimenter un compte dépôt"
        ),
        operation_description=(
            "Crée un compte dépôt ou alimente un compte "
            "existant.\n\n"
            "Un client commercial déjà enregistré peut "
            "être réutilisé après vérification.\n\n"
            "Admin et manager : bijouterie_id obligatoire.\n"
            "Caissier : bijouterie automatique.\n"
            "Vendeur et acheteur : non autorisés.\n\n"
            "Une clé d'idempotence UUID est obligatoire "
            "pour empêcher les doubles dépôts."
        ),
        manual_parameters=[
            IDEMPOTENCY_KEY_PARAMETER,
        ],
        request_body=CreateOrDepotCompteSerializer,
        responses={
            200: openapi.Response(
                description="Dépôt sur compte existant."
            ),
            201: openapi.Response(
                description="Compte créé et crédité."
            ),
            400: "Données invalides.",
            401: "Authentification obligatoire.",
            403: "Accès refusé.",
            409: "Conflit lors de la création.",
        },
        tags=["Gestion des comptes dépôt"],
    )
    def post(self, request):

        # ====================================================
        # 1. UTILISATEUR ET RÔLE
        # ====================================================

        user = request.user

        role = (
            get_role_name(user) or ""
        ).strip().lower()

        if (
            not user.is_active
            or role not in self.ALLOWED_ROLES
        ):

            return Response(
                {"detail": "Accès refusé."},
                status=status.HTTP_403_FORBIDDEN,
            )

        # ====================================================
        # 2. VALIDATION DES DONNÉES
        # ====================================================

        serializer = CreateOrDepotCompteSerializer(
            data=request.data,
            context={
                "request": request,
            },
        )

        serializer.is_valid(
            raise_exception=True
        )

        client_data = dict(
            serializer.validated_data["client"]
        )

        montant = serializer.validated_data["montant"]

        telephone = client_data["telephone"].strip()

        client_data["telephone"] = telephone

        bijouterie_id = serializer.validated_data.get(
            "bijouterie_id"
        )

        # ====================================================
        # 3. BIJOUTERIES ACCESSIBLES
        # ====================================================

        bijouteries = get_user_bijouteries(user)

        # ====================================================
        # 4. BIJOUTERIE DU CAISSIER
        # ====================================================

        if role == ROLE_CASHIER:

            user_bijouterie = bijouteries.first()

            if not user_bijouterie:

                raise PermissionDenied(
                    "Aucune bijouterie associée au caissier."
                )

            if (
                bijouterie_id is not None
                and bijouterie_id != user_bijouterie.pk
            ):

                raise PermissionDenied(
                    "Vous ne pouvez pas effectuer cette "
                    "opération dans une autre bijouterie."
                )

        # ====================================================
        # 5. BIJOUTERIE ADMIN OU MANAGER
        # ====================================================

        else:

            if not bijouterie_id:

                raise ValidationError({
                    "bijouterie_id": (
                        "Ce champ est obligatoire pour "
                        "l'admin et le manager."
                    )
                })

            user_bijouterie = (
                bijouteries
                .filter(pk=bijouterie_id)
                .first()
            )

            if not user_bijouterie:

                raise PermissionDenied(
                    "Bijouterie introuvable ou accès refusé."
                )

        # ====================================================
        # 6. TRAITEMENT FINANCIER ATOMIQUE
        # ====================================================

        def traitement():

            montant_normalise = money_strict(
                montant,
                field="montant",
            )

            # Vérifier à nouveau les autorisations.

            if not get_user_bijouteries(user).filter(
                pk=user_bijouterie.pk
            ).exists():

                raise PermissionDenied(
                    "Accès à cette bijouterie refusé."
                )

            # ================================================
            # 7. RECHERCHER LE CLIENT COMMERCIAL
            # ================================================

            try:

                client_base = (
                    Client.objects
                    .select_for_update()
                    .get(telephone=telephone)
                )

            except Client.DoesNotExist:

                client_base = None

            except Client.MultipleObjectsReturned:

                raise ValidationError({
                    "telephone": (
                        "Plusieurs clients correspondent "
                        "à ce numéro de téléphone."
                    )
                })

            nouveau_client = False

            # ================================================
            # 8. CLIENT COMMERCIAL EXISTANT
            # ================================================

            if client_base is not None:

                # Vérifier les informations d'identité.
                # Cette comparaison ne remplace pas une
                # vérification réelle de l'identité.

                for champ in ("nom", "prenom"):

                    valeur_saisie = (
                        client_data.get(champ) or ""
                    ).strip().casefold()

                    valeur_existante = (
                        getattr(client_base, champ, "") or ""
                    ).strip().casefold()

                    if (
                        not valeur_saisie
                        or valeur_saisie != valeur_existante
                    ):

                        raise ValidationError({
                            champ: (
                                "Les informations du client "
                                "doivent être vérifiées."
                            )
                        })

                # ============================================
                # VÉRIFIER LE RATTACHEMENT À LA BIJOUTERIE
                # ============================================

                client_associe = (
                    ClientBijouterie.objects
                    .filter(
                        client_id=client_base.pk,
                        bijouterie_id=user_bijouterie.pk,
                    )
                    .exists()
                )

                if not client_associe:

                    raise PermissionDenied(
                        "Le rattachement du client à cette "
                        "bijouterie doit être vérifié."
                    )

                # ============================================
                # RECHERCHER OU CRÉER LE PROFIL DÉPÔT
                # ============================================

                client_depot = (
                    creer_profil_depot_client_existant(
                        client=client_base,
                        bijouterie=user_bijouterie,
                    )
                )

            # ================================================
            # 9. CLIENT TOTALEMENT NOUVEAU
            # ================================================

            else:

                client_depot = ClientDepot.objects.create(
                    **client_data,
                    bijouterie=user_bijouterie,
                )

                nouveau_client = True

                # Associer le nouveau client à la bijouterie.

                ClientBijouterie.objects.get_or_create(
                    client_id=client_depot.pk,
                    bijouterie_id=user_bijouterie.pk,
                )

            # ================================================
            # 10. VÉRIFICATION DU PROFIL DÉPÔT
            # ================================================

            if client_depot.bijouterie_id is None:

                raise ValidationError({
                    "bijouterie": (
                        "Le profil dépôt ne possède "
                        "aucune bijouterie associée."
                    )
                })

            if (
                client_depot.bijouterie_id
                != user_bijouterie.pk
            ):

                raise PermissionDenied(
                    "Ce profil dépôt appartient "
                    "à une autre bijouterie."
                )

            # ================================================
            # 11. RECHERCHER LE COMPTE DÉPÔT
            # ================================================

            compte = (
                CompteDepot.objects
                .select_for_update()
                .filter(client_id=client_depot.pk)
                .first()
            )

            # ================================================
            # 12. COMPTE EXISTANT : DÉPÔT
            # ================================================

            if compte is not None:

                tx = effectuer_depot(
                    compte_id=compte.pk,
                    montant=montant_normalise,
                    user=user,
                    reference="DEPOT_COMPTE_EXISTANT",
                    commentaire=(
                        "Dépôt sur compte existant."
                    ),
                )

                operation_type = (
                    "deposit_existing_account"
                )

                message = (
                    "Compte existant détecté, "
                    "dépôt effectué avec succès."
                )

                http_status = status.HTTP_200_OK

                # Notification uniquement après commit.

                transaction.on_commit(
                    lambda tx=tx: (
                        send_compte_depot_notification(tx)
                    ),
                    robust=True,
                )

            # ================================================
            # 13. COMPTE INEXISTANT : OUVERTURE
            # ================================================

            else:

                numero = self.generer_numero_compte(
                    telephone
                )

                compte = CompteDepot.objects.create(
                    client=client_depot,
                    numero_compte=numero,
                    created_by=user,
                    solde=Decimal("0.00"),
                )

                # ============================================
                # DÉPÔT INITIAL
                # ============================================

                tx = effectuer_depot(
                    compte_id=compte.pk,
                    montant=montant_normalise,
                    user=user,
                    reference="OUVERTURE_COMPTE",
                    commentaire=(
                        "Ouverture et alimentation "
                        "du compte dépôt."
                    ),
                )

                # Synchroniser l'objet avec la base.

                compte.refresh_from_db()

                # ============================================
                # TYPE D'OPÉRATION
                # ============================================

                if nouveau_client:

                    operation_type = (
                        "create_client_account_and_deposit"
                    )

                    message = (
                        "Nouveau client créé, "
                        "compte dépôt ouvert et crédité."
                    )

                else:

                    operation_type = (
                        "create_account_and_deposit"
                    )

                    message = (
                        "Client commercial existant "
                        "réutilisé, compte dépôt "
                        "ouvert et crédité."
                    )

                http_status = status.HTTP_201_CREATED

                # ============================================
                # NOTIFICATION D'OUVERTURE DU COMPTE
                # ============================================

                transaction.on_commit(
                    lambda compte=compte,
                    montant=montant_normalise: (
                        send_compte_created_notification(
                            compte,
                            montant,
                        )
                    ),
                    robust=True,
                )

            # ================================================
            # 14. CONSTRUCTION DE LA RÉPONSE
            # ================================================

            reponse = {

                "message": message,

                "operation_type": operation_type,

                "client": ClientDepotSerializer(
                    client_depot,
                    context={
                        "request": request,
                    },
                ).data,

                "bijouterie": {
                    "id": user_bijouterie.pk,
                    "nom": user_bijouterie.nom,
                },

                "compte": {
                    "id": compte.pk,

                    "numero_compte": (
                        compte.numero_compte
                    ),

                    "solde": str(
                        tx.solde_apres
                    ),

                    "created_at": (
                        compte.created_at
                    ),
                },

                "transaction": (
                    CompteDepotTransactionSerializer(
                        tx,
                        context={
                            "request": request,
                        },
                    ).data
                ),
            }

            # ================================================
            # 15. CONVERSION EN JSON
            # ================================================
            #
            # DepotIdempotence.reponse est un JSONField.
            # Convertir notamment les dates et les Decimal.
            # ================================================

            reponse = json.loads(
                JSONRenderer().render(reponse)
            )

            return reponse, http_status

        # ====================================================
        # 16. EXÉCUTION AVEC IDEMPOTENCE
        # ====================================================

        try:

            return executer_operation_depot(
                request=request,

                donnees={
                    "operation": "CREATE_OR_DEPOT_COMPTE",

                    "bijouterie_id": user_bijouterie.pk,

                    "client": client_data,

                    "montant": format(
                        montant,
                        ".2f",
                    ),
                },

                traitement=traitement,
            )

        except IntegrityError:

            return Response(
                {
                    "detail": (
                        "Conflit lors de l'enregistrement "
                        "de l'opération. Vérifiez les données "
                        "avant de réessayer."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )

    # ========================================================
    # 17. GÉNÉRATION DU NUMÉRO DE COMPTE
    # ========================================================

    def generer_numero_compte(self, telephone):

        date_str = timezone.localtime(
            timezone.now()
        ).strftime("%y%m")

        prefix = f"{telephone}-{date_str}"[:25]

        if not CompteDepot.objects.filter(
            numero_compte=prefix
        ).exists():

            return prefix

        for _ in range(10):

            suffix = uuid.uuid4().hex[:4].upper()

            numero = f"{prefix}-{suffix}"

            if not CompteDepot.objects.filter(
                numero_compte=numero
            ).exists():

                return numero

        raise ValidationError({
            "numero_compte": (
                "Impossible de générer "
                "un numéro de compte unique."
            )
        })
        

# ============================================================
# EFFECTUER UN DÉPÔT SUR UN COMPTE DÉPÔT
# ============================================================

class DepotView(APIView):

    permission_classes = [
        IsStaffAuthenticated,
        IsAdminOrManagerOrCashier,
    ]

    http_method_names = [
        "post",
        "options",
    ]

    ALLOWED_ROLES = {
        ROLE_ADMIN,
        ROLE_MANAGER,
        ROLE_CASHIER,
    }

    @swagger_auto_schema(
        operation_id="depotCompteDepot",
        operation_summary=(
            "Effectuer un dépôt sur un compte dépôt"
        ),
        operation_description=(
            "Effectue un dépôt sur un compte dépôt "
            "via le téléphone du client.\n\n"
            "### Règles\n"
            "- Admin : toutes les bijouteries.\n"
            "- Manager : uniquement ses bijouteries.\n"
            "- Caissier : uniquement sa bijouterie.\n"
            "- Vendor : non autorisé.\n"
            "- Buyer : non autorisé.\n\n"
            "### Sécurité\n"
            "- Clé d'idempotence UUID obligatoire.\n"
            "- Protection contre les doubles dépôts.\n"
            "- Notification après validation de la transaction."
        ),
        manual_parameters=[
            IDEMPOTENCY_KEY_PARAMETER,
        ],
        request_body=CompteDepotTelephoneTransactionSerializer,
        responses={
            201: openapi.Response(
                description="Dépôt effectué avec succès",
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "message": openapi.Schema(
                            type=openapi.TYPE_STRING,
                            example=(
                                "Dépôt effectué avec succès."
                            ),
                        ),
                        "client": openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                "nom": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                ),
                                "prenom": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                ),
                                "telephone": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                ),
                            },
                        ),
                        "bijouterie": openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                "id": openapi.Schema(
                                    type=openapi.TYPE_INTEGER,
                                ),
                                "nom": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                ),
                            },
                        ),
                        "transaction": openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                        ),
                        "compte": openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                "numero_compte": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                ),
                                "nouveau_solde": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                    example="60000.00",
                                ),
                            },
                        ),
                        "receipt_url": openapi.Schema(
                            type=openapi.TYPE_STRING,
                        ),
                    },
                ),
            ),
            400: openapi.Response(
                description=(
                    "Données invalides, montant invalide "
                    "ou clé d'idempotence invalide."
                ),
            ),
            401: openapi.Response(
                description="Authentification obligatoire.",
            ),
            403: openapi.Response(
                description=(
                    "Accès refusé ou bijouterie non autorisée."
                ),
            ),
            404: openapi.Response(
                description="Compte introuvable.",
            ),
        },
        tags=["Gestion des comptes dépôt"],
    )
    def post(self, request):

        # ====================================================
        # 1. VÉRIFICATION DE L'UTILISATEUR
        # ====================================================

        user = request.user

        role = (
            get_role_name(user) or ""
        ).strip().lower()

        if (
            not user.is_active
            or role not in self.ALLOWED_ROLES
        ):

            return Response(
                {
                    "message": (
                        "Seul l'admin, le manager ou le caissier "
                        "peut effectuer un dépôt."
                    )
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # ====================================================
        # 2. VALIDATION DES DONNÉES
        # ====================================================

        serializer = CompteDepotTelephoneTransactionSerializer(
            data=request.data,
            context={
                "request": request,
            },
        )

        serializer.is_valid(
            raise_exception=True
        )

        telephone = (
            serializer.validated_data["telephone"]
        ).strip()

        montant = serializer.validated_data["montant"]

        # ====================================================
        # 3. RECHERCHER LE COMPTE DÉPÔT
        # ====================================================

        try:

            compte = (
                CompteDepot.objects
                .select_related(
                    "client",
                    "client__bijouterie",
                )
                .get(
                    client__telephone=telephone
                )
            )

        except CompteDepot.DoesNotExist:

            raise NotFound(
                "Compte introuvable."
            )

        except CompteDepot.MultipleObjectsReturned:

            raise ValidationError({
                "telephone": (
                    "Plusieurs comptes correspondent "
                    "à ce numéro de téléphone."
                )
            })

        # ====================================================
        # 4. VÉRIFICATION DE LA BIJOUTERIE
        # ====================================================

        client_bijouterie = compte.client.bijouterie

        if client_bijouterie is None:

            raise ValidationError({
                "compte": (
                    "Ce compte dépôt n'est lié "
                    "à aucune bijouterie."
                )
            })

        # ====================================================
        # 5. VÉRIFICATION DES AUTORISATIONS
        # ====================================================

        if not user_can_access_bijouterie(
            user,
            client_bijouterie,
        ):

            raise PermissionDenied(
                "Vous ne pouvez pas effectuer "
                "un dépôt sur ce compte."
            )

        # ====================================================
        # 6. TRAITEMENT FINANCIER ATOMIQUE
        # ====================================================

        def traitement():

            # Normaliser le montant.

            montant_normalise = money_strict(
                montant,
                field="montant",
            )

            # ================================================
            # 7. VERROUILLER LE CLIENT DÉPÔT
            # ================================================

            try:

                client = (
                    ClientDepot.objects
                    .select_for_update()
                    .get(pk=compte.client_id)
                )

            except ClientDepot.DoesNotExist:

                raise NotFound(
                    "Profil dépôt introuvable."
                )

            # ================================================
            # 8. VERROUILLER LE COMPTE
            # ================================================

            try:

                compte_verrouille = (
                    CompteDepot.objects
                    .select_for_update()
                    .get(
                        pk=compte.pk,
                        client_id=client.pk,
                    )
                )

            except CompteDepot.DoesNotExist:

                raise NotFound(
                    "Compte dépôt introuvable."
                )

            # ================================================
            # 9. REVÉRIFIER LES AUTORISATIONS
            # ================================================

            bijouterie = client.bijouterie

            if bijouterie is None:

                raise ValidationError({
                    "compte": (
                        "Ce compte dépôt n'est lié "
                        "à aucune bijouterie."
                    )
                })

            if (
                bijouterie.pk != client_bijouterie.pk
                or not user_can_access_bijouterie(
                    user,
                    bijouterie,
                )
            ):

                raise PermissionDenied(
                    "Vous ne pouvez pas effectuer "
                    "un dépôt sur ce compte."
                )

            if client.telephone != telephone:

                raise ValidationError({
                    "telephone": (
                        "Le téléphone du client a été modifié. "
                        "Veuillez rechercher à nouveau le compte."
                    )
                })

            # ================================================
            # 10. EFFECTUER LE DÉPÔT
            # ================================================

            tx = effectuer_depot(
                compte_id=compte_verrouille.pk,
                montant=montant_normalise,
                user=user,
            )

            # ================================================
            # 11. NOTIFICATION APRÈS COMMIT
            # ================================================

            transaction.on_commit(
                lambda tx=tx: (
                    send_compte_depot_notification(tx)
                ),
                robust=True,
            )

            # ================================================
            # 12. URL DU REÇU THERMIQUE 80 MM
            # ================================================

            receipt_url = request.build_absolute_uri(
                f"/api/compte-depot/transactions/"
                f"{tx.pk}/receipt/80mm/"
            )

            # ================================================
            # 13. CONSTRUCTION DE LA RÉPONSE
            # ================================================

            reponse = {

                "message": (
                    "Dépôt effectué avec succès."
                ),

                "client": {
                    "nom": client.nom,
                    "prenom": client.prenom,
                    "telephone": client.telephone,
                },

                "bijouterie": {
                    "id": bijouterie.pk,
                    "nom": bijouterie.nom,
                },

                "transaction": (
                    CompteDepotTransactionSerializer(
                        tx,
                        context={
                            "request": request,
                        },
                    ).data
                ),

                "compte": {
                    "numero_compte": (
                        compte_verrouille.numero_compte
                    ),
                    "nouveau_solde": str(
                        tx.solde_apres
                    ),
                },

                "receipt_url": receipt_url,
            }

            # ================================================
            # 14. CONVERSION JSON
            # ================================================

            reponse = json.loads(
                JSONRenderer().render(reponse)
            )

            return (
                reponse,
                status.HTTP_201_CREATED,
            )

        # ====================================================
        # 15. EXÉCUTION AVEC IDEMPOTENCE
        # ====================================================

        return executer_operation_depot(
            request=request,

            donnees={
                "operation": "DEPOT",
                "compte_id": compte.pk,
                "bijouterie_id": compte.client.bijouterie_id,
                "montant": str(montant),
            },

            traitement=traitement,
        )
        
        

from compte_depot.serializers import CompteDepotRetraitSerializer

# ============================================================
# EFFECTUER UN RETRAIT SUR UN COMPTE DÉPÔT
# ============================================================

# ============================================================
# EFFECTUER UN RETRAIT SUR UN COMPTE DÉPÔT
# ============================================================

class RetraitView(APIView):

    permission_classes = [
        IsStaffAuthenticated,
        IsAdminOrManagerOrCashier,
    ]

    http_method_names = [
        "post",
        "options",
    ]

    ALLOWED_ROLES = {
        ROLE_ADMIN,
        ROLE_MANAGER,
        ROLE_CASHIER,
    }

    @swagger_auto_schema(
        operation_id="retraitCompteDepot",

        operation_summary=(
            "Effectuer un retrait sur un compte dépôt"
        ),

        operation_description=(
            "Effectue un retrait sur un compte dépôt "
            "via son numéro de compte exact.\n\n"

            "### Règles\n"
            "- Admin : toutes les bijouteries.\n"
            "- Manager : uniquement ses bijouteries.\n"
            "- Caissier : uniquement sa bijouterie.\n"
            "- Vendor : non autorisé.\n"
            "- Buyer : non autorisé.\n\n"

            "### Sécurité\n"
            "- Numéro de compte obligatoire.\n"
            "- Vérification de la bijouterie.\n"
            "- Clé d'idempotence UUID obligatoire.\n"
            "- Vérification du solde disponible.\n"
            "- Verrouillage du compte pendant le retrait.\n"
            "- Protection contre les doubles retraits.\n"
            "- Notification après validation de la transaction."
        ),

        manual_parameters=[
            IDEMPOTENCY_KEY_PARAMETER,
        ],

        request_body=CompteDepotRetraitSerializer,

        responses={
            201: openapi.Response(
                description="Retrait effectué avec succès",
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "message": openapi.Schema(
                            type=openapi.TYPE_STRING,
                            example=(
                                "Retrait effectué avec succès."
                            ),
                        ),

                        "client": openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                "nom": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                ),
                                "prenom": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                ),
                                "telephone": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                ),
                            },
                        ),

                        "bijouterie": openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                "id": openapi.Schema(
                                    type=openapi.TYPE_INTEGER,
                                ),
                                "nom": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                ),
                            },
                        ),

                        "transaction": openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                        ),

                        "compte": openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                "numero_compte": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                ),
                                "nouveau_solde": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                    example="40000.00",
                                ),
                            },
                        ),

                        "receipt_url": openapi.Schema(
                            type=openapi.TYPE_STRING,
                        ),
                    },
                ),
            ),

            400: openapi.Response(
                description=(
                    "Données invalides, solde insuffisant, "
                    "montant invalide ou clé "
                    "d'idempotence invalide."
                ),
            ),

            401: openapi.Response(
                description="Authentification obligatoire.",
            ),

            403: openapi.Response(
                description=(
                    "Accès refusé ou bijouterie non autorisée."
                ),
            ),

            404: openapi.Response(
                description="Compte dépôt introuvable.",
            ),
        },

        tags=["Gestion des comptes dépôt"],
    )
    def post(self, request):

        # ====================================================
        # 1. VÉRIFICATION DE L'UTILISATEUR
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
                "Seul l'admin, le manager ou le caissier "
                "peut effectuer un retrait."
            )

        # ====================================================
        # 2. VALIDATION DES DONNÉES
        # ====================================================

        serializer = CompteDepotRetraitSerializer(
            data=request.data,
            context={
                "request": request,
            },
        )

        serializer.is_valid(
            raise_exception=True
        )

        numero_compte = (
            serializer.validated_data["numero_compte"]
        ).strip()

        montant = serializer.validated_data["montant"]

        # ====================================================
        # 3. BIJOUTERIES ACCESSIBLES
        # ====================================================

        bijouteries = get_user_bijouteries(user)

        if not bijouteries.exists():

            raise PermissionDenied(
                "Aucune bijouterie accessible."
            )

        # ====================================================
        # 4. RECHERCHER LE COMPTE PAR NUMÉRO
        # ====================================================

        try:

            compte = (
                CompteDepot.objects
                .select_related(
                    "client",
                    "client__bijouterie",
                )
                .get(
                    numero_compte=numero_compte,
                    client__bijouterie__in=bijouteries,
                )
            )

        except CompteDepot.DoesNotExist:

            raise NotFound(
                "Compte dépôt introuvable."
            )

        # ====================================================
        # 5. VÉRIFICATION DE LA BIJOUTERIE
        # ====================================================

        client_bijouterie = compte.client.bijouterie

        if client_bijouterie is None:

            raise ValidationError({
                "compte": (
                    "Ce compte dépôt n'est lié "
                    "à aucune bijouterie."
                )
            })

        if not user_can_access_bijouterie(
            user,
            client_bijouterie,
        ):

            raise PermissionDenied(
                "Vous ne pouvez pas effectuer "
                "un retrait sur ce compte."
            )

        # Conserver le numéro officiel enregistré en base.

        numero_compte_initial = compte.numero_compte

        # ====================================================
        # 6. TRAITEMENT FINANCIER ATOMIQUE
        # ====================================================

        def traitement():

            montant_normalise = money_strict(
                montant,
                field="montant",
            )

            # ================================================
            # 7. VERROUILLER LE CLIENT DÉPÔT
            # ================================================

            try:

                client = (
                    ClientDepot.objects
                    .select_for_update()
                    .get(
                        pk=compte.client_id,
                    )
                )

            except ClientDepot.DoesNotExist:

                raise NotFound(
                    "Profil dépôt introuvable."
                )

            # ================================================
            # 8. VERROUILLER LE COMPTE DÉPÔT
            # ================================================

            try:

                compte_verrouille = (
                    CompteDepot.objects
                    .select_for_update()
                    .get(
                        pk=compte.pk,
                        client_id=client.pk,
                    )
                )

            except CompteDepot.DoesNotExist:

                raise NotFound(
                    "Compte dépôt introuvable."
                )

            # ================================================
            # 9. REVÉRIFIER LA BIJOUTERIE
            # ================================================

            bijouterie = client.bijouterie

            if bijouterie is None:

                raise ValidationError({
                    "compte": (
                        "Ce compte dépôt n'est lié "
                        "à aucune bijouterie."
                    )
                })

            # ================================================
            # 10. REVÉRIFIER LES AUTORISATIONS
            # ================================================

            if (
                bijouterie.pk != client_bijouterie.pk
                or not user_can_access_bijouterie(
                    user,
                    bijouterie,
                )
            ):

                raise PermissionDenied(
                    "Vous ne pouvez pas effectuer "
                    "un retrait sur ce compte."
                )

            # ================================================
            # 11. REVÉRIFIER LE NUMÉRO DE COMPTE
            # ================================================

            if (
                compte_verrouille.numero_compte
                != numero_compte_initial
            ):

                raise ValidationError({
                    "numero_compte": (
                        "Le numéro du compte a été modifié. "
                        "Veuillez rechercher à nouveau "
                        "le compte dépôt."
                    )
                })

            # ================================================
            # 12. EFFECTUER LE RETRAIT
            # ================================================
            #
            # Le service effectuer_retrait vérifie :
            #
            # - Le montant strictement positif.
            # - Le montant minimum autorisé.
            # - Le multiple de retrait autorisé.
            # - Le solde disponible.
            # - La cohérence de la transaction.
            #
            # ================================================

            tx = effectuer_retrait(
                compte_id=compte_verrouille.pk,
                montant=montant_normalise,
                user=user,
            )

            # ================================================
            # 13. NOTIFICATION APRÈS COMMIT
            # ================================================

            transaction.on_commit(
                lambda tx=tx: (
                    send_compte_depot_notification(tx)
                ),
                robust=True,
            )

            # ================================================
            # 14. URL DU REÇU THERMIQUE 80 MM
            # ================================================

            receipt_url = request.build_absolute_uri(
                f"/api/compte-depot/transactions/"
                f"{tx.pk}/receipt/80mm/"
            )

            # ================================================
            # 15. CONSTRUCTION DE LA RÉPONSE
            # ================================================

            reponse = {

                "message": (
                    "Retrait effectué avec succès."
                ),

                "client": {
                    "nom": client.nom,
                    "prenom": client.prenom,
                    "telephone": client.telephone,
                },

                "bijouterie": {
                    "id": bijouterie.pk,
                    "nom": bijouterie.nom,
                },

                "transaction": (
                    CompteDepotTransactionSerializer(
                        tx,
                        context={
                            "request": request,
                        },
                    ).data
                ),

                "compte": {
                    "numero_compte": (
                        compte_verrouille.numero_compte
                    ),

                    "nouveau_solde": str(
                        tx.solde_apres
                    ),
                },

                "receipt_url": receipt_url,
            }

            # ================================================
            # 16. CONVERSION JSON
            # ================================================

            reponse = json.loads(
                JSONRenderer().render(reponse)
            )

            return (
                reponse,
                status.HTTP_201_CREATED,
            )

        # ====================================================
        # 17. EXÉCUTION AVEC IDEMPOTENCE
        # ====================================================

        return executer_operation_depot(
            request=request,

            donnees={
                "operation": "RETRAIT",
                "compte_id": compte.pk,
                "bijouterie_id": client_bijouterie.pk,
                "montant": str(montant),
            },

            traitement=traitement,
        )


# ============================================================
# CONSULTER LE SOLDE D'UN COMPTE DÉPÔT
# ============================================================

class GetSoldeAPIView(APIView):

    permission_classes = [
        IsStaffAuthenticated,
        CanViewCompteDepotSolde,
    ]

    renderer_classes = [
        UserRenderer,
    ]

    http_method_names = [
        "get",
        "head",
        "options",
    ]

    ALLOWED_ROLES = {
        ROLE_ADMIN,
        ROLE_MANAGER,
        ROLE_CASHIER,
        ROLE_VENDOR,
    }

    @swagger_auto_schema(
        operation_id="getSoldeCompteDepot",
        operation_summary=(
            "Consulter le solde d'un compte dépôt"
        ),
        operation_description="""
        Récupère le solde d'un compte dépôt
        via le numéro de téléphone du client.

        Règles d'accès :
        - Administrateur principal : tous les comptes.
        - Administrateur secondaire : tous les comptes.
        - Manager : uniquement ses bijouteries.
        - Caissier : uniquement sa bijouterie.
        - Vendeur : uniquement sa bijouterie.
        - Acheteur : non autorisé.
        - Utilisateur public : non autorisé.

        La recherche utilise le numéro de téléphone exact.

        Cette opération ne modifie ni le solde
        ni les transactions du compte dépôt.
        """,
        manual_parameters=[
            openapi.Parameter(
                "telephone",
                openapi.IN_QUERY,
                description=(
                    "Numéro de téléphone exact du client "
                    "lié au compte dépôt"
                ),
                type=openapi.TYPE_STRING,
                required=True,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Solde récupéré avec succès",
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "client": openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                "nom": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                ),
                                "prenom": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                ),
                                "telephone": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                ),
                            },
                        ),
                        "bijouterie": openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                "id": openapi.Schema(
                                    type=openapi.TYPE_INTEGER,
                                ),
                                "nom": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                ),
                            },
                        ),
                        "compte": openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                "numero_compte": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                ),
                                "solde": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                    example="150000.00",
                                ),
                                "created_at": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                    format="date-time",
                                ),
                            },
                        ),
                    },
                ),
            ),
            400: openapi.Response(
                description=(
                    "Téléphone invalide, compte ambigu "
                    "ou compte sans bijouterie."
                ),
            ),
            401: openapi.Response(
                description="Authentification obligatoire.",
            ),
            403: openapi.Response(
                description="Accès refusé.",
            ),
            404: openapi.Response(
                description="Compte non trouvé.",
            ),
        },
        tags=["Gestion des comptes dépôt"],
    )
    def get(self, request):

        # ====================================================
        # 1. VÉRIFICATION DE L'UTILISATEUR
        # ====================================================

        user = request.user

        role = (
            get_role_name(user) or ""
        ).strip().lower()

        if (
            not user.is_active
            or role not in self.ALLOWED_ROLES
        ):

            return Response(
                {
                    "message": "Accès refusé."
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # ====================================================
        # 2. VALIDATION DU TÉLÉPHONE
        # ====================================================

        telephone = (
            request.query_params.get("telephone") or ""
        ).strip()

        if not telephone:

            return Response(
                {
                    "detail": (
                        "Le paramètre 'telephone' est requis."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ====================================================
        # 3. RECHERCHER LE COMPTE DÉPÔT
        # ====================================================

        try:

            compte = (
                CompteDepot.objects
                .select_related(
                    "client",
                    "client__bijouterie",
                )
                .get(
                    client__telephone=telephone,
                )
            )

        except CompteDepot.DoesNotExist:

            return Response(
                {
                    "detail": "Compte non trouvé."
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        except CompteDepot.MultipleObjectsReturned:

            return Response(
                {
                    "detail": (
                        "Plusieurs comptes correspondent "
                        "à ce numéro de téléphone."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ====================================================
        # 4. VÉRIFICATION DE LA BIJOUTERIE
        # ====================================================

        client_bijouterie = compte.client.bijouterie

        if client_bijouterie is None:

            return Response(
                {
                    "detail": (
                        "Ce compte n'est lié "
                        "à aucune bijouterie."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ====================================================
        # 5. VÉRIFICATION DES AUTORISATIONS
        # ====================================================

        if not user_can_access_bijouterie(
            user,
            client_bijouterie,
        ):

            return Response(
                {
                    "detail": (
                        "Vous n'avez pas accès "
                        "à la bijouterie de ce compte."
                    )
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # ====================================================
        # 6. CONSTRUCTION DE LA RÉPONSE
        # ====================================================

        reponse = {

            "client": {
                "nom": compte.client.nom,
                "prenom": compte.client.prenom,
                "telephone": compte.client.telephone,
            },

            "bijouterie": {
                "id": client_bijouterie.pk,
                "nom": client_bijouterie.nom,
            },

            "compte": {
                "numero_compte": compte.numero_compte,
                "solde": str(compte.solde),
                "created_at": compte.created_at,
            },
        }

        # ====================================================
        # 7. RÉPONSE SÉCURISÉE
        # ====================================================

        response = Response(
            reponse,
            status=status.HTTP_200_OK,
        )

        response["Cache-Control"] = (
            "private, no-store, max-age=0"
        )

        return response


# ============================================================
# LISTE DES COMPTES DÉPÔT AVEC FILTRE
# ============================================================

class ListerTousComptesAPIView(APIView):

    permission_classes = [
        IsStaffAuthenticated,
        IsAdminOrManagerOrCashier,
    ]

    http_method_names = [
        "get",
        "head",
        "options",
    ]

    pagination_class = CompteDepotPagination

    ALLOWED_ROLES = {
        ROLE_ADMIN,
        ROLE_MANAGER,
        ROLE_CASHIER,
    }

    @swagger_auto_schema(
        operation_id="listerTousComptesDepot",
        operation_summary="Lister les comptes dépôt",
        operation_description="""
        Liste paginée des comptes dépôt accessibles.

        Règles d'accès :
        - Admin : tous les comptes.
        - Manager : uniquement ses bijouteries.
        - Caissier : uniquement sa bijouterie.
        - Vendor : non autorisé.
        - Buyer : non autorisé.

        Fonctionnalités :
        - Recherche facultative par téléphone.
        - Recherche partielle ou exacte.
        - Pagination de 20 comptes par défaut.
        - Maximum 100 comptes par page.
        - Affichage du solde via CompteDepotSerializer.
        - Classement du plus récent au plus ancien.

        Cette opération est exclusivement en lecture.
        """,
        manual_parameters=[
            openapi.Parameter(
                "telephone",
                openapi.IN_QUERY,
                description=(
                    "Numéro de téléphone partiel ou complet"
                ),
                type=openapi.TYPE_STRING,
                required=False,
            ),
            openapi.Parameter(
                "page",
                openapi.IN_QUERY,
                description="Numéro de la page",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
            openapi.Parameter(
                "page_size",
                openapi.IN_QUERY,
                description=(
                    "Nombre de comptes par page "
                    "(maximum 100)"
                ),
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
        ],
        responses={
            200: openapi.Response(
                description=(
                    "Liste paginée des comptes dépôt"
                ),
            ),
            401: openapi.Response(
                description=(
                    "Authentification obligatoire"
                ),
            ),
            403: openapi.Response(
                description="Accès refusé",
            ),
            404: openapi.Response(
                description="Page introuvable",
            ),
        },
        tags=["Gestion des comptes dépôt"],
    )
    def get(self, request):

        # ====================================================
        # 1. VÉRIFICATION DE L'UTILISATEUR
        # ====================================================

        user = request.user

        role = (
            get_role_name(user) or ""
        ).strip().lower()

        if (
            not user.is_active
            or role not in self.ALLOWED_ROLES
        ):

            return Response(
                {
                    "detail": "Accès refusé."
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # ====================================================
        # 2. BIJOUTERIES ACCESSIBLES
        # ====================================================

        bijouteries = get_user_bijouteries(user)

        if not bijouteries.exists():

            return Response(
                {
                    "detail": (
                        "Aucune bijouterie accessible "
                        "pour cet utilisateur."
                    )
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # ====================================================
        # 3. COMPTES DÉPÔT ACCESSIBLES
        # ====================================================

        comptes = (
            CompteDepot.objects
            .select_related(
                "client",
                "client__bijouterie",
                "created_by",
            )
            .filter(
                client__bijouterie__in=bijouteries,
            )
        )

        # ====================================================
        # 4. RECHERCHE FACULTATIVE PAR TÉLÉPHONE
        # ====================================================

        telephone = (
            request.query_params.get("telephone") or ""
        ).strip()

        if telephone:

            comptes = comptes.filter(
                client__telephone__icontains=telephone,
            )

        # ====================================================
        # 5. TRI DES COMPTES
        # ====================================================

        comptes = comptes.order_by(
            "-created_at",
            "-pk",
        )

        # ====================================================
        # 6. PAGINATION
        # ====================================================

        paginator = self.pagination_class()

        page = paginator.paginate_queryset(
            comptes,
            request,
            view=self,
        )

        # ====================================================
        # 7. SÉRIALISATION
        # ====================================================

        serializer = CompteDepotSerializer(
            page,
            many=True,
            context={
                "request": request,
            },
        )

        # ====================================================
        # 8. RÉPONSE PAGINÉE
        # ====================================================

        response = paginator.get_paginated_response(
            serializer.data
        )

        # ====================================================
        # 9. PROTECTION DES DONNÉES FINANCIÈRES
        # ====================================================

        response["Cache-Control"] = (
            "private, no-store, max-age=0"
        )

        return response

# ============================================================
# HISTORIQUE DES MOUVEMENTS — EXPORT EXCEL
# ============================================================

class ExportCompteDepotTransactionsExcelAPIView(APIView):

    permission_classes = [
        IsStaffAuthenticated,
        IsAdminOrManagerOrCashier,
    ]

    http_method_names = [
        "get",
        "head",
        "options",
    ]

    ALLOWED_ROLES = {
        ROLE_ADMIN,
        ROLE_MANAGER,
        ROLE_CASHIER,
    }

    ALLOWED_TRANSACTION_TYPES = {
        CompteDepotTransaction.TYPE_DEPOT,
        CompteDepotTransaction.TYPE_RETRAIT,
    }

    ALLOWED_STATUTS = {
        CompteDepotTransaction.STAT_TERMINE,
        CompteDepotTransaction.STAT_ECHOUE,
        CompteDepotTransaction.STAT_ATTENTE,
    }

    EXCEL_CONTENT_TYPE = (
        "application/vnd.openxmlformats-officedocument."
        "spreadsheetml.sheet"
    )

    MAX_EXCEL_ROWS = 1_048_576

    @swagger_auto_schema(
        operation_id="exportCompteDepotTransactionsExcel",
        operation_summary=(
            "Exporter les transactions compte dépôt en Excel"
        ),
        operation_description=(
            "Exporte l'historique des mouvements financiers "
            "des comptes dépôt accessibles à l'utilisateur.\n\n"
            "### Règles d'accès\n"
            "- Admin : toutes les bijouteries.\n"
            "- Manager : uniquement ses bijouteries.\n"
            "- Caissier : uniquement sa bijouterie.\n"
            "- Vendor : non autorisé.\n"
            "- Buyer : non autorisé.\n\n"
            "### Filtres disponibles\n"
            "- Téléphone partiel ou complet.\n"
            "- Numéro de compte partiel ou complet.\n"
            "- Type de transaction.\n"
            "- Statut de transaction.\n"
            "- Date de début.\n"
            "- Date de fin.\n\n"
            "Les dates sont inclusives et utilisent "
            "le format YYYY-MM-DD.\n\n"
            "Cette opération est exclusivement en lecture."
        ),
        manual_parameters=[
            openapi.Parameter(
                "telephone",
                openapi.IN_QUERY,
                description=(
                    "Numéro de téléphone partiel ou complet"
                ),
                type=openapi.TYPE_STRING,
                required=False,
            ),
            openapi.Parameter(
                "numero_compte",
                openapi.IN_QUERY,
                description=(
                    "Numéro de compte partiel ou complet"
                ),
                type=openapi.TYPE_STRING,
                required=False,
            ),
            openapi.Parameter(
                "type_transaction",
                openapi.IN_QUERY,
                description="Type de transaction",
                type=openapi.TYPE_STRING,
                enum=[
                    CompteDepotTransaction.TYPE_DEPOT,
                    CompteDepotTransaction.TYPE_RETRAIT,
                ],
                required=False,
            ),
            openapi.Parameter(
                "statut",
                openapi.IN_QUERY,
                description="Statut de la transaction",
                type=openapi.TYPE_STRING,
                enum=[
                    CompteDepotTransaction.STAT_TERMINE,
                    CompteDepotTransaction.STAT_ECHOUE,
                    CompteDepotTransaction.STAT_ATTENTE,
                ],
                required=False,
            ),
            openapi.Parameter(
                "start_date",
                openapi.IN_QUERY,
                description="Date de début : YYYY-MM-DD",
                type=openapi.TYPE_STRING,
                format=openapi.FORMAT_DATE,
                required=False,
            ),
            openapi.Parameter(
                "end_date",
                openapi.IN_QUERY,
                description="Date de fin : YYYY-MM-DD",
                type=openapi.TYPE_STRING,
                format=openapi.FORMAT_DATE,
                required=False,
            ),
        ],
        produces=[
            EXCEL_CONTENT_TYPE,
        ],
        responses={
            200: openapi.Response(
                description="Fichier Excel généré avec succès",
                schema=openapi.Schema(
                    type=openapi.TYPE_FILE,
                ),
            ),
            400: openapi.Response(
                description=(
                    "Filtres invalides, période invalide "
                    "ou limite Excel dépassée."
                ),
            ),
            401: openapi.Response(
                description="Authentification obligatoire.",
            ),
            403: openapi.Response(
                description="Accès refusé.",
            ),
        },
        tags=["Gestion des comptes dépôt"],
    )
    def get(self, request):

        # ====================================================
        # 1. VÉRIFICATION DE L'UTILISATEUR
        # ====================================================

        user = request.user

        role = (
            get_role_name(user) or ""
        ).strip().lower()

        if (
            not user.is_active
            or role not in self.ALLOWED_ROLES
        ):

            return Response(
                {
                    "message": "Accès refusé."
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # ====================================================
        # 2. BIJOUTERIES ACCESSIBLES
        # ====================================================

        bijouteries = get_user_bijouteries(user)

        if not bijouteries.exists():

            return Response(
                {
                    "detail": (
                        "Aucune bijouterie accessible."
                    )
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # ====================================================
        # 3. RÉCUPÉRATION DES FILTRES
        # ====================================================

        telephone = (
            request.query_params.get("telephone") or ""
        ).strip()

        numero_compte = (
            request.query_params.get("numero_compte") or ""
        ).strip()

        type_transaction = (
            request.query_params.get("type_transaction") or ""
        ).strip()

        statut = (
            request.query_params.get("statut") or ""
        ).strip()

        start_date_raw = (
            request.query_params.get("start_date") or ""
        ).strip()

        end_date_raw = (
            request.query_params.get("end_date") or ""
        ).strip()

        # ====================================================
        # 4. VALIDATION DU TYPE DE TRANSACTION
        # ====================================================

        if (
            type_transaction
            and type_transaction
            not in self.ALLOWED_TRANSACTION_TYPES
        ):

            raise ValidationError({
                "type_transaction": (
                    "Type de transaction invalide."
                )
            })

        # ====================================================
        # 5. VALIDATION DU STATUT
        # ====================================================

        if (
            statut
            and statut not in self.ALLOWED_STATUTS
        ):

            raise ValidationError({
                "statut": (
                    "Statut de transaction invalide."
                )
            })

        # ====================================================
        # 6. VALIDATION DES DATES
        # ====================================================

        start_date = self.valider_date(
            start_date_raw,
            "start_date",
        )

        end_date = self.valider_date(
            end_date_raw,
            "end_date",
        )

        if (
            start_date
            and end_date
            and start_date > end_date
        ):

            raise ValidationError({
                "end_date": (
                    "La date de fin doit être supérieure "
                    "ou égale à la date de début."
                )
            })

        # ====================================================
        # 7. TRANSACTIONS ACCESSIBLES
        # ====================================================

        qs = (
            CompteDepotTransaction.objects
            .select_related(
                "compte",
                "compte__client",
                "compte__client__bijouterie",
                "user",
            )
            .filter(
                compte__client__bijouterie__in=bijouteries,
            )
        )

        # ====================================================
        # 8. FILTRE PAR TÉLÉPHONE
        # ====================================================

        if telephone:

            qs = qs.filter(
                compte__client__telephone__icontains=telephone,
            )

        # ====================================================
        # 9. FILTRE PAR NUMÉRO DE COMPTE
        # ====================================================

        if numero_compte:

            qs = qs.filter(
                compte__numero_compte__icontains=numero_compte,
            )

        # ====================================================
        # 10. FILTRE PAR TYPE DE TRANSACTION
        # ====================================================

        if type_transaction:

            qs = qs.filter(
                type_transaction=type_transaction,
            )

        # ====================================================
        # 11. FILTRE PAR STATUT
        # ====================================================

        if statut:

            qs = qs.filter(
                statut=statut,
            )

        # ====================================================
        # 12. FILTRE PAR PÉRIODE
        # ====================================================

        if start_date:

            qs = qs.filter(
                date_transaction__date__gte=start_date,
            )

        if end_date:

            qs = qs.filter(
                date_transaction__date__lte=end_date,
            )

        # ====================================================
        # 13. TRI DES TRANSACTIONS
        # ====================================================

        qs = qs.order_by(
            "-date_transaction",
            "-pk",
        )

        # ====================================================
        # 14. VÉRIFIER LA LIMITE EXCEL
        # ====================================================

        if qs.count() >= self.MAX_EXCEL_ROWS:

            raise ValidationError({
                "export": (
                    "Le nombre de transactions dépasse "
                    "la capacité d'une feuille Excel. "
                    "Veuillez réduire la période."
                )
            })

        # ====================================================
        # 15. CRÉATION DU CLASSEUR EXCEL
        # ====================================================

        wb = Workbook()

        ws = wb.active

        ws.title = "Transactions Compte Depot"

        # ====================================================
        # 16. EN-TÊTES
        # ====================================================

        headers = [
            "Date",
            "Bijouterie",
            "Type",
            "Statut",
            "Numero compte",
            "Nom",
            "Prenom",
            "Telephone",
            "Montant",
            "Solde avant",
            "Solde apres",
            "Reference",
            "Commentaire",
            "Utilisateur",
        ]

        ws.append(headers)

        # ====================================================
        # 17. STYLE DES EN-TÊTES
        # ====================================================

        header_fill = PatternFill(
            fill_type="solid",
            fgColor="1F4E78",
        )

        header_font = Font(
            bold=True,
            color="FFFFFF",
        )

        header_alignment = Alignment(
            horizontal="center",
            vertical="center",
        )

        for cell in ws[1]:

            cell.fill = header_fill

            cell.font = header_font

            cell.alignment = header_alignment

        ws.row_dimensions[1].height = 25

        # ====================================================
        # 18. LARGEURS INITIALES
        # ====================================================

        column_widths = [
            len(header)
            for header in headers
        ]

        # ====================================================
        # 19. EXPORT DES TRANSACTIONS
        # ====================================================

        for tx in qs.iterator(chunk_size=2000):

            if ws.max_row >= self.MAX_EXCEL_ROWS:

                wb.close()

                raise ValidationError({
                    "export": (
                        "La capacité maximale d'Excel "
                        "a été atteinte."
                    )
                })

            compte = tx.compte

            client = compte.client

            bijouterie = client.bijouterie

            # ================================================
            # UTILISATEUR AYANT EFFECTUÉ L'OPÉRATION
            # ================================================

            user_label = ""

            if tx.user:

                user_label = (
                    getattr(tx.user, "email", None)
                    or getattr(tx.user, "username", "")
                    or str(tx.user)
                )

            # ================================================
            # DATE DE TRANSACTION
            # ================================================

            date_transaction = None

            if tx.date_transaction:

                date_transaction = tx.date_transaction

                if timezone.is_aware(date_transaction):

                    date_transaction = timezone.localtime(
                        date_transaction
                    )

                # Excel ne supporte pas les datetime
                # contenant des informations de fuseau horaire.

                date_transaction = date_transaction.replace(
                    tzinfo=None,
                )

            # ================================================
            # CONSTRUCTION DE LA LIGNE
            # ================================================

            row = [
                date_transaction,

                self.texte_excel(
                    bijouterie.nom if bijouterie else ""
                ),

                self.texte_excel(
                    tx.get_type_transaction_display()
                ),

                self.texte_excel(
                    tx.get_statut_display()
                ),

                self.texte_excel(
                    compte.numero_compte
                ),

                self.texte_excel(
                    client.nom
                ),

                self.texte_excel(
                    client.prenom
                ),

                self.texte_excel(
                    client.telephone
                ),

                tx.montant,

                tx.solde_avant,

                tx.solde_apres,

                self.texte_excel(
                    tx.reference
                ),

                self.texte_excel(
                    tx.commentaire
                ),

                self.texte_excel(
                    user_label
                ),
            ]

            ws.append(row)

            row_number = ws.max_row

            # ================================================
            # PROTECTION DES CELLULES TEXTUELLES
            # ================================================
            #
            # Forcer les données textuelles à rester du texte.
            # Empêche leur interprétation comme formules.
            #
            # ================================================

            for column_number in (
                2, 3, 4, 5, 6, 7, 8, 12, 13, 14
            ):

                cell = ws.cell(
                    row=row_number,
                    column=column_number,
                )

                cell.data_type = "s"

            # ================================================
            # FORMAT DE LA DATE
            # ================================================

            ws.cell(
                row=row_number,
                column=1,
            ).number_format = "yyyy-mm-dd hh:mm:ss"

            # ================================================
            # FORMAT DES IDENTIFIANTS
            # ================================================

            for column_number in (5, 8):

                ws.cell(
                    row=row_number,
                    column=column_number,
                ).number_format = "@"

            # ================================================
            # FORMAT DES MONTANTS
            # ================================================

            for column_number in (9, 10, 11):

                cell = ws.cell(
                    row=row_number,
                    column=column_number,
                )

                cell.number_format = '#,##0.00 "FCFA"'

                cell.alignment = Alignment(
                    horizontal="right",
                )

            # ================================================
            # CALCUL PROGRESSIF DES LARGEURS
            # ================================================

            for index, value in enumerate(row):

                if value is None:

                    length = 0

                elif index == 0:

                    length = 19

                elif index in (8, 9, 10):

                    length = len(
                        f"{value:,.2f} FCFA"
                    )

                else:

                    length = max(
                        (
                            len(line)
                            for line in str(value).splitlines()
                        ),
                        default=0,
                    )

                column_widths[index] = max(
                    column_widths[index],
                    min(length, 40),
                )

        # ====================================================
        # 20. LARGEUR DES COLONNES
        # ====================================================

        for index, length in enumerate(
            column_widths,
            start=1,
        ):

            column_letter = get_column_letter(index)

            ws.column_dimensions[
                column_letter
            ].width = min(
                max(length + 2, 12),
                42,
            )

        # ====================================================
        # 21. OPTIONS D'AFFICHAGE
        # ====================================================

        # Garder les en-têtes visibles.

        ws.freeze_panes = "A2"

        # Activer les filtres Excel.

        ws.auto_filter.ref = (
            f"A1:N{ws.max_row}"
        )

        # Masquer le quadrillage.

        ws.sheet_view.showGridLines = False

        # ====================================================
        # 22. NOM DU FICHIER
        # ====================================================

        date_export = timezone.now()

        if timezone.is_aware(date_export):

            date_export = timezone.localtime(
                date_export
            )

        filename = (
            "transactions_compte_depot_"
            f"{date_export.strftime('%Y%m%d_%H%M%S')}.xlsx"
        )

        # ====================================================
        # 23. RÉPONSE HTTP
        # ====================================================

        response = HttpResponse(
            content_type=self.EXCEL_CONTENT_TYPE,
        )

        response["Content-Disposition"] = (
            f'attachment; filename="{filename}"'
        )

        response["Cache-Control"] = (
            "private, no-store, max-age=0"
        )

        response["X-Content-Type-Options"] = (
            "nosniff"
        )

        # ====================================================
        # 24. GÉNÉRATION DU FICHIER EXCEL
        # ====================================================

        try:

            wb.save(response)

        finally:

            wb.close()

        return response

    # ========================================================
    # 25. VALIDATION D'UNE DATE
    # ========================================================

    @staticmethod
    def valider_date(value, field):

        if not value:

            return None

        try:

            date_value = parse_date(value)

        except (ValueError, TypeError):

            date_value = None

        if (
            date_value is None
            or date_value.isoformat() != value
        ):

            raise ValidationError({
                field: (
                    "Date invalide. "
                    "Utilisez le format YYYY-MM-DD."
                )
            })

        return date_value

    # ========================================================
    # 26. NETTOYAGE DES DONNÉES TEXTUELLES EXCEL
    # ========================================================

    @staticmethod
    def texte_excel(value):

        if value is None:

            return ""

        texte = str(value)

        # Supprimer les caractères interdits dans Excel.

        texte = ILLEGAL_CHARACTERS_RE.sub(
            "",
            texte,
        )

        # Longueur maximale d'une cellule Excel.

        return texte[:32767]


# ============================================================
# DASHBOARD COMPTE DÉPÔT
# ============================================================

class CompteDepotDashboardAPIView(APIView):

    permission_classes = [
        IsStaffAuthenticated,
        IsAdminOrManagerOrCashier,
    ]

    http_method_names = [
        "get",
        "head",
        "options",
    ]

    ALLOWED_ROLES = {
        ROLE_ADMIN,
        ROLE_MANAGER,
        ROLE_CASHIER,
    }

    @swagger_auto_schema(
        operation_id="dashboardCompteDepot",
        operation_summary="Dashboard comptes dépôt",
        operation_description=(
            "Dashboard financier des comptes dépôt "
            "accessibles à l'utilisateur.\n\n"
            "### Règles d'accès\n"
            "- Admin : toutes les bijouteries.\n"
            "- Manager : uniquement ses bijouteries.\n"
            "- Caissier : uniquement sa bijouterie.\n"
            "- Vendor : non autorisé.\n"
            "- Buyer : non autorisé.\n\n"
            "### Indicateurs\n"
            "- Nombre total de comptes.\n"
            "- Solde global actuel.\n"
            "- Total des dépôts terminés.\n"
            "- Total des retraits terminés.\n"
            "- Nombre de transactions.\n"
            "- Transactions par type.\n"
            "- Top 10 des comptes par solde.\n"
            "- 10 dernières transactions.\n\n"
            "### Période\n"
            "Les dates filtrent uniquement les transactions. "
            "Les soldes et le nombre de comptes représentent "
            "la situation actuelle."
        ),
        manual_parameters=[
            openapi.Parameter(
                "start_date",
                openapi.IN_QUERY,
                description="Date de début : YYYY-MM-DD",
                type=openapi.TYPE_STRING,
                format=openapi.FORMAT_DATE,
                required=False,
            ),
            openapi.Parameter(
                "end_date",
                openapi.IN_QUERY,
                description="Date de fin : YYYY-MM-DD",
                type=openapi.TYPE_STRING,
                format=openapi.FORMAT_DATE,
                required=False,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Dashboard comptes dépôt",
            ),
            400: openapi.Response(
                description="Dates ou période invalides.",
            ),
            401: openapi.Response(
                description="Authentification obligatoire.",
            ),
            403: openapi.Response(
                description="Accès refusé.",
            ),
        },
        tags=["Gestion des comptes dépôt"],
    )
    def get(self, request):

        # ====================================================
        # 1. VÉRIFICATION DE L'UTILISATEUR
        # ====================================================

        user = request.user

        role = (
            get_role_name(user) or ""
        ).strip().lower()

        if (
            not user.is_active
            or role not in self.ALLOWED_ROLES
        ):

            return Response(
                {
                    "message": "Accès refusé."
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # ====================================================
        # 2. BIJOUTERIES ACCESSIBLES
        # ====================================================

        bijouteries = get_user_bijouteries(user)

        if not bijouteries.exists():

            return Response(
                {
                    "detail": (
                        "Aucune bijouterie accessible."
                    )
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # ====================================================
        # 3. RÉCUPÉRATION DES DATES
        # ====================================================

        start_date_raw = (
            request.query_params.get("start_date") or ""
        ).strip()

        end_date_raw = (
            request.query_params.get("end_date") or ""
        ).strip()

        start_date = self.valider_date(
            start_date_raw,
            "start_date",
        )

        end_date = self.valider_date(
            end_date_raw,
            "end_date",
        )

        # ====================================================
        # 4. VALIDATION DE LA PÉRIODE
        # ====================================================

        if (
            start_date
            and end_date
            and start_date > end_date
        ):

            raise ValidationError({
                "end_date": (
                    "La date de fin doit être supérieure "
                    "ou égale à la date de début."
                )
            })

        # ====================================================
        # 5. COMPTES DÉPÔT ACCESSIBLES
        # ====================================================

        compte_qs = (
            CompteDepot.objects
            .filter(
                client__bijouterie__in=bijouteries,
            )
        )

        # ====================================================
        # 6. TRANSACTIONS ACCESSIBLES
        # ====================================================

        tx_qs = (
            CompteDepotTransaction.objects
            .filter(
                compte__client__bijouterie__in=bijouteries,
            )
        )

        # ====================================================
        # 7. FILTRE PAR PÉRIODE
        # ====================================================

        if start_date:

            tx_qs = tx_qs.filter(
                date_transaction__date__gte=start_date,
            )

        if end_date:

            tx_qs = tx_qs.filter(
                date_transaction__date__lte=end_date,
            )

        # ====================================================
        # 8. INDICATEURS DES COMPTES
        # ====================================================

        compte_stats = compte_qs.aggregate(

            total_comptes=Count("pk"),

            total_solde_global=Coalesce(
                Sum("solde"),
                Decimal("0.00"),
                output_field=DecimalField(
                    max_digits=24,
                    decimal_places=2,
                ),
            ),
        )

        total_comptes = compte_stats[
            "total_comptes"
        ]

        total_solde_global = compte_stats[
            "total_solde_global"
        ]

        # ====================================================
        # 9. INDICATEURS DES TRANSACTIONS
        # ====================================================

        transaction_stats = tx_qs.aggregate(

            nombre_transactions=Count("pk"),

            total_depots=Coalesce(
                Sum(
                    "montant",
                    filter=Q(
                        type_transaction=(
                            CompteDepotTransaction.TYPE_DEPOT
                        ),
                        statut=(
                            CompteDepotTransaction.STAT_TERMINE
                        ),
                    ),
                ),
                Decimal("0.00"),
                output_field=DecimalField(
                    max_digits=24,
                    decimal_places=2,
                ),
            ),

            total_retraits=Coalesce(
                Sum(
                    "montant",
                    filter=Q(
                        type_transaction=(
                            CompteDepotTransaction.TYPE_RETRAIT
                        ),
                        statut=(
                            CompteDepotTransaction.STAT_TERMINE
                        ),
                    ),
                ),
                Decimal("0.00"),
                output_field=DecimalField(
                    max_digits=24,
                    decimal_places=2,
                ),
            ),
        )

        nombre_transactions = transaction_stats[
            "nombre_transactions"
        ]

        total_depots = transaction_stats[
            "total_depots"
        ]

        total_retraits = transaction_stats[
            "total_retraits"
        ]

        # ====================================================
        # 10. TOP 10 DES COMPTES PAR SOLDE
        # ====================================================

        top_comptes = (
            compte_qs
            .select_related(
                "client",
                "client__bijouterie",
            )
            .order_by(
                "-solde",
                "-pk",
            )[:10]
        )

        top_comptes_data = []

        for compte in top_comptes:

            client = compte.client

            bijouterie = client.bijouterie

            top_comptes_data.append({

                "numero_compte": (
                    compte.numero_compte
                ),

                "solde": compte.solde,

                "client_nom": client.nom or "",

                "client_prenom": client.prenom or "",

                "telephone": client.telephone or "",

                "bijouterie": {
                    "id": bijouterie.pk,
                    "nom": bijouterie.nom,
                } if bijouterie else None,
            })

        # ====================================================
        # 11. TRANSACTIONS PAR TYPE
        # ====================================================
        #
        # count : nombre total de transactions du type.
        #
        # total : montant des transactions terminées
        # uniquement.
        #
        # ====================================================

        transactions_par_type = (
            tx_qs
            .values(
                "type_transaction",
            )
            .annotate(

                count=Count("pk"),

                total=Coalesce(
                    Sum(
                        "montant",
                        filter=Q(
                            statut=(
                                CompteDepotTransaction
                                .STAT_TERMINE
                            ),
                        ),
                    ),
                    Decimal("0.00"),
                    output_field=DecimalField(
                        max_digits=24,
                        decimal_places=2,
                    ),
                ),
            )
            .order_by(
                "type_transaction",
            )
        )

        # ====================================================
        # 12. DIX DERNIÈRES TRANSACTIONS
        # ====================================================

        latest_transactions = (
            tx_qs
            .select_related(
                "compte",
                "compte__client",
                "compte__client__bijouterie",
                "user",
            )
            .order_by(
                "-date_transaction",
                "-pk",
            )[:10]
        )

        latest_transactions_data = (
            CompteDepotTransactionSerializer(
                latest_transactions,
                many=True,
                context={
                    "request": request,
                },
            ).data
        )

        # ====================================================
        # 13. CONSTRUCTION DE LA RÉPONSE
        # ====================================================

        reponse = {

            "periode": {

                "start_date": (
                    start_date.isoformat()
                    if start_date
                    else None
                ),

                "end_date": (
                    end_date.isoformat()
                    if end_date
                    else None
                ),
            },

            "kpis": {

                "total_comptes": total_comptes,

                "total_solde_global": total_solde_global,

                "total_depots": total_depots,

                "total_retraits": total_retraits,

                "nombre_transactions": nombre_transactions,
            },

            "transactions_par_type": list(
                transactions_par_type
            ),

            "top_comptes": top_comptes_data,

            "dernieres_transactions": (
                latest_transactions_data
            ),
        }

        # ====================================================
        # 14. RÉPONSE HTTP
        # ====================================================

        response = Response(
            reponse,
            status=status.HTTP_200_OK,
        )

        response["Cache-Control"] = (
            "private, no-store, max-age=0"
        )

        return response

    # ========================================================
    # 15. VALIDATION DES DATES
    # ========================================================

    @staticmethod
    def valider_date(value, field):

        if not value:

            return None

        try:

            date_value = parse_date(value)

        except (ValueError, TypeError):

            date_value = None

        if (
            date_value is None
            or date_value.isoformat() != value
        ):

            raise ValidationError({
                field: (
                    "Date invalide. "
                    "Utilisez le format YYYY-MM-DD."
                )
            })

        return date_value


# ============================================================
# REÇU COMPTE DÉPÔT — THERMIQUE 80 MM
# ============================================================

class CompteDepotTransactionReceipt80mmPDFAPIView(APIView):

    permission_classes = [
        IsStaffAuthenticated,
        IsAdminOrManagerOrCashier,
    ]

    http_method_names = [
        "get",
        "head",
        "options",
    ]

    ALLOWED_ROLES = {
        ROLE_ADMIN,
        ROLE_MANAGER,
        ROLE_CASHIER,
    }

    @swagger_auto_schema(
        operation_id="compteDepotTransactionReceipt",
        operation_summary=(
            "Récupérer les données d'un reçu compte dépôt"
        ),
        operation_description=(
            "Retourne les données nécessaires au frontend "
            "pour afficher et imprimer un reçu compte dépôt "
            "au format thermique 80 mm.\n\n"
            "### Règles d'accès\n"
            "- Admin : toutes les bijouteries.\n"
            "- Manager : uniquement ses bijouteries.\n"
            "- Caissier : uniquement sa bijouterie.\n"
            "- Vendor : non autorisé.\n"
            "- Buyer : non autorisé.\n\n"
            "### Règles métier\n"
            "- Seules les transactions terminées "
            "peuvent donner lieu à un reçu de paiement.\n"
            "- Le solde affiché correspond au solde "
            "après la transaction concernée.\n"
            "- Le reçu peut être réimprimé.\n"
            "- Cette opération ne modifie aucune "
            "donnée financière."
        ),
        responses={
            200: openapi.Response(
                description=(
                    "Données du reçu récupérées avec succès"
                ),
            ),
            400: openapi.Response(
                description=(
                    "Transaction non terminée "
                    "ou transaction sans bijouterie."
                ),
            ),
            401: openapi.Response(
                description="Authentification obligatoire.",
            ),
            403: openapi.Response(
                description="Accès refusé.",
            ),
            404: openapi.Response(
                description="Transaction introuvable.",
            ),
        },
        tags=["Gestion des comptes dépôt"],
    )
    def get(self, request, transaction_id):

        # ====================================================
        # 1. VÉRIFICATION DE L'UTILISATEUR
        # ====================================================

        user = request.user

        role = (
            get_role_name(user) or ""
        ).strip().lower()

        if (
            not user.is_active
            or role not in self.ALLOWED_ROLES
        ):

            return Response(
                {
                    "message": "Accès refusé."
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # ====================================================
        # 2. RECHERCHER LA TRANSACTION
        # ====================================================

        try:

            tx = (
                CompteDepotTransaction.objects
                .select_related(
                    "compte",
                    "compte__client",
                    "compte__client__bijouterie",
                    "user",
                )
                .get(
                    pk=transaction_id,
                )
            )

        except CompteDepotTransaction.DoesNotExist:

            return Response(
                {
                    "detail": "Transaction introuvable."
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        # ====================================================
        # 3. RÉCUPÉRATION DU COMPTE ET DU CLIENT
        # ====================================================

        compte = tx.compte

        client = compte.client

        client_bijouterie = client.bijouterie

        # ====================================================
        # 4. VÉRIFICATION DE LA BIJOUTERIE
        # ====================================================

        if client_bijouterie is None:

            return Response(
                {
                    "detail": (
                        "Cette transaction n'est liée "
                        "à aucune bijouterie."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ====================================================
        # 5. VÉRIFICATION DES AUTORISATIONS
        # ====================================================

        if not user_can_access_bijouterie(
            user,
            client_bijouterie,
        ):

            return Response(
                {
                    "detail": (
                        "Vous n'avez pas accès "
                        "à cette transaction."
                    )
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # ====================================================
        # 6. VÉRIFICATION DU STATUT DE LA TRANSACTION
        # ====================================================

        if (
            tx.statut
            != CompteDepotTransaction.STAT_TERMINE
        ):

            return Response(
                {
                    "detail": (
                        "Seules les transactions terminées "
                        "peuvent donner lieu à un reçu."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ====================================================
        # 7. UTILISATEUR AYANT EFFECTUÉ LA TRANSACTION
        # ====================================================

        operateur = tx.user

        # ====================================================
        # 8. CONSTRUCTION DES DONNÉES DU REÇU
        # ====================================================

        reponse = {

            # ================================================
            # ORGANISATION
            # ================================================

            "organisation": {

                "nom": "BIJOUTERIE RIO GOLD",

                "bijouterie": {
                    "id": client_bijouterie.pk,
                    "nom": client_bijouterie.nom,
                },
            },

            # ================================================
            # CLIENT
            # ================================================

            "client": {

                "nom": client.nom,

                "prenom": client.prenom,

                "telephone": client.telephone,
            },

            # ================================================
            # COMPTE DÉPÔT
            # ================================================

            "compte": {

                "id": compte.pk,

                "numero_compte": (
                    compte.numero_compte
                ),

                # Solde historique après la transaction.
                # Ne pas utiliser compte.solde.

                "solde": str(
                    tx.solde_apres
                ),
            },

            # ================================================
            # TRANSACTION FINANCIÈRE
            # ================================================

            "transaction": {

                "id": tx.pk,

                "type_transaction": (
                    tx.type_transaction
                ),

                "type_transaction_label": (
                    tx.get_type_transaction_display()
                ),

                "montant": str(
                    tx.montant
                ),

                "solde_avant": str(
                    tx.solde_avant
                ),

                "solde_apres": str(
                    tx.solde_apres
                ),

                "statut": tx.statut,

                "statut_label": (
                    tx.get_statut_display()
                ),

                "reference": tx.reference,

                "commentaire": tx.commentaire,

                "date_transaction": (
                    tx.date_transaction
                ),
            },

            # ================================================
            # OPÉRATEUR HISTORIQUE
            # ================================================

            "effectue_par": {

                "id": tx.user_id,

                "email": (
                    getattr(
                        operateur,
                        "email",
                        None,
                    )
                    if operateur
                    else None
                ),

                "username": (
                    getattr(
                        operateur,
                        "username",
                        None,
                    )
                    if operateur
                    else None
                ),
            },
        }

        # ====================================================
        # 9. RÉPONSE HTTP
        # ====================================================

        response = Response(
            reponse,
            status=status.HTTP_200_OK,
        )

        # ====================================================
        # 10. PROTECTION DES DONNÉES FINANCIÈRES
        # ====================================================

        response["Cache-Control"] = (
            "private, no-store, max-age=0"
        )

        response["X-Content-Type-Options"] = (
            "nosniff"
        )

        return response
    
    

