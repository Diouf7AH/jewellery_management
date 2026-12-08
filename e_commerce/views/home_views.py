# e_commerce/views/home_views.py

from django.db.models import Q
from django.utils import timezone
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from e_commerce.models import EcommerceBanner
from e_commerce.selectors.home import get_active_header, get_active_top_bar
from e_commerce.selectors.produits import get_ecommerce_produits
from e_commerce.serializers import (EcommerceHeaderPublicSerializer,
                                    EcommerceHomeQuerySerializer,
                                    EcommerceHomeSerializer,
                                    EcommerceTopBarPublicSerializer)

# ============================================================
# TOP BAR PUBLIQUE
# ============================================================
# ============================================================
# PAGE D'ACCUEIL E-COMMERCE
# ============================================================


# ============================================================
# TOP BAR — CONSULTATION PUBLIQUE
# ============================================================
 

# ============================================================
# HEADER — CONSULTATION PUBLIQUE
# ============================================================
