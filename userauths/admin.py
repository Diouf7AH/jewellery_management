# userauths/admin.py

from django.contrib import admin

from administration.admin import ReadOnlySecurityAdmin

from .models import OutboxEmail, Role, User

# ============================================================
# 1. UTILISATEURS
# ============================================================

@admin.register(User)
class UserAdmin(ReadOnlySecurityAdmin):
    """
    Consultation technique des utilisateurs.

    Aucune création, modification ou suppression
    depuis Django Admin.

    Les opérations métier passent par les API
    et les services sécurisés.
    """

    list_display = (
        "id",
        "email",
        "username",
        "telephone",
        "effective_role",
        "is_active",
        "is_staff",
        "is_superuser",
        "is_email_verified",
        "date_joined",
    )

    list_filter = (
        "is_active",
        "is_staff",
        "is_superuser",
        "is_email_verified",
        "user_role",
        "date_joined",
    )

    search_fields = (
        "email",
        "username",
        "telephone",
        "first_name",
        "last_name",
    )

    list_select_related = (
        "user_role",
    )

    ordering = (
        "-date_joined",
    )

    readonly_fields = (
        "id",
        "email",
        "username",
        "telephone",
        "first_name",
        "last_name",
        "user_role",
        "effective_role",
        "is_active",
        "is_staff",
        "is_superuser",
        "is_email_verified",
        "last_login",
        "date_joined",
        "slug",
    )

    fieldsets = (

        (
            "Informations personnelles",
            {
                "fields": (
                    "id",
                    "email",
                    "username",
                    "telephone",
                    "first_name",
                    "last_name",
                    "slug",
                ),
            },
        ),

        (
            "Rôle et permissions",
            {
                "fields": (
                    "user_role",
                    "effective_role",
                    "is_staff",
                    "is_superuser",
                ),
            },
        ),

        (
            "État du compte",
            {
                "fields": (
                    "is_active",
                    "is_email_verified",
                ),
            },
        ),

        (
            "Historique",
            {
                "fields": (
                    "date_joined",
                    "last_login",
                ),
            },
        ),
    )

    @admin.display(description="Rôle effectif")
    def effective_role(self, obj):

        return obj.role_name or "Aucun rôle"


# ============================================================
# 2. RÔLES
# ============================================================

@admin.register(Role)
class RoleAdmin(ReadOnlySecurityAdmin):
    """
    Consultation des rôles existants.

    La modification des rôles est interdite
    depuis Django Admin.
    """

    list_display = (
        "id",
        "role",
    )

    search_fields = (
        "role",
    )

    readonly_fields = (
        "id",
        "role",
    )

    fields = readonly_fields

    ordering = (
        "role",
    )


# ============================================================
# 3. EMAILS EN ATTENTE
# ============================================================

@admin.register(OutboxEmail)
class OutboxEmailAdmin(ReadOnlySecurityAdmin):
    """
    Consultation technique de la file d'attente
    des emails.

    Les contenus sensibles ne sont pas affichés.
    """

    list_display = (
        "id",
        "to",
        "template",
        "status",
        "attempts",
        "next_try_at",
        "created_at",
    )

    list_filter = (
        "template",
        "status",
        "created_at",
    )

    search_fields = (
        "to",
        "template",
    )

    readonly_fields = (
        "id",
        "to",
        "template",
        "status",
        "attempts",
        "next_try_at",
        "created_at",
    )

    fields = readonly_fields

    ordering = (
        "-created_at",
    )
