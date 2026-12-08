# administration/models.py

from __future__ import annotations

from django.conf import settings
from django.db import models

from staff.models import StaffCore

# ============================================================
# 1. ADMINISTRATEUR
# ============================================================
# ============================================================
# 1. ADMINISTRATEUR
# ============================================================

class Administrator(StaffCore):
    """
    Administrateur du système Rio-Gold.

    Un seul administrateur principal est autorisé.
    Plusieurs administrateurs secondaires sont autorisés.

    Les administrateurs secondaires disposent
    d'autorisations spécifiques attribuées par le principal.

    session_version permet la révocation globale
    des access tokens et refresh tokens JWT.
    """

    # ========================================================
    # UTILISATEUR
    # ========================================================

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="staff_admin_profile",
        related_query_name="admin_profile",
    )

    # ========================================================
    # ADMINISTRATEUR PRINCIPAL
    # ========================================================

    is_principal = models.BooleanField(
        default=False,
        db_index=True,
    )

    principal_key = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        unique=True,
        editable=False,
    )

    # ========================================================
    # AUTORISATIONS ADMINISTRATIVES
    # ========================================================

    peut_gerer_bijouteries = models.BooleanField(
        default=False,
        help_text=(
            "Autorise la gestion des bijouteries."
        ),
    )

    peut_gerer_staff = models.BooleanField(
        default=False,
        help_text=(
            "Autorise la gestion du personnel "
            "non administrateur."
        ),
    )

    peut_voir_finances = models.BooleanField(
        default=False,
        help_text=(
            "Autorise la consultation des "
            "informations financières."
        ),
    )
    
    peut_gerer_referentiel = models.BooleanField(
        default=False,
        help_text=(
            "Autorise la gestion du "
            "référentiel des produits."
        ),
    )

    # ========================================================
    # SÉCURITÉ JWT
    # ========================================================

    session_version = models.PositiveBigIntegerField(
        default=1,
        editable=False,
    )

    # ========================================================
    # RÉCUPÉRATION
    # ========================================================

    last_recovery_at = models.DateTimeField(
        null=True,
        blank=True,
        editable=False,
    )

    peut_gerer_ecommerce = models.BooleanField(
        default=False,
        verbose_name="Peut gérer le site e-commerce",
    )
    
    # ========================================================
    # META
    # ========================================================

    class Meta:

        verbose_name = "Administrateur"
        verbose_name_plural = "Administrateurs"

        ordering = [
            "-is_principal",
            "-created_at",
        ]

        constraints = [

            models.CheckConstraint(
                condition=(
                    models.Q(
                        is_principal=True,
                        principal_key=1,
                        principal_key__isnull=False,
                        verifie=True,
                    )
                    |
                    models.Q(
                        is_principal=False,
                        principal_key__isnull=True,
                    )
                ),
                name="admin_valid_principal",
            ),

            models.CheckConstraint(
                condition=models.Q(
                    session_version__gte=1,
                ),
                name="admin_valid_session_version",
            ),
        ]

    # ========================================================
    # SAUVEGARDE
    # ========================================================

    def save(self, *args, **kwargs):

        self.principal_key = (
            1 if self.is_principal else None
        )

        update_fields = kwargs.get("update_fields")

        if (
            update_fields is not None
            and "is_principal" in update_fields
        ):

            kwargs["update_fields"] = set(
                update_fields
            ) | {"principal_key"}

        super().save(*args, **kwargs)

    # ========================================================
    # REPRÉSENTATION
    # ========================================================

    def __str__(self):

        designation = (
            "Principal"
            if self.is_principal
            else "Secondaire"
        )

        return f"{self.user.email} - {designation}"


# ============================================================
# 2. ÉTAT GLOBAL DE SÉCURITÉ
# ============================================================

class AdminSecurityState(models.Model):
    """
    État global de sécurité de Rio-Gold.

    Une seule ligne est autorisée.

    La protection d'urgence permet de restreindre
    les opérations sensibles en cas de piratage.
    """

    # ========================================================
    # IDENTIFIANT UNIQUE
    # ========================================================

    id = models.PositiveSmallIntegerField(
        primary_key=True,
        default=1,
        editable=False,
    )

    # ========================================================
    # PROTECTION D'URGENCE
    # ========================================================

    emergency_mode = models.BooleanField(
        default=False,
    )

    reason = models.TextField(
        blank=True,
        default="",
    )

    # ========================================================
    # ACTIVATION
    # ========================================================

    activated_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    activated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="admin_emergencies_activated",
    )

    # ========================================================
    # DÉSACTIVATION
    # ========================================================

    deactivated_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    deactivated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="admin_emergencies_deactivated",
    )

    # ========================================================
    # DATES
    # ========================================================

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        verbose_name = "État de sécurité"
        verbose_name_plural = "États de sécurité"

        constraints = [
            models.CheckConstraint(
                condition=models.Q(id=1),
                name="admin_security_singleton",
            ),
        ]

    def __str__(self):
        if self.emergency_mode:
            return "Protection d'urgence active"

        return "Protection normale"


