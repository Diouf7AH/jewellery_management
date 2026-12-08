# administration/views.py

from __future__ import annotations

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from administration.models import AdminAuditLog, Administrator
from administration.permissions import (IsAdministrator, IsNormalSecurityMode,
                                        IsPrincipalAdministrator)
from administration.serializers import (AdminAuditLogSerializer,
                                        AdministratorCreateSerializer,
                                        AdministratorDeactivateSerializer,
                                        AdministratorPasswordSerializer,
                                        AdministratorReactivateSerializer,
                                        AdministratorSerializer,
                                        AdministratorUpdateSerializer,
                                        AdminSecurityStateSerializer)
from administration.services.admin_service import (
    ensure_principal_administrator, list_administrators)
from administration.services.security_service import (
    ensure_normal_security_mode, get_security_state)
from administration.services.session_service import validate_admin_session
from backend.authentication import SecureJWTAuthentication

# ============================================================
# 1. PAGINATION
# ============================================================

class AdministrationPagination(PageNumberPagination):

    page_size = 20

    page_size_query_param = None


# ============================================================
# 2. FILTRES DE RECHERCHE DES ADMINISTRATEURS
# ============================================================

class AdministratorFilterSerializer(
    serializers.Serializer
):

    search = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=150,
    )

    type_administrateur = serializers.ChoiceField(
        choices=[
            "principal",
            "secondaire",
        ],
        required=False,
    )

    statut = serializers.ChoiceField(
        choices=[
            "actif",
            "desactive",
            "compte_bloque",
        ],
        required=False,
    )


# ============================================================
# 3. FILTRES DU JOURNAL DE SÉCURITÉ
# ============================================================

class AdminAuditLogFilterSerializer(
    serializers.Serializer
):

    action = serializers.ChoiceField(
        choices=AdminAuditLog.Action.choices,
        required=False,
    )

    source = serializers.ChoiceField(
        choices=AdminAuditLog.Source.choices,
        required=False,
    )

    severity = serializers.ChoiceField(
        choices=AdminAuditLog.Severity.choices,
        required=False,
    )

    administrator_id = serializers.IntegerField(
        required=False,
        min_value=1,
    )

    date_debut = serializers.DateField(
        required=False,
    )

    date_fin = serializers.DateField(
        required=False,
    )

    def validate(self, attrs):

        date_debut = attrs.get("date_debut")

        date_fin = attrs.get("date_fin")

        if (
            date_debut
            and date_fin
            and date_debut > date_fin
        ):

            raise serializers.ValidationError({
                "date_fin": (
                    "La date de fin doit être supérieure "
                    "ou égale à la date de début."
                )
            })

        return attrs


# ============================================================
# 4. PARAMÈTRES SWAGGER
# ============================================================

PAGE_PARAMETER = openapi.Parameter(
    name="page",
    in_=openapi.IN_QUERY,
    description="Numéro de la page.",
    type=openapi.TYPE_INTEGER,
)


ADMINISTRATOR_FILTER_PARAMETERS = [

    openapi.Parameter(
        name="search",
        in_=openapi.IN_QUERY,
        description=(
            "Recherche par email, username, "
            "téléphone, prénom ou nom."
        ),
        type=openapi.TYPE_STRING,
    ),

    openapi.Parameter(
        name="type_administrateur",
        in_=openapi.IN_QUERY,
        type=openapi.TYPE_STRING,
        enum=[
            "principal",
            "secondaire",
        ],
    ),

    openapi.Parameter(
        name="statut",
        in_=openapi.IN_QUERY,
        type=openapi.TYPE_STRING,
        enum=[
            "actif",
            "desactive",
            "compte_bloque",
        ],
    ),

    PAGE_PARAMETER,
]


