# userauths/urls_staff.py

from django.urls import path

from userauths.views import (StaffLoginView, StaffLogoutView, StaffProfileView,
                             StaffTokenRefreshView, StaffValidateTokenView)

app_name = "auth_staff"


urlpatterns = [

    # ========================================================
    # 1. CONNEXION STAFF
    # ========================================================

    path(
        "login/",
        StaffLoginView.as_view(),
        name="login",
    ),

    # ========================================================
    # 2. RENOUVELLEMENT JWT STAFF
    # ========================================================

    path(
        "refresh/",
        StaffTokenRefreshView.as_view(),
        name="refresh",
    ),

    # ========================================================
    # 3. DÉCONNEXION STAFF
    # ========================================================

    path(
        "logout/",
        StaffLogoutView.as_view(),
        name="logout",
    ),

    # ========================================================
    # 4. VALIDATION JWT STAFF
    # ========================================================

    path(
        "validate-token/",
        StaffValidateTokenView.as_view(),
        name="validate_token",
    ),

    # ========================================================
    # 5. PROFIL STAFF
    # ========================================================

    path(
        "profile/",
        StaffProfileView.as_view(),
        name="profile",
    ),
]

