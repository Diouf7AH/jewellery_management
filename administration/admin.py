# administration/admin.py

from __future__ import annotations

from django.contrib import admin
from django.core.exceptions import PermissionDenied

from administration.models import (AdminAuditLog, Administrator,
                                   AdminSecurityState)

# ============================================================
# 1. ADMINISTRATION TECHNIQUE EN LECTURE SEULE
# ============================================================

class ReadOnlySecurityAdmin(admin.ModelAdmin):
    """
    Classe commune aux modèles sensibles de sécurité.

    Autorise uniquement la consultation par un
    superutilisateur technique Django actif.

    Interdit :
    - La création.
    - La modification.
    - La suppression.
    - Les actions groupées.
    """

    actions = None

    list_per_page = 20

    list_max_show_all = 20

    show_full_result_count = False

    # ========================================================
    # VÉRIFICATION DE L'ADMINISTRATEUR TECHNIQUE
    # ========================================================

    def _is_technical_administrator(self, request):

        return self.admin_site.has_permission(request)

    # ========================================================
    # VISIBILITÉ DU MODULE
    # ========================================================

    def has_module_permission(self, request):

        return self._is_technical_administrator(
            request
        )

    # ========================================================
    # CONSULTATION
    # ========================================================

    def has_view_permission(
        self,
        request,
        obj=None,
    ):

        return self._is_technical_administrator(
            request
        )

    # ========================================================
    # INTERDICTION DE CRÉATION
    # ========================================================

    def has_add_permission(self, request):

        return False

    # ========================================================
    # INTERDICTION DE MODIFICATION
    # ========================================================

    def has_change_permission(
        self,
        request,
        obj=None,
    ):

        return False

    # ========================================================
    # INTERDICTION DE SUPPRESSION
    # ========================================================

    def has_delete_permission(
        self,
        request,
        obj=None,
    ):

        return False

    # ========================================================
    # INTERDICTION DES ACTIONS GROUPÉES
    # ========================================================

    def get_actions(self, request):

        return {}

    # ========================================================
    # PROTECTION SUPPLÉMENTAIRE
    # ========================================================

    def save_model(
        self,
        request,
        obj,
        form,
        change,
    ):

        raise PermissionDenied(
            "La modification de ces données "
            "depuis Django Admin est interdite."
        )

    def delete_model(self, request, obj):

        raise PermissionDenied(
            "La suppression de ces données "
            "depuis Django Admin est interdite."
        )

    def delete_queryset(
        self,
        request,
        queryset,
    ):

        raise PermissionDenied(
            "La suppression groupée "
            "de ces données est interdite."
        )


# ============================================================
# 2. ADMINISTRATEURS
# ============================================================

@admin.register(Administrator)
class AdministratorAdmin(ReadOnlySecurityAdmin):

    list_display = (
        "id",
        "email",
        "username",
        "type_administrateur",
        "compte_actif",
        "verifie",
        "peut_gerer_bijouteries",
        "peut_gerer_staff",
        "peut_voir_finances",
        "peut_gerer_referentiel",
        "session_version",
        "last_recovery_at",
        "created_at",
    )

    list_filter = (
        "is_principal",
        "verifie",
        "user__is_active",
        "peut_gerer_bijouteries",
        "peut_gerer_staff",
        "peut_voir_finances",
        "peut_gerer_referentiel",
        "created_at",
        "last_recovery_at",
    )

    search_fields = (
        "user__email",
        "user__username",
        "user__telephone",
        "user__first_name",
        "user__last_name",
    )

    list_select_related = (
        "user",
        "desactive_par",
    )

    list_display_links = (
        "id",
        "email",
    )

    ordering = (
        "-is_principal",
        "-created_at",
        "-pk",
    )

    readonly_fields = (
        "id",
        "user_id_display",
        "email",
        "username",
        "telephone",
        "full_name",
        "compte_actif",
        "is_principal",
        "principal_key",
        "verifie",
        "raison_desactivation",
        "date_desactivation",
        "desactive_par_email",
        "session_version",
        "last_recovery_at",
        "created_at",
        "updated_at",
        "peut_gerer_bijouteries",
        "peut_gerer_staff",
        "peut_voir_finances",
        "peut_gerer_referentiel",
    )

    fieldsets = (

        (
            "Identification",
            {
                "fields": (
                    "id",
                    "user_id_display",
                    "email",
                    "username",
                    "telephone",
                    "full_name",
                ),
            },
        ),

        (
            "Statut administratif",
            {
                "fields": (
                    "is_principal",
                    "principal_key",
                    "compte_actif",
                    "verifie",
                ),
            },
        ),
        
        (
            "Permissions déléguées",
            {
                "fields": (
                    "peut_gerer_bijouteries",
                    "peut_gerer_staff",
                    "peut_voir_finances",
                    "peut_gerer_referentiel",
                ),
            },
        ),

        (
            "Désactivation",
            {
                "fields": (
                    "raison_desactivation",
                    "date_desactivation",
                    "desactive_par_email",
                ),
            },
        ),

        (
            "Sécurité des sessions",
            {
                "fields": (
                    "session_version",
                    "last_recovery_at",
                ),
            },
        ),

        (
            "Historique",
            {
                "fields": (
                    "created_at",
                    "updated_at",
                ),
            },
        ),
    )

    # ========================================================
    # INFORMATIONS UTILISATEUR
    # ========================================================

    @admin.display(
        description="ID utilisateur",
    )
    def user_id_display(self, obj):

        return obj.user_id

    @admin.display(
        description="Adresse email",
        ordering="user__email",
    )
    def email(self, obj):

        return obj.user.email

    @admin.display(
        description="Nom utilisateur",
        ordering="user__username",
    )
    def username(self, obj):

        return obj.user.username

    @admin.display(
        description="Téléphone",
    )
    def telephone(self, obj):

        return obj.user.telephone or "—"

    @admin.display(
        description="Nom complet",
    )
    def full_name(self, obj):

        full_name = (
            f"{obj.user.first_name} "
            f"{obj.user.last_name}"
        ).strip()

        return full_name or obj.user.username

    @admin.display(
        description="Compte actif",
        boolean=True,
        ordering="user__is_active",
    )
    def compte_actif(self, obj):

        return obj.user.is_active

    @admin.display(
        description="Type d'administrateur",
        ordering="is_principal",
    )
    def type_administrateur(self, obj):

        if obj.is_principal:

            return "Principal"

        return "Secondaire"

    @admin.display(
        description="Désactivé par",
    )
    def desactive_par_email(self, obj):

        if obj.desactive_par_id:

            return obj.desactive_par.email

        return "—"