AUDIT_LOG_FILTER_PARAMETERS = [

    openapi.Parameter(
        name="action",
        in_=openapi.IN_QUERY,
        type=openapi.TYPE_STRING,
        enum=list(AdminAuditLog.Action.values),
    ),

    openapi.Parameter(
        name="source",
        in_=openapi.IN_QUERY,
        type=openapi.TYPE_STRING,
        enum=list(AdminAuditLog.Source.values),
    ),

    openapi.Parameter(
        name="severity",
        in_=openapi.IN_QUERY,
        type=openapi.TYPE_STRING,
        enum=list(AdminAuditLog.Severity.values),
    ),

    openapi.Parameter(
        name="administrator_id",
        in_=openapi.IN_QUERY,
        description="Identifiant du profil concerné.",
        type=openapi.TYPE_INTEGER,
    ),

    openapi.Parameter(
        name="date_debut",
        in_=openapi.IN_QUERY,
        type=openapi.TYPE_STRING,
        format="date",
    ),

    openapi.Parameter(
        name="date_fin",
        in_=openapi.IN_QUERY,
        type=openapi.TYPE_STRING,
        format="date",
    ),

    PAGE_PARAMETER,
]


# ============================================================
# 5. HELPERS INTERNES
# ============================================================

def _get_administrator(pk: int) -> Administrator:
    """
    Récupère un administrateur à partir
    de l'identifiant de son profil.
    """

    return get_object_or_404(
        Administrator.objects.select_related(
            "user",
            "desactive_par",
        ),
        pk=pk,
    )


def _get_secondary_administrator(
    pk: int,
) -> Administrator:
    """
    Empêche les modifications ordinaires
    de l'administrateur principal.
    """

    administrator = _get_administrator(pk)

    if administrator.is_principal:

        raise PermissionDenied(
            "Cette opération est interdite "
            "sur l'administrateur principal."
        )

    return administrator


def _ensure_secure_admin_operation(request):
    """
    Vérifie à nouveau la sécurité après acquisition
    du verrou global.

    Cette fonction doit être appelée dans
    une transaction atomique.
    """

    # ========================================================
    # VÉRIFICATION DU MODE DE SÉCURITÉ
    # ========================================================

    ensure_normal_security_mode(
        for_update=True,
    )

    # ========================================================
    # VÉRIFICATION DU PRINCIPAL ET DE SA SESSION JWT
    # ========================================================

    ensure_principal_administrator(
        actor=request.user,
        for_update=True,
        request=request,
    )


def _administrator_response(
    *,
    administrator,
    message,
    status_code=status.HTTP_200_OK,
):
    """
    Construit une réponse administrative uniforme.
    """

    return Response(
        {
            "message": message,
            "administrateur": AdministratorSerializer(
                administrator,
            ).data,
        },
        status=status_code,
    )


# ============================================================
# 6. CLASSES DE BASE
# ============================================================

class AdministratorAPIView(APIView):
    """
    Classe de base des endpoints administratifs.

    - Authentification exclusivement JWT.
    - Vérification de la version de session.
    - Vérification du profil administrateur.
    - Vérification du mode d'urgence.
    - Protection contre la mise en cache.
    """

    authentication_classes = [
        SecureJWTAuthentication,
    ]

    permission_classes = [
        IsAuthenticated,
        IsAdministrator,
    ]

    parser_classes = [
        JSONParser,
    ]

    # ========================================================
    # AUTHENTIFICATION ADMINISTRATIVE
    # ========================================================

    def perform_authentication(self, request):

        super().perform_authentication(request)

        if request.user.is_authenticated:

            validate_admin_session(
                user=request.user,
                token=request.auth,
            )

    # ========================================================
    # PROTECTION DES RÉPONSES SENSIBLES
    # ========================================================

    def finalize_response(
        self,
        request,
        response,
        *args,
        **kwargs,
    ):

        response = super().finalize_response(
            request,
            response,
            *args,
            **kwargs,
        )

        response["Cache-Control"] = "no-store, private"

        return response


