# backend/pagination.py

from rest_framework.pagination import PageNumberPagination

# ============================================================
# PAGINATION STANDARD — COMMUNE À TOUTES LES APPLICATIONS
# ============================================================

class StandardPagination(PageNumberPagination):

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100
    page_query_param = "page"


# ============================================================
# COMPTE DÉPÔT — COMPATIBILITÉ AVEC LES VUES EXISTANTES
# ============================================================

class CompteDepotTransactionPagination(StandardPagination):
    pass


class ClientRechercheDepotPagination(StandardPagination):
    pass


class CompteDepotPagination(StandardPagination):
    pass


# ============================================================
# OPÉRATIONS FINANCIÈRES
# ============================================================

class OperationPaiementPagination(StandardPagination):
    pass