# backend/swagger.py

from drf_yasg import openapi

# ============================================================
# INFORMATIONS DE L'API RIO-GOLD
# ============================================================

api_info = openapi.Info(
    title="Rio Gold API",

    default_version="v1",

    description="API Rio Gold ERP",

    contact=openapi.Contact(
        email="lamzooo555@gmail.com",
    ),

    license=openapi.License(
        name="MIT License",
    ),
)
