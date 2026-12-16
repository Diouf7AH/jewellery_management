# administration/management/commands/init_admin_principal.py

from __future__ import annotations

import sys

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction

from administration.models import (AdminAuditLog, Administrator,
                                   AdminSecurityState)
from administration.services.audit_service import log_security_event
from backend.roles import (ROLE_ADMIN, get_declared_role_name,
                           get_verified_administrator_profile,
                           get_verified_staff_roles)

User = get_user_model()


# ============================================================
# 1. COMMANDE D'INITIALISATION
# ============================================================

class Command(BaseCommand):

    help = (
        "Initialise le profil administrateur principal "
        "et le système de sécurité administrative."
    )

    # ========================================================
    # 2. ARGUMENTS
    # ========================================================

    def add_arguments(self, parser):

        parser.add_argument(
            "--status",
            action="store_true",
            help=(
                "Affiche l'état de l'initialisation "
                "sans modifier la base de données."
            ),
        )

    # ========================================================
    # 3. POINT D'ENTRÉE
    # ========================================================

    def handle(self, *args, **options):

        if options["status"]:

            self._show_status()

            return

        try:

            self._ensure_interactive_terminal()

            self._initialize()

        except (KeyboardInterrupt, EOFError):

            raise CommandError(
                "Initialisation annulée."
            ) from None

        except IntegrityError as exc:

            raise CommandError(
                "Impossible de terminer l'initialisation. "
                "Une contrainte de la base de données "
                "n'a pas été respectée."
            ) from exc

    # ========================================================
    # 4. VÉRIFICATION DU TERMINAL
    # ========================================================

    def _ensure_interactive_terminal(self):

        if not sys.stdin.isatty():

            raise CommandError(
                "Cette commande nécessite "
                "un terminal interactif."
            )

    # ========================================================
    # 5. RÉCUPÉRATION DU SUPERUTILISATEUR
    # ========================================================

    def _get_superuser(
        self,
        *,
        for_update=False,
    ):

        queryset = User.objects.filter(
            is_superuser=True,
        ).order_by("pk")

        if for_update:

            queryset = queryset.select_for_update()

        superusers = list(queryset[:2])

        if not superusers:

            raise CommandError(
                "Aucun superutilisateur Django trouvé. "
                "Un compte principal doit d'abord exister."
            )

        if len(superusers) > 1:

            raise CommandError(
                "Plusieurs superutilisateurs existent. "
                "Vérifiez les comptes depuis le VPS "
                "avant de poursuivre."
            )

        return superusers[0]

    # ========================================================
    # 6. VALIDATION DU SUPERUTILISATEUR
    # ========================================================

    def _validate_superuser(self, user):

        if not user.is_superuser:

            raise CommandError(
                "Le compte doit être superutilisateur."
            )

        if not user.is_staff:

            raise CommandError(
                "Le superutilisateur doit être staff."
            )

        if not user.is_active:

            raise CommandError(
                "Le compte superutilisateur est désactivé."
            )

        if not user.has_usable_password():

            raise CommandError(
                "Le compte ne possède pas "
                "de mot de passe utilisable."
            )

        if get_declared_role_name(user) != ROLE_ADMIN:

            raise CommandError(
                "Le superutilisateur doit posséder "
                "le rôle admin."
            )

        if get_verified_staff_roles(user):

            raise CommandError(
                "Le superutilisateur possède un autre "
                "profil professionnel actif."
            )

    # ========================================================
    # 7. VÉRIFICATION DES ADMINISTRATEURS EXISTANTS
    # ========================================================

    def _ensure_not_initialized(self):

        if Administrator.objects.filter(
            is_principal=True,
        ).exists():

            raise CommandError(
                "Un administrateur principal existe déjà. "
                "Une nouvelle initialisation est interdite. "
                "Utilisez recover_admin_principal "
                "si une récupération est nécessaire."
            )

        if Administrator.objects.filter(
            principal_key__isnull=False,
        ).exists():

            raise CommandError(
                "Une clé administrative principale existe "
                "déjà. Vérifiez la cohérence des profils."
            )

    # ========================================================
    # 8. VÉRIFICATION DES AUTRES COMPTES ADMIN
    # ========================================================

    def _validate_existing_administrators(
        self,
        principal_user,
    ):

        administrators = (
            User.objects
            .filter(user_role__role=ROLE_ADMIN)
            .exclude(pk=principal_user.pk)
        )

        invalid_accounts = []

        for user in administrators.iterator():

            profile = getattr(
                user,
                "staff_admin_profile",
                None,
            )

            if (
                profile is None
                or profile.is_principal
                or user.is_superuser
                or not user.is_staff
            ):

                invalid_accounts.append(user.pk)

        if invalid_accounts:

            identifiers = ", ".join(
                str(pk)
                for pk in invalid_accounts
            )

            raise CommandError(
                "Certains comptes administrateurs "
                "existants nécessitent une vérification "
                "ou une migration de leur profil. "
                f"Identifiants User : {identifiers}."
            )

    # ========================================================
    # 9. AFFICHAGE DU STATUT
    # ========================================================

    def _show_status(self):

        self.stdout.write("")

        self.stdout.write(
            self.style.MIGRATE_HEADING(
                "RIO-GOLD — INITIALISATION ADMINISTRATIVE"
            )
        )

        self.stdout.write("=" * 55)

        # ====================================================
        # SUPERUTILISATEURS
        # ====================================================

        superusers = User.objects.filter(
            is_superuser=True,
        ).order_by("pk")

        superuser_count = superusers.count()

        self.stdout.write(
            f"Nombre de superutilisateurs : "
            f"{superuser_count}"
        )

        for user in superusers.iterator():

            self.stdout.write(
                f"  User ID : {user.pk}"
            )

            self.stdout.write(
                f"  Email : {user.email!r}"
            )

            self.stdout.write(
                f"  Username : {user.username!r}"
            )

            self.stdout.write(
                f"  Rôle : {get_declared_role_name(user)}"
            )

            self.stdout.write(
                f"  Compte actif : {user.is_active}"
            )

            self.stdout.write(
                f"  Staff : {user.is_staff}"
            )

        # ====================================================
        # ADMINISTRATEUR PRINCIPAL
        # ====================================================

        principal = (
            Administrator.objects
            .select_related("user")
            .filter(is_principal=True)
            .first()
        )

        self.stdout.write("")

        if principal is None:

            self.stdout.write(
                self.style.WARNING(
                    "Administrateur principal : "
                    "NON INITIALISÉ"
                )
            )

        else:

            self.stdout.write(
                self.style.SUCCESS(
                    "Profil administrateur principal : "
                    "INITIALISÉ"
                )
            )

            self.stdout.write(
                f"  Administrator ID : {principal.pk}"
            )

            self.stdout.write(
                f"  User ID : {principal.user_id}"
            )

            self.stdout.write(
                f"  Email : {principal.user.email!r}"
            )

            self.stdout.write(
                f"  Principal key : {principal.principal_key}"
            )

            self.stdout.write(
                f"  Profil vérifié : {principal.verifie}"
            )

            self.stdout.write(
                f"  Version de session : "
                f"{principal.session_version}"
            )

        # ====================================================
        # ÉTAT DE SÉCURITÉ
        # ====================================================

        security_state = (
            AdminSecurityState.objects
            .filter(pk=1)
            .first()
        )

        self.stdout.write("")

        if security_state is None:

            self.stdout.write(
                self.style.WARNING(
                    "État de sécurité : NON INITIALISÉ"
                )
            )

        elif security_state.emergency_mode:

            self.stdout.write(
                self.style.WARNING(
                    "État de sécurité : MODE D'URGENCE"
                )
            )

        else:

            self.stdout.write(
                self.style.SUCCESS(
                    "État de sécurité : NORMAL"
                )
            )

        # ====================================================
        # COHÉRENCE GLOBALE
        # ====================================================

        principal_valid = False

        if principal is not None:

            profile = (
                get_verified_administrator_profile(
                    principal.user
                )
            )

            principal_valid = bool(
                profile
                and profile.pk == principal.pk
                and principal.principal_key == 1
                and principal.user.has_usable_password()
            )

        initialized = bool(
            superuser_count == 1
            and principal_valid
            and security_state is not None
        )

        self.stdout.write("=" * 55)

        if initialized:

            self.stdout.write(
                self.style.SUCCESS(
                    "Initialisation administrative cohérente."
                )
            )

        else:

            self.stdout.write(
                self.style.WARNING(
                    "Initialisation administrative "
                    "incomplète ou incohérente."
                )
            )

    # ========================================================
    # 10. CONFIRMATION DE L'INITIALISATION
    # ========================================================

    def _confirm_initialization(self, user):

        self.stdout.write("")

        self.stdout.write(
            self.style.MIGRATE_HEADING(
                "RIO-GOLD — ADMINISTRATEUR PRINCIPAL"
            )
        )

        self.stdout.write("=" * 55)

        self.stdout.write(
            f"User ID       : {user.pk}"
        )

        self.stdout.write(
            f"Email         : {user.email!r}"
        )

        self.stdout.write(
            f"Username      : {user.username!r}"
        )

        self.stdout.write(
            f"Téléphone     : {user.telephone!r}"
        )

        self.stdout.write(
            f"Rôle          : {get_declared_role_name(user)}"
        )

        self.stdout.write(
            f"Superuser     : {user.is_superuser}"
        )

        self.stdout.write(
            f"Staff         : {user.is_staff}"
        )

        self.stdout.write(
            f"Compte actif  : {user.is_active}"
        )

        self.stdout.write("=" * 55)

        self.stdout.write("")

        self.stdout.write(
            "Ce compte deviendra l'administrateur "
            "principal de Rio-Gold."
        )

        self.stdout.write(
            "Son email, son username, son téléphone "
            "et son mot de passe seront conservés."
        )

        self.stdout.write(
            "Aucun nouveau compte utilisateur "
            "ne sera créé."
        )

        self.stdout.write("")

        confirmation = input(
            "Saisissez INITIALISER pour confirmer : "
        ).strip()

        if confirmation != "INITIALISER":

            raise CommandError(
                "Initialisation annulée."
            )

    # ========================================================
    # 11. INITIALISATION TRANSACTIONNELLE
    # ========================================================

    @transaction.atomic
    def _execute_initialization(
        self,
        *,
        expected_user_id,
        expected_email,
        expected_username,
        expected_telephone,
    ):

        # ====================================================
        # INITIALISATION ET VERROUILLAGE DE LA SÉCURITÉ
        # ====================================================

        security_state, security_created = (
            AdminSecurityState.objects
            .select_for_update()
            .get_or_create(
                pk=1,
                defaults={
                    "emergency_mode": False,
                    "reason": "",
                },
            )
        )

        # ====================================================
        # NOUVELLE VÉRIFICATION
        # ====================================================

        self._ensure_not_initialized()

        # ====================================================
        # VERROUILLAGE DU PROFIL EXISTANT
        # ====================================================

        existing_profile = (
            Administrator.objects
            .select_for_update()
            .filter(user_id=expected_user_id)
            .first()
        )

        # ====================================================
        # VERROUILLAGE DU SUPERUTILISATEUR
        # ====================================================

        user = self._get_superuser(
            for_update=True,
        )

        if (
            user.pk != expected_user_id
            or user.email != expected_email
            or user.username != expected_username
            or user.telephone != expected_telephone
        ):

            raise CommandError(
                "Les informations du superutilisateur "
                "ont changé pendant l'initialisation. "
                "Veuillez recommencer."
            )

        self._validate_superuser(user)

        self._validate_existing_administrators(user)

        # ====================================================
        # CRÉATION OU COMPLÉMENT DU PROFIL
        # ====================================================

        if existing_profile is None:

            administrator = Administrator.objects.create(
                user=user,
                is_principal=True,
                verifie=True,
                session_version=1,
                peut_gerer_bijouteries=True,
                peut_gerer_staff=True,
                peut_voir_finances=True,
                peut_gerer_referentiel=True,
                peut_gerer_ecommerce=True,
            )

            action = AdminAuditLog.Action.ADMIN_CREATED

        else:

            administrator = existing_profile

            if not administrator.verifie:

                raise CommandError(
                    "Le profil administratif existant "
                    "est désactivé. Une vérification "
                    "manuelle est nécessaire."
                )

            administrator.is_principal = True

            administrator.peut_gerer_bijouteries = True

            administrator.peut_gerer_staff = True

            administrator.peut_voir_finances = True
            
            administrator.peut_gerer_referentiel = True

            administrator.raison_desactivation = None

            administrator.date_desactivation = None

            administrator.desactive_par = None
            
            # Invalide les anciennes sessions du profil.
            administrator.session_version += 1

            administrator.save(
                update_fields=[
                    "is_principal",
                    "principal_key",
                    "peut_gerer_bijouteries",
                    "peut_gerer_staff",
                    "peut_voir_finances",
                    "peut_gerer_referentiel",
                    "raison_desactivation",
                    "date_desactivation",
                    "desactive_par",
                    "session_version",
                    "updated_at",
                ],
            )

            action = AdminAuditLog.Action.ADMIN_UPDATED

        # ====================================================
        # VÉRIFICATION DE LA CLÉ PRINCIPALE
        # ====================================================

        if administrator.principal_key != 1:

            raise CommandError(
                "La clé principale n'a pas été "
                "correctement initialisée."
            )

        # ====================================================
        # VÉRIFICATION DU PROFIL FINAL
        # ====================================================

        # Nouvelle instance pour éviter un ancien
        # cache de relation OneToOne sur user.

        current_user = User.objects.get(
            pk=user.pk,
        )

        verified_profile = (
            get_verified_administrator_profile(
                current_user
            )
        )

        if (
            verified_profile is None
            or not verified_profile.is_principal
            or verified_profile.pk != administrator.pk
        ):

            raise CommandError(
                "Le profil administrateur principal "
                "n'est pas valide."
            )

        # ====================================================
        # JOURNAL DE SÉCURITÉ
        # ====================================================

        log_security_event(
            action=action,
            source=AdminAuditLog.Source.VPS,
            severity=AdminAuditLog.Severity.CRITICAL,
            actor=None,
            target=administrator,
            details={
                "reason_code": (
                    "PRINCIPAL_INITIALIZATION"
                ),
                "administrator_id": administrator.pk,
                "user_id": user.pk,
                "new_session_version": (
                    administrator.session_version
                ),
                "emergency_mode": (
                    security_state.emergency_mode
                ),
                "peut_gerer_bijouteries": True,
                "peut_gerer_staff": True,
                "peut_voir_finances": True,
                "peut_gerer_referentiel": True,
            },
        )

        return (
            administrator,
            security_state,
            security_created,
        )

    # ========================================================
    # 12. PROCESSUS D'INITIALISATION
    # ========================================================

    def _initialize(self):

        # ====================================================
        # CONTRÔLES PRÉLIMINAIRES
        # ====================================================

        self._ensure_not_initialized()

        user = self._get_superuser()

        self._validate_superuser(user)

        self._validate_existing_administrators(user)

        # ====================================================
        # CONFIRMATION INTERACTIVE
        # ====================================================

        self._confirm_initialization(user)

        # ====================================================
        # INITIALISATION ATOMIQUE
        # ====================================================

        (
            administrator,
            security_state,
            security_created,
        ) = self._execute_initialization(
            expected_user_id=user.pk,
            expected_email=user.email,
            expected_username=user.username,
            expected_telephone=user.telephone,
        )

        # ====================================================
        # RÉSULTAT APRÈS VALIDATION DE LA TRANSACTION
        # ====================================================

        self.stdout.write("")

        self.stdout.write("=" * 55)

        self.stdout.write(
            self.style.SUCCESS(
                "ADMINISTRATEUR PRINCIPAL "
                "INITIALISÉ AVEC SUCCÈS"
            )
        )

        self.stdout.write("=" * 55)

        self.stdout.write(
            f"Administrator ID : {administrator.pk}"
        )

        self.stdout.write(
            f"User ID          : {administrator.user_id}"
        )

        self.stdout.write(
            f"Email            : {administrator.user.email!r}"
        )

        self.stdout.write(
            f"Principal        : {administrator.is_principal}"
        )

        self.stdout.write(
            f"Principal key    : {administrator.principal_key}"
        )

        self.stdout.write(
            f"Profil vérifié   : {administrator.verifie}"
        )

        self.stdout.write(
            f"Session version  : "
            f"{administrator.session_version}"
        )

        self.stdout.write("")

        if security_created:

            self.stdout.write(
                self.style.SUCCESS(
                    "État global de sécurité initialisé."
                )
            )

        else:

            self.stdout.write(
                "État global de sécurité existant conservé."
            )

        if security_state.emergency_mode:

            self.stdout.write(
                self.style.WARNING(
                    "La protection d'urgence reste active."
                )
            )

        else:

            self.stdout.write(
                self.style.SUCCESS(
                    "Mode de sécurité : NORMAL"
                )
            )

        self.stdout.write("")

        self.stdout.write(
            self.style.SUCCESS(
                "Journal de sécurité enregistré."
            )
        )

        self.stdout.write(
            "Les identifiants et le mot de passe "
            "du compte utilisateur ont été conservés."
        )

        self.stdout.write(
            "Une nouvelle connexion sera nécessaire "
            "après intégration de la sécurité JWT."
        )

        self.stdout.write("=" * 55)