# ============================================================
# 3. JOURNAL DE SÉCURITÉ
# ============================================================

class AdminAuditLog(models.Model):
    """
    Historique des événements administratifs
    et des opérations sensibles.

    Aucun mot de passe, token JWT ou secret
    ne doit être enregistré dans ce journal.
    """

    # ========================================================
    # TYPES D'ACTIONS
    # ========================================================

    class Action(models.TextChoices):

        LOGIN_SUCCESS = (
            "LOGIN_SUCCESS",
            "Connexion réussie",
        )

        LOGIN_FAILED = (
            "LOGIN_FAILED",
            "Échec de connexion",
        )

        ADMIN_CREATED = (
            "ADMIN_CREATED",
            "Administrateur créé",
        )

        ADMIN_UPDATED = (
            "ADMIN_UPDATED",
            "Administrateur modifié",
        )

        ADMIN_DEACTIVATED = (
            "ADMIN_DEACTIVATED",
            "Administrateur désactivé",
        )

        ADMIN_REACTIVATED = (
            "ADMIN_REACTIVATED",
            "Administrateur réactivé",
        )

        PASSWORD_CHANGED = (
            "PASSWORD_CHANGED",
            "Mot de passe modifié",
        )

        EMAIL_CHANGED = (
            "EMAIL_CHANGED",
            "Adresse email modifiée",
        )

        SESSIONS_REVOKED = (
            "SESSIONS_REVOKED",
            "Sessions révoquées",
        )

        ALL_SESSIONS_REVOKED = (
            "ALL_SESSIONS_REVOKED",
            "Toutes les sessions administratives révoquées",
        )

        EMERGENCY_ACTIVATED = (
            "EMERGENCY_ACTIVATED",
            "Protection d'urgence activée",
        )

        EMERGENCY_DEACTIVATED = (
            "EMERGENCY_DEACTIVATED",
            "Protection d'urgence désactivée",
        )

        PRINCIPAL_RECOVERED = (
            "PRINCIPAL_RECOVERED",
            "Administrateur principal récupéré",
        )

        RECOVERY_FAILED = (
            "RECOVERY_FAILED",
            "Échec de récupération",
        )

        ACCESS_DENIED = (
            "ACCESS_DENIED",
            "Accès refusé",
        )

    # ========================================================
    # SOURCE DE L'OPÉRATION
    # ========================================================

    class Source(models.TextChoices):

        API = "API", "API REST"

        VPS = "VPS", "Serveur VPS"

        SYSTEM = "SYSTEM", "Système"

    # ========================================================
    # NIVEAU DE SÉCURITÉ
    # ========================================================

    class Severity(models.TextChoices):

        INFO = "INFO", "Information"

        WARNING = "WARNING", "Avertissement"

        CRITICAL = "CRITICAL", "Critique"

    # ========================================================
    # RESPONSABLE DE L'ACTION
    # ========================================================

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="admin_security_actions",
    )

    # ========================================================
    # ADMINISTRATEUR CONCERNÉ
    # ========================================================

    target = models.ForeignKey(
        "administration.Administrator",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="security_logs",
    )

    # ========================================================
    # ACTION
    # ========================================================

    action = models.CharField(
        max_length=50,
        choices=Action.choices,
    )

    source = models.CharField(
        max_length=10,
        choices=Source.choices,
        default=Source.API,
    )

    severity = models.CharField(
        max_length=10,
        choices=Severity.choices,
        default=Severity.INFO,
    )

    # ========================================================
    # INFORMATIONS DE SÉCURITÉ
    # ========================================================

    ip_address = models.GenericIPAddressField(
        null=True,
        blank=True,
    )

    user_agent = models.TextField(
        blank=True,
        default="",
    )

    message = models.TextField(
        blank=True,
        default="",
    )

    details = models.JSONField(
        default=dict,
        blank=True,
    )

    # ========================================================
    # DATE DE L'ÉVÉNEMENT
    # ========================================================

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        verbose_name = "Journal de sécurité"
        verbose_name_plural = "Journaux de sécurité"

        ordering = ["-created_at", "-pk"]

        indexes = [
            models.Index(
                fields=["action", "created_at"],
                name="admin_log_action_date",
            ),
            models.Index(
                fields=["severity", "created_at"],
                name="admin_log_severity_date",
            ),
            models.Index(
                fields=["target", "created_at"],
                name="admin_log_target_date",
            ),
            models.Index(
                fields=["created_at"],
                name="admin_log_date",
            ),
        ]

    def __str__(self):
        return (
            f"{self.get_action_display()} "
            f"- {self.created_at}"
        )
        

