# administration/management/commands/recover_admin_principal.py

from __future__ import annotations

import logging
import sys
import warnings
from getpass import GetPassWarning, getpass

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException

from administration.services.recovery_service import (
    AdminRecoveryError, RecoveryReason, get_principal_administrator,
    recover_admin_principal)
from administration.services.security_service import (
    activate_emergency_mode, deactivate_emergency_mode, get_security_state)
from backend.roles import (get_declared_role_name,
                           get_verified_administrator_profile)

User = get_user_model()

logger = logging.getLogger(__name__)


# ============================================================
# COMMANDE DE RÉCUPÉRATION
# ============================================================

class Command(BaseCommand):

    help = (
        "Gestion de la récupération sécurisée "
        "de l'administrateur principal de Rio-Gold."
    )

    # ========================================================
    # 1. OPTIONS DE LA COMMANDE
    # ========================================================

    def add_arguments(self, parser):

        group = parser.add_mutually_exclusive_group()

        group.add_argument(
            "--status",
            action="store_true",
            help="Consulter l'état global de sécurité.",
        )

        group.add_argument(
            "--lock",
            action="store_true",
            help="Activer la protection d'urgence.",
        )

        group.add_argument(
            "--unlock",
            action="store_true",
            help="Désactiver la protection d'urgence.",
        )

    # ========================================================
    # 2. POINT D'ENTRÉE
    # ========================================================

    def handle(self, *args, **options):

        self._display_header()

        try:

            if options["status"]:

                self._show_status()

                return

            # Toutes les opérations de modification
            # nécessitent un terminal interactif.

            self._ensure_interactive_terminal()

            if options["lock"]:

                self._lock_system()

                return

            if options["unlock"]:

                self._unlock_system()

                return

            self._recover_account()

        except (KeyboardInterrupt, EOFError):

            raise CommandError(
                "Opération interrompue. "
                "Les mesures de sécurité déjà enregistrées "
                "restent applicables. "
                "Utilisez --status pour vérifier leur état."
            ) from None

        except AdminRecoveryError as exc:

            raise CommandError(str(exc)) from None

        except APIException:

            raise CommandError(
                "L'opération de sécurité a échoué. "
                "Vérifiez l'état du système."
            ) from None

        except CommandError:

            raise

        except Exception as exc:

            # Ne jamais enregistrer les mots de passe,
            # les tokens ou les données saisies.

            logger.error(
                "Erreur technique pendant une commande "
                "de sécurité administrative. Type : %s",
                type(exc).__name__,
            )

            raise CommandError(
                "Une erreur technique est survenue. "
                "Vérifiez les journaux du serveur "
                "et l'état de sécurité."
            ) from None

    # ========================================================
    # 3. EN-TÊTE
    # ========================================================

    def _display_header(self):

        self.stdout.write("")

        self.stdout.write("=" * 60)

        self.stdout.write(
            self.style.SUCCESS(
                "RIO-GOLD - CENTRE DE SÉCURITÉ"
            )
        )

        self.stdout.write(
            "Administration et récupération sécurisée"
        )

        self.stdout.write("=" * 60)

        self.stdout.write("")

    # ========================================================
    # 4. VÉRIFICATION DU TERMINAL
    # ========================================================

    def _ensure_interactive_terminal(self):

        if (
            not sys.stdin.isatty()
            or not sys.stderr.isatty()
        ):

            raise CommandError(
                "Cette opération nécessite "
                "un terminal interactif sécurisé."
            )

    # ========================================================
    # 5. AFFICHAGE DES DATES
    # ========================================================

    def _format_datetime(self, value):

        if value is None:

            return "Non renseignée"

        if timezone.is_aware(value):

            value = timezone.localtime(value)

        return value.strftime(
            "%d/%m/%Y à %H:%M:%S"
        )

    # ========================================================
    # 6. CONSULTATION DE L'ÉTAT DE SÉCURITÉ
    # ========================================================

    def _show_status(self):

        security_state = get_security_state()

        self.stdout.write(
            self.style.MIGRATE_HEADING(
                "ÉTAT GLOBAL DE SÉCURITÉ"
            )
        )

        self.stdout.write("")

        if security_state.emergency_mode:

            self.stdout.write(
                self.style.ERROR(
                    "Protection d'urgence : ACTIVE"
                )
            )

        else:

            self.stdout.write(
                self.style.SUCCESS(
                    "Protection d'urgence : INACTIVE"
                )
            )

        self.stdout.write(
            f"Motif : {security_state.reason!r}"
        )

        self.stdout.write(
            "Dernière activation : "
            + self._format_datetime(
                security_state.activated_at
            )
        )

        self.stdout.write(
            "Dernière désactivation : "
            + self._format_datetime(
                security_state.deactivated_at
            )
        )

        self.stdout.write("")

        # ====================================================
        # INFORMATIONS DU PRINCIPAL
        # ====================================================

        administrator = get_principal_administrator()

        user = administrator.user

        self.stdout.write(
            self.style.MIGRATE_HEADING(
                "ADMINISTRATEUR PRINCIPAL"
            )
        )

        self.stdout.write("")

        self.stdout.write(
            f"Identifiant profil : {administrator.pk}"
        )

        self.stdout.write(
            f"Identifiant utilisateur : {user.pk}"
        )

        self.stdout.write(
            f"Email : {user.email!r}"
        )

        self.stdout.write(
            f"Username : {user.username!r}"
        )

        self.stdout.write(
            f"Téléphone : {user.telephone!r}"
        )

        self.stdout.write(
            "Compte utilisateur : "
            + (
                "Actif"
                if user.is_active
                else "Désactivé"
            )
        )

        self.stdout.write(
            "Profil administrateur : "
            + (
                "Actif"
                if administrator.verifie
                else "Désactivé"
            )
        )

        # ====================================================
        # PRIVILÈGES ADMINISTRATIFS
        # ====================================================

        self.stdout.write(
            f"Superutilisateur : {user.is_superuser}"
        )

        self.stdout.write(
            f"Staff : {user.is_staff}"
        )

        self.stdout.write(
            f"Rôle déclaré : "
            f"{get_declared_role_name(user)!r}"
        )

        self.stdout.write(
            f"Administrateur principal : "
            f"{administrator.is_principal}"
        )

        self.stdout.write(
            f"Email vérifié : "
            f"{user.is_email_verified}"
        )

        self.stdout.write(
            f"Mot de passe utilisable : "
            f"{user.has_usable_password()}"
        )

        self.stdout.write(
            "Version des sessions JWT : "
            f"{administrator.session_version}"
        )

        self.stdout.write(
            "Dernière récupération : "
            + self._format_datetime(
                administrator.last_recovery_at
            )
        )

        # ====================================================
        # VÉRIFICATION DE LA CONFIGURATION
        # ====================================================

        profile = get_verified_administrator_profile(
            user
        )

        self.stdout.write("")

        if (
            profile is None
            or not profile.is_principal
            or profile.pk != administrator.pk
        ):

            self.stdout.write(
                self.style.ERROR(
                    "ATTENTION : configuration "
                    "administrative incohérente."
                )
            )

        else:

            self.stdout.write(
                self.style.SUCCESS(
                    "Configuration administrative valide."
                )
            )

        # ====================================================
        # DÉTECTION DES AUTRES SUPERUTILISATEURS
        # ====================================================

        other_superusers_count = (
            User.objects.filter(
                is_superuser=True,
            )
            .exclude(pk=user.pk)
            .count()
        )

        if other_superusers_count:

            self.stdout.write(
                self.style.ERROR(
                    f"ALERTE : {other_superusers_count} "
                    "autre(s) superutilisateur(s) détecté(s)."
                )
            )

        else:

            self.stdout.write(
                self.style.SUCCESS(
                    "Aucun autre superutilisateur détecté."
                )
            )

        self.stdout.write("")

    # ========================================================
    # 7. ACTIVATION IMMÉDIATE DE LA PROTECTION
    # ========================================================

    def _activate_protection(self):

        """
        Active la protection d'urgence.

        Si elle est déjà active, force une nouvelle
        révocation des sessions administratives.
        """

        activate_emergency_mode(
            reason=(
                "Suspicion de compromission "
                "du système administratif."
            ),
            reason_code=(
                RecoveryReason.ACCOUNT_COMPROMISED
            ),
            force_revoke=True,
        )

        self.stdout.write(
            self.style.SUCCESS(
                "[OK] Protection d'urgence active."
            )
        )

        self.stdout.write(
            self.style.SUCCESS(
                "[OK] Révocation administrative enregistrée."
            )
        )

    # ========================================================
    # 8. COMMANDE --lock
    # ========================================================

    def _lock_system(self):

        self.stdout.write(
            self.style.WARNING(
                "ACTIVATION DE LA PROTECTION D'URGENCE"
            )
        )

        self.stdout.write("")

        self.stdout.write(
            "Cette opération va :"
        )

        self.stdout.write(
            "- Bloquer les opérations administratives sensibles."
        )

        self.stdout.write(
            "- Révoquer les sessions administratives."
        )

        self.stdout.write(
            "- Bloquer les administrateurs secondaires."
        )

        self.stdout.write(
            "- Enregistrer les événements de sécurité."
        )

        self.stdout.write("")

        confirmation = input(
            "Tapez VERROUILLER pour confirmer : "
        ).strip()

        if confirmation != "VERROUILLER":

            self.stdout.write(
                self.style.WARNING(
                    "Opération annulée."
                )
            )

            return

        self._activate_protection()

        self.stdout.write("")

        self.stdout.write(
            self.style.WARNING(
                "Le système reste en protection d'urgence "
                "jusqu'au déverrouillage depuis le VPS."
            )
        )

    # ========================================================
    # 9. CONTRÔLE AVANT DÉVERROUILLAGE
    # ========================================================

    def _validate_before_unlock(self):

        """
        Vérifie la configuration du principal avant
        le retour au mode normal.

        Cette méthode doit être appelée dans une
        transaction après verrouillage de
        AdminSecurityState.
        """

        administrator = get_principal_administrator(
            for_update=True,
        )

        user = User.objects.select_for_update().get(
            pk=administrator.user_id,
        )

        profile = get_verified_administrator_profile(
            user
        )

        if (
            profile is None
            or not profile.is_principal
            or profile.pk != administrator.pk
        ):

            raise CommandError(
                "Le compte administrateur principal "
                "n'est pas correctement configuré. "
                "La protection reste active."
            )

        if not user.has_usable_password():

            raise CommandError(
                "Le principal ne possède pas "
                "de mot de passe utilisable. "
                "La protection reste active."
            )

        if User.objects.filter(
            is_superuser=True,
        ).exclude(
            pk=user.pk,
        ).exists():

            raise CommandError(
                "Un autre superutilisateur a été détecté. "
                "Le déverrouillage est interdit."
            )

    # ========================================================
    # 10. COMMANDE --unlock
    # ========================================================

    def _unlock_system(self):

        security_state = get_security_state()

        if not security_state.emergency_mode:

            self.stdout.write(
                self.style.SUCCESS(
                    "La protection d'urgence "
                    "est déjà désactivée."
                )
            )

            return

        # Conserver la date de l'incident présenté
        # à l'opérateur avant sa confirmation.

        expected_activated_at = (
            security_state.activated_at
        )

        self.stdout.write(
            self.style.WARNING(
                "DÉSACTIVATION DE LA PROTECTION D'URGENCE"
            )
        )

        self.stdout.write("")

        self.stdout.write(
            "Avant de continuer, assurez-vous que :"
        )

        self.stdout.write(
            "- Le compte principal est sécurisé."
        )

        self.stdout.write(
            "- Les administrateurs secondaires "
            "ont été vérifiés."
        )

        self.stdout.write(
            "- Les comptes suspects ont été neutralisés."
        )

        self.stdout.write(
            "- Les permissions ont été contrôlées."
        )

        self.stdout.write(
            "- Les événements suspects ont été examinés."
        )

        self.stdout.write(
            "- Les identifiants compromis ont été remplacés."
        )

        self.stdout.write(
            "- Les accès au VPS ont été contrôlés."
        )

        self.stdout.write(
            "- Les autres mécanismes de connexion "
            "et de récupération ont été vérifiés."
        )

        self.stdout.write("")

        confirmation = input(
            "Tapez DEVERROUILLER pour confirmer : "
        ).strip()

        if confirmation != "DEVERROUILLER":

            self.stdout.write(
                self.style.WARNING(
                    "Opération annulée. "
                    "La protection reste active."
                )
            )

            return

        # ====================================================
        # DÉVERROUILLAGE TRANSACTIONNEL
        # ====================================================

        with transaction.atomic():

            security_state = get_security_state(
                for_update=True,
            )

            if not security_state.emergency_mode:

                self.stdout.write(
                    self.style.WARNING(
                        "La protection est déjà désactivée."
                    )
                )

                return

            if (
                security_state.activated_at
                != expected_activated_at
            ):

                raise CommandError(
                    "L'état de sécurité a changé "
                    "depuis votre confirmation. "
                    "Relancez la commande --unlock."
                )

            self._validate_before_unlock()

            deactivate_emergency_mode()

        # Les messages de succès sont affichés
        # après validation de la transaction.

        self.stdout.write("")

        self.stdout.write(
            self.style.SUCCESS(
                "[OK] Protection d'urgence désactivée."
            )
        )

        self.stdout.write(
            self.style.SUCCESS(
                "[OK] Révocation administrative enregistrée."
            )
        )

        self.stdout.write(
            self.style.SUCCESS(
                "[OK] Journal de sécurité enregistré."
            )
        )

        self.stdout.write("")

        self.stdout.write(
            "Les administrateurs doivent se reconnecter."
        )

    # ========================================================
    # 11. CHOIX DU MOTIF DE RÉCUPÉRATION
    # ========================================================

    def _select_recovery_reason(self):

        reasons = {
            "1": RecoveryReason.PASSWORD_FORGOTTEN,
            "2": RecoveryReason.EMAIL_INACCESSIBLE,
            "3": RecoveryReason.ACCOUNT_LOCKED,
            "4": RecoveryReason.ACCOUNT_COMPROMISED,
        }

        self.stdout.write(
            "Sélectionnez le motif de récupération :"
        )

        self.stdout.write("")

        self.stdout.write(
            "1. Mot de passe oublié"
        )

        self.stdout.write(
            "2. Adresse email inaccessible"
        )

        self.stdout.write(
            "3. Compte bloqué"
        )

        self.stdout.write(
            "4. Compte piraté ou suspect"
        )

        self.stdout.write(
            "0. Annuler"
        )

        self.stdout.write("")

        while True:

            choice = input(
                "Votre choix : "
            ).strip()

            if choice == "0":

                return None

            if choice in reasons:

                return reasons[choice]

            self.stdout.write(
                self.style.ERROR(
                    "Choix invalide."
                )
            )

    # ========================================================
    # 12. SAISIE DES IDENTIFIANTS FACULTATIFS
    # ========================================================

    def _ask_optional_value(
        self,
        *,
        label,
        current_value,
        required=False,
    ):

        self.stdout.write("")

        self.stdout.write(
            f"{label} actuel : {current_value!r}"
        )

        if required:

            while True:

                value = input(
                    f"Nouveau {label.lower()} : "
                ).strip()

                # Comparaison insensible à la casse
                # pour les identifiants.

                if (
                    value
                    and value.casefold()
                    != (current_value or "").strip().casefold()
                ):

                    return value

                self.stdout.write(
                    self.style.ERROR(
                        "Une nouvelle valeur différente "
                        "est obligatoire."
                    )
                )

        value = input(
            f"Nouveau {label.lower()} "
            "(Entrée pour conserver) : "
        ).strip()

        return value or None

    # ========================================================
    # 13. SAISIE SÉCURISÉE DU MOT DE PASSE
    # ========================================================

    def _ask_password(self):

        self.stdout.write("")

        self.stdout.write(
            "Définissez un nouveau mot de passe."
        )

        self.stdout.write(
            "La saisie ne sera pas affichée."
        )

        self.stdout.write("")

        for attempt in range(3):

            try:

                # Refuser toute saisie si getpass
                # ne peut pas désactiver l'affichage.

                with warnings.catch_warnings():

                    warnings.simplefilter(
                        "error",
                        GetPassWarning,
                    )

                    password = getpass(
                        "Nouveau mot de passe : "
                    )

                    confirmation = getpass(
                        "Confirmer le mot de passe : "
                    )

            except GetPassWarning:

                raise CommandError(
                    "Impossible de garantir "
                    "une saisie invisible du mot de passe."
                ) from None

            if not password:

                self.stdout.write(
                    self.style.ERROR(
                        "Le mot de passe est obligatoire."
                    )
                )

                continue

            if password != confirmation:

                self.stdout.write(
                    self.style.ERROR(
                        "Les mots de passe "
                        "ne correspondent pas."
                    )
                )

                continue

            return password

        raise CommandError(
            "Nombre maximal de tentatives atteint."
        )

    # ========================================================
    # 14. RÉCUPÉRATION DU COMPTE PRINCIPAL
    # ========================================================

    def _recover_account(self):

        # ====================================================
        # CHOIX DU MOTIF
        # ====================================================

        reason_code = self._select_recovery_reason()

        if reason_code is None:

            self.stdout.write(
                self.style.WARNING(
                    "Récupération annulée."
                )
            )

            return

        self.stdout.write("")

        self.stdout.write(
            "Motif : "
            + RecoveryReason.CHOICES[reason_code]
        )

        # ====================================================
        # PROTECTION IMMÉDIATE EN CAS DE PIRATAGE
        # ====================================================

        if (
            reason_code
            == RecoveryReason.ACCOUNT_COMPROMISED
        ):

            self._activate_protection()

        # ====================================================
        # IDENTIFICATION DU PRINCIPAL
        # ====================================================

        administrator = get_principal_administrator()

        user = administrator.user

        self.stdout.write("")

        self.stdout.write(
            self.style.SUCCESS(
                "[OK] Administrateur principal identifié."
            )
        )

        self.stdout.write(
            f"Identifiant : {administrator.pk}"
        )

        self.stdout.write(
            f"Téléphone actuel : {user.telephone!r}"
        )

        if (
            reason_code
            == RecoveryReason.ACCOUNT_COMPROMISED
        ):

            self.stdout.write(
                self.style.WARNING(
                    "Vérifiez également le numéro de "
                    "téléphone associé au compte avant "
                    "le déverrouillage du système."
                )
            )

        # ====================================================
        # NOUVELLE ADRESSE EMAIL
        # ====================================================

        new_email = self._ask_optional_value(
            label="Email",
            current_value=user.email,
            required=(
                reason_code
                == RecoveryReason.EMAIL_INACCESSIBLE
            ),
        )

        # ====================================================
        # NOUVEAU USERNAME
        # ====================================================

        new_username = self._ask_optional_value(
            label="Username",
            current_value=user.username,
        )

        # ====================================================
        # NOUVEAU MOT DE PASSE
        # ====================================================

        new_password = self._ask_password()

        # ====================================================
        # CONFIRMATION FINALE
        # ====================================================

        self.stdout.write("")

        self.stdout.write(
            self.style.WARNING(
                "CONFIRMATION DE LA RÉCUPÉRATION"
            )
        )

        self.stdout.write("")

        self.stdout.write(
            "Email : "
            f"{(new_email or user.email)!r}"
        )

        self.stdout.write(
            "Username : "
            f"{(new_username or user.username)!r}"
        )

        self.stdout.write(
            "Mot de passe : sera remplacé"
        )

        self.stdout.write(
            "Compte utilisateur : sera activé"
        )

        self.stdout.write(
            "Profil administrateur : sera activé"
        )

        self.stdout.write(
            "Superutilisateur : True"
        )

        self.stdout.write(
            "Staff : True"
        )

        self.stdout.write(
            "Rôle : admin"
        )

        self.stdout.write(
            "Anciennes sessions JWT : seront révoquées"
        )

        self.stdout.write("")

        confirmation = input(
            "Tapez RECUPERER pour confirmer : "
        ).strip()

        if confirmation != "RECUPERER":

            self.stdout.write(
                self.style.WARNING(
                    "Récupération annulée. "
                    "Les protections déjà activées "
                    "restent applicables."
                )
            )

            return

        # ====================================================
        # EXÉCUTION DU SERVICE DE RÉCUPÉRATION
        # ====================================================

        administrator = recover_admin_principal(
            reason_code=reason_code,
            new_password=new_password,
            new_email=new_email,
            new_username=new_username,
        )

        # ====================================================
        # RÉSULTAT
        # ====================================================

        user = administrator.user

        self.stdout.write("")

        self.stdout.write(
            self.style.SUCCESS(
                "[OK] Compte principal restauré."
            )
        )

        self.stdout.write(
            self.style.SUCCESS(
                "[OK] Mot de passe remplacé."
            )
        )

        self.stdout.write(
            self.style.SUCCESS(
                "[OK] Révocation administrative enregistrée."
            )
        )

        self.stdout.write(
            self.style.SUCCESS(
                "[OK] Journal de sécurité enregistré."
            )
        )

        self.stdout.write("")

        self.stdout.write(
            f"Email : {user.email!r}"
        )

        self.stdout.write(
            f"Username : {user.username!r}"
        )

        self.stdout.write(
            f"Téléphone : {user.telephone!r}"
        )

        self.stdout.write(
            f"Compte actif : {user.is_active}"
        )

        self.stdout.write(
            f"Profil actif : {administrator.verifie}"
        )

        self.stdout.write(
            f"Superutilisateur : {user.is_superuser}"
        )

        self.stdout.write(
            f"Staff : {user.is_staff}"
        )

        self.stdout.write(
            f"Rôle : {get_declared_role_name(user)!r}"
        )

        self.stdout.write(
            f"Principal : {administrator.is_principal}"
        )

        self.stdout.write(
            f"Email vérifié : {user.is_email_verified}"
        )

        self.stdout.write(
            "Version JWT : "
            f"{administrator.session_version}"
        )

        # ====================================================
        # VÉRIFICATION FINALE DE LA PROTECTION
        # ====================================================

        security_state = get_security_state()

        if security_state.emergency_mode:

            self.stdout.write("")

            self.stdout.write(
                self.style.WARNING(
                    "ATTENTION : la protection "
                    "d'urgence reste active."
                )
            )

            self.stdout.write(
                "Vérifiez le système avant d'exécuter :"
            )

            self.stdout.write(
                "python manage.py "
                "recover_admin_principal --unlock"
            )

        self.stdout.write("")

        self.stdout.write(
            self.style.SUCCESS(
                "RESTAURATION DU COMPTE TERMINÉE."
            )
        )

        self.stdout.write("")
        
    
    