# ============================================================
# 3. ÉTAT GLOBAL DE SÉCURITÉ
# ============================================================

@admin.register(AdminSecurityState)
class AdminSecurityStateAdmin(ReadOnlySecurityAdmin):

    list_display = (
        "id",
        "statut_securite",
        "emergency_mode",
        "activated_at",
        "deactivated_at",
        "updated_at",
    )

    readonly_fields = (
        "id",
        "emergency_mode",
        "statut_securite",
        "reason",
        "activated_at",
        "activated_by_email",
        "deactivated_at",
        "deactivated_by_email",
        "created_at",
        "updated_at",
    )

    list_select_related = (
        "activated_by",
        "deactivated_by",
    )

    fieldsets = (

        (
            "État global de sécurité",
            {
                "fields": (
                    "id",
                    "statut_securite",
                    "emergency_mode",
                    "reason",
                ),
            },
        ),

        (
            "Activation de la protection",
            {
                "fields": (
                    "activated_at",
                    "activated_by_email",
                ),
            },
        ),

        (
            "Désactivation de la protection",
            {
                "fields": (
                    "deactivated_at",
                    "deactivated_by_email",
                ),
            },
        ),

        (
            "Historique",
            {
                "fields": (
                    "created_at",
                    "updated_at",
                ),
            },
        ),
    )

    @admin.display(
        description="État de sécurité",
    )
    def statut_securite(self, obj):

        if obj.emergency_mode:

            return "PROTECTION D'URGENCE ACTIVE"

        return "MODE NORMAL"

    @admin.display(
        description="Activé par",
    )
    def activated_by_email(self, obj):

        if obj.activated_by_id:

            return obj.activated_by.email

        return "—"

    @admin.display(
        description="Désactivé par",
    )
    def deactivated_by_email(self, obj):

        if obj.deactivated_by_id:

            return obj.deactivated_by.email

        return "—"


# ============================================================
# 4. JOURNAL DE SÉCURITÉ
# ============================================================

@admin.register(AdminAuditLog)
class AdminAuditLogAdmin(ReadOnlySecurityAdmin):

    list_display = (
        "id",
        "action",
        "severity",
        "source",
        "actor_email",
        "target_email",
        "ip_address",
        "created_at",
    )

    list_filter = (
        "action",
        "severity",
        "source",
        "created_at",
    )

    search_fields = (
        "actor__email",
        "actor__username",
        "target__user__email",
        "target__user__username",
        "ip_address",
        "message",
    )

    list_select_related = (
        "actor",
        "target",
        "target__user",
    )

    ordering = (
        "-created_at",
        "-pk",
    )

    date_hierarchy = "created_at"

    readonly_fields = (
        "id",
        "actor_email",
        "actor_username",
        "target_id_display",
        "target_email",
        "target_is_principal",
        "action",
        "source",
        "severity",
        "ip_address",
        "user_agent",
        "message",
        "details",
        "created_at",
    )

    fieldsets = (

        (
            "Événement de sécurité",
            {
                "fields": (
                    "id",
                    "action",
                    "severity",
                    "source",
                    "message",
                    "created_at",
                ),
            },
        ),

        (
            "Auteur de l'opération",
            {
                "fields": (
                    "actor_email",
                    "actor_username",
                ),
            },
        ),

        (
            "Administrateur concerné",
            {
                "fields": (
                    "target_id_display",
                    "target_email",
                    "target_is_principal",
                ),
            },
        ),

        (
            "Informations techniques",
            {
                "fields": (
                    "ip_address",
                    "user_agent",
                    "details",
                ),
            },
        ),
    )

    @admin.display(
        description="Auteur",
        ordering="actor__email",
    )
    def actor_email(self, obj):

        if obj.actor_id:

            return obj.actor.email

        return "—"

    @admin.display(
        description="Username de l'auteur",
    )
    def actor_username(self, obj):

        if obj.actor_id:

            return obj.actor.username

        return "—"

    @admin.display(
        description="ID administrateur concerné",
    )
    def target_id_display(self, obj):

        return obj.target_id

    @admin.display(
        description="Administrateur concerné",
        ordering="target__user__email",
    )
    def target_email(self, obj):

        if obj.target_id:

            return obj.target.user.email

        return "—"

    @admin.display(
        description="Administrateur principal",
        boolean=True,
    )
    def target_is_principal(self, obj):

        if obj.target_id:

            return obj.target.is_principal

        return None
    
    