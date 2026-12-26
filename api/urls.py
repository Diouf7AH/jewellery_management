# backend/api/urls.py
from django.urls import include, path

from administration import views as admin_views
from api import views as api_views
from compte_depot import views as compte_depot_views
from e_commerce.views.administration.catalogue_views import (
    EcommerceProduitListCreateView, EcommerceProduitManageView)
from e_commerce.views.administration.home_views import (
    EcommerceAvantageListCreateView, EcommerceAvantageManageView,
    EcommerceBannerListCreateView, EcommerceBannerManageView,
    EcommerceCategorieListCreateView, EcommerceCategorieManageView,
    EcommerceHeaderManageView, EcommerceTopBarManageView)
# from e_commerce.views.catalogue_views import (
#     EcommerceProduitDetailView, EcommerceProduitHistoriqueListView,
#     EcommerceProduitListView)
# from e_commerce.views.home_views import (EcommerceAvantageListView,
#                                          EcommerceBannerListView,
#                                          EcommerceCategorieListView,
#                                          EcommerceHeaderView,
#                                          EcommerceHomeView,
#                                          EcommerceTopBarView)
from finance import views as finance_views
from inventory import views as inv_views
from order import views as order_views
from purchase import views as achat_views
from reparation import views as reparation_views
# Vente, achat, stock
from sale import views as sale_views
from staff import views as staff_views
from stock import views as stock_views
from stock_matiere_premiere import views as stock_matiere_premiere_views
# Produits & structure
from store import views as store_views
# Authentification
from userauths import views as userauths_views
from vendor import views as vendor_views

# ============================================================
# VUES PUBLIQUES — PAGE D'ACCUEIL
# ============================================================


# ============================================================
# VUES PUBLIQUES — CATALOGUE
# ============================================================


# ============================================================
# ADMINISTRATION — PAGE D'ACCUEIL
# ============================================================


# ============================================================
# ADMINISTRATION — CATALOGUE
# ============================================================



# ============================================================
# E-COMMERCE — PUBLIC
# ============================================================


# ============================================================
# E-COMMERCE — ADMINISTRATION
# ============================================================


