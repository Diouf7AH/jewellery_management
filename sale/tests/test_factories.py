# sale/tests/test_factories.py

from decimal import Decimal

from django.test import TestCase

from sale.tests.factories import (create_client_depot, create_compte_depot,
                                  create_sale_environment)


class FactoriesTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.env = create_sale_environment(
            quantite_achetee=10,
            quantite_allouee=5,
        )

    # ========================================================
    # 1. VENDEUR
    # ========================================================

    def test_vendor(self):

        vendor = self.env["vendor"]

        self.assertTrue(vendor.verifie)

        self.assertTrue(vendor.user.is_active)

        self.assertTrue(
            vendor.user.is_email_verified
        )

        self.assertEqual(
            vendor.bijouterie_id,
            self.env["bijouterie"].pk,
        )

        self.assertEqual(
            vendor.user.role_name,
            "vendor",
        )

    # ========================================================
    # 2. CAISSIER
    # ========================================================

    def test_cashier(self):

        cashier = self.env["cashier"]

        self.assertTrue(cashier.verifie)

        self.assertEqual(
            cashier.user.role_name,
            "cashier",
        )

        self.assertEqual(
            cashier.bijouterie_id,
            self.env["bijouterie"].pk,
        )

    # ========================================================
    # 3. PRODUIT
    # ========================================================

    def test_produit(self):

        produit = self.env["produit"]

        self.assertTrue(produit.sku)

        self.assertTrue(produit.slug)

        self.assertEqual(
            produit.poids,
            Decimal("3.00"),
        )

        self.assertEqual(
            produit.purete.purete,
            "18",
        )

    # ========================================================
    # 4. ACHAT
    # ========================================================

    def test_achat(self):

        achat = self.env["achat"]

        achat.refresh_from_db()

        self.assertTrue(achat.numero_achat)

        self.assertEqual(
            achat.montant_total_ht,
            Decimal("1200000.00"),
        )

        self.assertEqual(
            achat.montant_total_ttc,
            Decimal("1200000.00"),
        )

    # ========================================================
    # 5. PRODUIT LINE
    # ========================================================

    def test_produit_line(self):

        ligne = self.env["produit_line"]

        self.assertEqual(
            ligne.quantite,
            10,
        )

        self.assertEqual(
            ligne.etat,
            "N",
        )

        self.assertEqual(
            ligne.numero_ligne_lot,
            1,
        )

        self.assertEqual(
            ligne.poids_unitaire_achat,
            Decimal("3.00"),
        )

    # ========================================================
    # 6. STOCK MAGASIN
    # ========================================================

    def test_stock_magasin(self):

        stock = self.env["stock"]

        self.assertEqual(
            stock.en_stock,
            5,
        )

        self.assertTrue(stock.stock_key)

    # ========================================================
    # 7. STOCK VENDEUR
    # ========================================================

    def test_vendor_stock(self):

        stock = self.env["vendor_stock"]

        self.assertEqual(
            stock.quantite_allouee,
            5,
        )

        self.assertEqual(
            stock.quantite_vendue,
            0,
        )

        self.assertEqual(
            stock.quantite_disponible,
            5,
        )

    # ========================================================
    # 8. COHERENCE DES QUANTITES
    # ========================================================

    def test_coherence_stock(self):

        ligne = self.env["produit_line"]

        stock = self.env["stock"]

        vendor_stock = self.env["vendor_stock"]

        self.assertEqual(
            stock.en_stock
            + vendor_stock.quantite_disponible,
            ligne.quantite,
        )

    # ========================================================
    # 9. CLIENT COMMERCIAL
    # ========================================================

    def test_client(self):

        client = self.env["client"]

        self.assertTrue(
            client.bijouteries.filter(
                pk=self.env["bijouterie"].pk
            ).exists()
        )

    # ========================================================
    # 10. COMPTE DEPOT
    # ========================================================

    def test_compte_depot(self):

        client = create_client_depot(
            bijouterie=self.env["bijouterie"],
        )

        compte = create_compte_depot(
            client=client,
            created_by=self.env["cashier_user"],
        )

        self.assertTrue(compte.numero_compte)

        self.assertEqual(
            compte.solde,
            Decimal("0.00"),
        )

        self.assertEqual(
            compte.client_id,
            client.pk,
        )

    # ========================================================
    # 11. MODES DE PAIEMENT
    # ========================================================

    def test_modes_paiement(self):

        self.assertEqual(
            self.env["cash"].code,
            "cash",
        )

        self.assertEqual(
            self.env["wave"].code,
            "wave",
        )

        self.assertEqual(
            self.env["depot"].code,
            "depot",
        )

        self.assertTrue(
            self.env["depot"].est_mode_depot
        )

        self.assertFalse(
            self.env["cash"].est_mode_depot
        )
        
        