# vendor/views.py

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
from datetime import date as ddate
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.paginator import EmptyPage, Paginator
from django.db.models import (Avg, Case, Count, DecimalField,
                              ExpressionWrapper, F, IntegerField, OuterRef, Q,
                              Subquery, Sum, Value, When)
from django.db.models.functions import (Coalesce, TruncDate, TruncDay,
                                        TruncMonth, TruncWeek)
from django.utils import timezone
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import generics, permissions, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from backend.permissions import IsStaffAuthenticated
from backend.query_scopes import scope_bijouterie_q
from backend.roles import ROLE_ADMIN, ROLE_MANAGER, ROLE_VENDOR, get_role_name
from inventory.models import Bucket, InventoryMovement, MovementType
from purchase.models import Lot, ProduitLine
from purchase.services.etiquettes import build_code_etiquette
from purchase.services.qr_code_service import (QR_PREFIX, InvalidQRCodeError,
                                               build_qr_content,
                                               build_qr_content_from_id,
                                               decode_qr_content)
from sale.models import Facture, VenteProduit
from staff.models import Manager
from stock.models import Stock, VendorStock
from stock.serializers import VendorStockSerializer
from vendor.services.qr_scan_service import (decode_etiquette_qr,
                                             resolve_scan_vendor)
from vendor.services.sku_search_service import rechercher_lots_par_sku
from vendor.services.vendor_service import get_connected_vendor

from .models import Vendor
from .serializer import (VendorStockResponseSerializer,
                         VendorStockVendorSerializer)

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
# BACKEND
# ============================================================






# ============================================================
# INVENTORY
# ============================================================



# ============================================================
# PURCHASE
# ============================================================



# ============================================================
# SALE
# ============================================================



# ============================================================
# STAFF
# ============================================================



# ============================================================
# STOCK
# ============================================================




# ============================================================
# STORE
# ============================================================




# ============================================================
# USER AUTH
# ============================================================



# ============================================================
# VENDOR
# ============================================================




# ============================================================
# CONSTANTES
# ============================================================

ZERO = Decimal("0.00")


# ============================================================
# USER MODEL
# ============================================================

User = get_user_model()


# ============================================================
# ROLES
# ============================================================

allowed_all_roles = [
    "admin",
    "manager",
    "vendeur",
]

allowed_roles_admin_manager = [
    "admin",
    "manager",
]


