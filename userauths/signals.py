# userauths/signals.py

from __future__ import annotations

import logging

from django.apps import apps as django_apps
from django.conf import settings
from django.db import router, transaction
from django.db.models.signals import post_migrate, post_save
from django.dispatch import receiver
from django_rest_passwordreset.signals import reset_password_token_created

from backend.roles import SYSTEM_ROLES

from .models import Profile
from .utils import can_reset_password_by_email, send_password_reset_email

logger = logging.getLogger(__name__)


# ============================================================
# 1. RÉINITIALISATION DU MOT DE PASSE
# ============================================================

@receiver(
    reset_password_token_created,
    dispatch_uid="userauths_password_reset_token_created",
)
def password_reset_token_created_handler(
    sender,
    instance,
    reset_password_token,
    **kwargs,
):
    """
    Envoie l'email de réinitialisation du mot de passe
    après validation de la transaction.

    Sécurité :
        - récupération du principal par VPS uniquement ;
        - récupération des secondaires par le principal ;
        - récupération habituelle pour les autres utilisateurs ;
        - suppression du token non autorisé ;
        - nouvelle vérification avant l'envoi ;
        - aucune journalisation de la clé du token.

    Une erreur SMTP est journalisée sans interrompre
    la création d'un token autorisé.
    """

    token_model = type(reset_password_token)

    token_pk = reset_password_token.pk

    user_id = reset_password_token.user_id

    database = reset_password_token._state.db or "default"

    # ========================================================
    # PREMIÈRE VÉRIFICATION DE SÉCURITÉ
    # ========================================================

    reset_user = reset_password_token.user

    if not can_reset_password_by_email(reset_user):

        # Supprime le token déjà créé par
        # django-rest-passwordreset.

        token_model.objects.using(database).filter(
            pk=token_pk,
            user_id=user_id,
        ).delete()

        logger.warning(
            "Réinitialisation par email refusée "
            "pour user_id=%s.",
            user_id,
        )

        return

    # ========================================================
    # ENVOI APRÈS VALIDATION DE LA TRANSACTION
    # ========================================================

    def send_email():

        try:

            # Recharge le token et son utilisateur
            # depuis la base de données.

            token = (
                token_model.objects
                .using(database)
                .select_related("user")
                .filter(
                    pk=token_pk,
                    user_id=user_id,
                )
                .first()
            )

            # Le token peut avoir été supprimé
            # entre sa création et l'envoi.

            if token is None:
                return

            # ================================================
            # DEUXIÈME VÉRIFICATION DE SÉCURITÉ
            # ================================================

            # Le rôle ou l'état du compte peut avoir
            # changé depuis la création du token.

            if not can_reset_password_by_email(token.user):

                token_model.objects.using(database).filter(
                    pk=token_pk,
                    user_id=user_id,
                ).delete()

                logger.warning(
                    "Envoi du lien de réinitialisation "
                    "annulé pour user_id=%s.",
                    user_id,
                )

                return

            # ================================================
            # ENVOI DE L'EMAIL
            # ================================================

            send_password_reset_email(
                sender=sender,
                instance=instance,
                reset_password_token=token,
                **kwargs,
            )

        except Exception as exc:

            # Ne journalise pas le token,
            # le lien de récupération ou le contenu SMTP.

            logger.error(
                "Erreur lors de l'envoi de l'email "
                "de réinitialisation pour user_id=%s. "
                "Type d'erreur=%s.",
                user_id,
                type(exc).__name__,
            )

    transaction.on_commit(
        send_email,
        using=database,
    )


# ============================================================
# 2. CRÉATION AUTOMATIQUE DU PROFIL PERSONNEL
# ============================================================

@receiver(
    post_save,
    sender=settings.AUTH_USER_MODEL,
    dispatch_uid="userauths_create_profile",
)
def create_profile_for_new_user(
    sender,
    instance,
    created,
    raw=False,
    using=None,
    **kwargs,
):
    """
    Crée automatiquement un Profile
    lorsqu'un nouvel utilisateur est créé.

    - Ne s'exécute pas lors d'une mise à jour.
    - Ignore les chargements de fixtures.
    - Évite la duplication du profil.
    - Respecte la base de données utilisée.
    """

    if raw or not created:
        return

    database = using or instance._state.db or "default"

    Profile.objects.using(database).get_or_create(
        user=instance,
    )


# ============================================================
# 3. INITIALISATION DES RÔLES SYSTÈME
# ============================================================
# ============================================================
# 3. INITIALISATION DES RÔLES SYSTÈME
# ============================================================

@receiver(
    post_migrate,
    dispatch_uid="userauths_create_system_roles",
)
def create_system_roles(
    sender,
    using,
    apps=None,
    **kwargs,
):
    """
    Initialise les rôles système après les migrations
    de l'application userauths.

    Idempotent :
        un rôle existant n'est pas recréé.

    Compatible avec :
        - les migrations ;
        - la commande flush ;
        - TransactionTestCase ;
        - les bases de données multiples ;
        - les modèles historiques de migration.
    """

    if sender.label != "userauths":
        return

    # Utilise le registre historique pendant les migrations.
    # Utilise le registre courant lorsque apps est absent.

    registry = apps if apps is not None else django_apps

    RoleModel = registry.get_model(
        "userauths",
        "Role",
    )

    # Respecte les règles de routage des bases de données.

    if not router.allow_migrate_model(
        using,
        RoleModel,
    ):
        return

    # Création idempotente des rôles système.

    for role_name in sorted(SYSTEM_ROLES):

        RoleModel.objects.using(using).get_or_create(
            role=role_name,
        )
        
        