class PrincipalAdministratorAPIView(
    AdministratorAPIView
):
    """
    Vue réservée à l'administrateur principal.

    La consultation reste possible pendant
    la protection d'urgence.
    """

    permission_classes = [
        IsAuthenticated,
        IsPrincipalAdministrator,
    ]


class SecureAdministratorAPIView(
    PrincipalAdministratorAPIView
):
    """
    Vue réservée aux modifications administratives.

    Les opérations sont interdites pendant
    la protection d'urgence.
    """

    permission_classes = [
        IsAuthenticated,
        IsPrincipalAdministrator,
        IsNormalSecurityMode,
    ]


# ============================================================
# 7. LISTE DES ADMINISTRATEURS
# ============================================================

class AdministratorListAPIView(
    PrincipalAdministratorAPIView
):

    @swagger_auto_schema(
        tags=["Administration"],
        operation_summary=(
            "Liste des administrateurs"
        ),
        manual_parameters=(
            ADMINISTRATOR_FILTER_PARAMETERS
        ),
        responses={
            200: "Liste paginée des administrateurs.",
            400: "Filtres invalides.",
            401: "Authentification obligatoire.",
            403: "Accès interdit.",
        },
    )
    def get(self, request):

        # ====================================================
        # VALIDATION DES FILTRES
        # ====================================================

        filter_serializer = AdministratorFilterSerializer(
            data=request.query_params,
        )

        filter_serializer.is_valid(
            raise_exception=True,
        )

        filters = filter_serializer.validated_data

        # ====================================================
        # RÉCUPÉRATION DES ADMINISTRATEURS
        # ====================================================

        queryset = list_administrators(
            actor=request.user,
            request=request,
        )

        # ====================================================
        # RECHERCHE
        # ====================================================

        search = filters.get("search")

        if search:

            queryset = queryset.filter(
                Q(user__email__icontains=search)
                | Q(user__username__icontains=search)
                | Q(user__telephone__icontains=search)
                | Q(user__first_name__icontains=search)
                | Q(user__last_name__icontains=search)
            )

        # ====================================================
        # TYPE D'ADMINISTRATEUR
        # ====================================================

        type_administrateur = filters.get(
            "type_administrateur"
        )

        if type_administrateur == "principal":

            queryset = queryset.filter(
                is_principal=True,
            )

        elif type_administrateur == "secondaire":

            queryset = queryset.filter(
                is_principal=False,
            )

        # ====================================================
        # STATUT
        # ====================================================

        statut = filters.get("statut")

        if statut == "actif":

            queryset = queryset.filter(
                verifie=True,
                user__is_active=True,
            )

        elif statut == "desactive":

            queryset = queryset.filter(
                verifie=False,
                user__is_active=True,
            )

        elif statut == "compte_bloque":

            queryset = queryset.filter(
                user__is_active=False,
            )

        # ====================================================
        # TRI ET PAGINATION
        # ====================================================

        queryset = queryset.order_by(
            "-is_principal",
            "-created_at",
            "-pk",
        )

        paginator = AdministrationPagination()

        page = paginator.paginate_queryset(
            queryset,
            request,
            view=self,
        )

        serializer = AdministratorSerializer(
            page,
            many=True,
        )

        return paginator.get_paginated_response(
            serializer.data,
        )


# ============================================================
# 8. DÉTAIL D'UN ADMINISTRATEUR
# ============================================================

class AdministratorDetailAPIView(
    PrincipalAdministratorAPIView
):

    @swagger_auto_schema(
        tags=["Administration"],
        operation_summary=(
            "Détail d'un administrateur"
        ),
        responses={
            200: AdministratorSerializer,
            401: "Authentification obligatoire.",
            403: "Accès interdit.",
            404: "Administrateur introuvable.",
        },
    )
    def get(self, request, pk):

        administrator = _get_administrator(pk)

        serializer = AdministratorSerializer(
            administrator,
        )

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )


# ============================================================
# 9. CRÉATION D'UN ADMINISTRATEUR SECONDAIRE
# ============================================================

