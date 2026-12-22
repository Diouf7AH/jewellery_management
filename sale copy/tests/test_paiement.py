# sale/tests/test_paiement.py

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from sale.services.montant_service import (ZERO, calculer_solde_paiement,
                                           money, money_strict)

# ============================================================
# 1. TESTS DU CALCUL DU SOLDE
# ============================================================

class TestCalculerSoldePaiement(SimpleTestCase):

    # ========================================================
    # 1. PAIEMENT INITIAL
    # ========================================================

    def test_paiement_initial(self):

        solde = calculer_solde_paiement(
            montant_total=Decimal("150000.00"),
            total_paye=Decimal("0.00"),
        )

        self.assertEqual(
            solde,
            Decimal("150000.00"),
        )

        self.assertGreater(solde, ZERO)

    # ========================================================
    # 2. PAIEMENT PARTIEL
    # ========================================================

    def test_paiement_partiel(self):

        solde = calculer_solde_paiement(
            montant_total=Decimal("150000.00"),
            total_paye=Decimal("50000.00"),
        )

        self.assertEqual(
            solde,
            Decimal("100000.00"),
        )

        self.assertGreater(solde, ZERO)

    # ========================================================
    # 3. NOUVEAU PAIEMENT
    # ========================================================

    def test_nouveau_paiement(self):

        montant_deja_paye = Decimal("50000.00")
        nouveau_paiement = Decimal("40000.00")

        total_paye = (
            montant_deja_paye + nouveau_paiement
        )

        solde = calculer_solde_paiement(
            montant_total=Decimal("150000.00"),
            total_paye=total_paye,
        )

        self.assertEqual(
            total_paye,
            Decimal("90000.00"),
        )

        self.assertEqual(
            solde,
            Decimal("60000.00"),
        )

    # ========================================================
    # 4. PAIEMENT COMPLET
    # ========================================================

    def test_paiement_complet(self):

        solde = calculer_solde_paiement(
            montant_total=Decimal("150000.00"),
            total_paye=Decimal("150000.00"),
        )

        self.assertEqual(
            solde,
            ZERO,
        )

    # ========================================================
    # 5. TROP-PERÇU EXISTANT
    # ========================================================

    def test_trop_percu_existant_interdit(self):

        with self.assertRaises(ValidationError):

            calculer_solde_paiement(
                montant_total=Decimal("150000.00"),
                total_paye=Decimal("160000.00"),
            )

    # ========================================================
    # 6. NOUVEAU PAIEMENT SUPÉRIEUR AU SOLDE
    # ========================================================

    def test_nouveau_paiement_superieur_au_solde(self):

        montant_deja_paye = Decimal("50000.00")
        nouveau_paiement = Decimal("100001.00")

        total_paye = (
            montant_deja_paye + nouveau_paiement
        )

        with self.assertRaises(ValidationError):

            calculer_solde_paiement(
                montant_total=Decimal("150000.00"),
                total_paye=total_paye,
            )

    # ========================================================
    # 7. PAIEMENT NÉGATIF
    # ========================================================

    def test_paiement_negatif_interdit(self):

        with self.assertRaises(ValidationError):

            calculer_solde_paiement(
                montant_total=Decimal("150000.00"),
                total_paye=Decimal("-1000.00"),
            )

    # ========================================================
    # 8. MONTANT TOTAL NÉGATIF
    # ========================================================

    def test_montant_total_negatif_interdit(self):

        with self.assertRaises(ValidationError):

            calculer_solde_paiement(
                montant_total=Decimal("-150000.00"),
                total_paye=ZERO,
            )

    # ========================================================
    # 9. MONTANT NAN
    # ========================================================

    def test_montant_nan_interdit(self):

        with self.assertRaises(ValidationError):

            calculer_solde_paiement(
                montant_total=Decimal("NaN"),
                total_paye=ZERO,
            )

    # ========================================================
    # 10. MONTANT INFINI
    # ========================================================

    def test_montant_infini_interdit(self):

        with self.assertRaises(ValidationError):

            calculer_solde_paiement(
                montant_total=Decimal("Infinity"),
                total_paye=ZERO,
            )

    # ========================================================
    # 11. TOTAL PAYÉ NAN
    # ========================================================

    def test_total_paye_nan_interdit(self):

        with self.assertRaises(ValidationError):

            calculer_solde_paiement(
                montant_total=Decimal("150000.00"),
                total_paye=Decimal("NaN"),
            )

    # ========================================================
    # 12. TOTAL PAYÉ INFINI
    # ========================================================

    def test_total_paye_infini_interdit(self):

        with self.assertRaises(ValidationError):

            calculer_solde_paiement(
                montant_total=Decimal("150000.00"),
                total_paye=Decimal("Infinity"),
            )

    # ========================================================
    # 13. PAIEMENT ZÉRO SUR FACTURE ZÉRO
    # ========================================================

    def test_paiement_zero_sur_facture_zero(self):

        solde = calculer_solde_paiement(
            montant_total=ZERO,
            total_paye=ZERO,
        )

        self.assertEqual(
            solde,
            ZERO,
        )

    # ========================================================
    # 14. PAIEMENT POSITIF SUR FACTURE ZÉRO
    # ========================================================

    def test_paiement_positif_sur_facture_zero(self):

        with self.assertRaises(ValidationError):

            calculer_solde_paiement(
                montant_total=ZERO,
                total_paye=Decimal("1000.00"),
            )

    # ========================================================
    # 15. ARRONDI DU SOLDE
    # ========================================================

    def test_arrondi_du_solde(self):

        solde = calculer_solde_paiement(
            montant_total=Decimal("150000.456"),
            total_paye=Decimal("50000.123"),
        )

        self.assertEqual(
            solde,
            Decimal("100000.34"),
        )


