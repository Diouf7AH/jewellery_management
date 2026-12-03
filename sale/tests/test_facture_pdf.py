# sale/tests/test_facture.py

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from sale.models import Facture


class TestCalculFacture(SimpleTestCase):
    """
    Tests unitaires des calculs financiers de Facture.

    Aucun enregistrement en base de données.
    """

    # ========================================================
    # 1. FACTURE SANS TVA ET SANS FRAIS
    # ========================================================

    def test_facture_sans_tva_sans_frais(self):

        facture = Facture(
            montant_ht=Decimal("150000.00"),
            appliquer_tva=False,
            frais_transaction=Decimal("0.00"),
        )

        facture.recalculer_totaux()

        self.assertEqual(
            facture.taux_tva,
            Decimal("0.00"),
        )

        self.assertEqual(
            facture.montant_tva,
            Decimal("0.00"),
        )

        self.assertEqual(
            facture.montant_total,
            Decimal("150000.00"),
        )

    # ========================================================
    # 2. FACTURE SANS TVA AVEC FRAIS
    # ========================================================

    def test_facture_sans_tva_avec_frais(self):

        facture = Facture(
            montant_ht=Decimal("150000.00"),
            appliquer_tva=False,
            frais_transaction=Decimal("2500.00"),
        )

        facture.recalculer_totaux()

        self.assertEqual(
            facture.montant_total,
            Decimal("152500.00"),
        )

    # ========================================================
    # 3. FACTURE AVEC TVA SANS FRAIS
    # ========================================================

    def test_facture_avec_tva_sans_frais(self):

        facture = Facture(
            montant_ht=Decimal("150000.00"),
            appliquer_tva=True,
            taux_tva=Decimal("18.00"),
            frais_transaction=Decimal("0.00"),
        )

        facture.recalculer_totaux()

        self.assertEqual(
            facture.montant_tva,
            Decimal("27000.00"),
        )

        self.assertEqual(
            facture.montant_total,
            Decimal("177000.00"),
        )

    # ========================================================
    # 4. FACTURE AVEC TVA ET FRAIS
    # ========================================================

    def test_facture_avec_tva_et_frais(self):

        facture = Facture(
            montant_ht=Decimal("150000.00"),
            appliquer_tva=True,
            taux_tva=Decimal("18.00"),
            frais_transaction=Decimal("2500.00"),
        )

        facture.recalculer_totaux()

        self.assertEqual(
            facture.montant_tva,
            Decimal("27000.00"),
        )

        self.assertEqual(
            facture.montant_total,
            Decimal("179500.00"),
        )

    # ========================================================
    # 5. DÉSACTIVATION DE LA TVA
    # ========================================================

    def test_tva_desactivee_efface_les_champs_tva(self):

        facture = Facture(
            montant_ht=Decimal("100000.00"),
            appliquer_tva=False,
            taux_tva=Decimal("18.00"),
            montant_tva=Decimal("18000.00"),
            frais_transaction=Decimal("0.00"),
        )

        facture.recalculer_totaux()

        self.assertEqual(
            facture.taux_tva,
            Decimal("0.00"),
        )

        self.assertEqual(
            facture.montant_tva,
            Decimal("0.00"),
        )

        self.assertEqual(
            facture.montant_total,
            Decimal("100000.00"),
        )

    # ========================================================
    # 6. TVA ACTIVÉE SANS TAUX
    # ========================================================

    def test_tva_activee_sans_taux(self):

        facture = Facture(
            montant_ht=Decimal("100000.00"),
            appliquer_tva=True,
            taux_tva=None,
            frais_transaction=Decimal("0.00"),
        )

        with self.assertRaises(ValidationError) as ctx:

            facture.recalculer_totaux()

        self.assertIn(
            "taux_tva",
            ctx.exception.message_dict,
        )

    # ========================================================
    # 7. ARRONDI DE LA TVA
    # ========================================================

    def test_arrondi_tva_half_up(self):

        facture = Facture(
            montant_ht=Decimal("100.03"),
            appliquer_tva=True,
            taux_tva=Decimal("5.00"),
            frais_transaction=Decimal("0.00"),
        )

        facture.recalculer_totaux()

        # 100.03 × 5 % = 5.0015 -> 5.00

        self.assertEqual(
            facture.montant_tva,
            Decimal("5.00"),
        )

        self.assertEqual(
            facture.montant_total,
            Decimal("105.03"),
        )

    # ========================================================
    # 8. ARRONDI EXACTEMENT À UN DEMI-CENTIME
    # ========================================================

    def test_arrondi_tva_exactement_demi_centime(self):

        facture = Facture(
            montant_ht=Decimal("0.05"),
            appliquer_tva=True,
            taux_tva=Decimal("10.00"),
            frais_transaction=Decimal("0.00"),
        )

        facture.recalculer_totaux()

        # 0.05 × 10 % = 0.005 -> 0.01

        self.assertEqual(
            facture.montant_tva,
            Decimal("0.01"),
        )

        self.assertEqual(
            facture.montant_total,
            Decimal("0.06"),
        )

    # ========================================================
    # 9. MONTANT TOTAL ÉGAL À ZÉRO
    # ========================================================

    def test_montant_zero(self):

        facture = Facture(
            montant_ht=Decimal("0.00"),
            appliquer_tva=False,
            frais_transaction=Decimal("0.00"),
        )

        facture.recalculer_totaux()

        self.assertEqual(
            facture.montant_total,
            Decimal("0.00"),
        )

    # ========================================================
    # 10. TYPE DE FACTURE PAR DÉFAUT
    # ========================================================

    def test_type_facture_par_defaut(self):

        facture = Facture()

        self.assertEqual(
            facture.type_facture,
            Facture.TYPE_PROFORMA,
        )

    # ========================================================
    # 11. STATUT DE FACTURE PAR DÉFAUT
    # ========================================================

    def test_statut_facture_par_defaut(self):

        facture = Facture()

        self.assertEqual(
            facture.status,
            Facture.STAT_NON_PAYE,
        )

    # ========================================================
    # 12. FACTURE NON VERROUILLÉE PAR DÉFAUT
    # ========================================================

    def test_facture_non_verrouillee_par_defaut(self):

        facture = Facture()

        self.assertFalse(
            facture.is_locked
        )

    # ========================================================
    # 13. STOCK NON CONSOMMÉ PAR DÉFAUT
    # ========================================================

    def test_stock_non_consomme_par_defaut(self):

        facture = Facture()

        self.assertFalse(
            facture.stock_consumed
        )
        
        