class AdministratorCreateAPIView(
    SecureAdministratorAPIView
):

    @swagger_auto_schema(
        tags=["Administration"],
        operation_summary=(
            "Créer un administrateur secondaire"
        ),
        request_body=AdministratorCreateSerializer,
        responses={
            201: "Administrateur créé avec succès.",
            400: "Données invalides.",
            401: "Authentification obligatoire.",
            403: "Opération interdite.",
        },
    )
    @transaction.atomic
    def post(self, request):

        # ====================================================
        # VÉRIFICATION TRANSACTIONNELLE
        # ====================================================

        _ensure_secure_admin_operation(request)

        # ====================================================
        # VALIDATION DES DONNÉES
        # ====================================================

        serializer = AdministratorCreateSerializer(
            data=request.data,
            context={
                "request": request,
            },
        )

        serializer.is_valid(
            raise_exception=True,
        )

        # ====================================================
        # CRÉATION
        # ====================================================

        administrator = serializer.save()

        return _administrator_response(
            administrator=administrator,
            message=(
                "Administrateur créé avec succès."
            ),
            status_code=status.HTTP_201_CREATED,
        )


# ============================================================
# 10. MODIFICATION D'UN ADMINISTRATEUR SECONDAIRE
# ============================================================

class AdministratorUpdateAPIView(
    SecureAdministratorAPIView
):

    @swagger_auto_schema(
        tags=["Administration"],
        operation_summary=(
            "Modifier un administrateur secondaire"
        ),
        request_body=AdministratorUpdateSerializer,
        responses={
            200: "Administrateur modifié avec succès.",
            400: "Données invalides.",
            401: "Authentification obligatoire.",
            403: "Opération interdite.",
            404: "Administrateur introuvable.",
        },
    )
    @transaction.atomic
    def patch(self, request, pk):

        # ====================================================
        # VÉRIFICATION TRANSACTIONNELLE
        # ====================================================

        _ensure_secure_admin_operation(request)

        # ====================================================
        # RÉCUPÉRATION DU SECONDAIRE
        # ====================================================

        administrator = _get_secondary_administrator(
            pk,
        )

        # ====================================================
        # VALIDATION DES DONNÉES
        # ====================================================

        serializer = AdministratorUpdateSerializer(
            instance=administrator,
            data=request.data,
            partial=True,
            context={
                "request": request,
            },
        )

        serializer.is_valid(
            raise_exception=True,
        )

        # ====================================================
        # MODIFICATION
        # ====================================================

        administrator = serializer.save()

        return _administrator_response(
            administrator=administrator,
            message=(
                "Administrateur modifié avec succès."
            ),
        )


# ============================================================
# 11. DÉSACTIVATION D'UN ADMINISTRATEUR
# ============================================================

class AdministratorDeactivateAPIView(
    SecureAdministratorAPIView
):

    @swagger_auto_schema(
        tags=["Administration"],
        operation_summary=(
            "Désactiver un administrateur secondaire"
        ),
        request_body=AdministratorDeactivateSerializer,
        responses={
            200: "Administrateur désactivé.",
            400: "Motif invalide.",
            401: "Authentification obligatoire.",
            403: "Opération interdite.",
            404: "Administrateur introuvable.",
        },
    )
    @transaction.atomic
    def post(self, request, pk):

        # ====================================================
        # VÉRIFICATION TRANSACTIONNELLE
        # ====================================================

        _ensure_secure_admin_operation(request)

        # ====================================================
        # RÉCUPÉRATION DU SECONDAIRE
        # ====================================================

        administrator = _get_secondary_administrator(
            pk,
        )

        # ====================================================
        # VALIDATION DU MOTIF
        # ====================================================

        serializer = AdministratorDeactivateSerializer(
            instance=administrator,
            data=request.data,
            context={
                "request": request,
            },
        )

        serializer.is_valid(
            raise_exception=True,
        )

        # ====================================================
        # DÉSACTIVATION ET RÉVOCATION DES SESSIONS
        # ====================================================

        administrator = serializer.save()

        return _administrator_response(
            administrator=administrator,
            message=(
                "Administrateur désactivé. "
                "Ses anciennes sessions sont invalides."
            ),
        )


