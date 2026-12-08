# userauths/password_reset_views.py

from __future__ import annotations

import logging

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from django_rest_passwordreset.models import (
    ResetPasswordToken, get_password_reset_token_expiry_time)
from django_rest_passwordreset.serializers import (EmailSerializer,
                                                   PasswordTokenSerializer,
                                                   ResetTokenSerializer)
from django_rest_passwordreset.signals import (post_password_reset,
                                               pre_password_reset,
                                               reset_password_token_created)
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from userauths.utils import can_reset_password_by_email

User = get_user_model()

logger = logging.getLogger(__name__)


# ============================================================
# CONSTANTES
# ============================================================

PASSWORD_RESET_REQUEST_MESSAGE = (
    "Si un compte éligible correspond à cette adresse "
    "email, un lien de réinitialisation sera envoyé."
)

INVALID_RESET_TOKEN_MESSAGE = (
    "Ce lien de réinitialisation est invalide "
    "ou a expiré."
)


# ============================================================
# 1. LIMITATION DES REQUÊTES
# ============================================================

class PasswordResetRequestThrottle(SimpleRateThrottle):
    """
    Limitation des demandes de réinitialisation
    par adresse IP.
    """

    scope = "password_reset_request"

    rate = "5/hour"

    def get_cache_key(self, request, view):

        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class PasswordResetTokenThrottle(SimpleRateThrottle):
    """
    Limitation des tentatives de validation
    et de confirmation des tokens.
    """

    scope = "password_reset_token"

    rate = "20/hour"

    def get_cache_key(self, request, view):

        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


# ============================================================
# 2. FONCTIONS INTERNES
# ============================================================

def _token_is_expired(token):
    """
    Vérifie la durée de validité du token
    selon la configuration de django_rest_passwordreset.
    """

    from datetime import timedelta

    expiry_hours = (
        get_password_reset_token_expiry_time()
    )

    expires_at = (
        token.created_at
        + timedelta(hours=expiry_hours)
    )

    return timezone.now() >= expires_at


def _raise_invalid_token():
    """
    Retourne une erreur générique.

    Ne révèle pas le rôle de l'utilisateur,
    ni la raison exacte du refus.
    """

    raise ValidationError(
        {
            "token": [
                INVALID_RESET_TOKEN_MESSAGE,
            ],
        }
    )


def _get_eligible_reset_token(
    *,
    token_key,
    for_update=False,
):
    """
    Recherche un token valide associé à un compte
    autorisé à réinitialiser son mot de passe.

    Si for_update=True, cette fonction doit être
    appelée dans une transaction atomique.

    Ordre de verrouillage :
        1. User
        2. ResetPasswordToken
    """

    token = ResetPasswordToken.objects.filter(
        key=token_key,
    ).first()

    if token is None:

        _raise_invalid_token()

    # Récupération de l'utilisateur
    users = User.objects.all()

    if for_update:

        users = users.select_for_update()

    user = users.filter(
        pk=token.user_id,
    ).first()

    if user is None:

        _raise_invalid_token()

    # Nouvelle lecture du token après
    # verrouillage éventuel de l'utilisateur.
    tokens = ResetPasswordToken.objects.all()

    if for_update:

        tokens = tokens.select_for_update()

    token = tokens.filter(
        pk=token.pk,
        key=token_key,
        user_id=user.pk,
    ).first()

    if token is None:

        _raise_invalid_token()

    # Interdiction de récupération des
    # comptes administratifs par email.
    if not can_reset_password_by_email(user):

        _raise_invalid_token()

    # Vérification du mot de passe utilisable
    if not user.has_usable_password():

        _raise_invalid_token()

    # Vérification de l'expiration
    if _token_is_expired(token):

        _raise_invalid_token()

    return token, user


# ============================================================
# 3. VUE DE BASE
# ============================================================

class SecurePasswordResetAPIView(APIView):
    """
    Vue publique de réinitialisation du mot de passe.

    Aucun JWT n'est nécessaire.
    """

    authentication_classes = []

    permission_classes = [
        AllowAny,
    ]

    parser_classes = [
        JSONParser,
    ]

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

        response["Cache-Control"] = (
            "no-store, private"
        )

        return response


# ============================================================
# 4. DEMANDE DE RÉINITIALISATION
# ============================================================