# ============================================================
# 2. TESTS DE L'ARRONDI MONÉTAIRE
# ============================================================

class TestMoney(SimpleTestCase):

    def test_arrondi_inferieur(self):

        self.assertEqual(
            money("1250.454"),
            Decimal("1250.45"),
        )

    def test_arrondi_superieur(self):

        self.assertEqual(
            money("1250.456"),
            Decimal("1250.46"),
        )

    def test_arrondi_half_up(self):

        self.assertEqual(
            money("1250.455"),
            Decimal("1250.46"),
        )

    def test_montant_entier(self):

        self.assertEqual(
            money("150000"),
            Decimal("150000.00"),
        )


# ============================================================
# 3. TESTS DE VALIDATION MONÉTAIRE STRICTE
# ============================================================

class TestMoneyStrict(SimpleTestCase):

    # ========================================================
    # 1. MONTANT VALIDE
    # ========================================================

    def test_montant_valide(self):

        self.assertEqual(
            money_strict("150000.50"),
            Decimal("150000.50"),
        )

    # ========================================================
    # 2. MONTANT ENTIER
    # ========================================================

    def test_montant_entier(self):

        self.assertEqual(
            money_strict("150000"),
            Decimal("150000.00"),
        )

    # ========================================================
    # 3. MONTANT ZÉRO
    # ========================================================

    def test_montant_zero(self):

        self.assertEqual(
            money_strict("0"),
            ZERO,
        )

    # ========================================================
    # 4. PRÉCISION SUPÉRIEURE À DEUX DÉCIMALES
    # ========================================================

    def test_precision_superieure_a_deux_decimales(self):

        with self.assertRaises(ValidationError):

            money_strict("100.001")

    # ========================================================
    # 5. ZÉROS DÉCIMAUX SUPPLÉMENTAIRES
    # ========================================================

    def test_zeros_decimaux_supplementaires(self):

        self.assertEqual(
            money_strict("100.000"),
            Decimal("100.00"),
        )

    # ========================================================
    # 6. MONTANT NÉGATIF
    # ========================================================

    def test_montant_negatif_interdit(self):

        with self.assertRaises(ValidationError):

            money_strict("-1000.00")

    # ========================================================
    # 7. MONTANT NONE
    # ========================================================

    def test_montant_none_interdit(self):

        with self.assertRaises(ValidationError):

            money_strict(None)

    # ========================================================
    # 8. CHAÎNE VIDE
    # ========================================================

    def test_montant_vide_interdit(self):

        with self.assertRaises(ValidationError):

            money_strict("")

    # ========================================================
    # 9. ESPACES UNIQUEMENT
    # ========================================================

    def test_montant_espaces_interdit(self):

        with self.assertRaises(ValidationError):

            money_strict("   ")

    # ========================================================
    # 10. BOOLÉEN
    # ========================================================

    def test_montant_booleen_interdit(self):

        for valeur in (True, False):

            with self.subTest(valeur=valeur):

                with self.assertRaises(ValidationError):

                    money_strict(valeur)

    # ========================================================
    # 11. MONTANT NAN
    # ========================================================

    def test_montant_nan_interdit(self):

        with self.assertRaises(ValidationError):

            money_strict("NaN")

    # ========================================================
    # 12. MONTANT INFINI
    # ========================================================

    def test_montant_infini_interdit(self):

        for valeur in ("Infinity", "-Infinity"):

            with self.subTest(valeur=valeur):

                with self.assertRaises(ValidationError):

                    money_strict(valeur)

    # ========================================================
    # 13. VALEUR NON NUMÉRIQUE
    # ========================================================

    def test_montant_non_numerique_interdit(self):

        with self.assertRaises(ValidationError):

            money_strict("abc")