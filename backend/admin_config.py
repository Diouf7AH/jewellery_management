# backend/admin_config.py

from django.contrib.admin.apps import AdminConfig


class SecureAdminConfig(AdminConfig):

    default_site = "backend.admin_site.SecureAdminSite"

    def ready(self):

        super().ready()

        from django.contrib import admin

        from backend.admin_security import apply_admin_security

        apply_admin_security(admin.site)
        
        