class VendorStockView(APIView):
    """
    Liste du stock disponible d'un vendeur.

    - Vendeur : son propre stock.
    - Admin : vendeur sélectionné par email.
    - Manager : vendeur appartenant à son périmètre.
    - Toutes les années sont incluses.
    - Seules les lignes disponibles sont retournées.
    - Totaux globaux avant pagination.
    """

    permission_classes = [IsStaffAuthenticated]
    http_method_names = ["get", "options"]

    DEFAULT_PAGE_SIZE = 50
    MAX_PAGE_SIZE = 100

    @swagger_auto_schema(
        operation_summary="Stock disponible du vendeur",
        operation_description=(
            "Retourne tous les produits disponibles "
            "du vendeur, toutes années confondues.\n\n"
            "Le vendeur connecté consulte son propre stock.\n"
            "Admin et manager doivent fournir vendor_email.\n"
            "Le manager est limité à ses bijouteries.\n\n"
            "Les produits sont détaillés avec ProduitSerializer.\n"
            "Les lignes épuisées ne sont pas retournées.\n"
            "Les totaux concernent toutes les affectations."
        ),
        manual_parameters=[
            openapi.Parameter(
                "vendor_email",
                openapi.IN_QUERY,
                description=(
                    "Email du vendeur. "
                    "Obligatoire pour admin et manager."
                ),
                type=openapi.TYPE_STRING,
                required=False,
            ),
            openapi.Parameter(
                "page",
                openapi.IN_QUERY,
                description="Numéro de page. Défaut : 1.",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
            openapi.Parameter(
                "page_size",
                openapi.IN_QUERY,
                description=(
                    "Nombre de produits par page. "
                    "Défaut : 50, maximum : 100."
                ),
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
        ],
        responses={
            200: VendorStockResponseSerializer(),
            400: "Paramètres invalides",
            403: "Accès refusé",
            404: "Vendeur ou page introuvable",
        },
        tags=["vendor"],
    )
    def get(self, request):

        # ==========================================
        # 1. RÔLE ET PARAMÈTRES
        # ==========================================

        role = (
            get_role_name(request.user) or ""
        ).lower()

        vendor_email = (
            request.query_params.get("vendor_email") or ""
        ).strip().lower()

        # ==========================================
        # 2. PAGINATION
        # ==========================================

        try:
            page_number = int(
                request.query_params.get("page", 1)
            )

            page_size = int(
                request.query_params.get(
                    "page_size",
                    self.DEFAULT_PAGE_SIZE,
                )
            )

        except (TypeError, ValueError):
            return Response(
                {
                    "detail": (
                        "page et page_size doivent "
                        "être des entiers valides."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if page_number < 1 or page_size < 1:
            return Response(
                {
                    "detail": (
                        "page et page_size doivent "
                        "être supérieurs ou égaux à 1."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        page_size = min(
            page_size,
            self.MAX_PAGE_SIZE,
        )

        # ==========================================
        # 3. IDENTIFICATION DU VENDEUR
        # ==========================================

        if role == ROLE_VENDOR:

            vendor = get_connected_vendor(
                request.user
            )

            if vendor is None:
                return Response(
                    {
                        "detail": (
                            "Profil vendeur introuvable "
                            "ou désactivé."
                        )
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

        elif role in (ROLE_ADMIN, ROLE_MANAGER):

            if not vendor_email:
                return Response(
                    {
                        "detail": (
                            "vendor_email est obligatoire "
                            "pour admin et manager."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            vendor = (
                Vendor.objects
                .select_related(
                    "user",
                    "bijouterie",
                )
                .filter(
                    user__email__iexact=vendor_email,
                    verifie=True,
                )
                .first()
            )

            if vendor is None:
                return Response(
                    {
                        "detail": (
                            "Vendeur introuvable "
                            "ou désactivé."
                        )
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            # ======================================
            # CONTRÔLE DU MANAGER
            # ======================================

            if role == ROLE_MANAGER:

                manager = getattr(
                    request.user,
                    "staff_manager_profile",
                    None,
                )

                if (
                    manager is None
                    or not manager.verifie
                ):
                    return Response(
                        {
                            "detail": (
                                "Profil manager introuvable "
                                "ou désactivé."
                            )
                        },
                        status=status.HTTP_403_FORBIDDEN,
                    )

                allowed = scope_bijouterie_q(
                    request.user,
                    prefix="bijouterie",
                )

                accessible = (
                    Vendor.objects
                    .filter(pk=vendor.pk)
                    .filter(allowed)
                    .exists()
                )

                if not accessible:
                    return Response(
                        {
                            "detail": (
                                "Ce vendeur n'appartient pas "
                                "à votre périmètre."
                            )
                        },
                        status=status.HTTP_403_FORBIDDEN,
                    )

        else:
            return Response(
                {
                    "detail": "Accès refusé."
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # ==========================================
        # 4. VÉRIFICATION BIJOUTERIE
        # ==========================================

        if not vendor.bijouterie_id:
            return Response(
                {
                    "detail": (
                        "Le vendeur n'est rattaché "
                        "à aucune bijouterie."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ==========================================
        # 5. QUERYSET : TOUTES LES ANNÉES
        # ==========================================

        stock_qs = (
            VendorStock.objects
            .filter(
                vendor=vendor,
                bijouterie_id=vendor.bijouterie_id,
            )
        )

        # Aucun filtre created_at__year.

        # ==========================================
        # 6. TOTAUX GLOBAUX
        # ==========================================

        # Calcul de la quantité disponible,
        # sans autoriser un résultat négatif.

        stock_qs = stock_qs.annotate(
            disponible_calcule=Case(
                When(
                    quantite_allouee__gt=F(
                        "quantite_vendue"
                    ),
                    then=(
                        F("quantite_allouee")
                        - F("quantite_vendue")
                    ),
                ),
                default=Value(0),
                output_field=IntegerField(),
            )
        )

        totaux = stock_qs.aggregate(
            quantite_allouee=Coalesce(
                Sum("quantite_allouee"),
                0,
            ),
            quantite_vendue=Coalesce(
                Sum("quantite_vendue"),
                0,
            ),
            quantite_disponible=Coalesce(
                Sum("disponible_calcule"),
                0,
            ),
        )

        # ==========================================
        # 7. STOCK DISPONIBLE
        # ==========================================

        stock_disponible_qs = (
            stock_qs
            .filter(
                disponible_calcule__gt=0
            )
            .select_related(
                "vendor",
                "vendor__user",
                "bijouterie",

                "produit_line",
                "produit_line__lot",

                "produit_line__produit",
                "produit_line__produit__categorie",
                "produit_line__produit__marque",
                "produit_line__produit__purete",
                "produit_line__produit__modele",
            )
            .order_by(
                "-created_at",
                "-id",
            )
        )

        # ==========================================
        # 8. POIDS DISPONIBLE GLOBAL
        # ==========================================

        # Somme calculée sur toutes les lignes
        # disponibles, avant pagination.

        total_poids_disponible = Decimal("0.000")

        for stock in stock_disponible_qs.iterator(
            chunk_size=1000
        ):

            produit = stock.produit_line.produit

            if (
                produit is None
                or produit.poids is None
            ):
                continue

            total_poids_disponible += (
                Decimal(str(produit.poids))
                * Decimal(str(stock.disponible_calcule))
            )

        # ==========================================
        # 9. PAGINATION
        # ==========================================

        paginator = Paginator(
            stock_disponible_qs,
            page_size,
        )

        if paginator.count == 0:

            if page_number != 1:
                return Response(
                    {
                        "detail": (
                            "Cette page n'existe pas."
                        )
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            page_results = []
            total_pages = 0
            has_next = False
            has_previous = False

        else:

            try:
                page_obj = paginator.page(
                    page_number
                )

            except EmptyPage:
                return Response(
                    {
                        "detail": (
                            "Cette page n'existe pas."
                        )
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            page_results = page_obj.object_list

            total_pages = paginator.num_pages

            has_next = page_obj.has_next()
            has_previous = page_obj.has_previous()

        # ==========================================
        # 10. SERIALIZATION
        # ==========================================

        vendor_data = VendorStockVendorSerializer(
            vendor
        ).data

        stock_data = VendorStockSerializer(
            page_results,
            many=True,
            context={
                "request": request,
            },
        ).data

        # ==========================================
        # 11. RÉPONSE FINALE
        # ==========================================

        response_data = {
            "vendor": vendor_data,

            "filtre": {
                "annee": None,
            },

            "totaux": {
                "quantite_allouee": (
                    totaux["quantite_allouee"]
                ),
                "quantite_vendue": (
                    totaux["quantite_vendue"]
                ),
                "quantite_disponible": (
                    totaux["quantite_disponible"]
                ),
                "poids_disponible": (
                    total_poids_disponible
                ),
            },

            "pagination": {
                "page": page_number,
                "page_size": page_size,
                "total_pages": total_pages,
                "total_results": paginator.count,
                "has_next": has_next,
                "has_previous": has_previous,
            },

            "count": len(stock_data),

            "produits": stock_data,
        }

        response_serializer = VendorStockResponseSerializer(
            data=response_data
        )

        response_serializer.is_valid(
            raise_exception=True
        )

        return Response(
            response_serializer.validated_data,
            status=status.HTTP_200_OK,
        )


class VendorScanQRCodeAPIView(APIView):
    """
    Scan QR Code des bijoux RIO-GOLD.

    Rôles :
        VENDOR  : son propre stock.
        MANAGER : stock d'un vendeur de ses bijouteries.
        ADMIN   : stock d'un vendeur de toute bijouterie.

    Format QR :
        PL:<id ProduitLine>

    Exemples :
        PL:1254
        PL:1255

    Fonctionnement :
        - Maximum 100 QR Codes.
        - Regroupement des QR identiques.
        - Calcul de quantite_demandee.
        - Vérification de la bijouterie.
        - Vérification de VendorStock.
        - Aucun mouvement de stock.
        - Aucune réservation de stock.

    Plusieurs bijoux identiques appartenant à une même
    ProduitLine possèdent le même QR Code.
    """

    permission_classes = [IsStaffAuthenticated]

    http_method_names = ["post", "options"]

    MAX_QR_CODES = 100

    # ========================================================
    # SWAGGER
    # ========================================================

    @swagger_auto_schema(
        operation_summary="Scanner les QR Codes des bijoux",
        operation_description=(
            "Scanne un ou plusieurs QR Codes "
            "des étiquettes RIO-GOLD.\n\n"

            "**Accès :**\n"
            "- Vendeur : son propre stock.\n"
            "- Manager : vendeur de l'une de ses bijouteries.\n"
            "- Admin : vendeur de n'importe quelle bijouterie.\n\n"

            "**Paramètres :**\n"
            "- `qr_codes` : liste obligatoire des QR Codes.\n"
            "- `vendor_email` : obligatoire pour manager et admin.\n\n"

            "**Règles :**\n"
            "- Format QR : `PL:<id ProduitLine>`.\n"
            "- Exemple : `PL:1254`.\n"
            "- Maximum 100 scans par requête.\n"
            "- Les QR identiques sont regroupés.\n"
            "- Chaque répétition augmente `quantite_demandee`.\n"
            "- La ProduitLine doit appartenir à la bijouterie "
            "du vendeur.\n"
            "- La disponibilité est vérifiée dans `VendorStock`.\n"
            "- Aucun stock n'est réservé ou déduit.\n"
            "- Une réponse HTTP 200 peut contenir `success=false`."
        ),
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=["qr_codes"],
            properties={
                "vendor_email": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    format=openapi.FORMAT_EMAIL,
                    description=(
                        "Email du vendeur dont le stock "
                        "est consulté. Obligatoire pour "
                        "manager et admin. Facultatif "
                        "pour le vendeur connecté."
                    ),
                    example="vendeur@riogold.com",
                ),
                "qr_codes": openapi.Schema(
                    type=openapi.TYPE_ARRAY,
                    minItems=1,
                    maxItems=100,
                    description=(
                        "Liste des QR Codes au format "
                        "PL:<id ProduitLine>. "
                        "Les doublons sont autorisés."
                    ),
                    items=openapi.Items(
                        type=openapi.TYPE_STRING,
                    ),
                    example=[
                        "PL:1254",
                        "PL:1254",
                        "PL:1255",
                    ],
                ),
            },
        ),
        responses={
            200: openapi.Response(
                description="Résultat des scans QR Codes.",
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "success": openapi.Schema(
                            type=openapi.TYPE_BOOLEAN,
                        ),
                        "vendor": openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                "id": openapi.Schema(
                                    type=openapi.TYPE_INTEGER,
                                ),
                                "email": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                ),
                                "bijouterie_id": openapi.Schema(
                                    type=openapi.TYPE_INTEGER,
                                ),
                            },
                        ),
                        "nombre_scans": openapi.Schema(
                            type=openapi.TYPE_INTEGER,
                        ),
                        "nombre_produits": openapi.Schema(
                            type=openapi.TYPE_INTEGER,
                        ),
                        "nombre_erreurs": openapi.Schema(
                            type=openapi.TYPE_INTEGER,
                        ),
                        "nombre_produits_indisponibles": openapi.Schema(
                            type=openapi.TYPE_INTEGER,
                        ),
                        "produits": openapi.Schema(
                            type=openapi.TYPE_ARRAY,
                            items=openapi.Items(
                                type=openapi.TYPE_OBJECT,
                                properties={
                                    "qr_code": openapi.Schema(
                                        type=openapi.TYPE_STRING,
                                    ),
                                    "code_etiquette": openapi.Schema(
                                        type=openapi.TYPE_STRING,
                                    ),
                                    "produit_line_id": openapi.Schema(
                                        type=openapi.TYPE_INTEGER,
                                    ),
                                    "produit_line_uuid": openapi.Schema(
                                        type=openapi.TYPE_STRING,
                                    ),
                                    "produit_id": openapi.Schema(
                                        type=openapi.TYPE_INTEGER,
                                    ),
                                    "sku": openapi.Schema(
                                        type=openapi.TYPE_STRING,
                                        x_nullable=True,
                                    ),
                                    "nom": openapi.Schema(
                                        type=openapi.TYPE_STRING,
                                    ),
                                    "lot_id": openapi.Schema(
                                        type=openapi.TYPE_INTEGER,
                                    ),
                                    "vendor_stock_id": openapi.Schema(
                                        type=openapi.TYPE_INTEGER,
                                    ),
                                    "poids_unitaire_achat": openapi.Schema(
                                        type=openapi.TYPE_STRING,
                                        x_nullable=True,
                                    ),
                                    "quantite_demandee": openapi.Schema(
                                        type=openapi.TYPE_INTEGER,
                                    ),
                                    "quantite_allouee": openapi.Schema(
                                        type=openapi.TYPE_INTEGER,
                                    ),
                                    "quantite_vendue": openapi.Schema(
                                        type=openapi.TYPE_INTEGER,
                                    ),
                                    "quantite_disponible": openapi.Schema(
                                        type=openapi.TYPE_INTEGER,
                                    ),
                                    "peut_vendre": openapi.Schema(
                                        type=openapi.TYPE_BOOLEAN,
                                    ),
                                },
                            ),
                        ),
                        "erreurs": openapi.Schema(
                            type=openapi.TYPE_ARRAY,
                            items=openapi.Items(
                                type=openapi.TYPE_OBJECT,
                                properties={
                                    "qr_code": openapi.Schema(
                                        type=openapi.TYPE_STRING,
                                    ),
                                    "code": openapi.Schema(
                                        type=openapi.TYPE_STRING,
                                    ),
                                    "detail": openapi.Schema(
                                        type=openapi.TYPE_STRING,
                                    ),
                                },
                            ),
                        ),
                    },
                ),
            ),
            400: openapi.Response(
                description="Données ou QR Codes invalides.",
            ),
            401: openapi.Response(
                description="Authentification requise.",
            ),
            403: openapi.Response(
                description="Accès refusé.",
            ),
        },
        tags=["vendor"],
    )
    def post(self, request):

        # ====================================================
        # 1. RÉCUPÉRER LE VENDEUR AUTORISÉ
        # ====================================================

        vendor = resolve_scan_vendor(
            user=request.user,
            vendor_email=request.data.get("vendor_email"),
        )

        # La fonction vérifie :
        # - le rôle du compte connecté ;
        # - l'activation du vendeur ;
        # - les bijouteries du manager ;
        # - l'accès global de l'admin.

        # ====================================================
        # 2. VÉRIFIER LA BIJOUTERIE DU VENDEUR
        # ====================================================

        if not vendor.bijouterie_id:

            return Response(
                {
                    "detail": (
                        "Le vendeur n'est rattaché "
                        "à aucune bijouterie."
                    ),
                    "code": "VENDOR_WITHOUT_BIJOUTERIE",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ====================================================
        # 3. VALIDATION DE LA LISTE DES QR CODES
        # ====================================================

        qr_codes = request.data.get("qr_codes")

        if not isinstance(qr_codes, list) or not qr_codes:

            return Response(
                {
                    "detail": (
                        "qr_codes doit être une liste non vide."
                    ),
                    "code": "INVALID_QR_CODES",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if len(qr_codes) > self.MAX_QR_CODES:

            return Response(
                {
                    "detail": (
                        f"Maximum {self.MAX_QR_CODES} "
                        "QR Codes par requête."
                    ),
                    "code": "QR_CODES_LIMIT_EXCEEDED",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ====================================================
        # 4. DÉCODAGE ET VALIDATION DES QR CODES
        # ====================================================

        produit_line_ids = []

        erreurs_validation = []

        for index, qr_code in enumerate(qr_codes):

            if (
                not isinstance(qr_code, str)
                or not qr_code.strip()
            ):

                erreurs_validation.append(
                    {
                        "index": index,
                        "qr_code": qr_code,
                        "code": "INVALID_QR_CODE",
                        "detail": (
                            "Le QR Code doit être "
                            "une chaîne non vide."
                        ),
                    }
                )

                continue

            try:

                # Exemple :
                # PL:1254 -> 1254

                produit_line_id = decode_qr_content(
                    qr_code
                )

                produit_line_ids.append(
                    produit_line_id
                )

            except InvalidQRCodeError as exc:

                erreurs_validation.append(
                    {
                        "index": index,
                        "qr_code": qr_code,
                        "code": "INVALID_QR_CODE",
                        "detail": str(exc),
                    }
                )

        # Si un seul QR Code est invalide,
        # la requête entière est refusée.

        if erreurs_validation:

            return Response(
                {
                    "detail": (
                        "Un ou plusieurs QR Codes "
                        "sont invalides."
                    ),
                    "code": "QR_VALIDATION_FAILED",
                    "erreurs": erreurs_validation,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ====================================================
        # 5. REGROUPER LES QR CODES IDENTIQUES
        # ====================================================

        # Exemple :
        #
        # [1254, 1254, 1254, 1255]
        #
        # devient :
        #
        # {
        #     1254: 3,
        #     1255: 1,
        # }

        compteurs = Counter(
            produit_line_ids
        )

        ids_uniques = list(
            compteurs.keys()
        )

        # ====================================================
        # 6. RECHERCHER LES PRODUITLINE
        # ====================================================

        # Recherche par identifiant entier.
        #
        # Sécurité :
        # seules les ProduitLine appartenant à la
        # bijouterie du vendeur sont accessibles.

        produit_lines = (
            ProduitLine.objects
            .select_related(
                "lot",
                "lot__achat",
                "produit",
                "produit__categorie",
                "produit__marque",
                "produit__purete",
                "produit__modele",
            )
            .filter(
                pk__in=ids_uniques,
                lot__achat__bijouterie_id=(
                    vendor.bijouterie_id
                ),
            )
        )

        produit_lines_map = {
            pl.pk: pl
            for pl in produit_lines
        }

        # ====================================================
        # 7. RECHERCHER LE STOCK DU VENDEUR
        # ====================================================

        # Seules les ProduitLine autorisées sont recherchées.
        #
        # Aucun filtre annuel :
        # le stock disponible concerne toutes les années.

        vendor_stocks = (
            VendorStock.objects
            .filter(
                vendor=vendor,
                bijouterie_id=vendor.bijouterie_id,
                produit_line_id__in=list(
                    produit_lines_map.keys()
                ),
            )
        )

        vendor_stocks_map = {
            stock.produit_line_id: stock
            for stock in vendor_stocks
        }

        # ====================================================
        # 8. PRÉPARER LES RÉSULTATS
        # ====================================================

        produits = []

        erreurs = []

        # ====================================================
        # 9. TRAITER CHAQUE PRODUITLINE
        # ====================================================

        for (
            produit_line_id,
            quantite_demandee,
        ) in compteurs.items():

            qr_code = build_qr_content_from_id(
                produit_line_id
            )

            # ------------------------------------------------
            # 9.1. RÉCUPÉRER LA PRODUITLINE
            # ------------------------------------------------

            produit_line = produit_lines_map.get(
                produit_line_id
            )


            # ------------------------------------------------
            # 9.1. RÉCUPÉRER LA PRODUITLINE
            # ------------------------------------------------

            produit_line = produit_lines_map.get(
                produit_line_id
            )

            if produit_line is None:

                erreurs.append(
                    {
                        "qr_code": qr_code,
                        "code": "PRODUIT_LINE_NOT_FOUND",
                        "detail": (
                            "Étiquette introuvable "
                            "dans la bijouterie du vendeur."
                        ),
                    }
                )

                continue

            # Génération centralisée du QR Code.

            qr_code = build_qr_content(
                produit_line
            )

            # ------------------------------------------------
            # 9.2. VÉRIFIER L'AFFECTATION AU VENDEUR
            # ------------------------------------------------

            vendor_stock = vendor_stocks_map.get(
                produit_line.pk
            )

            if vendor_stock is None:

                erreurs.append(
                    {
                        "qr_code": qr_code,
                        "code": "STOCK_NOT_ASSIGNED",
                        "detail": (
                            "Produit non affecté au stock "
                            "du vendeur sélectionné."
                        ),
                    }
                )

                continue

            # ------------------------------------------------
            # 9.3. CALCULER LES QUANTITÉS
            # ------------------------------------------------

            quantite_allouee = int(
                vendor_stock.quantite_allouee
            )

            quantite_vendue = int(
                vendor_stock.quantite_vendue
            )

            quantite_disponible = max(
                0,
                quantite_allouee - quantite_vendue,
            )

            # La quantité demandée ne doit pas dépasser
            # la quantité réellement disponible.

            peut_vendre = (
                quantite_demandee
                <= quantite_disponible
            )

            # ------------------------------------------------
            # 9.4. INFORMATIONS DU PRODUIT
            # ------------------------------------------------

            produit = produit_line.produit

            produits.append(
                {
                    "qr_code": qr_code,

                    "code_etiquette": (
                        build_code_etiquette(
                            produit_line
                        )
                    ),

                    "produit_line_id": (
                        produit_line.pk
                    ),

                    # L'UUID est conservé dans la réponse.
                    # Il n'est simplement plus imprimé
                    # dans le QR Code.

                    "produit_line_uuid": (
                        str(produit_line.uuid)
                    ),

                    "produit_id": produit.pk,

                    "sku": produit.sku,

                    "nom": produit.nom,

                    "lot_id": produit_line.lot_id,

                    "vendor_stock_id": vendor_stock.pk,

                    "poids_unitaire_achat": (
                        str(
                            produit_line.poids_unitaire_achat
                        )
                        if (
                            produit_line.poids_unitaire_achat
                            is not None
                        )
                        else None
                    ),

                    "quantite_demandee": (
                        quantite_demandee
                    ),

                    "quantite_allouee": (
                        quantite_allouee
                    ),

                    "quantite_vendue": (
                        quantite_vendue
                    ),

                    "quantite_disponible": (
                        quantite_disponible
                    ),

                    "peut_vendre": peut_vendre,
                }
            )

        # ====================================================
        # 10. CALCULER LES TOTAUX
        # ====================================================

        nombre_erreurs = len(
            erreurs
        )

        nombre_indisponibles = sum(
            1
            for produit in produits
            if not produit["peut_vendre"]
        )

        success = (
            nombre_erreurs == 0
            and nombre_indisponibles == 0
        )

        # ====================================================
        # 11. RÉPONSE FINALE
        # ====================================================

        return Response(
            {
                "success": success,

                "vendor": {
                    "id": vendor.pk,
                    "email": vendor.user.email,
                    "bijouterie_id": (
                        vendor.bijouterie_id
                    ),
                },

                "nombre_scans": len(
                    qr_codes
                ),

                "nombre_produits": len(
                    produits
                ),

                "nombre_erreurs": (
                    nombre_erreurs
                ),

                "nombre_produits_indisponibles": (
                    nombre_indisponibles
                ),

                "produits": produits,

                "erreurs": erreurs,
            },
            status=status.HTTP_200_OK,
        )
        
class RechercheLotsParSKUAPIView(APIView):
    """
    Recherche les lignes de lots disponibles
    dans le stock du vendeur.

    Recherche manuelle par SKU ou automatique
    par QR code Base36.
    """

    permission_classes = [
        IsStaffAuthenticated,
    ]

    @swagger_auto_schema(
        operation_summary="Rechercher les lots par SKU ou QR code",

        operation_description=(
            "Recherche les lignes de lots disponibles "
            "dans le stock du vendeur autorisé.\n\n"
            "- Fournir soit le SKU, soit le QR code.\n"
            "- Ne pas fournir les deux simultanément.\n"
            "- Format QR : PL:<ID_BASE36>.\n"
            "- Exemple QR : PL:1 ou PL:2S.\n"
            "- Administrateur ou manager : "
            "vendor_email obligatoire.\n"
            "- Vendeur : utilise son propre stock.\n"
            "- Aucun stock n'est modifié."
        ),

        tags=["Vendor"],

        manual_parameters=[
            openapi.Parameter(
                name="sku",
                in_=openapi.IN_QUERY,
                type=openapi.TYPE_STRING,
                required=False,
                description=(
                    "SKU du produit pour une recherche manuelle. "
                    "Laisser vide pour une recherche QR."
                ),
            ),

            openapi.Parameter(
                name="qr",
                in_=openapi.IN_QUERY,
                type=openapi.TYPE_STRING,
                required=False,
                description=(
                    "QR code de la ProduitLine au format "
                    "Base36. Exemple : PL:1."
                ),
            ),

            openapi.Parameter(
                name="vendor_email",
                in_=openapi.IN_QUERY,
                type=openapi.TYPE_STRING,
                format="email",
                required=False,
                description=(
                    "Email du vendeur. Obligatoire pour "
                    "un administrateur ou un manager."
                ),
            ),
        ],

        responses={
            200: openapi.Response(
                description="Lignes de lots disponibles."
            ),
            400: openapi.Response(
                description=(
                    "Paramètres invalides, QR incorrect "
                    "ou aucun stock disponible."
                )
            ),
            401: openapi.Response(
                description="Authentification requise."
            ),
            403: openapi.Response(
                description="Accès non autorisé."
            ),
        },
    )
    def get(self, request):

        try:

            resultat = rechercher_lots_par_sku(
                user=request.user,
                role=get_role_name(request.user),
                sku=request.query_params.get("sku"),
                qr=request.query_params.get("qr"),
                vendor_email=request.query_params.get(
                    "vendor_email"
                ),
            )

            return Response(
                resultat,
                status=status.HTTP_200_OK,
            )

        except ValidationError as exc:

            return Response(
                {
                    "errors": (
                        exc.message_dict
                        if hasattr(exc, "message_dict")
                        else exc.messages
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )


class VendorDashboardView(APIView):
    """
    Dashboard individuel vendeur.

    VENDEUR :
      - son propre dashboard
      - 3 dernières années

    MANAGER :
      - vendeurs de ses bijouteries
      - 5 dernières années

    ADMIN :
      - tous les vendeurs
      - 5 dernières années

    Pagination manuelle des lignes de vente.
    Stock disponible calculé sans filtre annuel.
    """

    permission_classes = [IsStaffAuthenticated]
    http_method_names = ["get", "options"]

    DEFAULT_PAGE_SIZE = 10
    MAX_PAGE_SIZE = 100

    @swagger_auto_schema(
        operation_summary="Dashboard vendeur",
        operation_description=(
            "Statistiques commerciales et stock actuel "
            "d'un vendeur.\n\n"
            "### Permissions\n"
            "- Vendeur : son dashboard, 3 années.\n"
            "- Manager : vendeurs de ses bijouteries, 5 années.\n"
            "- Admin : tous les vendeurs, 5 années.\n\n"
            "### Filtres\n"
            "- `vendor_email` : obligatoire pour admin/manager.\n"
            "- `annee` : année courante par défaut.\n"
            "- `mois` : mois courant par défaut pour "
            "l'année courante, décembre sinon.\n"
            "- `periode` : jour, semaine, mois ou annee.\n"
            "- `page` : page des lignes de vente, défaut 1.\n"
            "- `page_size` : défaut 10, maximum 100.\n\n"
            "### Pagination\n"
            "La pagination concerne les lignes de vente. "
            "Les statistiques et le top 5 restent globaux "
            "sur la période filtrée.\n\n"
            "### Stock\n"
            "Le stock disponible correspond au stock actuel, "
            "sans exclusion des affectations anciennes."
        ),
        manual_parameters=[
            openapi.Parameter(
                "vendor_email",
                openapi.IN_QUERY,
                description=(
                    "Email du vendeur. Obligatoire "
                    "pour admin et manager."
                ),
                type=openapi.TYPE_STRING,
                required=False,
            ),
            openapi.Parameter(
                "annee",
                openapi.IN_QUERY,
                description=(
                    "Année recherchée. "
                    "3 dernières années pour vendeur ; "
                    "5 pour admin/manager."
                ),
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
            openapi.Parameter(
                "mois",
                openapi.IN_QUERY,
                description="Mois de référence entre 1 et 12.",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
            openapi.Parameter(
                "periode",
                openapi.IN_QUERY,
                description="Période des statistiques.",
                type=openapi.TYPE_STRING,
                enum=["jour", "semaine", "mois", "annee"],
                required=False,
            ),
            openapi.Parameter(
                "page",
                openapi.IN_QUERY,
                description="Page des lignes vendues. Défaut : 1.",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
            openapi.Parameter(
                "page_size",
                openapi.IN_QUERY,
                description="10 par défaut, maximum 100.",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
        ],
        responses={
            200: openapi.Response(
                description=(
                    "Dashboard avec statistiques, stock, "
                    "top produits et ventes paginées."
                ),
            ),
            400: openapi.Response(
                description="Paramètres invalides.",
            ),
            403: openapi.Response(
                description="Accès refusé.",
            ),
            404: openapi.Response(
                description="Vendeur ou page introuvable.",
            ),
        },
        tags=["vendor"],
    )
    def get(self, request):

        # ==================================================
        # 1. IDENTIFICATION DU RÔLE
        # ==================================================

        role = (get_role_name(request.user) or "").lower()

        vendor_email = (
            request.query_params.get("vendor_email") or ""
        ).strip().lower()

        if role == ROLE_VENDOR:

            nombre_annees = 3

            vendor = get_connected_vendor(request.user)

            if vendor is None:
                return Response(
                    {
                        "detail": (
                            "Profil vendeur introuvable "
                            "ou désactivé."
                        ),
                        "code": "VENDOR_UNAVAILABLE",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            if (
                vendor_email
                and vendor_email != vendor.user.email.lower()
            ):
                return Response(
                    {
                        "detail": (
                            "Un vendeur ne peut consulter "
                            "que son propre dashboard."
                        ),
                        "code": "ACCESS_DENIED",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

        elif role in {ROLE_ADMIN, ROLE_MANAGER}:

            nombre_annees = 5

            if not vendor_email:
                return Response(
                    {
                        "detail": (
                            "vendor_email est obligatoire "
                            "pour admin/manager."
                        ),
                        "code": "VENDOR_EMAIL_REQUIRED",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            vendor = (
                Vendor.objects
                .select_related("user", "bijouterie")
                .filter(user__email__iexact=vendor_email)
                .first()
            )

            if vendor is None:
                return Response(
                    {
                        "detail": "Vendeur introuvable.",
                        "code": "VENDOR_NOT_FOUND",
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            if not vendor.verifie:
                return Response(
                    {
                        "detail": "Profil vendeur désactivé.",
                        "code": "VENDOR_DISABLED",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            if role == ROLE_MANAGER:

                manager = getattr(
                    request.user,
                    "staff_manager_profile",
                    None,
                )

                if not manager or not manager.verifie:
                    return Response(
                        {
                            "detail": (
                                "Profil manager introuvable "
                                "ou désactivé."
                            ),
                            "code": "MANAGER_UNAVAILABLE",
                        },
                        status=status.HTTP_403_FORBIDDEN,
                    )

                allowed = scope_bijouterie_q(
                    request.user,
                    prefix="bijouterie",
                )

                if not (
                    Vendor.objects
                    .filter(pk=vendor.pk)
                    .filter(allowed)
                    .exists()
                ):
                    return Response(
                        {
                            "detail": (
                                "Ce vendeur n'appartient pas "
                                "à votre périmètre."
                            ),
                            "code": "VENDOR_OUT_OF_SCOPE",
                        },
                        status=status.HTTP_403_FORBIDDEN,
                    )

        else:
            return Response(
                {
                    "detail": "Accès refusé.",
                    "code": "ACCESS_DENIED",
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        if not vendor.bijouterie_id:
            return Response(
                {
                    "detail": (
                        "Le vendeur n'est rattaché "
                        "à aucune bijouterie."
                    ),
                    "code": "VENDOR_WITHOUT_BIJOUTERIE",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ==================================================
        # 2. ANNÉES AUTORISÉES
        # ==================================================

        today = timezone.localdate()
        current_year = today.year

        annee_min = current_year - nombre_annees + 1
        annee_max = current_year

        annees_autorisees = list(
            range(annee_max, annee_min - 1, -1)
        )

        annee_param = request.query_params.get("annee")

        try:
            annee = (
                int(annee_param)
                if annee_param not in (None, "")
                else current_year
            )
        except (TypeError, ValueError):
            return Response(
                {
                    "detail": "annee doit être un entier.",
                    "code": "INVALID_YEAR",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if annee not in annees_autorisees:
            return Response(
                {
                    "detail": (
                        f"Année non autorisée. "
                        f"Choisissez entre "
                        f"{annee_min} et {annee_max}."
                    ),
                    "code": "YEAR_OUT_OF_RANGE",
                    "annees_autorisees": annees_autorisees,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ==================================================
        # 3. MOIS
        # ==================================================

        mois_param = request.query_params.get("mois")

        default_mois = (
            today.month if annee == current_year else 12
        )

        try:
            mois = (
                int(mois_param)
                if mois_param not in (None, "")
                else default_mois
            )
        except (TypeError, ValueError):
            return Response(
                {
                    "detail": "mois doit être un entier.",
                    "code": "INVALID_MONTH",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not 1 <= mois <= 12:
            return Response(
                {
                    "detail": (
                        "mois doit être compris entre 1 et 12."
                    ),
                    "code": "INVALID_MONTH",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if (
            annee == current_year
            and mois > today.month
        ):
            return Response(
                {
                    "detail": "Le mois demandé est futur.",
                    "code": "FUTURE_MONTH",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ==================================================
        # 4. PÉRIODE
        # ==================================================

        periode = (
            request.query_params.get("periode") or "mois"
        ).strip().lower()

        if periode not in {
            "jour",
            "semaine",
            "mois",
            "annee",
        }:
            return Response(
                {
                    "detail": (
                        "periode doit être jour, semaine, "
                        "mois ou annee."
                    ),
                    "code": "INVALID_PERIOD",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ==================================================
        # 5. PAGINATION MANUELLE
        # ==================================================

        page_param = request.query_params.get(
            "page",
            "1",
        )

        page_size_param = request.query_params.get(
            "page_size",
            str(self.DEFAULT_PAGE_SIZE),
        )

        try:
            page_number = int(page_param)
            page_size = int(page_size_param)
        except (TypeError, ValueError):
            return Response(
                {
                    "detail": (
                        "page et page_size doivent être "
                        "des entiers valides."
                    ),
                    "code": "INVALID_PAGINATION",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if page_number < 1 or page_size < 1:
            return Response(
                {
                    "detail": (
                        "page et page_size doivent être "
                        "supérieurs ou égaux à 1."
                    ),
                    "code": "INVALID_PAGINATION",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        page_size = min(
            page_size,
            self.MAX_PAGE_SIZE,
        )

        # ==================================================
        # 6. DATES DE LA PÉRIODE
        # ==================================================

        if periode == "annee":

            start_date = date(annee, 1, 1)
            end_date = date(annee + 1, 1, 1)

        else:

            if (
                annee == current_year
                and mois == today.month
            ):
                reference_date = today

            else:
                if mois == 12:
                    next_month = date(annee + 1, 1, 1)
                else:
                    next_month = date(annee, mois + 1, 1)

                reference_date = (
                    next_month - timedelta(days=1)
                )

            if periode == "jour":

                start_date = reference_date
                end_date = (
                    reference_date + timedelta(days=1)
                )

            elif periode == "semaine":

                start_date = (
                    reference_date
                    - timedelta(
                        days=reference_date.weekday()
                    )
                )

                end_date = (
                    start_date + timedelta(days=7)
                )

            else:

                start_date = date(annee, mois, 1)

                if mois == 12:
                    end_date = date(annee + 1, 1, 1)
                else:
                    end_date = date(annee, mois + 1, 1)

        # Exclure les dates futures.
        today_exclusive = today + timedelta(days=1)

        if end_date > today_exclusive:
            end_date = today_exclusive

        tz = timezone.get_current_timezone()

        start_datetime = timezone.make_aware(
            datetime.combine(start_date, time.min),
            timezone=tz,
        )

        end_datetime = timezone.make_aware(
            datetime.combine(end_date, time.min),
            timezone=tz,
        )

        # ==================================================
        # 7. QUERYSET DES VENTES
        # ==================================================

        ventes = VenteProduit.objects.filter(
            vendor=vendor,
            vente__created_at__gte=start_datetime,
            vente__created_at__lt=end_datetime,
        )

        # À adapter aux statuts de Vente :
        # exclure les ventes annulées / retournées.

        montant_field = DecimalField(
            max_digits=18,
            decimal_places=2,
        )

        # ==================================================
        # 8. STATISTIQUES GLOBALES
        # ==================================================

        stats = ventes.aggregate(
            nombre_ventes=Count(
                "vente_id",
                distinct=True,
            ),
            quantite_vendue=Coalesce(
                Sum("quantite"),
                0,
                output_field=IntegerField(),
            ),
            chiffre_affaires=Coalesce(
                Sum("montant_total"),
                Decimal("0.00"),
                output_field=montant_field,
            ),
        )

        # ==================================================
        # 9. ÉVOLUTION DES VENTES
        # ==================================================

        # Une année complète : regroupement mensuel.
        # Autres périodes : regroupement quotidien.

        if periode == "annee":
            trunc_function = TruncMonth
        else:
            trunc_function = TruncDate

        evolution_qs = (
            ventes
            .annotate(
                periode_date=trunc_function(
                    "vente__created_at"
                )
            )
            .values("periode_date")
            .annotate(
                quantite_vendue=Coalesce(
                    Sum("quantite"),
                    0,
                    output_field=IntegerField(),
                ),
                chiffre_affaires=Coalesce(
                    Sum("montant_total"),
                    Decimal("0.00"),
                    output_field=montant_field,
                ),
            )
            .order_by("periode_date")
        )

        # evolution = [
        #     {
        #         "date": item["periode_date"].isoformat(),
        #         "quantite_vendue": item[
        #             "quantite_vendue"
        #         ],
        #         "chiffre_affaires": str(
        #             item["chiffre_affaires"]
        #         ),
        #     }
        #     for item in evolution_qs
        # ]
        
        evolution = []

        for item in evolution_qs:
            periode_date = item["periode_date"]

            if periode_date is None:
                continue

            evolution.append({
                "date": periode_date.isoformat(),
                "quantite_vendue": item["quantite_vendue"],
                "chiffre_affaires": str(
                    item["chiffre_affaires"]
                ),
            })

        # ==================================================
        # 10. TOP 5 PRODUITS
        # ==================================================

        top_qs = (
            ventes
            .values(
                "produit_line__produit_id",
                "produit_line__produit__nom",
            )
            .annotate(
                quantite_vendue=Coalesce(
                    Sum("quantite"),
                    0,
                    output_field=IntegerField(),
                ),
                chiffre_affaires=Coalesce(
                    Sum("montant_total"),
                    Decimal("0.00"),
                    output_field=montant_field,
                ),
            )
            .order_by(
                "-quantite_vendue",
                "produit_line__produit_id",
            )[:5]
        )

        top_rows = list(top_qs)

        # Charger les images des cinq produits sans N+1.
        produit_ids = [
            item["produit_line__produit_id"]
            for item in top_rows
            if item["produit_line__produit_id"] is not None
        ]

        # Utilise le modèle lié à ProduitLine.produit
        # sans supposer le chemin d'import de Produit.
        ProduitModel = (
            VenteProduit._meta
            .get_field("produit_line")
            .remote_field.model
            ._meta.get_field("produit")
            .remote_field.model
        )

        produits_map = ProduitModel.objects.in_bulk(
            produit_ids
        )

        def image_url(produit):
            if not produit:
                return None

            image = getattr(produit, "image", None)

            if not image:
                return None

            try:
                url = image.url
            except (ValueError, AttributeError):
                return None

            return request.build_absolute_uri(url)

        top_produits = []

        for item in top_rows:

            produit_id = item[
                "produit_line__produit_id"
            ]

            produit = produits_map.get(produit_id)

            top_produits.append(
                {
                    "produit_id": produit_id,
                    "produit_nom": item[
                        "produit_line__produit__nom"
                    ],
                    "image": image_url(produit),
                    "quantite_vendue": item[
                        "quantite_vendue"
                    ],
                    "chiffre_affaires": str(
                        item["chiffre_affaires"]
                    ),
                }
            )

        # ==================================================
        # 11. DERNIÈRES VENTES : PAGINATION
        # ==================================================

        dernieres_ventes_qs = (
            ventes
            .select_related(
                "vente",
                "produit_line__produit",
            )
            .order_by(
                "-vente__created_at",
                "-id",
            )
        )

        paginator = Paginator(
            dernieres_ventes_qs,
            page_size,
        )

        if paginator.count == 0:

            if page_number != 1:
                return Response(
                    {
                        "detail": "Cette page n'existe pas.",
                        "code": "PAGE_NOT_FOUND",
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            page_results = []
            total_pages = 0
            has_next = False
            has_previous = False

        else:

            try:
                page_obj = paginator.page(page_number)

            except EmptyPage:
                return Response(
                    {
                        "detail": "Cette page n'existe pas.",
                        "code": "PAGE_NOT_FOUND",
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            page_results = page_obj.object_list
            total_pages = paginator.num_pages
            has_next = page_obj.has_next()
            has_previous = page_obj.has_previous()

        dernieres_ventes = []

        for item in page_results:

            produit = item.produit_line.produit

            dernieres_ventes.append(
                {
                    "vente_id": item.vente_id,
                    "numero_vente": (
                        item.vente.numero_vente
                    ),
                    "produit_id": produit.id,
                    "produit_nom": produit.nom,
                    "image": image_url(produit),
                    "quantite": item.quantite,
                    "montant": str(
                        item.montant_total
                    ),
                    "date": (
                        item.vente.created_at.isoformat()
                        if item.vente.created_at is not None
                        else None
                    ),
                }
            )

        pagination = {
            "page": page_number,
            "page_size": page_size,
            "total_pages": total_pages,
            "total_results": paginator.count,
            "has_next": has_next,
            "has_previous": has_previous,
        }

        # ==================================================
        # 12. STOCK DISPONIBLE ACTUEL
        # ==================================================

        stock_qs = (
            VendorStock.objects
            .filter(
                vendor=vendor,
                bijouterie_id=vendor.bijouterie_id,
            )
            .annotate(
                disponible=ExpressionWrapper(
                    F("quantite_allouee")
                    - F("quantite_vendue"),
                    output_field=IntegerField(),
                )
            )
            .filter(disponible__gt=0)
        )

        stock_stats = stock_qs.aggregate(
            quantite_disponible=Coalesce(
                Sum("disponible"),
                0,
                output_field=IntegerField(),
            ),
            references_disponibles=Count("id"),
        )

        # ==================================================
        # 13. RÉPONSE FINALE
        # ==================================================

        return Response(
            {
                "vendor": {
                    "id": vendor.id,
                    "email": vendor.user.email,
                    "full_name": (
                        vendor.user.get_full_name()
                        or vendor.user.email
                    ),
                    "bijouterie_id": (
                        vendor.bijouterie_id
                    ),
                    "bijouterie_nom": (
                        vendor.bijouterie.nom
                    ),
                },

                "permissions": {
                    "role": role,
                    "nombre_annees": nombre_annees,
                    "annee_min": annee_min,
                    "annee_max": annee_max,
                    "annees_autorisees": (
                        annees_autorisees
                    ),
                },

                "filtre": {
                    "annee": annee,
                    "mois": mois,
                    "periode": periode,
                    "date_debut": (
                        start_date.isoformat()
                    ),
                    "date_fin_exclue": (
                        end_date.isoformat()
                    ),
                },

                "statistiques": {
                    "nombre_ventes": (
                        stats["nombre_ventes"]
                    ),
                    "quantite_vendue": (
                        stats["quantite_vendue"]
                    ),
                    "chiffre_affaires": str(
                        stats["chiffre_affaires"]
                    ),
                },

                "stock": stock_stats,

                "evolution": evolution,

                "top_produits": top_produits,

                "pagination": pagination,

                "count": len(dernieres_ventes),

                "dernieres_ventes": (
                    dernieres_ventes
                ),
            },
            status=status.HTTP_200_OK,
        )
