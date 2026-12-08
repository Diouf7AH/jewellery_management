# backend/authentication.py

from __future__ import annotations

from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed

from administration.services.emergency_access_service import \
    ensure_emergency_access_allowed
from administration.services.session_service import \
    validate_token_admin_security
from backend.roles import ALL_AUTH_SCOPES, get_auth_scope

# ============================================================
# AUTHENTIFICATION JWT SÉCURISÉE RIO-GOLD
# ============================================================

class SecureJWTAuthentication(JWTAuthentication):
    """
    Authentification JWT globale de Rio-Gold.

    Responsabilités :

    - Authentification standard Simple JWT.
    - Validation du contexte Staff/Public.
    - Vérification de la cohérence du compte utilisateur.
    - Validation des sessions administratives.
    - Révocation des anciennes sessions administratives.
    - Contrôle des accès en mode d'urgence.
    """

    # ========================================================
    # 1. VALIDATION DU CONTEXTE STAFF / PUBLIC
    # ========================================================

    def validate_auth_scope(self, user, validated_token):
        """
        Vérifie que le contexte du JWT correspond
        au contexte réel du compte utilisateur.
        """

        token_scope = validated_token.get("auth_scope")

        # Vérification du contexte présent dans le JWT.
        if (
            not isinstance(token_scope, str)
            or token_scope not in ALL_AUTH_SCOPES
        ):
            raise AuthenticationFailed(
                "Le contexte d'authentification du token est invalide.",
                code="invalid_auth_scope",
            )

        # Détermination du contexte réel de l'utilisateur.
        current_scope = get_auth_scope(user)

        # Refus des comptes non autorisés.
        if current_scope is None:
            raise AuthenticationFailed(
                "Ce compte utilisateur n'est pas autorisé à se connecter.",
                code="account_not_authorized",
            )

        # Vérification de la correspondance des contextes.
        if token_scope != current_scope:
            raise AuthenticationFailed(
                "Le contexte du token ne correspond pas "
                "au compte utilisateur.",
                code="auth_scope_mismatch",
            )

        return token_scope

    # ========================================================
    # 2. VALIDATION DE L'UTILISATEUR ET DE SA SESSION
    # ========================================================

    def get_user(self, validated_token):

        user = super().get_user(
            validated_token
        )

        # Nouveau contrôle du contexte Staff/Public.
        self.validate_auth_scope(
            user=user,
            validated_token=validated_token,
        )

        # Validation administrative existante.
        validate_token_admin_security(
            user=user,
            token=validated_token,
        )

        return user

    # ========================================================
    # 3. CONTRÔLE DE LA REQUÊTE
    # ========================================================

    def authenticate(self, request):

        authentication_result = super().authenticate(
            request
        )

        # Aucun token JWT fourni.
        if authentication_result is None:
            return None

        user, validated_token = authentication_result

        # Vérification centralisée du mode d'urgence.
        ensure_emergency_access_allowed(
            request=request,
            user=user,
        )

        return user, validated_token
    
    

