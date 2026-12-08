# backend/admin_site.py

from __future__ import annotations

from django.contrib.admin import AdminSite
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth import logout
from django.core.exceptions import ValidationError
from django.http import HttpResponseForbidden
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache

from administration.models import Administrator, AdminSecurityState
from backend.roles import get_verified_administrator_profile

# ============================================================
# CONSTANTES
# ============================================================

ADMINISTRATOR_ID_SESSION_KEY = (
    "rio_gold_administrator_id"
)

ADMIN_SESSION_VERSION_KEY = (
    "rio_gold_admin_session_version"
)


# ============================================================
# PROFIL ADMINISTRATIF AUTORISÉ
# ============================================================

def get_authorized_principal(user):
    """
    Retourne uniquement un administrateur principal
    autorisé à accéder à Django Admin.

    En mode d'urgence, aucun administrateur
    ne peut accéder à cette interface.
    """

    if not user:

        return None

    if not user.is_authenticated:

        return None

    if not user.is_active:

        return None

    if not user.is_staff:

        return None

    if not user.is_superuser:

        return None

    # Vérification du profil administratif
    profile = get_verified_administrator_profile(user)

    if profile is None:

        return None

    # Lecture de la version actuelle en base
    administrator = Administrator.objects.filter(
        pk=profile.pk,
        user_id=user.pk,
        is_principal=True,
        principal_key=1,
        verifie=True,
    ).first()

    if administrator is None:

        return None

    # Vérification de l'état de sécurité
    security_state = AdminSecurityState.objects.filter(
        pk=1,
    ).first()

    # Sécurité non initialisée
    if security_state is None:

        return None

    # Blocage complet pendant le mode d'urgence
    if security_state.emergency_mode:

        return None

    return administrator


# ============================================================
# FORMULAIRE DE CONNEXION DJANGO ADMIN
# ============================================================

class SecureAdminAuthenticationForm(
    AdminAuthenticationForm,
):
    """
    Autorise exclusivement la connexion
    de l'administrateur principal.
    """

    def confirm_login_allowed(self, user):

        # Vérifications standards de Django
        super().confirm_login_allowed(user)

        # Vérification de la sécurité Rio-Gold
        administrator = get_authorized_principal(user)

        if administrator is None:

            raise ValidationError(
                "Connexion administrative non autorisée.",
                code="invalid_admin_access",
            )

        # Capture de la version au moment
        # de la validation de la connexion.
        self.authorized_administrator = administrator


# ============================================================
# INTERFACE DJANGO ADMIN SÉCURISÉE
# ============================================================

class SecureAdminSite(AdminSite):
    """
    Interface technique Django Admin de Rio-Gold.

    Accessible uniquement à l'administrateur principal,
    lorsque le système de sécurité est en mode normal.
    """

    site_header = "Rio-Gold — Administration technique"

    site_title = "Rio-Gold Administration"

    index_title = "Centre d'administration technique"

    site_url = None

    enable_nav_sidebar = True

    login_form = SecureAdminAuthenticationForm


    # ========================================================
    # 1. VÉRIFICATION DES PERMISSIONS
    # ========================================================

    def has_permission(self, request):

        # Vérifications standards Django
        if not super().has_permission(request):

            return False

        # Vérification du principal
        administrator = get_authorized_principal(
            request.user,
        )

        if administrator is None:

            logout(request)

            return False

        # Identifiant administratif enregistré
        # dans la session Django
        administrator_id = request.session.get(
            ADMINISTRATOR_ID_SESSION_KEY,
        )

        # Version enregistrée dans la session Django
        session_version = request.session.get(
            ADMIN_SESSION_VERSION_KEY,
        )

        # Vérification des types
        if (
            type(administrator_id) is not int
            or type(session_version) is not int
        ):

            logout(request)

            return False

        # Vérification de l'identité administrative
        if administrator_id != administrator.pk:

            logout(request)

            return False

        # Vérification de la version de session
        if session_version != administrator.session_version:

            logout(request)

            return False

        return True


    # ========================================================
    # 2. CONNEXION DJANGO ADMIN
    # ========================================================

    @method_decorator(never_cache)
    def login(self, request, extra_context=None):

        # Utilisation de notre propre LoginView
        # pour enregistrer la version administrative.
        from django.contrib.auth.views import LoginView
        from django.urls import reverse

        admin_site = self

        # Conserver le comportement de redirection
        # pour une session déjà autorisée.
        if request.method == "GET":

            if self.has_permission(request):

                from django.http import HttpResponseRedirect

                return HttpResponseRedirect(
                    reverse(
                        "admin:index",
                        current_app=self.name,
                    )
                )


        class SecureAdminLoginView(LoginView):

            authentication_form = (
                SecureAdminAuthenticationForm
            )

            template_name = (
                admin_site.login_template
                or "admin/login.html"
            )

            def form_valid(self, form):

                administrator = (
                    form.authorized_administrator
                )

                # Nouvelle vérification avant connexion
                current_administrator = (
                    get_authorized_principal(
                        form.get_user(),
                    )
                )

                if (
                    current_administrator is None
                    or current_administrator.pk
                    != administrator.pk
                    or current_administrator.session_version
                    != administrator.session_version
                ):

                    form.add_error(
                        None,
                        "La session administrative a changé. "
                        "Veuillez vous reconnecter.",
                    )

                    return self.form_invalid(form)

                # Connexion standard Django
                response = super().form_valid(form)

                # Enregistrement de la version validée,
                # jamais d'une nouvelle version récupérée
                # après la connexion.
                self.request.session[
                    ADMINISTRATOR_ID_SESSION_KEY
                ] = administrator.pk

                self.request.session[
                    ADMIN_SESSION_VERSION_KEY
                ] = administrator.session_version

                return response


        context = {

            **self.each_context(request),

            "title": "Connexion administrative",

            "subtitle": None,

            "app_path": request.get_full_path(),

            "username": (
                request.user.get_username()
                if request.user.is_authenticated
                else ""
            ),

            **(extra_context or {}),
        }

        request.current_app = self.name

        return SecureAdminLoginView.as_view(

            extra_context=context,

            next_page=reverse(
                "admin:index",
                current_app=self.name,
            ),

        )(request)


    # ========================================================
    # 3. INTERDICTION DU CHANGEMENT DE MOT DE PASSE
    # ========================================================

    def password_change(self, request, extra_context=None):
        """
        Le mot de passe du principal ne peut pas
        être modifié depuis Django Admin.
        """

        return HttpResponseForbidden(
            "La gestion du mot de passe de "
            "l'administrateur principal est "
            "exclusivement réservée au VPS."
        )


    # ========================================================
    # 4. INTERDICTION DE LA PAGE DE CONFIRMATION
    # ========================================================

    def password_change_done(
        self,
        request,
        extra_context=None,
    ):

        return HttpResponseForbidden(
            "Cette opération administrative "
            "n'est pas autorisée."
        )