class SecureResetPasswordRequestToken(
    SecurePasswordResetAPIView,
):
    """
    Génère un token de réinitialisation uniquement
    pour les comptes non administratifs éligibles.

    La réponse reste identique lorsque :

    - Le compte n'existe pas.
    - Le compte est désactivé.
    - Le compte est administratif.
    - Le compte est éligible.
    """

    throttle_classes = [
        PasswordResetRequestThrottle,
    ]

    serializer_class = EmailSerializer

    @transaction.atomic
    def post(self, request, *args, **kwargs):

        serializer = self.serializer_class(
            data=request.data,
        )

        serializer.is_valid(
            raise_exception=True,
        )

        email = (
            serializer.validated_data["email"]
            .strip()
            .lower()
        )

        # Recherche du compte et verrouillage.
        # Refus des identités ambiguës.
        users = list(
            User.objects.select_for_update()
            .filter(email__iexact=email)
            .order_by("pk")[:2]
        )

        if len(users) != 1:

            return self._success_response()

        user = users[0]

        # ====================================================
        # PROTECTION DES ADMINISTRATEURS
        # ====================================================

        if not can_reset_password_by_email(user):

            return self._success_response()

        if not user.has_usable_password():

            return self._success_response()

        # ====================================================
        # INVALIDATION DES ANCIENS TOKENS
        # ====================================================

        ResetPasswordToken.objects.filter(
            user_id=user.pk,
        ).delete()

        # ====================================================
        # CRÉATION DU NOUVEAU TOKEN
        # ====================================================

        token = ResetPasswordToken.objects.create(

            user=user,

            ip_address=request.META.get(
                "REMOTE_ADDR",
            ),

            user_agent=request.META.get(
                "HTTP_USER_AGENT",
                "",
            )[:256],
        )

        # ====================================================
        # ENVOI DU SIGNAL
        # ====================================================

        reset_password_token_created.send(

            sender=self.__class__,

            instance=self,

            reset_password_token=token,
        )

        # Le receiver dans signals.py doit programmer
        # l'envoi de l'email avec transaction.on_commit().

        return self._success_response()

    @staticmethod
    def _success_response():

        return Response(

            {
                "status": "OK",
                "message": (
                    PASSWORD_RESET_REQUEST_MESSAGE
                ),
            },

            status=status.HTTP_200_OK,
        )


# ============================================================
# 5. VALIDATION DU TOKEN
# ============================================================

class SecureResetPasswordValidateToken(
    SecurePasswordResetAPIView,
):
    """
    Vérifie la validité du lien avant d'afficher
    le formulaire du nouveau mot de passe.
    """

    throttle_classes = [
        PasswordResetTokenThrottle,
    ]

    serializer_class = ResetTokenSerializer

    def post(self, request, *args, **kwargs):

        serializer = self.serializer_class(
            data=request.data,
        )

        serializer.is_valid(
            raise_exception=True,
        )

        token_key = (
            serializer.validated_data["token"]
        )

        # Vérification du token et du compte.
        _get_eligible_reset_token(
            token_key=token_key,
        )

        return Response(

            {
                "status": "OK",
            },

            status=status.HTTP_200_OK,
        )


# ============================================================
# 6. CONFIRMATION DU NOUVEAU MOT DE PASSE
# ============================================================

class SecureResetPasswordConfirm(
    SecurePasswordResetAPIView,
):
    """
    Modifie le mot de passe d'un compte
    non administratif éligible.

    Un ancien token administratif ne peut pas
    être utilisé, même s'il a été créé avant
    l'installation du système de sécurité.
    """

    throttle_classes = [
        PasswordResetTokenThrottle,
    ]

    serializer_class = PasswordTokenSerializer

    @transaction.atomic
    def post(self, request, *args, **kwargs):

        serializer = self.serializer_class(
            data=request.data,
        )

        serializer.is_valid(
            raise_exception=True,
        )

        token_key = (
            serializer.validated_data["token"]
        )

        new_password = (
            serializer.validated_data["password"]
        )

        # ====================================================
        # VALIDATION ET VERROUILLAGE
        # ====================================================

        token, user = _get_eligible_reset_token(

            token_key=token_key,

            for_update=True,
        )

        # ====================================================
        # VALIDATION DU NOUVEAU MOT DE PASSE
        # ====================================================

        try:

            validate_password(
                new_password,
                user=user,
            )

        except DjangoValidationError as exc:

            raise ValidationError(
                {
                    "password": exc.messages,
                }
            )

        # Le nouveau mot de passe doit être différent.
        if user.check_password(new_password):

            raise ValidationError(
                {
                    "password": [
                        "Le nouveau mot de passe doit "
                        "être différent de l'ancien.",
                    ],
                }
            )

        # ====================================================
        # SIGNAL AVANT RÉINITIALISATION
        # ====================================================

        pre_password_reset.send(

            sender=self.__class__,

            user=user,
        )

        # ====================================================
        # MODIFICATION DU MOT DE PASSE
        # ====================================================

        user.set_password(
            new_password,
        )

        user.save(
            update_fields=["password"],
        )

        # ====================================================
        # INVALIDATION DE TOUS LES TOKENS DE RÉCUPÉRATION
        # ====================================================

        ResetPasswordToken.objects.filter(
            user_id=user.pk,
        ).delete()

        # ====================================================
        # SIGNAL APRÈS RÉINITIALISATION
        # ====================================================

        transaction.on_commit(
            lambda: post_password_reset.send(
                sender=self.__class__,
                user=user,
            )
        )

        # Ne jamais journaliser le mot de passe
        # ni la valeur du token.
        logger.info(
            "Password reset completed. user_id=%s",
            user.pk,
        )

        return Response(

            {
                "status": "OK",

                "message": (
                    "Votre mot de passe a été "
                    "réinitialisé avec succès."
                ),
            },

            status=status.HTTP_200_OK,
        )

