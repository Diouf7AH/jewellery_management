# userauths/password_reset_urls.py

from django.urls import path

from userauths.password_reset_views import (SecureResetPasswordConfirm,
                                            SecureResetPasswordRequestToken,
                                            SecureResetPasswordValidateToken)

app_name = "password_reset"


urlpatterns = [

    # ========================================================
    # 1. DEMANDE DE RÉINITIALISATION DU MOT DE PASSE
    # ========================================================

    path(
        "",
        SecureResetPasswordRequestToken.as_view(),
        name="reset-password-request",
    ),

    # ========================================================
    # 2. VALIDATION DU TOKEN DE RÉINITIALISATION
    # ========================================================

    path(
        "validate_token/",
        SecureResetPasswordValidateToken.as_view(),
        name="reset-password-validate",
    ),

    # ========================================================
    # 3. CONFIRMATION DU NOUVEAU MOT DE PASSE
    # ========================================================

    path(
        "confirm/",
        SecureResetPasswordConfirm.as_view(),
        name="reset-password-confirm",
    ),
]