urlpatterns = [
    
    # Store API Endpoints
    # path('', userauths_views.getRoutes),
    
    # Liste des administrateurs
    path("administrateurs/list/",admin_views.AdministratorListAPIView.as_view(),name="administrator_list",),
    # Détail d'un administrateur
    path("administrateurs/detail/<int:pk>/",admin_views.AdministratorDetailAPIView.as_view(),name="administrator_detail",),
    # Création d'un administrateur secondaire
    path("administrateurs/create/",admin_views.AdministratorCreateAPIView.as_view(),name="administrator_create",),
    # Modification d'un administrateur secondaire
    path("administrateurs/update/<int:pk>/",admin_views.AdministratorUpdateAPIView.as_view(),name="administrator_update",),
    # Désactivation d'un administrateur secondaire
    path("administrateurs/deactivate/<int:pk>/", admin_views.AdministratorDeactivateAPIView.as_view(),name="administrator_deactivate",),
    # Réactivation d'un administrateur secondaire
    path("administrateurs/reactivate/<int:pk>/",admin_views.AdministratorReactivateAPIView.as_view(),name="administrator_reactivate",),
    # Réinitialisation du mot de passe d'un secondaire
    path("administrateurs/password/<int:pk>/",admin_views.AdministratorPasswordAPIView.as_view(),name="administrator_password",),
    # ========================================================
    # 2. CENTRE DE SÉCURITÉ
    # ========================================================
    # Consultation de l'état de sécurité
    path("security/status/",admin_views.AdminSecurityStateAPIView.as_view(),name="security_status",),
    # Consultation du journal de sécurité
    path("security/logs/",admin_views.AdminAuditLogListAPIView.as_view(),name="security_logs",),

        # ========================================================
    # AUTHENTIFICATION STAFF
    # ========================================================

    path(
        "auth/",
        include("userauths.urls_staff"),
    ),

    # ========================================================
    # AUTHENTIFICATION PUBLIC
    # ========================================================

    path(
        "public/auth/",
        include("userauths.urls_public"),
    ),

    # ========================================================
    # CONFIRMATION EMAIL
    # ========================================================

    path(
        "auth/resend-verification/",
        userauths_views.ResendVerificationEmailView.as_view(),
        name="resend-verification",
    ),

    path(
        "verify-email/",
        userauths_views.EmailVerificationView.as_view(),
        name="verify-email",
    ),

    # ========================================================
    # GESTION DES UTILISATEURS
    # ========================================================

    path(
        "user/list",
        userauths_views.UsersView.as_view(),
        name="users_list",
    ),

    path(
        "user/<int:pk>",
        userauths_views.UserDetailUpdateView.as_view(),
        name="detail",
    ),

    # ========================================================
    # GESTION DES RÔLES
    # ========================================================

    path(
        "role/list",
        userauths_views.ListRolesAPIView.as_view(),
        name="list-roles",
    ),

    path(
        "role/create",
        userauths_views.CreateRoleAPIView.as_view(),
        name="create-role",
    ),

    path(
        "role/get-one/<int:pk>",
        userauths_views.GetOneRoleAPIView.as_view(),
        name="get-one-role",
    ),

    path(
        "role/update/<int:pk>",
        userauths_views.UpdateRoleAPIView.as_view(),
        name="update-role",
    ),

    path(
        "role/delete/<int:pk>",
        userauths_views.DeleteRoleAPIView.as_view(),
        name="delete-role",
    ),

    # ========================================================
    # CONSULTATION ADMINISTRATIVE DES PROFILS
    # ========================================================

    path(
        "profiles/<int:user_id>",
        userauths_views.ProfileDetailAdminView.as_view(),
        name="profile-detail-admin",
    ),

    # ========================================================
    # RÉINITIALISATION SÉCURISÉE DU MOT DE PASSE
    # ========================================================

    path(
        "password_reset/",
        include("userauths.password_reset_urls"),
    ),

    # ============================================================
    # PROFILS PERSONNELS
    # ============================================================

    # STORE
    
    #Bijouterie
    path('bijouterie/list', store_views.BijouterieListAPIView.as_view(), name='bijouterie_list'),
    path('bijouterie/create', store_views.BijouterieCreateAPIView.as_view(), name='bijouterie_create'),
    path('bijouterie/update/<int:pk>', store_views.BijouterieUpdateAPIView.as_view(), name='bijouterie_update'),
    path('bijouterie/delete/<int:pk>', store_views.BijouterieDeleteAPIView.as_view(), name='bijouterie_delete'),
    #Categorie
    path('categorie/list', store_views.CategorieListAPIView.as_view(), name='categorie-list'),
    path('categorie/create', store_views.CategorieCreateAPIView.as_view(), name='categorie-create'),
    # path('categorie/update-par-nom/<str:nom>', store_views.CategorieUpdateAPIView.as_view(), name='update_categorie_par_nom'),
    path(
        'categorie/update/<int:pk>',
        store_views.CategorieUpdateAPIView.as_view(),
        name='categorie_put',
    ),
    path('categorie/delete/<int:pk>', store_views.CategorieDeleteAPIView.as_view(), name='categorie_delete'),
    # Purete
    path('purete/list', store_views.PureteListAPIView.as_view(), name='purete_list'),
    path('purete/create', store_views.PureteCreateAPIView.as_view(), name='purete_create'),
    path('purete/update/<int:pk>', store_views.PureteUpdateAPIView.as_view(), name='purity_update'),
    path('purete/delete/<int:pk>', store_views.PureteDeleteAPIView.as_view(), name='purety_Delete'),
    # Marque
    path('marque-purete/list', store_views.ListMarquePureteView.as_view(), name='list-marque-purete'),
    path('marque-purete/history-prix', store_views.MarquePureteHistoryListView.as_view(), name='marque-purete-history-prix'),
    # path('marque/create', store_views.MarqueCreateAPIView.as_view(), name='marque_create'),
    path("marque/marque-puretes", store_views.CreateMarquePureteView.as_view(), name="create-marque-puretes"),
    path('marque/update/<int:pk>', store_views.MarqueUpdateAPIView.as_view(), name='marque_update'),
    path('marque/delete/<int:pk>', store_views.MarqueDeleteAPIView.as_view(), name='marque_delete'),
    # Model
    path('modele/list', store_views.ModeleListAPIView.as_view(), name='modele_list'),
    path('modele/create', store_views.ModeleCreateAPIView.as_view(), name='modele_create'),
    path('modele/update/<int:pk>', store_views.ModeleUpdateAPIView.as_view(), name='modele_put'),
    path('modele/delete/<int:pk>', store_views.ModeleDeleteAPIView.as_view(), name='modele_delete'),

    # Produit
    path('produit/list', store_views.ProduitListAPIView.as_view(), name='produit_list'),
    # path("produits/recherche-sku/",store_views.ProduitRechercheSKUAPIView.as_view(),name="produit-recherche-sku",),
    path(
        'produit/detail/<int:pk>',
        store_views.ProduitGetOneAPIView.as_view(),
        name='produit-detail-id',
    ),
    # path(
    #     'produit/<slug:slug>',
    #     store_views.ProduitDetailSlugView.as_view(),
    #     name='produit-detail-slug',
    # ),
    path(
        'prix/evolution-graphique',
        store_views.MarquePuretePrixEvolutionView.as_view(),
        name='prix-evolution-graphique',
    ),
    path("produits/recherche/",store_views.ProduitRechercheView.as_view(),name="produit-recherche",),
    path("produits/recherche-qr/", store_views.ProduitRechercheQRView.as_view(),name="produit-recherche-qr",),
    # Création d'un produit
    path("produit/create",store_views.ProduitCreateAPIView.as_view(),name="produit_create",),
    path('produit/update/<int:pk>', store_views.ProduitUpdateAPIView.as_view(), name='produit_update'),
    path('produit/delete/<int:pk>', store_views.ProduitDeleteAPIView.as_view(), name='produit_delete'),
    # path('gallery/by-produit/', store_views.GetGalleryByProduitAPIView.as_view(), name='get-gallery-by-produit'),
    # path('produit/recent-list', store_views.ProduitRecentListAPIView.as_view(), name='produit-recent-list'),
    
    # path('produit/export/qr-codes/', store_views.ExportQRCodeExcelAPIView.as_view(), name='export-qr-codes'),
    # path('api/produits/<int:pk>/qrcode/', ProduitQRCodeView.as_view(), name='produit-qrcode'),
    path("produit/<slug:slug>", store_views.ProduitDetailSlugView.as_view(), name="produit-detail-slug"),    
    path("prix/evolution", store_views.MarquePuretePriceEvolutionView.as_view(), name="prix-evolution"),
    path("prix/history", store_views.MarquePuretePrixHistoryListView.as_view(), name="prix-history"),
    path("prix/history/<int:history_id>/rollback", store_views.MarquePuretePriceRollbackView.as_view(), name="prix-history-rollback"),
    path("prix/compare-dates", store_views.MarquePuretePriceCompareDatesView.as_view(), name="prix-compare-dates"),
    
    # END STORE
    
    #FOURNISEUR
    path(
    "fournisseur/recherche",achat_views.purchase_views.FournisseurRechercheAPIView.as_view(),name="fournisseur_recherche",),
    path('fournisseur/get-one/<int:pk>', achat_views.FournisseurGetView.as_view(), name='fournisseur_get_one'),
    path('fournisseur/update/<int:pk>', achat_views.FournisseurUpdateView.as_view(), name='fournisseur_update_one'),
    path('fournisseur/list', achat_views.FournisseurListView.as_view(), name='fournisseur-list'),
    
    # ACHAT
    path("achat/liste", achat_views.AchatListView.as_view(), name="achat-list"),
    path('achat/get-one-achat/<int:pk>', achat_views.AchatProduitGetOneView.as_view(), name='get_achat_produit'),
    # path("achat/lots/", achat_views.LotListView.as_view(), name="lots-list"),
    path("achat/lots/<int:pk>", achat_views.LotDetailView.as_view(), name="lot-detail"),
    path("achat/arrivage", achat_views.ArrivageCreateView.as_view(), name="arrivage-create"),
    path("achat/lots", achat_views.LotListView.as_view(), name="lot-list"),
    path("achat/arrivage/<int:lot_id>/meta", achat_views.ArrivageMetaUpdateView.as_view(), name="arrivage-meta-update"),
    # path("etiquettes/lot/<str:numero_lot>/",achat_views.LotEtiquettesZIPView.as_view(),name="etiquettes-lot",),
    path("lots/<str:numero_lot>/etiquettes/",achat_views.LotEtiquettesListAPIView.as_view(),name="lot-etiquettes-list",),
    path("lots/<str:numero_lot>/etiquettes/<int:numero_ligne>/download/",achat_views.LotEtiquetteDownloadAPIView.as_view(),name="lot-etiquette-download",),
    path("etiquettes/<uuid:uuid>/",achat_views.EtiquetteDetailAPIView.as_view(),name="etiquette-detail",),
    path("achat/dashboard", achat_views.AchatDashboardView.as_view(), name="achat-dashboard"),
    
    path("stocks/magasin/produits-disponibles/", stock_views.MagasinProduitDisponibleListView.as_view(),name="magasin-produits-disponibles",),
    # path("stocks/assign/vendor/",stock_views.BijouterieToVendorAssignmentView.as_view(),name="magasin-to-vendor-assignment",),
    path("stocks/bijouterie/affecter-vendeur/",stock_views.BijouterieToVendorAssignmentView.as_view(),name="stock-bijouterie-affecter-vendeur",),
    
    
    # INVENTORY
    # Journal des mouvements d'inventaire
    path("inventory/movements", inv_views.InventoryMovementListView.as_view(), name="inventory-movement-list"),
    path("inventory/adjustment/",inv_views.InventoryAdjustmentView.as_view(),name="inventory-adjustment",),
    # path("inventory/movements/export/", inv_views.InventoryMovementExportXlsxView.as_view(), name="inventory_movement_export_xlsx"),
    # path("inventory/table-per-bijouterie/", inv_views.InventoryMovementTablePerBijouterieView.as_view(),name="table-per-bijouterie",),
    # 🔹 V3 combinée : inventaire bijouterie + vendor (par produit)
    # path("inventory/bijouterie-vendor/", inv_views.InventoryBijouterieVendorTableView.as_view(),name="bijouterie-vendor-table",),
    # 🔹 Stats d’allocations par vendor / année
    # path("inventory/vendors/<int:vendor_id>/allocations/", inv_views.VendorAllocationStatsView.as_view(),name="vendor-allocation-stats",),
    path("inventory/produit-lines", inv_views.ProduitLineWithInventoryListView.as_view(),name="produit-line-with-inventory-list",),
    path("inventory/bijouteries", inv_views.InventoryBijouterieView.as_view(),name="inventory-summary-bijouteries",),
    path("inventory/vendors",inv_views.InventoryVendorView.as_view(),name="inventory-summary-vendors",),
    # END INVENTORY
    
    # staff
    # path('staff/add-staff', staff_views.CreateStaffMemberView.as_view(), name='add_staff'),
    # path("staff/<int:staff_id>/update", staff_views.UpdateStaffView.as_view(), name="staff-update"),
    path("staff/create", staff_views.CreateStaffView.as_view(), name="staff-c"),
    path("staff/<int:staff_id>/update", staff_views.UpdateStaffView.as_view(), name="staff-u"),
    path("staff/list", staff_views.ListStaffView.as_view(), name="staff"),
    path("staff/<str:role>/<int:staff_id>", staff_views.StaffDetailView.as_view(), name="staff-d"),
    path("staff/dashboard", staff_views.StaffDashboardView.as_view(), name="staff-dashboard"),
    path("manager/dashboard/", staff_views.ManagerDashboardView.as_view(),name="manager-dashboard",),
    path("cashier/dashboard/", staff_views.CashierDashboardView.as_view(),name="cashier-dashboard",),
    
    path("scan-qr/",vendor_views.VendorScanQRCodeAPIView.as_view(),name="vendor-scan-qr",),
    path("produits/recherche-sku/",vendor_views.RechercheLotsParSKUAPIView.as_view(),name="recherche_lots_sku",),
    path('vendor/stock-vendor', vendor_views.VendorStockView.as_view(), name='Vendor-stock'),
    path("vendor/dashboard/",vendor_views.VendorDashboardView.as_view(),name="vendor-dashboard",),
    # END VENDOR
    
    
    

    
    # SALE
    path('vente/add-vente', sale_views.VenteProduitCreateView.as_view(), name='creation-vente'),
    path("prestations/create/", sale_views.PrestationCreateAPIView.as_view(),name="prestation-create",),
    path("prestations/list/",sale_views.PrestationListAPIView.as_view(),name="prestation-list",),
    path("prestations/paiement/",sale_views.PaiementPrestationAPIView.as_view(),name="paiement_prestation",),
    # PDF
    path("factures/<str:numero_facture>/ticket-58mm/",sale_views.TicketProforma58mmView.as_view(),name="ticket-proforma-58mm",),
    path("factures/<str:numero_facture>/ticket-paiement-80mm/",sale_views.TicketPaiement80mmESCPosView.as_view(),name="ticket-paiement-80mm",),
    # path("factures/<str:numero_facture>/pdf-a5-portrait/", sale_views.FactureA5PortraitView.as_view(),name="facture-a5-portrait",),
    path("factures/<uuid:uuid>/pdf-a5-portrait/",sale_views.FactureA5PortraitView.as_view(),name="facture-a5-portrait",),
    # path("factures/<str:numero_facture>/facture-a5/",sale_views.FactureA5PortraitView.as_view(),name="facture-a5-portrait",),
    path('vente/list-produit', sale_views.VenteListAPIView.as_view(), name='vente-produit-list'),
    # path('vente/rapport-mensuel/', sale_views.RapportVentesMensuelAPIView.as_view(), name='rapport-ventes-mensuel'),
    path("ventes/<int:vente_id>/update", sale_views.UpdateVenteProduitView.as_view(), name="vente-update"),
    path("ventes/<int:vente_id>/cancel-proforma", sale_views.CancelProformaVenteView.as_view(), name="vente-cancel-proforma"),
    path("ventes/<int:vente_id>/retour", sale_views.RetourVenteProduitView.as_view(), name="vente-retour"),
    # path('facture/recherche-facture/<str:numero_facture>', sale_views.RechercherFactureView.as_view(), name='Recherche-facture-par-numero'),
    path('facture/List-factures-payees', sale_views.ListFacturePayeesView.as_view(), name='list-factures-payées'),
    path("facture/List-factures-a-payer", sale_views.ListFacturesAPayerView.as_view(),name="list_factures_a_payer",),
    # path("factures/<uuid:uuid>/download/",sale_views.FactureDownloadAPIView.as_view(),name="facture-download",),
    # path('facture/paiement-facture/<str:facture_numero>', sale_views.PaiementFactureView.as_view(), name='Paiement-facture-par-numero'),
    # path("factures/paiement", sale_views.PaiementFactureMultiModeView.as_view(),name="paiement-facture-multi-mode",),
    path("factures/paiement",sale_views.PaiementFactureMultiModeView.as_view(),name="paiement-facture-multi-mode",),
    path("factures/export-comptable", sale_views.ExportComptableView.as_view(), name="export-comptable"),
    path("operations/a-payer/",sale_views.ListOperationsAPayerView.as_view(),name="operations-a-payer",),
    path("operations/payees/",sale_views.ListOperationsPayeesView.as_view(),name="operations-payees",),
    # path("ventes/<int:vente_id>/livraison/confirm/", sale_views.ConfirmerLivraisonView.as_view(), name="vente-confirmer-livraison"),
    # END STOCK
    
    # BANK
    # principal POS
    path("create-or-depot", compte_depot_views.CreateOrDepotCompteView.as_view()),
    # operations
    # path("depot/<str:numero_compte>", compte_depot_views.DepotView.as_view()),
    path("compte-depot/depot/", compte_depot_views.DepotView.as_view(), name="compte-depot-depot"),
    path("compte-depot/retrait/", compte_depot_views.RetraitView.as_view(), name="compte-depot-retrait"),
    # path("retrait/<str:numero_compte>", compte_depot_views.RetraitView.as_view()),
    # solde
    path("solde", compte_depot_views.GetSoldeAPIView.as_view()),
    # comptes
    # path("comptes", compte_depot_views.ListCompteDepotView.as_view()),
    # path("comptes/search", compte_depot_views.ListerTousComptesAPIView.as_view()),
    path("compte-depot/list/", compte_depot_views.ListerTousComptesAPIView.as_view(),name="compte_depot_list",),
    path("clients-compte-depot/recherche/",compte_depot_views.ClientRechercheDepotAPIView.as_view(),name="client_recherche_depot",),
    # transactions
    # path("transactions", compte_depot_views.ListerToutesCompteDepotTransactionsAPIView.as_view()),
    path("transactions/export-excel", compte_depot_views.ExportCompteDepotTransactionsExcelAPIView.as_view()),
    # path("compte-depot/soldes/export-excel/",compte_depot_views.ExportCompteDepotSoldesExcelAPIView.as_view(),name="compte-depot-soldes-export-excel",),
    # dashboard
    path("dashboard", compte_depot_views.CompteDepotDashboardAPIView.as_view()),
    # reçu POS 80mm
    path("transactions/<int:transaction_id>/receipt/80mm",compte_depot_views.CompteDepotTransactionReceipt80mmPDFAPIView.as_view()),
    # END BANK
    
    path("commandes/", order_views.CommandeClientListView.as_view(), name="commande-list"),
    path("commandes/create/", order_views.CommandeClientCreateView.as_view(), name="commande-create"),
    path("commandes/<int:pk>/", order_views.CommandeClientDetailView.as_view(), name="commande-detail"),

    path("commandes/<int:pk>/assigner-ouvrier/", order_views.CommandeAssignerOuvrierView.as_view(), name="commande-assigner-ouvrier"),
    path("commandes/<int:pk>/terminer/", order_views.CommandeTerminerView.as_view(), name="commande-terminer"),
    path("commandes/<int:pk>/payer-solde/", order_views.CommandePayerSoldeView.as_view(), name="commande-payer-solde"),
    path("commandes/<int:pk>/livrer/", order_views.CommandeLivrerView.as_view(), name="commande-livrer"),

    path("commandes/<int:pk>/bon-commande/", order_views.CommandeBonCommandePDFView.as_view(), name="commande-bon-commande-pdf"),
    path("commandes/dashboard/", order_views.CommandeDashboardView.as_view(), name="commande-dashboard"),
    # path('', include('userauths.urls')),
    # path('', include('store.urls')),
    # path('', include('stock.urls')),
    # path('', include('sale.urls')),
    
    
    # rachats-clients
    # path("dashboard-matiere-premiere",stock_matiere_premiere_views.DashboardMatierePremiereView.as_view(),name="dashboard-matiere-premiere",),
    # ///
    path("rachats-clients/create/",stock_matiere_premiere_views.RachatClientCreateView.as_view(),name="rachat-client-create",),
    path("rachats-clients/",stock_matiere_premiere_views.RachatClientListView.as_view(),name="rachat-client-list",),
    path("rachats-clients/<uuid:uuid>/cancel/",stock_matiere_premiere_views.CancelRachatClientView.as_view(),name="cancel-rachat-client",),
    path("rachats-clients/<uuid:uuid>/paiement/",stock_matiere_premiere_views.PaiementRachatClientView.as_view(),name="rachat-client-paiement",),
    path("rachats-clients/<uuid:uuid>/ticket-58mm/",stock_matiere_premiere_views.RachatClientTicket58mmPDFView.as_view(),name="rachat-client-ticket-58mm",),
    path("rachats-clients/<uuid:uuid>/attestation/",stock_matiere_premiere_views.RachatClientAttestationPDFView.as_view(),name="rachat-client-attestation",),
    path("rachats/<uuid:uuid>/reverse/",stock_matiere_premiere_views.ReverseRachatClientView.as_view(), name="reverse-rachat-client",),
    path("achats-rachats-matiere-premiere/<uuid:uuid>/",stock_matiere_premiere_views.AchatRachatMatierePremiereDetailView.as_view(),name="achat-rachat-matiere-premiere-detail",),
    path("achats-matiere-premiere/<uuid:uuid>/reverse/",stock_matiere_premiere_views.ReverseAchatMatierePremiereView.as_view(),name="reverse-achat-matiere-premiere",),
    # /////
    
    path("achats-fournisseurs/create",stock_matiere_premiere_views.AchatMatierePremiereCreateView.as_view(),name="achat-matiere-premiere-create",),
    # path("rachats-clients/<int:rachat_id>/fiche-pdf",stock_matiere_premiere_views.RachatClientFichePDFView.as_view(),name="rachat-client-fiche-pdf",),
    # path("rachats-clients/<int:rachat_id>/cancel/",stock_matiere_premiere_views.CancelRachatClientView.as_view(),name="rachat-client-cancel",),
    # path("achats-matiere/<int:achat_id>/cancel",stock_matiere_premiere_views.CancelAchatMatierePremiereView.as_view(),name="achat-matiere-cancel",)
    path("achats-rachats-matiere-premiere/",stock_matiere_premiere_views.AchatRachatMatierePremiereListView.as_view(),name="achat-rachat-matiere-premiere-list",),
    path("dashboard/achats-rachats-matiere-premiere/",stock_matiere_premiere_views.DashboardAchatRachatMatierePremiereView.as_view(),name="dashboard-achats-rachats-matiere-premiere",),
    path("raffinages/create/",stock_matiere_premiere_views.RaffinageCreateView.as_view(),name="raffinage-create",),
    path("export/dashboard-matiere-premiere/",stock_matiere_premiere_views.ExportDashboardMatierePremiereExcelView.as_view(),),
    
    #Depenses
    path("depenses/create/", finance_views.DepenseCreateView.as_view()),
    path("depenses/", finance_views.DepenseListView.as_view()),
    path("depenses/<int:depense_id>/cancel/", finance_views.CancelDepenseView.as_view()),
    path("depenses/dashboard/", finance_views.DepenseDashboardView.as_view()),
    path("depenses/export-excel/", finance_views.ExportDepensesExcelView.as_view()),
    
    #reparation
    path("reparation/list/",reparation_views.ReparationListAPIView.as_view(),name="reparation-list",),
    path(
        "client/recherche/",
        reparation_views.ReparationClientRechercheAPIView.as_view(),
        name="reparation_client_recherche",
    ),
    path("reparation/create/", reparation_views.ReparationCreateAPIView.as_view(),name="reparation_create",),
    path("reparation/<int:pk>/detail/",reparation_views.ReparationDetailAPIView.as_view(),name="reparation_detail",),
    path("reparation/<int:pk>/ticket-depot/", reparation_views.TicketDepotReparationAPIView.as_view(),name="reparation_ticket_depot",),
    path("reparation/<int:pk>/paiement/", reparation_views.PaiementReparationAPIView.as_view(),name="reparation_paiement",),
    path("reparation/<int:pk>/recu-paiement/",reparation_views.RecuPaiementReparationAPIView.as_view(),name="reparation_recu_paiement",),

    
    # # ========================================================
    # # 1. PUBLIC — PAGE D'ACCUEIL
    # # ========================================================

    # path(
    #     "home/",
    #     EcommerceHomeView.as_view(),
    #     name="ecommerce-home",
    # ),

    # path(
    #     "top-bar/",
    #     EcommerceTopBarView.as_view(),
    #     name="ecommerce-top-bar",
    # ),

    # path(
    #     "header/",
    #     EcommerceHeaderView.as_view(),
    #     name="ecommerce-header",
    # ),

    # path(
    #     "banners/",
    #     EcommerceBannerListView.as_view(),
    #     name="ecommerce-banners",
    # ),

    # path(
    #     "avantages/",
    #     EcommerceAvantageListView.as_view(),
    #     name="ecommerce-avantages",
    # ),

    # path(
    #     "categories/",
    #     EcommerceCategorieListView.as_view(),
    #     name="ecommerce-categories",
    # ),

    # # ========================================================
    # # 2. PUBLIC — CATALOGUE
    # # ========================================================

    # path(
    #     "produits/",
    #     EcommerceProduitListView.as_view(),
    #     name="ecommerce-produits-list",
    # ),

    # path(
    #     "produits/historique/",
    #     EcommerceProduitHistoriqueListView.as_view(),
    #     name="ecommerce-produits-historique",
    # ),

    # path(
    #     "produits/<slug:slug>/",
    #     EcommerceProduitDetailView.as_view(),
    #     name="ecommerce-produit-detail",
    # ),

    # ========================================================
    # 3. STAFF — TOP BAR
    # ========================================================

    path(
        "staff/top-bar/",
        EcommerceTopBarManageView.as_view(),
        name="ecommerce-top-bar-staff",
    ),

    # ========================================================
    # 4. STAFF — HEADER
    # ========================================================

    path(
        "staff/header/",
        EcommerceHeaderManageView.as_view(),
        name="ecommerce-header-staff",
    ),

    # ========================================================
    # 5. STAFF — BANNIÈRES
    # ========================================================

    path(
        "staff/banners/",
        EcommerceBannerListCreateView.as_view(),
        name="ecommerce-banners-staff",
    ),

    path(
        "staff/banners/<int:pk>/",
        EcommerceBannerManageView.as_view(),
        name="ecommerce-banner-detail-staff",
    ),

    # ========================================================
    # 6. STAFF — AVANTAGES
    # ========================================================

    path(
        "staff/avantages/",
        EcommerceAvantageListCreateView.as_view(),
        name="ecommerce-avantages-staff",
    ),

    path(
        "staff/avantages/<int:pk>/",
        EcommerceAvantageManageView.as_view(),
        name="ecommerce-avantage-detail-staff",
    ),

    # ========================================================
    # 7. STAFF — CATÉGORIES
    # ========================================================

    path(
        "staff/categories/",
        EcommerceCategorieListCreateView.as_view(),
        name="ecommerce-categories-staff",
    ),

    path(
        "staff/categories/<int:pk>/",
        EcommerceCategorieManageView.as_view(),
        name="ecommerce-categorie-detail-staff",
    ),

    # ========================================================
    # 8. ADMINISTRATION — PUBLICATION DES PRODUITS
    # ========================================================

    path(
        "administration/produits/",
        EcommerceProduitListCreateView.as_view(),
        name="ecommerce-admin-produits-list-create",
    ),

    path(
        "administration/produits/<int:pk>/",
        EcommerceProduitManageView.as_view(),
        name="ecommerce-admin-produit-manage",
    ),



    
]