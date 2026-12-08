# # userauths/auth_backend.py

# import re

# from django.contrib.auth import get_user_model
# from django.contrib.auth.backends import ModelBackend
# from django.db.models import Q

# User = get_user_model()


# class EmailPhoneUsernameAuthenticationBackend(ModelBackend):
#     """
#     Authentification par :
#         - email
#         - username
#         - téléphone

#     Sécurité :
#         - email et username insensibles à la casse
#         - normalisation du téléphone
#         - refus des identifiants ambigus
#         - vérification du mot de passe
#         - compte actif obligatoire
#         - email vérifié obligatoire
#     """

#     @staticmethod
#     def normalize_phone(value):
#         """
#         Supprime les caractères non numériques.

#         Cette règle doit rester identique à celle
#         utilisée dans le modèle User.
#         """
#         return re.sub(r"\D", "", str(value or ""))

#     def user_can_authenticate(self, user):
#         """
#         Refuse les comptes inactifs
#         et les emails non vérifiés.
#         """
#         return bool(
#             super().user_can_authenticate(user)
#             and user.is_email_verified
#         )

#     def authenticate(
#         self,
#         request,
#         username=None,
#         password=None,
#         **kwargs,
#     ):
#         identifier = username

#         if identifier is None:
#             identifier = kwargs.get(User.USERNAME_FIELD)

#         if identifier is None or password is None:
#             return None

#         identifier = str(identifier).strip()

#         if not identifier:
#             return None

#         phone = self.normalize_phone(identifier)

#         # Recherche email et username.
#         conditions = (
#             Q(email__iexact=identifier)
#             | Q(username__iexact=identifier)
#         )

#         # Téléphone uniquement si l'identifiant
#         # est constitué de chiffres et séparateurs
#         # téléphoniques autorisés.
#         if (
#             phone
#             and re.fullmatch(r"\+?[\d\s().-]+", identifier)
#         ):
#             conditions |= Q(telephone=phone)

#         candidates = list(
#             User.objects.filter(conditions)
#             .distinct()[:2]
#         )

#         # Aucun compte ou identifiant ambigu.
#         if len(candidates) != 1:
#             User().set_password(password)
#             return None

#         user = candidates[0]

#         if (
#             user.check_password(password)
#             and self.user_can_authenticate(user)
#         ):
#             return user

#         return None

#     def get_user(self, user_id):
#         """
#         Recharge uniquement un utilisateur
#         autorisé à s'authentifier.
#         """
#         try:
#             user = User.objects.get(pk=user_id)

#         except (User.DoesNotExist, ValueError, TypeError):
#             return None

#         if self.user_can_authenticate(user):
#             return user

#         return None


# userauths/auth_backend.py

from __future__ import annotations

import re

from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q
from rest_framework.exceptions import PermissionDenied

from administration.services.security_service import get_security_state
from administration.services.session_service import is_administrative_account
from backend.roles import get_verified_administrator_profile

User = get_user_model()


class EmailPhoneUsernameAuthenticationBackend(ModelBackend):
    """
    Authentification par :
        - email
        - username
        - téléphone

    Sécurité :
        - email et username insensibles à la casse
        - normalisation du téléphone
        - refus des identifiants ambigus
        - vérification du mot de passe
        - compte actif obligatoire
        - vérification du profil administrateur
        - protection d'urgence
        - email vérifié obligatoire sauf principal
    """

    # ========================================================
    # 1. NORMALISATION DU TÉLÉPHONE
    # ========================================================

    @staticmethod
    def normalize_phone(value):
        """
        Supprime les caractères non numériques.
        """

        return re.sub(r"\D", "", str(value or ""))

    # ========================================================
    # 2. AUTORISATION DE CONNEXION
    # ========================================================

    def user_can_authenticate(self, user):
        """
        Vérifie si le compte est autorisé à se connecter.
        """

        # Compte actif obligatoire.
        if not super().user_can_authenticate(user):
            return False

        # ====================================================
        # ADMINISTRATEURS
        # ====================================================

        if is_administrative_account(user):

            administrator = (
                get_verified_administrator_profile(user)
            )

            # Profil absent, désactivé ou incohérent.
            if administrator is None:
                return False

            # État de sécurité obligatoirement initialisé.
            try:

                security_state = get_security_state()

            except PermissionDenied:

                return False

            # ================================================
            # ADMINISTRATEUR PRINCIPAL
            # ================================================

            if administrator.is_principal:

                # Autorise la connexion après une récupération
                # depuis le VPS, même si l'email a été remplacé.
                #
                # Les opérations restent soumises aux
                # permissions et au mode de sécurité.

                return True

            # ================================================
            # ADMINISTRATEURS SECONDAIRES
            # ================================================

            if security_state.emergency_mode:
                return False

            return bool(user.is_email_verified)

        # ====================================================
        # AUTRES UTILISATEURS
        # ====================================================

        # Fonctionnement existant conservé :
        # - manager
        # - vendor
        # - cashier
        # - buyer
        # - utilisateur simple

        return bool(user.is_email_verified)

    # ========================================================
    # 3. AUTHENTIFICATION
    # ========================================================

    def authenticate(
        self,
        request,
        username=None,
        password=None,
        **kwargs,
    ):

        identifier = username

        if identifier is None:
            identifier = kwargs.get(User.USERNAME_FIELD)

        if identifier is None or password is None:
            return None

        identifier = str(identifier).strip()

        if not identifier:
            return None

        phone = self.normalize_phone(identifier)

        # ====================================================
        # RECHERCHE EMAIL ET USERNAME
        # ====================================================

        conditions = (
            Q(email__iexact=identifier)
            | Q(username__iexact=identifier)
        )

        # ====================================================
        # RECHERCHE PAR TÉLÉPHONE
        # ====================================================

        if (
            phone
            and re.fullmatch(r"\+?[\d\s().-]+", identifier)
        ):

            conditions |= Q(telephone=phone)

        # ====================================================
        # RECHERCHE DES UTILISATEURS
        # ====================================================

        candidates = list(
            User.objects
            .filter(conditions)
            .distinct()
            .order_by("pk")[:2]
        )

        # ====================================================
        # COMPTE ABSENT OU IDENTIFIANT AMBIGU
        # ====================================================

        if len(candidates) != 1:

            User().set_password(password)

            return None

        user = candidates[0]

        # ====================================================
        # VÉRIFICATION DU MOT DE PASSE
        # ====================================================

        if not user.check_password(password):
            return None

        # ====================================================
        # VÉRIFICATION DU DROIT DE CONNEXION
        # ====================================================

        if not self.user_can_authenticate(user):
            return None

        return user

    # ========================================================
    # 4. RECHARGEMENT DE L'UTILISATEUR
    # ========================================================

    def get_user(self, user_id):
        """
        Recharge uniquement un utilisateur
        autorisé à s'authentifier.
        """

        try:

            user = User.objects.get(pk=user_id)

        except (
            User.DoesNotExist,
            ValueError,
            TypeError,
        ):

            return None

        if self.user_can_authenticate(user):
            return user

        return None
    
    