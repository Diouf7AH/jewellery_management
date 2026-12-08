# userauths/urls_public.py

from django.urls import path

from userauths.views import (PublicLoginView, PublicLogoutView,
                             PublicProfileView, PublicRegistrationView,
                             PublicTokenRefreshView, PublicValidateTokenView)

app_name = "auth_public"


urlpatterns = [

    # ========================================================
    # 1. INSCRIPTION PUBLIC
    # ========================================================

    path(
        "register/",
        PublicRegistrationView.as_view(),
        name="register",
    ),

    # ========================================================
    # 2. CONNEXION PUBLIC
    # ========================================================

    path(
        "login/",
        PublicLoginView.as_view(),
        name="login",
    ),

    # ========================================================
    # 3. RENOUVELLEMENT JWT PUBLIC
    # ========================================================

    path(
        "refresh/",
        PublicTokenRefreshView.as_view(),
        name="refresh",
    ),

    # ========================================================
    # 4. DÉCONNEXION PUBLIC
    # ========================================================

    path(
        "logout/",
        PublicLogoutView.as_view(),
        name="logout",
    ),

    # ========================================================
    # 5. VALIDATION JWT PUBLIC
    # ========================================================

    path(
        "validate-token/",
        PublicValidateTokenView.as_view(),
        name="validate_token",
    ),

    # ========================================================
    # 6. PROFIL PUBLIC
    # ========================================================

    path(
        "profile/",
        PublicProfileView.as_view(),
        name="profile",
    ),
]

