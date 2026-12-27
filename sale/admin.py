# sale/admin.py

from django.contrib import admin

from sale.models import (Client, Facture, ModePaiement, Paiement,
                         PaiementLigne, Vente, VenteProduit)

# ============================================================
# 1. PROTECTION DES DONNÉES FINANCIÈRES
# ============================================================

class FinancialReadOnlyMixin:
    """
    Empêche les modifications directes des opérations
    financières depuis Django Admin.

    Les opérations doivent passer par les services métier.
    """

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


# ============================================================
# 2. CLIENT
# ============================================================

@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):

    list_display = (
        "id",
        "nom",
        "prenom",
        "telephone",
    )

    search_fields = (
        "nom",
        "prenom",
        "telephone",
    )

    list_per_page = 50


# ============================================================
# 3. VENTE
# ============================================================

@admin.register(Vente)
class VenteAdmin(
    FinancialReadOnlyMixin,
    admin.ModelAdmin,
):

    list_display = (
        "id",
        "numero_vente",
        "client_full_name",
        "created_at",
        "montant_total",
    )

    search_fields = (
        "numero_vente",
        "client__nom",
        "client__prenom",
        "client__telephone",
    )

    list_select_related = (
        "client",
    )

    list_per_page = 50

    ordering = ("-created_at",)

    @admin.display(
        ordering="client__nom",
        description="Client",
    )
    def client_full_name(self, obj):

        client = obj.client

        if not client:
            return "—"

        return (
            f"{client.prenom or ''} "
            f"{client.nom or ''}"
        ).strip() or "—"


# ============================================================
# 4. PRODUITS VENDUS
# ============================================================

@admin.register(VenteProduit)
class VenteProduitAdmin(
    FinancialReadOnlyMixin,
    admin.ModelAdmin,
):

    list_display = (
        "id",
        "produit_col",
        "quantite",
        "poids_unitaire_vente",
        "prix_vente_grammes",
        "remise",
        "montant_ht",
        "montant_total",
        "client_full_name",
        "numero_vente",
    )

    search_fields = (
        "vente__numero_vente",
        "vente__client__nom",
        "vente__client__prenom",
        "produit_line__produit__nom",
        "produit_line__produit__sku",
    )

    list_select_related = (
        "vente",
        "vente__client",
        "produit_line",
        "produit_line__produit",
    )

    list_per_page = 50

    ordering = ("-id",)

    @admin.display(
        ordering="vente__numero_vente",
        description="N° vente",
    )
    def numero_vente(self, obj):

        vente = obj.vente

        return (
            vente.numero_vente or "—"
            if vente
            else "—"
        )

    @admin.display(
        ordering="vente__client__nom",
        description="Client",
    )
    def client_full_name(self, obj):

        vente = obj.vente

        if not vente or not vente.client:
            return "—"

        client = vente.client

        return (
            f"{client.prenom or ''} "
            f"{client.nom or ''}"
        ).strip() or "—"

    @admin.display(
        ordering="produit_line__produit__nom",
        description="Produit",
    )
    def produit_col(self, obj):

        produit_line = obj.produit_line

        if not produit_line:
            return "—"

        produit = produit_line.produit

        if not produit:
            return "—"

        return produit.nom or str(produit)


# ============================================================
# 5. LIGNES DE PAIEMENT INLINE
# ============================================================

class PaiementLigneInline(
    FinancialReadOnlyMixin,
    admin.TabularInline,
):

    model = PaiementLigne

    extra = 0

    can_delete = False

    fields = (
        "mode_paiement",
        "montant_paye",
        "reference",
        "compte_depot",
        "transaction_depot",
    )

    readonly_fields = fields

    show_change_link = True


# ============================================================
# 6. FACTURES ET PROFORMAS
# ============================================================