# ============================================================
# 12. RÉACTIVATION D'UN ADMINISTRATEUR
# ============================================================

class AdministratorReactivateAPIView(
    SecureAdministratorAPIView
):

    @swagger_auto_schema(
        tags=["Administration"],
        operation_summary=(
            "Réactiver un administrateur secondaire"
        ),
        request_body=AdministratorReactivateSerializer,
        responses={
            200: "Administrateur réactivé.",
            400: "Compte utilisateur inaccessible.",
            401: "Authentification obligatoire.",
            403: "Opération interdite.",
            404: "Administrateur introuvable.",
        },
    )
    @transaction.atomic
    def post(self, request, pk):

        # ====================================================
        # VÉRIFICATION TRANSACTIONNELLE
        # ====================================================

        _ensure_secure_admin_operation(request)

        # ====================================================
        # RÉCUPÉRATION DU SECONDAIRE
        # ====================================================

        administrator = _get_secondary_administrator(
            pk,
        )

        # ====================================================
        # VALIDATION
        # ====================================================

        serializer = AdministratorReactivateSerializer(
            instance=administrator,
            data=request.data,
            context={
                "request": request,
            },
        )

        serializer.is_valid(
            raise_exception=True,
        )

        # ====================================================
        # RÉACTIVATION
        # ====================================================

        administrator = serializer.save()

        return _administrator_response(
            administrator=administrator,
            message=(
                "Administrateur réactivé. "
                "Une nouvelle connexion est nécessaire."
            ),
        )


# ============================================================
# 13. RÉINITIALISATION DU MOT DE PASSE
# ============================================================

class AdministratorPasswordAPIView(
    SecureAdministratorAPIView
):

    @swagger_auto_schema(
        tags=["Administration"],
        operation_summary=(
            "Réinitialiser le mot de passe "
            "d'un administrateur secondaire"
        ),
        request_body=AdministratorPasswordSerializer,
        responses={
            200: "Mot de passe réinitialisé.",
            400: "Mot de passe invalide.",
            401: "Authentification obligatoire.",
            403: "Opération interdite.",
            404: "Administrateur introuvable.",
        },
    )
    @transaction.atomic
    def post(self, request, pk):

        # ====================================================
        # VÉRIFICATION TRANSACTIONNELLE
        # ====================================================

        _ensure_secure_admin_operation(request)

        # ====================================================
        # RÉCUPÉRATION DU SECONDAIRE
        # ====================================================

        administrator = _get_secondary_administrator(
            pk,
        )

        # ====================================================
        # VALIDATION DU NOUVEAU MOT DE PASSE
        # ====================================================

        serializer = AdministratorPasswordSerializer(
            instance=administrator,
            data=request.data,
            context={
                "request": request,
            },
        )

        serializer.is_valid(
            raise_exception=True,
        )

        # ====================================================
        # RÉINITIALISATION ET RÉVOCATION DES SESSIONS
        # ====================================================

        administrator = serializer.save()

        return _administrator_response(
            administrator=administrator,
            message=(
                "Mot de passe réinitialisé avec succès. "
                "Les anciennes sessions ont été révoquées."
            ),
        )


# ============================================================
# 14. CONSULTATION DE L'ÉTAT DE SÉCURITÉ
# ============================================================

