# sale/tests/test_vendor_stock_service.py

from types import SimpleNamespace
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase

from sale.services.vendor_stock_service import (_available_quantity,
                                                _positive_quantity,
                                                _validate_common,
                                                consume_vendor_stock,
                                                ensure_vendor_stock_available)


class TestVendorStockService(TestCase):

    # ========================================================
    # 1. INITIALISATION DES DONNÉES
    # ========================================================

    def setUp(self):

        # ----------------------------------------------------
        # BIJOUTERIE
        # ----------------------------------------------------

        self.bijouterie = SimpleNamespace(
            pk=10,
            id=10,
        )

        # ----------------------------------------------------
        # UTILISATEUR DU VENDEUR
        # ----------------------------------------------------

        self.user = SimpleNamespace(
            pk=2,
            id=2,
            is_active=True,
        )

        # ----------------------------------------------------
        # VENDEUR
        # ----------------------------------------------------

        self.vendor = SimpleNamespace(
            pk=3,
            id=3,
            bijouterie_id=10,
            verifie=True,
            user=self.user,
        )

        # ----------------------------------------------------
        # ACHAT
        # ----------------------------------------------------

        self.achat = SimpleNamespace(
            pk=4,
            id=4,
            bijouterie_id=10,
        )

        # ----------------------------------------------------
        # LOT
        # ----------------------------------------------------

        self.lot = SimpleNamespace(
            pk=7,
            id=7,
            achat=self.achat,
        )

        # ----------------------------------------------------
        # PRODUITLINE
        # ----------------------------------------------------

        self.produit_line = SimpleNamespace(
            pk=6,
            id=6,
            produit_id=5,
            lot_id=7,
            lot=self.lot,
            uuid="test-pl-6",
        )

        # ----------------------------------------------------
        # STOCK VENDEUR
        # ----------------------------------------------------

        self.stock = SimpleNamespace(
            pk=8,
            quantite_allouee=5,
            quantite_vendue=2,
        )

    # ========================================================
    # 2. TESTS DE DISPONIBILITÉ
    # ========================================================

    def test_disponibilite(self):

        self.assertEqual(
            _available_quantity(self.stock),
            3,
        )

    def test_disponibilite_stock_epuise(self):

        self.stock.quantite_vendue = 5

        self.assertEqual(
            _available_quantity(self.stock),
            0,
        )

    def test_disponibilite_stock_incoherent(self):

        self.stock.quantite_vendue = 8

        with self.assertRaises(ValidationError) as context:

            _available_quantity(self.stock)

        self.assertIn(
            "Quantités vendeur incohérentes",
            str(context.exception),
        )

    def test_quantite_allouee_negative(self):

        self.stock.quantite_allouee = -1

        with self.assertRaises(ValidationError):

            _available_quantity(self.stock)

    def test_quantite_vendue_negative(self):

        self.stock.quantite_vendue = -1

        with self.assertRaises(ValidationError):

            _available_quantity(self.stock)

    # ========================================================
    # 3. TESTS DE VALIDATION DES QUANTITÉS
    # ========================================================

    def test_quantite_positive(self):

        self.assertEqual(
            _positive_quantity(3),
            3,
        )

        self.assertEqual(
            _positive_quantity("3"),
            3,
        )

    def test_quantite_invalide(self):

        valeurs_invalides = [
            0,
            -1,
            1.5,
            True,
            False,
            None,
            "",
            "abc",
            "1.5",
            "-2",
        ]

        for valeur in valeurs_invalides:

            with self.subTest(valeur=valeur):

                with self.assertRaises(ValidationError):

                    _positive_quantity(valeur)

    def test_quantite_zero_interdite(self):

        with self.assertRaises(ValidationError):

            _validate_common(
                vendor=self.vendor,
                bijouterie=self.bijouterie,
                produit_line=self.produit_line,
                quantite=0,
            )

    # ========================================================
    # 4. TESTS DE VALIDATION COMMUNE
    # ========================================================

    def test_validation_commune_reussie(self):

        result = _validate_common(
            vendor=self.vendor,
            bijouterie=self.bijouterie,
            produit_line=self.produit_line,
            quantite=2,
        )

        self.assertEqual(result, 2)

    def test_vendeur_autre_bijouterie(self):

        self.vendor.bijouterie_id = 999

        with self.assertRaises(ValidationError) as context:

            _validate_common(
                vendor=self.vendor,
                bijouterie=self.bijouterie,
                produit_line=self.produit_line,
                quantite=1,
            )

        self.assertIn(
            "n'appartient pas",
            str(context.exception),
        )

    def test_vendeur_desactive(self):

        self.vendor.verifie = False

        with self.assertRaises(ValidationError) as context:

            _validate_common(
                vendor=self.vendor,
                bijouterie=self.bijouterie,
                produit_line=self.produit_line,
                quantite=1,
            )

        self.assertIn(
            "désactivé",
            str(context.exception),
        )

    def test_utilisateur_vendeur_inactif(self):

        self.user.is_active = False

        with self.assertRaises(ValidationError) as context:

            _validate_common(
                vendor=self.vendor,
                bijouterie=self.bijouterie,
                produit_line=self.produit_line,
                quantite=1,
            )

        self.assertIn(
            "inactif",
            str(context.exception),
        )

    def test_lot_autre_bijouterie(self):

        self.achat.bijouterie_id = 999

        with self.assertRaises(ValidationError) as context:

            _validate_common(
                vendor=self.vendor,
                bijouterie=self.bijouterie,
                produit_line=self.produit_line,
                quantite=1,
            )

        self.assertIn(
            "autre bijouterie",
            str(context.exception),
        )

    # ========================================================
    # 5. VÉRIFICATION DU STOCK SANS CONSOMMATION
    # ========================================================

    @patch(
        "sale.services.vendor_stock_service._get_vendor_stock"
    )
    def test_verification_stock_disponible(
        self,
        mock_get_stock,
    ):

        mock_get_stock.return_value = self.stock

        result = ensure_vendor_stock_available(
            vendor=self.vendor,
            bijouterie=self.bijouterie,
            produit_line=self.produit_line,
            quantite=2,
        )

        self.assertEqual(result, 3)

        # La vérification ne consomme aucun stock.
        self.assertEqual(
            self.stock.quantite_vendue,
            2,
        )

        mock_get_stock.assert_called_once_with(
            vendor=self.vendor,
            bijouterie=self.bijouterie,
            produit_line=self.produit_line,
        )

    @patch(
        "sale.services.vendor_stock_service._get_vendor_stock"
    )
    def test_verification_stock_insuffisant(
        self,
        mock_get_stock,
    ):

        mock_get_stock.return_value = self.stock

        with self.assertRaises(ValidationError) as context:

            ensure_vendor_stock_available(
                vendor=self.vendor,
                bijouterie=self.bijouterie,
                produit_line=self.produit_line,
                quantite=4,
            )

        self.assertIn(
            "Stock vendeur insuffisant",
            str(context.exception),
        )

    # ========================================================
    # 6. CONSOMMATION RÉUSSIE DU STOCK
    # ========================================================

    @patch(
        "sale.services.vendor_stock_service.VendorStock.objects"
    )
    @patch(
        "sale.services.vendor_stock_service._get_vendor_stock"
    )
    def test_consommation_reussie(
        self,
        mock_get_stock,
        mock_objects,
    ):

        mock_get_stock.return_value = self.stock

        mock_objects.filter.return_value.update.return_value = 1

        result = consume_vendor_stock(
            vendor=self.vendor,
            bijouterie=self.bijouterie,
            produit_line=self.produit_line,
            quantite=2,
        )

        # ----------------------------------------------------
        # RÉSULTAT
        # ----------------------------------------------------

        self.assertEqual(
            result,
            [
                {
                    "produit_line_id": 6,
                    "qty": 2,
                }
            ],
        )

        # ----------------------------------------------------
        # VERROUILLAGE
        # ----------------------------------------------------

        mock_get_stock.assert_called_once_with(
            vendor=self.vendor,
            bijouterie=self.bijouterie,
            produit_line=self.produit_line,
            lock=True,
        )

        # ----------------------------------------------------
        # MISE À JOUR
        # ----------------------------------------------------

        mock_update = (
            mock_objects.filter.return_value.update
        )

        mock_update.assert_called_once()

        update_kwargs = mock_update.call_args.kwargs

        self.assertIn(
            "quantite_vendue",
            update_kwargs,
        )

        self.assertIn(
            "updated_at",
            update_kwargs,
        )

        self.assertIsNotNone(
            update_kwargs["updated_at"]
        )

    # ========================================================
    # 7. CONSOMMATION DE TOUT LE STOCK DISPONIBLE
    # ========================================================

    @patch(
        "sale.services.vendor_stock_service.VendorStock.objects"
    )
    @patch(
        "sale.services.vendor_stock_service._get_vendor_stock"
    )
    def test_consommation_stock_total(
        self,
        mock_get_stock,
        mock_objects,
    ):

        mock_get_stock.return_value = self.stock

        mock_objects.filter.return_value.update.return_value = 1

        result = consume_vendor_stock(
            vendor=self.vendor,
            bijouterie=self.bijouterie,
            produit_line=self.produit_line,
            quantite=3,
        )

        self.assertEqual(
            result,
            [
                {
                    "produit_line_id": 6,
                    "qty": 3,
                }
            ],
        )

        mock_objects.filter.return_value.update.assert_called_once()

    # ========================================================
    # 8. STOCK INSUFFISANT
    # ========================================================

    @patch(
        "sale.services.vendor_stock_service.VendorStock.objects"
    )
    @patch(
        "sale.services.vendor_stock_service._get_vendor_stock"
    )
    def test_stock_insuffisant(
        self,
        mock_get_stock,
        mock_objects,
    ):

        mock_get_stock.return_value = self.stock

        with self.assertRaises(ValidationError) as context:

            consume_vendor_stock(
                vendor=self.vendor,
                bijouterie=self.bijouterie,
                produit_line=self.produit_line,
                quantite=4,
            )

        self.assertIn(
            "Stock vendeur insuffisant",
            str(context.exception),
        )

        # Aucun stock ne doit être modifié.
        mock_objects.filter.assert_not_called()

    # ========================================================
    # 9. CONFLIT DE MISE À JOUR ATOMIQUE
    # ========================================================

    @patch(
        "sale.services.vendor_stock_service.VendorStock.objects"
    )
    @patch(
        "sale.services.vendor_stock_service._get_vendor_stock"
    )
    def test_conflit_update_atomique(
        self,
        mock_get_stock,
        mock_objects,
    ):

        mock_get_stock.return_value = self.stock

        mock_objects.filter.return_value.update.return_value = 0

        with self.assertRaises(ValidationError) as context:

            consume_vendor_stock(
                vendor=self.vendor,
                bijouterie=self.bijouterie,
                produit_line=self.produit_line,
                quantite=1,
            )

        self.assertIn(
            "Conflit de stock vendeur",
            str(context.exception),
        )

        mock_objects.filter.return_value.update.assert_called_once()
        
        

