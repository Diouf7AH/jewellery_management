# sale/tests/test_paiement_service.py

from decimal import Decimal
from unittest.mock import MagicMock, patch
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.test import TestCase

from sale.models import Facture, Vente
from sale.services.paiement_service import effectuer_paiement_vente

SERVICE = "sale.services.paiement_service"


class TestPaiementService(TestCase):

    # ========================================================
    # 1. CONFIGURATION
    # ========================================================

    def start_patch(self, target):

        patcher = patch(f"{SERVICE}.{target}")

        mock = patcher.start()

        self.addCleanup(patcher.stop)

        return mock

    def setUp(self):

        self.cle = uuid4()

        # ----------------------------------------------------
        # UTILISATEUR
        # ----------------------------------------------------

        self.user = MagicMock()
        self.user.pk = 1
        self.user.is_authenticated = True
        self.user.is_active = True

        self.cashier = MagicMock()
        self.cashier.pk = 2

        # ----------------------------------------------------
        # VENTE
        # ----------------------------------------------------

        self.vente = MagicMock(spec=Vente)

        self.vente.pk = 100
        self.vente.numero_vente = "VENTE-TEST-001"
        self.vente.is_cancelled = False
        self.vente.source_vente = Vente.SOURCE_MAGASIN
        self.vente.bijouterie = MagicMock()
        self.vente.bijouterie_id = 1

        # ----------------------------------------------------
        # FACTURE
        # ----------------------------------------------------

        self.facture = MagicMock(spec=Facture)

        self.facture.pk = 200
        self.facture.numero_facture = "FACT-TEST-001"

        self.facture.type_facture = (
            Facture.TYPE_PROFORMA
        )

        self.facture.status = Facture.STAT_NON_PAYE
        self.facture.stock_consumed = False

        self.facture.est_reglee.return_value = True

        # ----------------------------------------------------
        # MODE DE PAIEMENT
        # ----------------------------------------------------

        self.mode_cash = MagicMock()
        self.mode_cash.code = "cash"

        self.mode_wave = MagicMock()
        self.mode_wave.code = "wave"

        self.mode_depot = MagicMock()
        self.mode_depot.code = "depot"

        # ----------------------------------------------------
        # PAIEMENT
        # ----------------------------------------------------

        self.paiement = MagicMock()
        self.paiement.pk = 300

        self.ligne = MagicMock()
        self.ligne.pk = 400

        self.ligne.mode_paiement = self.mode_cash

        self.ligne.montant_paye = Decimal(
            "150000.00"
        )

        # ----------------------------------------------------
        # MOCKS DES SERVICES
        # ----------------------------------------------------

        self.mock_resolve = self.start_patch(
            "_resolve_sale"
        )

        self.mock_resolve.return_value = (
            self.vente,
            self.facture,
        )

        self.mock_permissions = self.start_patch(
            "_validate_user_and_cashier"
        )

        self.mock_permissions.return_value = (
            self.cashier
        )

        self.mock_prepare_lines = self.start_patch(
            "_prepare_lines"
        )

        self.mock_validate_facture = self.start_patch(
            "validate_facture_payable"
        )

        self.mock_client = self.start_patch(
            "upsert_client_for_payment"
        )

        self.mock_reste = self.start_patch(
            "_reste_a_payer"
        )

        self.mock_comptes = self.start_patch(
            "_prepare_deposit_accounts"
        )

        self.mock_comptes.return_value = {}

        self.mock_paiement_filter = self.start_patch(
            "Paiement.objects.filter"
        )

        self.mock_paiement_filter.return_value.first.return_value = (
            None
        )

        self.mock_paiement_create = self.start_patch(
            "Paiement.objects.create"
        )

        self.mock_paiement_create.return_value = (
            self.paiement
        )

        self.mock_create_lines = self.start_patch(
            "_create_payment_lines"
        )

        self.mock_create_lines.return_value = (
            [self.ligne],
            [],
        )

        self.mock_recompute = self.start_patch(
            "Facture.recompute_facture_status"
        )

        self.mock_recompute.side_effect = (
            self.marquer_facture_payee
        )

        self.mock_confirm = self.start_patch(
            "confirm_sale_out_from_vendor"
        )

        self.mock_confirm.side_effect = (
            self.confirmer_stock
        )

        self.mock_pdf = self.start_patch(
            "_generate_final_invoice"
        )

        self.mock_vente_autre = self.start_patch(
            "VenteAutre.objects.filter"
        )

        self.mock_vente_autre.return_value.exists.return_value = (
            False
        )

        # ----------------------------------------------------
        # CONFIGURATION PAR DÉFAUT
        # ----------------------------------------------------

        self.configurer_paiement(
            montant="150000.00"
        )

        self.configurer_solde(
            avant="150000.00",
            apres="0.00",
        )

    # ========================================================
    # 2. HELPERS
    # ========================================================

    def preparer_ligne(
        self,
        *,
        mode,
        montant,
        reference="",
        numero_compte="",
    ):

        return {
            "mode": mode,
            "montant": Decimal(montant),
            "reference": reference,
            "provider_reference": "",
            "numero_compte": numero_compte,
        }

    def configurer_paiement(
        self,
        *,
        montant,
    ):

        prepared = [

            self.preparer_ligne(
                mode=self.mode_cash,
                montant=montant,
            )

        ]

        self.mock_prepare_lines.return_value = (
            prepared,
            Decimal(montant),
        )

    def configurer_solde(
        self,
        *,
        avant,
        apres,
    ):

        self.mock_reste.side_effect = [

            Decimal(avant),

            Decimal(apres),

        ]

    def marquer_facture_payee(
        self,
        facture,
    ):

        facture.status = Facture.STAT_PAYE

    def confirmer_stock(
        self,
        *,
        facture,
        by_user,
    ):

        if facture.stock_consumed:

            return {
                "created": 0,
                "already": 0,
                "lines_done": 0,
            }

        facture.stock_consumed = True

        return {
            "created": 1,
            "already": 0,
            "lines_done": 1,
        }

    def effectuer(
        self,
        **kwargs,
    ):

        donnees = {

            "user": self.user,

            "numero_facture": (
                self.facture.numero_facture
            ),

            "lignes_data": [

                {
                    "mode": "cash",
                    "montant": "150000.00",
                }

            ],

            "idempotency_key": self.cle,
        }

        donnees.update(kwargs)

        return effectuer_paiement_vente(
            **donnees
        )

    # ========================================================
    # 3. VALIDATIONS AVANT PAIEMENT
    # ========================================================

    def test_vente_annulee_refusee(self):

        self.vente.is_cancelled = True

        with self.assertRaises(ValidationError):

            self.effectuer()

        self.mock_paiement_create.assert_not_called()

        self.mock_confirm.assert_not_called()

    def test_utilisateur_non_autorise(self):

        self.mock_permissions.side_effect = (
            ValidationError(
                "Utilisateur non autorisé."
            )
        )

        with self.assertRaises(ValidationError):

            self.effectuer()

        self.mock_paiement_create.assert_not_called()

        self.mock_confirm.assert_not_called()

    def test_facture_deja_payee_refusee(self):

        self.facture.status = Facture.STAT_PAYE

        self.mock_validate_facture.side_effect = (
            ValidationError(
                "Facture déjà payée."
            )
        )

        with self.assertRaises(ValidationError):

            self.effectuer()

        self.mock_paiement_create.assert_not_called()

    def test_solde_zero_refuse(self):

        self.configurer_solde(
            avant="0.00",
            apres="0.00",
        )

        with self.assertRaises(ValidationError):

            self.effectuer()

        self.mock_paiement_create.assert_not_called()

    # ========================================================
    # 4. PAIEMENT INTÉGRAL OBLIGATOIRE
    # ========================================================

    def test_paiement_partiel_bijoux_refuse(self):

        self.configurer_paiement(
            montant="50000.00"
        )

        with self.assertRaises(ValidationError):

            self.effectuer()

        self.mock_client.assert_not_called()

        self.mock_comptes.assert_not_called()

        self.mock_paiement_create.assert_not_called()

        self.mock_create_lines.assert_not_called()

        self.mock_confirm.assert_not_called()

    def test_surpaiement_refuse(self):

        self.configurer_paiement(
            montant="160000.00"
        )

        with self.assertRaises(ValidationError):

            self.effectuer()

        self.mock_paiement_create.assert_not_called()

        self.mock_confirm.assert_not_called()

    # ========================================================
    # 5. PAIEMENT INTÉGRAL
    # ========================================================

    def test_paiement_integral_cash(self):

        resultat = self.effectuer()

        self.assertTrue(
            resultat["success"]
        )

        self.assertTrue(
            resultat["paiement_complet"]
        )

        self.assertTrue(
            resultat["facture_payee"]
        )

        self.assertEqual(
            resultat["reste_apres"],
            "0.00",
        )

        self.mock_paiement_create.assert_called_once()

        self.mock_create_lines.assert_called_once()

        self.mock_confirm.assert_called_once_with(
            facture=self.facture,
            by_user=self.user,
        )

        self.assertTrue(
            self.facture.stock_consumed
        )

    def test_paiement_integral_multimode(self):

        prepared = [

            self.preparer_ligne(
                mode=self.mode_cash,
                montant="50000.00",
            ),

            self.preparer_ligne(
                mode=self.mode_wave,
                montant="100000.00",
                reference="WAVE-001",
            ),

        ]

        self.mock_prepare_lines.return_value = (
            prepared,
            Decimal("150000.00"),
        )

        resultat = self.effectuer(
            lignes_data=[
                {
                    "mode": "cash",
                    "montant": "50000.00",
                },
                {
                    "mode": "wave",
                    "montant": "100000.00",
                    "reference": "WAVE-001",
                },
            ]
        )

        self.assertTrue(
            resultat["facture_payee"]
        )

        self.mock_create_lines.assert_called_once()

        self.mock_confirm.assert_called_once()

    # ========================================================
    # 6. COMPTE DÉPÔT
    # ========================================================

    def test_paiement_integral_compte_depot(self):

        prepared = [

            self.preparer_ligne(
                mode=self.mode_depot,
                montant="150000.00",
                numero_compte="DEPOT-001",
            )

        ]

        self.mock_prepare_lines.return_value = (
            prepared,
            Decimal("150000.00"),
        )

        self.mock_create_lines.return_value = (
            [self.ligne],
            [501],
        )

        resultat = self.effectuer(
            lignes_data=[
                {
                    "mode": "depot",
                    "montant": "150000.00",
                    "numero_compte": "DEPOT-001",
                }
            ]
        )

        self.assertTrue(
            resultat["facture_payee"]
        )

        self.assertEqual(
            resultat["depot_transaction_ids"],
            [501],
        )

        self.mock_comptes.assert_called_once_with(
            prepared=prepared,
            vente=self.vente,
            facture=self.facture,
            client_data=None,
        )

        self.mock_confirm.assert_called_once()

    def test_paiement_cash_et_compte_depot(self):

        prepared = [

            self.preparer_ligne(
                mode=self.mode_cash,
                montant="50000.00",
            ),

            self.preparer_ligne(
                mode=self.mode_depot,
                montant="100000.00",
                numero_compte="DEPOT-001",
            ),

        ]

        self.mock_prepare_lines.return_value = (
            prepared,
            Decimal("150000.00"),
        )

        self.mock_create_lines.return_value = (
            [self.ligne],
            [502],
        )

        resultat = self.effectuer(
            lignes_data=[
                {
                    "mode": "cash",
                    "montant": "50000.00",
                },
                {
                    "mode": "depot",
                    "montant": "100000.00",
                    "numero_compte": "DEPOT-001",
                },
            ]
        )

        self.assertTrue(
            resultat["paiement_complet"]
        )

        self.assertEqual(
            resultat["depot_transaction_ids"],
            [502],
        )

        self.mock_confirm.assert_called_once()

    def test_compte_depot_insuffisant(self):

        self.mock_comptes.side_effect = (
            ValidationError(
                "Solde du compte dépôt insuffisant."
            )
        )

        with self.assertRaises(ValidationError):

            self.effectuer()

        self.mock_paiement_create.assert_not_called()

        self.mock_create_lines.assert_not_called()

        self.mock_confirm.assert_not_called()

    # ========================================================
    # 7. CONSOMMATION DU STOCK
    # ========================================================

    def test_stock_insuffisant(self):

        self.mock_confirm.side_effect = (
            ValidationError(
                "Stock vendeur insuffisant."
            )
        )

        with self.assertRaises(ValidationError):

            self.effectuer()

        self.mock_confirm.assert_called_once()

        self.facture.save.assert_not_called()

        self.paiement.save.assert_not_called()

    def test_echec_creation_sale_out(self):

        self.mock_confirm.side_effect = (
            ValidationError(
                "Échec de création du SALE_OUT."
            )
        )

        with self.assertRaises(ValidationError):

            self.effectuer()

        self.facture.save.assert_not_called()

        self.paiement.save.assert_not_called()

    def test_stock_non_confirme_refuse(self):

        self.mock_confirm.side_effect = None

        self.mock_confirm.return_value = {

            "created": 0,
            "already": 0,
            "lines_done": 0,
        }

        self.facture.stock_consumed = False

        with self.assertRaises(ValidationError):

            self.effectuer()

        self.facture.save.assert_not_called()

    def test_ancien_stock_deja_consomme(self):

        self.facture.stock_consumed = True

        resultat = self.effectuer()

        self.assertTrue(
            resultat["facture_payee"]
        )

        self.assertEqual(
            resultat["stock_result"],
            {
                "created": 0,
                "already": 0,
                "lines_done": 0,
            },
        )

    # ========================================================
    # 8. CONTRÔLES FINANCIERS
    # ========================================================

    def test_solde_recalcule_incoherent(self):

        self.configurer_solde(
            avant="150000.00",
            apres="1000.00",
        )

        with self.assertRaises(ValidationError):

            self.effectuer()

        self.mock_confirm.assert_not_called()

    def test_facture_payee_mais_non_reglee(self):

        self.facture.est_reglee.return_value = (
            False
        )

        with self.assertRaises(ValidationError):

            self.effectuer()

        self.mock_confirm.assert_not_called()

    def test_facture_non_payee_apres_encaissement(self):

        self.mock_recompute.side_effect = None

        self.facture.status = (
            Facture.STAT_NON_PAYE
        )

        with self.assertRaises(ValidationError):

            self.effectuer()

        self.mock_confirm.assert_not_called()

    def test_ancienne_facture_partiellement_payee(self):

        self.facture.status = (
            Facture.STAT_PARTIEL
        )

        self.configurer_paiement(
            montant="100000.00"
        )

        self.configurer_solde(
            avant="100000.00",
            apres="0.00",
        )

        resultat = self.effectuer(
            lignes_data=[
                {
                    "mode": "cash",
                    "montant": "100000.00",
                }
            ]
        )

        self.assertTrue(
            resultat["facture_payee"]
        )

        self.assertEqual(
            resultat["reste_apres"],
            "0.00",
        )

    # ========================================================
    # 9. FINALISATION DE LA FACTURE
    # ========================================================

    def test_conversion_proforma_en_facture(self):

        self.effectuer()

        self.assertEqual(
            self.facture.type_facture,
            Facture.TYPE_FACTURE,
        )

        self.facture.save.assert_called_once_with(
            update_fields=["type_facture"]
        )

    def test_generation_pdf_apres_commit(self):

        with self.captureOnCommitCallbacks(
            execute=True
        ) as callbacks:

            self.effectuer()

            self.mock_pdf.assert_not_called()

        self.assertEqual(
            len(callbacks),
            1,
        )

        self.mock_pdf.assert_called_once_with(
            self.facture.pk
        )

    def test_snapshot_enregistre(self):

        resultat = self.effectuer()

        self.assertEqual(
            self.paiement.response_snapshot,
            resultat,
        )

        self.paiement.save.assert_called_once_with(
            update_fields=["response_snapshot"]
        )

    # ========================================================
    # 10. PRESTATIONS UNIQUEMENT
    # ========================================================

    def test_paiement_partiel_prestation(self):

        self.mock_resolve.return_value = (
            self.vente,
            None,
        )

        self.configurer_paiement(
            montant="50000.00"
        )

        self.configurer_solde(
            avant="150000.00",
            apres="100000.00",
        )

        resultat = self.effectuer(

            numero_facture=None,

            numero_vente=self.vente.numero_vente,

            lignes_data=[
                {
                    "mode": "cash",
                    "montant": "50000.00",
                }
            ],
        )

        self.assertTrue(
            resultat["success"]
        )

        self.assertFalse(
            resultat["paiement_complet"]
        )

        self.assertFalse(
            resultat["facture_payee"]
        )

        self.assertEqual(
            resultat["type_vente"],
            "prestation",
        )

        self.assertEqual(
            resultat["reste_apres"],
            "100000.00",
        )

        self.mock_prepare_lines.assert_called_once_with(
            [
                {
                    "mode": "cash",
                    "montant": "50000.00",
                }
            ],
            prestation_uniquement=True,
        )

        self.mock_confirm.assert_not_called()

        self.mock_pdf.assert_not_called()

    def test_prestation_multimode_refusee(self):

        self.mock_resolve.return_value = (
            self.vente,
            None,
        )

        self.mock_prepare_lines.side_effect = (
            ValidationError(
                "Un seul mode de paiement autorisé."
            )
        )

        with self.assertRaises(ValidationError):

            self.effectuer(
                numero_facture=None,
                numero_vente=self.vente.numero_vente,
                lignes_data=[
                    {
                        "mode": "cash",
                        "montant": "50000.00",
                    },
                    {
                        "mode": "wave",
                        "montant": "100000.00",
                    },
                ],
            )

        self.mock_paiement_create.assert_not_called()

        self.mock_confirm.assert_not_called()
        
        

