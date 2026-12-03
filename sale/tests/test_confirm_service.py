# sale/tests/test_confirm_service.py

from unittest.mock import MagicMock, patch

from django.core.exceptions import ValidationError
from django.test import TestCase

from inventory.models import MovementType
from sale.models import Facture, Vente, VenteProduit
from sale.services.confirm_service import confirm_sale_out_from_vendor


class TestConfirmSaleOutService(TestCase):
    """
    Tests unitaires de la confirmation SALE_OUT.

    Règles métier Rio-Gold :

    - Aucune réservation de bijoux.
    - Aucune consommation avant paiement intégral.
    - Une seule consommation par vente.
    - Vérification de la ProduitLine exacte.
    - Création obligatoire des mouvements SALE_OUT.
    - Refus des incohérences de stock.

    Les dépendances métier sont simulées.
    """

    # ========================================================
    # 1. INITIALISATION
    # ========================================================

    def setUp(self):

        self.user = MagicMock()
        self.user.pk = 1

        # ----------------------------------------------------
        # BIJOUTERIE
        # ----------------------------------------------------

        self.bijouterie = MagicMock()
        self.bijouterie.pk = 1

        # ----------------------------------------------------
        # VENDEUR
        # ----------------------------------------------------

        self.vendor = MagicMock()
        self.vendor.pk = 10
        self.vendor.bijouterie_id = 1
        self.vendor.bijouterie = self.bijouterie
        self.vendor.verifie = True

        # ----------------------------------------------------
        # VENTE
        # ----------------------------------------------------

        self.vente = MagicMock(spec=Vente)

        self.vente.pk = 100
        self.vente.id = 100

        self.vente.vendor_id = 10
        self.vente.vendor = self.vendor

        self.vente.bijouterie_id = 1
        self.vente.bijouterie = self.bijouterie

        self.vente.is_cancelled = False

        # ----------------------------------------------------
        # FACTURE
        # ----------------------------------------------------

        self.facture = MagicMock(spec=Facture)

        self.facture.pk = 1
        self.facture.id = 1

        self.facture.vente_id = 100
        self.facture.vente = self.vente

        self.facture.bijouterie_id = 1
        self.facture.bijouterie = self.bijouterie

        self.facture.status = Facture.STAT_PAYE
        self.facture.stock_consumed = False

        self.facture.est_reglee.return_value = True

        # ----------------------------------------------------
        # PRODUIT
        # ----------------------------------------------------

        self.produit = MagicMock()
        self.produit.pk = 20

        # ----------------------------------------------------
        # PRODUITLINE
        # ----------------------------------------------------

        self.produit_line = MagicMock()

        self.produit_line.pk = 30
        self.produit_line.id = 30

        self.produit_line.produit_id = 20
        self.produit_line.produit = self.produit

        # ----------------------------------------------------
        # LIGNE DE VENTE
        # ----------------------------------------------------

        self.ligne = MagicMock(spec=VenteProduit)

        self.ligne.pk = 40
        self.ligne.id = 40

        self.ligne.vente_id = 100
        self.ligne.vente = self.vente

        self.ligne.vendor_id = 10
        self.ligne.vendor = self.vendor

        self.ligne.produit_line_id = 30
        self.ligne.produit_line = self.produit_line

        self.ligne.quantite = 2

        # ====================================================
        # 2. SIMULATION DES DÉPENDANCES
        # ====================================================

        module = "sale.services.confirm_service"

        self.mock_facture_objects = self.start_patch(
            f"{module}.Facture.objects"
        )

        self.mock_vente_objects = self.start_patch(
            f"{module}.Vente.objects"
        )

        self.mock_movement_objects = self.start_patch(
            f"{module}.InventoryMovement.objects"
        )

        self.mock_lignes_objects = self.start_patch(
            f"{module}.VenteProduit.objects"
        )

        self.mock_consume = self.start_patch(
            f"{module}.consume_vendor_stock"
        )

        self.mock_create_movement = self.start_patch(
            f"{module}.create_sale_out_consumption"
        )

        # ----------------------------------------------------
        # FACTURE INITIALE : RÉCUPÉRATION VENTE_ID
        # ----------------------------------------------------

        self.mock_facture_objects.filter.return_value \
            .values.return_value \
            .first.return_value = {
                "vente_id": self.vente.pk,
            }

        # ----------------------------------------------------
        # VERROUILLAGE DE LA VENTE
        # ----------------------------------------------------

        self.mock_vente_objects.select_for_update.return_value \
            .filter.return_value \
            .first.return_value = self.vente

        # ----------------------------------------------------
        # VERROUILLAGE DE LA FACTURE
        # ----------------------------------------------------

        self.mock_facture_objects.select_for_update.return_value \
            .filter.return_value \
            .first.return_value = self.facture

        # ----------------------------------------------------
        # AUTRES FACTURES DE LA MÊME VENTE
        # ----------------------------------------------------

        self.mock_facture_objects.filter.return_value \
            .exclude.return_value \
            .exists.return_value = False

        # ----------------------------------------------------
        # MOUVEMENTS SALE_OUT EXISTANTS
        # ----------------------------------------------------

        self.mock_movement_objects.filter.return_value \
            .exists.return_value = False

        # ----------------------------------------------------
        # LIGNES DE VENTE
        # ----------------------------------------------------

        self.mock_lignes_objects.select_related.return_value \
            .filter.return_value \
            .order_by.return_value = [
                self.ligne,
            ]

        # ----------------------------------------------------
        # CONSOMMATION DU STOCK
        # ----------------------------------------------------

        self.mock_consume.return_value = [
            {
                "produit_line_id": 30,
                "qty": 2,
            }
        ]

        # ----------------------------------------------------
        # CRÉATION DU MOUVEMENT SALE_OUT
        # ----------------------------------------------------

        self.mock_create_movement.return_value = True

    # ========================================================
    # 3. MÉTHODES UTILITAIRES
    # ========================================================

    def start_patch(self, target):
        """
        Active un patch et garantit son nettoyage
        après chaque test.
        """

        patcher = patch(target)

        mocked = patcher.start()

        self.addCleanup(patcher.stop)

        return mocked

    def executer_confirmation(self):

        return confirm_sale_out_from_vendor(
            facture=self.facture,
            by_user=self.user,
        )

    def assert_aucune_consommation(self):

        self.mock_consume.assert_not_called()

        self.mock_create_movement.assert_not_called()

        self.facture.save.assert_not_called()

    # ========================================================
    # TEST 01 — FACTURE NON ENREGISTRÉE
    # ========================================================

    def test_facture_non_enregistree_refusee(self):

        self.facture.pk = None

        with self.assertRaisesMessage(
            ValidationError,
            "La facture doit être enregistrée.",
        ):
            self.executer_confirmation()

        self.assert_aucune_consommation()

    # ========================================================
    # TEST 02 — FACTURE INTROUVABLE
    # ========================================================

    def test_facture_introuvable_refusee(self):

        self.mock_facture_objects.filter.return_value \
            .values.return_value \
            .first.return_value = None

        with self.assertRaisesMessage(
            ValidationError,
            "Facture introuvable.",
        ):
            self.executer_confirmation()

        self.assert_aucune_consommation()

    # ========================================================
    # TEST 03 — VENTE INTROUVABLE
    # ========================================================

    def test_vente_introuvable_refusee(self):

        self.mock_vente_objects.select_for_update.return_value \
            .filter.return_value \
            .first.return_value = None

        with self.assertRaisesMessage(
            ValidationError,
            "Vente introuvable.",
        ):
            self.executer_confirmation()

        self.assert_aucune_consommation()

    # ========================================================
    # TEST 04 — VENTE ANNULÉE
    # ========================================================

    def test_vente_annulee_refusee(self):

        self.vente.is_cancelled = True

        with self.assertRaisesMessage(
            ValidationError,
            "d'une vente annulée",
        ):
            self.executer_confirmation()

        self.assert_aucune_consommation()

    # ========================================================
    # TEST 05 — BIJOUTERIES DIFFÉRENTES
    # ========================================================

    def test_bijouteries_differentes_refusees(self):

        self.vente.bijouterie_id = 999

        with self.assertRaisesMessage(
            ValidationError,
            "à des bijouteries différentes",
        ):
            self.executer_confirmation()

        self.assert_aucune_consommation()

    # ========================================================
    # TEST 06 — FACTURE NON PAYÉE
    # ========================================================

    def test_facture_non_payee_refusee(self):

        self.facture.status = Facture.STAT_NON_PAYE

        with self.assertRaisesMessage(
            ValidationError,
            "uniquement lorsque la facture est payée",
        ):
            self.executer_confirmation()

        self.assert_aucune_consommation()

    # ========================================================
    # TEST 07 — FACTURE PARTIELLEMENT PAYÉE
    # ========================================================

    def test_facture_partiellement_payee_refusee(self):

        self.facture.status = Facture.STAT_PARTIEL

        with self.assertRaisesMessage(
            ValidationError,
            "uniquement lorsque la facture est payée",
        ):
            self.executer_confirmation()

        self.assert_aucune_consommation()

    # ========================================================
    # TEST 08 — STATUT PAYÉ MAIS SOLDE RESTANT
    # ========================================================

    def test_facture_payee_mais_non_reglee_refusee(self):

        self.facture.status = Facture.STAT_PAYE

        self.facture.est_reglee.return_value = False

        with self.assertRaisesMessage(
            ValidationError,
            "La facture n'est pas intégralement réglée.",
        ):
            self.executer_confirmation()

        self.assert_aucune_consommation()

    # ========================================================
    # TEST 09 — STOCK DÉJÀ CONSOMMÉ
    # ========================================================

    def test_stock_deja_consomme_ne_recommence_pas(self):

        self.facture.stock_consumed = True

        result = self.executer_confirmation()

        self.assertEqual(
            result,
            {
                "created": 0,
                "already": 0,
                "lines_done": 0,
            },
        )

        self.assert_aucune_consommation()

    # ========================================================
    # TEST 10 — AUTRE FACTURE DÉJÀ CONSOMMÉE
    # ========================================================

    def test_autre_facture_stock_consomme_refusee(self):

        self.mock_facture_objects.filter.return_value \
            .exclude.return_value \
            .exists.return_value = True

        with self.assertRaisesMessage(
            ValidationError,
            "par une autre facture",
        ):
            self.executer_confirmation()

        self.assert_aucune_consommation()

    # ========================================================
    # TEST 11 — MOUVEMENTS SALE_OUT EXISTANTS
    # ========================================================

    def test_mouvements_existants_avec_flag_false_refuses(self):

        self.mock_movement_objects.filter.return_value \
            .exists.return_value = True

        with self.assertRaisesMessage(
            ValidationError,
            "Des mouvements SALE_OUT existent déjà",
        ):
            self.executer_confirmation()

        self.mock_movement_objects.filter.assert_called_once_with(
            vente_id=self.vente.pk,
            movement_type=MovementType.SALE_OUT,
        )

        self.assert_aucune_consommation()

    # ========================================================
    # TEST 12 — AUCUNE LIGNE DE BIJOU
    # ========================================================

    def test_aucune_ligne_bijou_refusee(self):

        self.mock_lignes_objects.select_related.return_value \
            .filter.return_value \
            .order_by.return_value = []

        with self.assertRaisesMessage(
            ValidationError,
            "La vente ne contient aucun bijou.",
        ):
            self.executer_confirmation()

        self.assert_aucune_consommation()

    # ========================================================
    # TEST 13 — QUANTITÉ INVALIDE
    # ========================================================

    def test_quantite_invalide_refusee(self):

        self.ligne.quantite = 0

        with self.assertRaisesMessage(
            ValidationError,
            "quantité invalide",
        ):
            self.executer_confirmation()

        self.assert_aucune_consommation()

    # ========================================================
    # TEST 14 — STOCK INSUFFISANT
    # ========================================================

    def test_stock_insuffisant_refuse(self):

        self.mock_consume.side_effect = ValidationError(
            "Stock vendeur insuffisant."
        )

        with self.assertRaisesMessage(
            ValidationError,
            "Stock vendeur insuffisant.",
        ):
            self.executer_confirmation()

        self.mock_consume.assert_called_once()

        self.mock_create_movement.assert_not_called()

        self.facture.save.assert_not_called()

        self.assertFalse(
            self.facture.stock_consumed
        )

    # ========================================================
    # TEST 15 — QUANTITÉ CONSOMMÉE INCORRECTE
    # ========================================================

    def test_quantite_consommation_incorrecte_refusee(self):

        self.mock_consume.return_value = [
            {
                "produit_line_id": 30,
                "qty": 1,
            }
        ]

        with self.assertRaisesMessage(
            ValidationError,
            "quantité consommée incohérente",
        ):
            self.executer_confirmation()

        self.mock_create_movement.assert_not_called()

        self.facture.save.assert_not_called()

        self.assertFalse(
            self.facture.stock_consumed
        )

    # ========================================================
    # TEST 16 — MAUVAISE PRODUITLINE CONSOMMÉE
    # ========================================================

    def test_produit_line_incorrecte_refusee(self):

        self.mock_consume.return_value = [
            {
                "produit_line_id": 999,
                "qty": 2,
            }
        ]

        with self.assertRaisesMessage(
            ValidationError,
            "ne correspond pas à la ProduitLine scannée",
        ):
            self.executer_confirmation()

        self.mock_create_movement.assert_not_called()

        self.facture.save.assert_not_called()

        self.assertFalse(
            self.facture.stock_consumed
        )

    # ========================================================
    # TEST 17 — ÉCHEC CRÉATION SALE_OUT
    # ========================================================

    def test_echec_creation_sale_out_refuse(self):

        self.mock_create_movement.return_value = False

        with self.assertRaisesMessage(
            ValidationError,
            "impossible de créer le mouvement SALE_OUT",
        ):
            self.executer_confirmation()

        self.mock_consume.assert_called_once()

        self.mock_create_movement.assert_called_once()

        self.facture.save.assert_not_called()

        self.assertFalse(
            self.facture.stock_consumed
        )

    # ========================================================
    # TEST 18 — CONSOMMATION RÉUSSIE
    # ========================================================

    def test_consommation_stock_reussie(self):

        result = self.executer_confirmation()

        self.assertEqual(
            result,
            {
                "created": 1,
                "already": 0,
                "lines_done": 1,
            },
        )

        self.mock_consume.assert_called_once_with(
            vendor=self.vendor,
            bijouterie=self.bijouterie,
            produit_line=self.produit_line,
            quantite=2,
        )

        self.mock_create_movement.assert_called_once_with(
            facture=self.facture,
            vente=self.vente,
            vente_ligne=self.ligne,
            produit_line=self.produit_line,
            qty=2,
            by_user=self.user,
        )

        self.assertTrue(
            self.facture.stock_consumed
        )

        self.facture.save.assert_called_once_with(
            update_fields=["stock_consumed"]
        )

    # ========================================================
    # TEST 19 — DOUBLE APPEL
    # ========================================================

    def test_double_appel_ne_consomme_pas_deux_fois(self):

        premier_resultat = (
            self.executer_confirmation()
        )

        deuxieme_resultat = (
            self.executer_confirmation()
        )

        self.assertEqual(
            premier_resultat,
            {
                "created": 1,
                "already": 0,
                "lines_done": 1,
            },
        )

        self.assertEqual(
            deuxieme_resultat,
            {
                "created": 0,
                "already": 0,
                "lines_done": 0,
            },
        )

        self.mock_consume.assert_called_once()

        self.mock_create_movement.assert_called_once()

        self.facture.save.assert_called_once()

        self.assertTrue(
            self.facture.stock_consumed
        )
        