class AdminSecurityStateAPIView(
    AdministratorAPIView
):
    """
    Consultation de l'état global de sécurité.

    Mode normal :
        - Administrateur principal.
        - Administrateurs secondaires actifs.

    Mode d'urgence :
        - Administrateur principal uniquement.
    """

    permission_classes = [
        IsAuthenticated,
        IsAdministrator,
    ]

    @swagger_auto_schema(
        tags=["Administration - Sécurité"],
        operation_summary=(
            "Consulter l'état global de sécurité"
        ),
        responses={
            200: AdminSecurityStateSerializer,
            401: "Authentification obligatoire.",
            403: "Accès interdit.",
        },
    )
    def get(self, request):

        # ====================================================
        # RÉCUPÉRATION DE L'ÉTAT DE SÉCURITÉ
        # ====================================================

        security_state = get_security_state()

        # ====================================================
        # VÉRIFICATION DE LA SESSION ADMINISTRATIVE
        # ====================================================

        administrator = validate_admin_session(
            user=request.user,
            token=request.auth,
        )

        # ====================================================
        # PROTECTION D'URGENCE
        # ====================================================

        if (
            security_state.emergency_mode
            and not administrator.is_principal
        ):

            raise PermissionDenied(
                "L'accès administratif est suspendu "
                "pendant la protection d'urgence.",
                code="emergency_mode_active",
            )

        # ====================================================
        # RÉPONSE
        # ====================================================

        serializer = AdminSecurityStateSerializer(
            security_state,
        )

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )


# ============================================================
# 15. JOURNAL DE SÉCURITÉ
# ============================================================

class AdminAuditLogListAPIView(
    PrincipalAdministratorAPIView
):
    """
    Consultation du journal de sécurité.

    Accessible exclusivement à l'administrateur principal,
    y compris pendant la protection d'urgence.
    """

    @swagger_auto_schema(
        tags=["Administration - Sécurité"],
        operation_summary=(
            "Consulter le journal de sécurité"
        ),
        manual_parameters=(
            AUDIT_LOG_FILTER_PARAMETERS
        ),
        responses={
            200: "Journal de sécurité paginé.",
            400: "Filtres invalides.",
            401: "Authentification obligatoire.",
            403: "Accès interdit.",
        },
    )
    def get(self, request):

        # ====================================================
        # VALIDATION DES FILTRES
        # ====================================================

        filter_serializer = AdminAuditLogFilterSerializer(
            data=request.query_params,
        )

        filter_serializer.is_valid(
            raise_exception=True,
        )

        filters = filter_serializer.validated_data

        # ====================================================
        # RÉCUPÉRATION DU JOURNAL
        # ====================================================

        queryset = (
            AdminAuditLog.objects
            .select_related(
                "actor",
                "target",
                "target__user",
            )
            .order_by(
                "-created_at",
                "-pk",
            )
        )

        # ====================================================
        # FILTRE PAR ACTION
        # ====================================================

        action = filters.get("action")

        if action:

            queryset = queryset.filter(
                action=action,
            )

        # ====================================================
        # FILTRE PAR SOURCE
        # ====================================================

        source = filters.get("source")

        if source:

            queryset = queryset.filter(
                source=source,
            )

        # ====================================================
        # FILTRE PAR NIVEAU DE SÉCURITÉ
        # ====================================================

        severity = filters.get("severity")

        if severity:

            queryset = queryset.filter(
                severity=severity,
            )

        # ====================================================
        # FILTRE PAR ADMINISTRATEUR CONCERNÉ
        # ====================================================

        administrator_id = filters.get(
            "administrator_id"
        )

        if administrator_id:

            queryset = queryset.filter(
                target_id=administrator_id,
            )

        # ====================================================
        # FILTRE PAR PÉRIODE
        # ====================================================

        date_debut = filters.get("date_debut")

        date_fin = filters.get("date_fin")

        if date_debut:

            queryset = queryset.filter(
                created_at__date__gte=date_debut,
            )

        if date_fin:

            queryset = queryset.filter(
                created_at__date__lte=date_fin,
            )

        # ====================================================
        # PAGINATION
        # ====================================================

        paginator = AdministrationPagination()

        page = paginator.paginate_queryset(
            queryset,
            request,
            view=self,
        )

        serializer = AdminAuditLogSerializer(
            page,
            many=True,
        )

        return paginator.get_paginated_response(
            serializer.data,
        )
        
        
        