@admin.register(Facture)
class FactureAdmin(
    FinancialReadOnlyMixin,
    admin.ModelAdmin,
):

    list_display = (
        "numero_document_col",
        "vente",
        "bijouterie",
        "type_facture",
        "montant_total",
        "total_paye_col",
        "reste_a_payer_col",
        "status",
        "date_creation",
        "date_emission",
        "est_reglee_col",
        "is_locked",
    )

    list_filter = (
        "status",
        "type_facture",
        "bijouterie",
        "date_creation",
        "date_emission",
        "is_locked",
    )

    search_fields = (
        "numero_facture",
        "numero_proforma",
        "uuid",
        "vente__numero_vente",
        "vente__client__nom",
        "vente__client__prenom",
        "vente__client__telephone",
    )

    readonly_fields = (
        "uuid",
        "numero_document_col",
        "numero_proforma",
        "numero_facture",
        "date_creation",
        "date_emission",
        "total_paye_col",
        "reste_a_payer_col",
        "est_reglee_col",
        "integrity_hash",
        "signed_at",
        "is_locked",
        "locked_at",
        "stock_consumed",
    )

    list_select_related = (
        "vente",
        "bijouterie",
    )

    list_per_page = 50

    ordering = ("-date_creation", "-id")

    date_hierarchy = "date_creation"

    # ========================================================
    # NUMÉRO DU DOCUMENT COURANT
    # ========================================================

    @admin.display(description="N° document")
    def numero_document_col(self, obj):

        return obj.numero_document or "—"

    # ========================================================
    # TOTAL PAYÉ
    # ========================================================

    @admin.display(description="Total payé")
    def total_paye_col(self, obj):

        return obj.total_paye

    # ========================================================
    # RESTE À PAYER
    # ========================================================

    @admin.display(description="Reste à payer")
    def reste_a_payer_col(self, obj):

        return obj.reste_a_payer

    # ========================================================
    # FACTURE RÉGLÉE
    # ========================================================

    @admin.display(
        description="Réglée",
        boolean=True,
    )
    def est_reglee_col(self, obj):

        return obj.est_reglee()


# ============================================================
# 7. PAIEMENTS
# ============================================================

@admin.register(Paiement)
class PaiementAdmin(
    FinancialReadOnlyMixin,
    admin.ModelAdmin,
):

    list_display = (
        "id",
        "numero_document_col",
        "montant_total_paye",
        "cashier",
        "created_by",
        "date_paiement",
    )

    list_filter = (
        "date_paiement",
        "cashier",
        "facture__bijouterie",
    )

    search_fields = (
        "facture__numero_facture",
        "facture__numero_proforma",
        "facture__vente__numero_vente",
        "facture__vente__client__nom",
        "facture__vente__client__prenom",
        "facture__vente__client__telephone",
        "created_by__username",
    )

    readonly_fields = (
        "date_paiement",
        "montant_total_paye",
        "numero_document_col",
    )

    list_select_related = (
        "facture",
        "cashier",
        "created_by",
    )

    inlines = [
        PaiementLigneInline,
    ]

    list_per_page = 50

    ordering = ("-date_paiement", "-id")

    date_hierarchy = "date_paiement"

    @admin.display(description="N° document")
    def numero_document_col(self, obj):

        facture = obj.facture

        if not facture:
            return "—"

        return facture.numero_document or "—"


# ============================================================
# 8. LIGNES DE PAIEMENT
# ============================================================

@admin.register(PaiementLigne)
class PaiementLigneAdmin(
    FinancialReadOnlyMixin,
    admin.ModelAdmin,
):

    list_display = (
        "id",
        "paiement",
        "numero_document_col",
        "mode_paiement",
        "montant_paye",
        "reference",
        "compte_depot",
        "transaction_depot",
    )

    list_filter = (
        "mode_paiement",
        "paiement__facture__bijouterie",
    )

    search_fields = (
        "paiement__facture__numero_facture",
        "paiement__facture__numero_proforma",
        "paiement__facture__vente__numero_vente",
        "mode_paiement__nom",
        "mode_paiement__code",
        "reference",
    )

    list_select_related = (
        "paiement",
        "paiement__facture",
        "mode_paiement",
        "compte_depot",
        "transaction_depot",
    )

    list_per_page = 50

    ordering = ("-id",)

    @admin.display(description="N° document")
    def numero_document_col(self, obj):

        paiement = obj.paiement

        if not paiement or not paiement.facture:
            return "—"

        return (
            paiement.facture.numero_document
            or "—"
        )


# ============================================================
# 9. MODES DE PAIEMENT
# ============================================================

@admin.register(ModePaiement)
class ModePaiementAdmin(admin.ModelAdmin):

    list_display = (
        "id",
        "nom",
        "code",
        "active",
        "est_mode_depot",
        "necessite_reference",
        "ordre_affichage",
    )

    list_filter = (
        "active",
        "est_mode_depot",
        "necessite_reference",
    )

    search_fields = (
        "nom",
        "code",
    )

    list_editable = (
        "active",
        "ordre_affichage",
    )

    ordering = (
        "ordre_affichage",
        "id",
    )

    list_per_page = 50