# backend/admin_security.py

from __future__ import annotations

from django.contrib import admin
from django.contrib.admin.sites import NotRegistered

# ============================================================
# 1. MODÈLES INTERDITS DANS DJANGO ADMIN
# ============================================================

HIDDEN_ADMIN_MODELS = frozenset({
    "auth.group",
    "userauths.outboxemail",
    "django_rest_passwordreset.resetpasswordtoken",
    "token_blacklist.outstandingtoken",
    "token_blacklist.blacklistedtoken",
})


# ============================================================
# 2. PROTECTION EN LECTURE SEULE
# ============================================================

class ReadOnlyAdminMixin:
    """
    Autorise uniquement la consultation dans Django Admin.

    Les opérations d'écriture doivent passer par les
    services métier et les API sécurisées.
    """

    def has_view_permission(self, request, obj=None):
        return self.admin_site.has_permission(request)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_actions(self, request):
        return {}

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)

        model_fields = [
            field.name
            for field in self.model._meta.fields
        ]

        many_to_many_fields = [
            field.name
            for field in self.model._meta.many_to_many
        ]

        return tuple(dict.fromkeys([
            *fields,
            *model_fields,
            *many_to_many_fields,
        ]))

    def get_inline_instances(self, request, obj=None):
        """
        Désactive les formulaires de modification
        des objets associés.
        """
        return []


# ============================================================
# 3. RETIRER LES MODÈLES SENSIBLES
# ============================================================

def unregister_sensitive_models(admin_site):
    """
    Retire uniquement les modèles du panel.

    Aucune table et aucune donnée ne sont supprimées.
    """

    for model in tuple(admin_site._registry):

        if model._meta.label_lower not in HIDDEN_ADMIN_MODELS:
            continue

        try:
            admin_site.unregister(model)

        except NotRegistered:
            continue


# ============================================================
# 4. PROTÉGER LES MODÈLES RESTANTS
# ============================================================

def protect_registered_models(admin_site):
    """
    Applique la lecture seule aux modèles enregistrés,
    tout en conservant leurs configurations existantes.
    """

    for model, model_admin in tuple(
        admin_site._registry.items()
    ):

        if isinstance(model_admin, ReadOnlyAdminMixin):
            continue

        original_admin_class = type(model_admin)

        protected_admin_class = type(
            f"ReadOnly{original_admin_class.__name__}",
            (ReadOnlyAdminMixin, original_admin_class),
            {
                "__module__": original_admin_class.__module__,
            },
        )

        admin_site.unregister(model)

        admin_site.register(
            model,
            protected_admin_class,
        )


# ============================================================
# 5. APPLIQUER LA POLITIQUE DE SÉCURITÉ
# ============================================================

def apply_admin_security(admin_site=None):
    """
    Applique la politique globale de sécurité du panel.

    1. Retire les modèles sensibles.
    2. Protège les modèles restants en lecture seule.

    Cette fonction peut être appelée plusieurs fois.
    """

    if admin_site is None:
        admin_site = admin.site

    unregister_sensitive_models(admin_site)

    protect_registered_models(admin_site)

