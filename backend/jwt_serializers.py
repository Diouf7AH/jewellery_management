# backend/jwt_serializers.py

from __future__ import annotations

from django.contrib.auth import get_user_model
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings

from administration.services.session_service import \
    validate_token_admin_security
from backend.roles import (ALL_AUTH_SCOPES, AUTH_SCOPE_PUBLIC,
                           AUTH_SCOPE_STAFF, get_auth_scope)

User = get_user_model()


# ============================================================
# 1. RENOUVELLEMENT JWT SÉCURISÉ RIO-GOLD
# ============================================================

class SecureTokenRefreshSerializer(TokenRefreshSerializer):
    """
    Classe commune de renouvellement sécurisé des JWT.

    Responsabilités :

    - Validation standard du RefreshToken.
    - Identification de l'utilisateur.
    - Vérification du compte utilisateur.
    - Validation du contexte Staff/Public.
    - Vérification de la session administrative.
    - Rotation et blacklist selon la configuration Simple JWT.

    Le contexte attendu doit être défini par une sous-classe.
    """

    expected_auth_scope = None

    # ========================================================
    # VALIDATION DU CONTEXTE STAFF / PUBLIC
    # ========================================================

    def validate_auth_scope(self, user, refresh):
        """
        Vérifie la correspondance entre :

        - Le contexte attendu par le serializer.
        - Le contexte enregistré dans le RefreshToken.
        - Le contexte réel du compte utilisateur.
        """

        expected_scope = self.expected_auth_scope

        # Vérification du contexte configuré côté serveur.
        if expected_scope not in ALL_AUTH_SCOPES:

            raise InvalidToken(
                "Le contexte de renouvellement "
                "du token est invalide."
            )

        # Récupération du contexte du RefreshToken.
        token_scope = refresh.get("auth_scope")

        # Vérification du type et de la valeur du contexte.
        if (
            not isinstance(token_scope, str)
            or token_scope not in ALL_AUTH_SCOPES
        ):

            raise InvalidToken(
                "Le contexte d'authentification "
                "du refresh token est invalide."
            )

        # Vérification du contexte attendu par le serializer.
        if token_scope != expected_scope:

            raise InvalidToken(
                "Ce refresh token ne correspond pas "
                "à cet espace d'authentification."
            )

        # Détermination du contexte réel de l'utilisateur.
        current_scope = get_auth_scope(user)

        # Refus des comptes non autorisés.
        if current_scope is None:

            raise AuthenticationFailed(
                "Ce compte utilisateur n'est pas "
                "autorisé à se connecter.",
                code="account_not_authorized",
            )

        # Vérification de la cohérence du compte.
        if current_scope != token_scope:

            raise AuthenticationFailed(
                "Le contexte du token ne correspond pas "
                "au compte utilisateur.",
                code="auth_scope_mismatch",
            )

        return token_scope

    # ========================================================
    # VALIDATION ET RENOUVELLEMENT DU REFRESH TOKEN
    # ========================================================

    def validate(self, attrs):

        # ====================================================
        # 1. VALIDATION DU REFRESH TOKEN
        # ====================================================

        refresh = self.token_class(
            attrs["refresh"],
        )

        # ====================================================
        # 2. IDENTIFICATION DE L'UTILISATEUR
        # ====================================================

        user_id = refresh.get(
            api_settings.USER_ID_CLAIM,
        )

        if user_id is None:

            raise InvalidToken(
                "Le token ne contient pas "
                "d'identifiant utilisateur valide."
            )

        # ====================================================
        # 3. RÉCUPÉRATION DE L'UTILISATEUR
        # ====================================================

        try:

            user = User.objects.get(
                **{
                    api_settings.USER_ID_FIELD: user_id,
                }
            )

        except (
            User.DoesNotExist,
            ValueError,
            TypeError,
            OverflowError,
        ):

            raise AuthenticationFailed(
                "Compte utilisateur introuvable.",
                code="user_not_found",
            )

        # ====================================================
        # 4. VÉRIFICATION DU COMPTE UTILISATEUR
        # ====================================================

        if not user.is_active:

            raise AuthenticationFailed(
                "Ce compte utilisateur est désactivé.",
                code="inactive_user",
            )

        # ====================================================
        # 5. VALIDATION DU CONTEXTE STAFF / PUBLIC
        # ====================================================

        self.validate_auth_scope(
            user=user,
            refresh=refresh,
        )

        # ====================================================
        # 6. CONTRÔLE DE LA SESSION ADMINISTRATIVE
        # ====================================================

        validate_token_admin_security(
            user=user,
            token=refresh,
        )

        # ====================================================
        # 7. RENOUVELLEMENT STANDARD SIMPLE JWT
        # ====================================================

        data = super().validate(attrs)

        # ====================================================
        # 8. RETOUR DES NOUVEAUX TOKENS
        # ====================================================

        return data


# ============================================================
# 2. RENOUVELLEMENT JWT — ESPACE STAFF
# ============================================================

class StaffTokenRefreshSerializer(
    SecureTokenRefreshSerializer
):
    """
    Renouvellement des JWT de l'espace professionnel.

    Utilisateurs concernés :

    - Administrateur principal.
    - Administrateur secondaire.
    - Manager.
    - Vendeur.
    - Caissier.
    - Acheteur.
    """

    expected_auth_scope = AUTH_SCOPE_STAFF


# ============================================================
# 3. RENOUVELLEMENT JWT — ESPACE PUBLIC
# ============================================================

class PublicTokenRefreshSerializer(
    SecureTokenRefreshSerializer
):
    """
    Renouvellement des JWT de l'espace client Public.

    Réservé aux utilisateurs simples autorisés.
    """

    expected_auth_scope = AUTH_SCOPE_PUBLIC