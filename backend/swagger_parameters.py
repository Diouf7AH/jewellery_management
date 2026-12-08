# backend/swagger_parameters.py

from drf_yasg import openapi

# ============================================================
# CLÉ D'IDEMPOTENCE
# ============================================================

IDEMPOTENCY_KEY_PARAMETER = openapi.Parameter(
    name="Idempotency-Key",
    in_=openapi.IN_HEADER,
    description=(
        "Clé UUID unique permettant d'éviter "
        "la double exécution d'une opération."
    ),
    type=openapi.TYPE_STRING,
    format=openapi.FORMAT_UUID,
    required=True,
)

