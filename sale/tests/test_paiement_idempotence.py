# sale/tests/test_paiement_idempotence.py

from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import SimpleTestCase, TestCase

from sale.models import Facture, Vente
from sale.services.paiement_service import (_empreinte_paiement,
                                            _normaliser_cle_idempotence,
                                            effectuer_paiement_vente)

SERVICE = "sale.services.paiement_service"


# ============================================================
# 1. VALIDATION DES CLÉS D'IDEMPOTENCE
# ============================================================

class TestNormaliserCleIdempotence(SimpleTestCase):

    def test_cle_none_refusee(self):

        with self.assertRaises(ValidationError):
            _normaliser_cle_idempotence(None)

    def test_cle_vide_refusee(self):

        with self.assertRaises(ValidationError):
            _normaliser_cle_idempotence("")

    def test_cle_espaces_refusee(self):

        with self.assertRaises(ValidationError):
            _normaliser_cle_idempotence("   ")

    def test_uuid_invalide_refuse(self):

        with self.assertRaises(ValidationError):
            _normaliser_cle_idempotence("UUID-INVALIDE")

    def test_uuid_objet_valide(self):

        cle = uuid4()

        resultat = _normaliser_cle_idempotence(cle)

        self.assertEqual(resultat, cle)
        self.assertIsInstance(resultat, UUID)

    def test_uuid_chaine_valide(self):

        cle = uuid4()

        resultat = _normaliser_cle_idempotence(
            str(cle)
        )

        self.assertEqual(resultat, cle)

    def test_uuid_majuscules_valide(self):

        cle = uuid4()

        resultat = _normaliser_cle_idempotence(
            str(cle).upper()
        )

        self.assertEqual(resultat, cle)


# ============================================================
# 2. VALIDATION DES EMPREINTES SHA-256
# ============================================================

class TestEmpreintePaiement(SimpleTestCase):

    def setUp(self):

        self.vente = SimpleNamespace(pk=100)

        self.facture = SimpleNamespace(pk=200)

        self.mode_cash = SimpleNamespace(
            code="cash"
        )

        self.mode_wave = SimpleNamespace(
            code="wave"
        )

        self.mode_depot = SimpleNamespace(
            code="depot"
        )

        self.client_data = {
            "nom": "Diop",
            "prenom": "Moussa",
            "telephone": "770000000",
        }

        self.prepared = [
            self.preparer_ligne(
                mode=self.mode_cash,
                montant="150000.00",
            )
        ]

    # --------------------------------------------------------
    # HELPERS
    # --------------------------------------------------------

    def preparer_ligne(
        self,
        *,
        mode,
        montant,
        reference="",
        provider_reference="",
        numero_compte="",
    ):

        return {
            "mode": mode,
            "montant": Decimal(montant),
            "reference": reference,
            "provider_reference": provider_reference,
            "numero_compte": numero_compte,
        }

    def empreinte(self, **kwargs):

        donnees = {
            "vente": self.vente,
            "facture": self.facture,
            "prepared": self.prepared,
            "client_data": self.client_data,
        }

        donnees.update(kwargs)

        return _empreinte_paiement(**donnees)

    # --------------------------------------------------------
    # FORMAT ET STABILITÉ
    # --------------------------------------------------------

    def test_format_sha256(self):

        resultat = self.empreinte()

        self.assertIsInstance(resultat, str)

        self.assertEqual(len(resultat), 64)

        self.assertRegex(
            resultat,
            r"^[0-9a-f]{64}$",
        )

    def test_meme_demande_meme_empreinte(self):

        premiere = self.empreinte()
        seconde = self.empreinte()

        self.assertEqual(premiere, seconde)

    # --------------------------------------------------------
    # VENTE ET FACTURE
    # --------------------------------------------------------

    def test_vente_differente(self):

        premiere = self.empreinte()

        seconde = self.empreinte(
            vente=SimpleNamespace(pk=101)
        )

        self.assertNotEqual(premiere, seconde)

    def test_facture_differente(self):

        premiere = self.empreinte()

        seconde = self.empreinte(
            facture=SimpleNamespace(pk=201)
        )

        self.assertNotEqual(premiere, seconde)

    def test_paiement_sans_facture(self):

        premiere = self.empreinte()

        seconde = self.empreinte(
            facture=None
        )

        self.assertNotEqual(premiere, seconde)

    # --------------------------------------------------------
    # MONTANT ET MODE DE PAIEMENT
    # --------------------------------------------------------

    def test_montant_different(self):

        premiere = self.empreinte()

        prepared = [
            self.preparer_ligne(
                mode=self.mode_cash,
                montant="160000.00",
            )
        ]

        seconde = self.empreinte(
            prepared=prepared
        )

        self.assertNotEqual(premiere, seconde)

    def test_mode_paiement_different(self):

        premiere = self.empreinte()

        prepared = [
            self.preparer_ligne(
                mode=self.mode_wave,
                montant="150000.00",
            )
        ]

        seconde = self.empreinte(
            prepared=prepared
        )

        self.assertNotEqual(premiere, seconde)

    # --------------------------------------------------------
    # RÉFÉRENCES
    # --------------------------------------------------------

    def test_reference_differente(self):

        ligne_a = self.preparer_ligne(
            mode=self.mode_wave,
            montant="150000.00",
            reference="WAVE-001",
        )

        ligne_b = self.preparer_ligne(
            mode=self.mode_wave,
            montant="150000.00",
            reference="WAVE-002",
        )

        self.assertNotEqual(
            self.empreinte(prepared=[ligne_a]),
            self.empreinte(prepared=[ligne_b]),
        )

    def test_provider_reference_differente(self):

        ligne_a = self.preparer_ligne(
            mode=self.mode_wave,
            montant="150000.00",
            provider_reference="PROVIDER-001",
        )

        ligne_b = self.preparer_ligne(
            mode=self.mode_wave,
            montant="150000.00",
            provider_reference="PROVIDER-002",
        )

        self.assertNotEqual(
            self.empreinte(prepared=[ligne_a]),
            self.empreinte(prepared=[ligne_b]),
        )

    # --------------------------------------------------------
    # COMPTE DÉPÔT
    # --------------------------------------------------------

    def test_numero_compte_different(self):

        ligne_a = self.preparer_ligne(
            mode=self.mode_depot,
            montant="150000.00",
            numero_compte="DEPOT-001",
        )

        ligne_b = self.preparer_ligne(
            mode=self.mode_depot,
            montant="150000.00",
            numero_compte="DEPOT-002",
        )

        self.assertNotEqual(
            self.empreinte(prepared=[ligne_a]),
            self.empreinte(prepared=[ligne_b]),
        )

    # --------------------------------------------------------
    # CLIENT
    # --------------------------------------------------------

    def test_client_different(self):

        premiere = self.empreinte()

        client = {
            **self.client_data,
            "telephone": "780000000",
        }

        seconde = self.empreinte(
            client_data=client
        )

        self.assertNotEqual(premiere, seconde)

    def test_client_absent(self):

        premiere = self.empreinte()

        seconde = self.empreinte(
            client_data=None
        )

        self.assertNotEqual(premiere, seconde)

    def test_ordre_champs_client_sans_importance(self):

        client_inverse = dict(
            reversed(
                list(self.client_data.items())
            )
        )

        self.assertEqual(
            self.empreinte(),
            self.empreinte(
                client_data=client_inverse
            ),
        )

    # --------------------------------------------------------
    # PAIEMENT MULTIMODE
    # --------------------------------------------------------

    def test_ordre_lignes_sans_importance(self):

        ligne_cash = self.preparer_ligne(
            mode=self.mode_cash,
            montant="50000.00",
        )

        ligne_wave = self.preparer_ligne(
            mode=self.mode_wave,
            montant="100000.00",
            reference="WAVE-001",
        )

        premiere = self.empreinte(
            prepared=[
                ligne_cash,
                ligne_wave,
            ]
        )

        seconde = self.empreinte(
            prepared=[
                ligne_wave,
                ligne_cash,
            ]
        )

        self.assertEqual(premiere, seconde)

    def test_repartition_multimode_differente(self):

        prepared_a = [
            self.preparer_ligne(
                mode=self.mode_cash,
                montant="50000.00",
            ),
            self.preparer_ligne(
                mode=self.mode_wave,
                montant="100000.00",
            ),
        ]

        prepared_b = [
            self.preparer_ligne(
                mode=self.mode_cash,
                montant="100000.00",
            ),
            self.preparer_ligne(
                mode=self.mode_wave,
                montant="50000.00",
            ),
        ]

        self.assertNotEqual(
            self.empreinte(prepared=prepared_a),
            self.empreinte(prepared=prepared_b),
        )


# ============================================================
# 3. REJEU ET PROTECTION DU PAIEMENT
# ============================================================

class TestRejeuPaiement(TestCase):

    def start_patch(self, target):

        patcher = patch(
            f"{SERVICE}.{target}"
        )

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

        # ----------------------------------------------------
        # VENTE
        # ----------------------------------------------------

        self.vente = MagicMock(spec=Vente)

        self.vente.pk = 100

        self.vente.numero_vente = (
            "VENTE-TEST-001"
        )

        self.vente.source_vente = (
            Vente.SOURCE_MAGASIN
        )

        self.vente.is_cancelled = False
        self.vente.bijouterie = MagicMock()

        # Client déjà associé à la vente.
        self.vente.client_id = 10

        # ----------------------------------------------------
        # FACTURE
        # ----------------------------------------------------

        self.facture = MagicMock(spec=Facture)

        self.facture.pk = 200

        self.facture.numero_facture = (
            "FACT-TEST-001"
        )

        self.facture.status = (
            Facture.STAT_PAYE
        )

        self.facture.type_facture = (
            Facture.TYPE_FACTURE
        )

        self.facture.stock_consumed = True

        # ----------------------------------------------------
        # LIGNES DE PAIEMENT
        # ----------------------------------------------------

        self.mode_cash = SimpleNamespace(
            code="cash",
            est_mode_depot=False,
        )

        self.mode_depot = SimpleNamespace(
            code="depot",
            est_mode_depot=True,
        )

        self.prepared = [
            {
                "mode": self.mode_cash,
                "montant": Decimal("150000.00"),
                "reference": "",
                "provider_reference": "",
                "numero_compte": "",
            }
        ]

        self.lignes_data = [
            {
                "mode": "cash",
                "montant": "150000.00",
            }
        ]

        self.client_data = None

        # ----------------------------------------------------
        # SNAPSHOT DU PAIEMENT EXISTANT
        # ----------------------------------------------------

        self.snapshot = {
            "success": True,
            "paiement_id": 300,
            "numero_vente": "VENTE-TEST-001",
            "numero_facture": "FACT-TEST-001",
            "montant_paiement": "150000.00",
            "reste_avant": "150000.00",
            "reste_apres": "0.00",
            "paiement_complet": True,
            "facture_payee": True,
            "depot_transaction_ids": [],
            "stock_result": {
                "created": 1,
                "already": 0,
                "lines_done": 1,
            },
        }

        self.existant = SimpleNamespace(
            pk=300,
            created_by_id=self.user.pk,
            vente_id=self.vente.pk,
            facture_id=self.facture.pk,
            request_fingerprint=self.empreinte(),
            response_snapshot=self.snapshot,
        )

        # ----------------------------------------------------
        # MOCKS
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

        self.mock_prepare = self.start_patch(
            "_prepare_lines"
        )

        self.mock_prepare.return_value = (
            self.prepared,
            Decimal("150000.00"),
        )

        self.mock_filter = self.start_patch(
            "Paiement.objects.filter"
        )

        self.mock_filter.return_value.first.return_value = (
            self.existant
        )

        self.mock_create = self.start_patch(
            "Paiement.objects.create"
        )

        self.mock_validate_facture = self.start_patch(
            "validate_facture_payable"
        )

        self.mock_reste = self.start_patch(
            "_reste_a_payer"
        )

        self.mock_reste.return_value = (
            Decimal("150000.00")
        )

        self.mock_client = self.start_patch(
            "upsert_client_for_payment"
        )

        self.mock_comptes = self.start_patch(
            "_prepare_deposit_accounts"
        )

        self.mock_comptes.return_value = {}

        self.mock_lignes = self.start_patch(
            "_create_payment_lines"
        )

        self.mock_retrait = self.start_patch(
            "effectuer_retrait"
        )

        self.mock_confirm = self.start_patch(
            "confirm_sale_out_from_vendor"
        )

        self.mock_pdf = self.start_patch(
            "_generate_final_invoice"
        )

    # ========================================================
    # HELPERS
    # ========================================================

    def empreinte(self):

        return _empreinte_paiement(
            vente=self.vente,
            facture=self.facture,
            prepared=self.prepared,
            client_data=self.client_data,
        )

    def effectuer(self, **kwargs):

        donnees = {
            "user": self.user,
            "numero_facture": (
                self.facture.numero_facture
            ),
            "lignes_data": self.lignes_data,
            "client_data": self.client_data,
            "idempotency_key": self.cle,
        }

        donnees.update(kwargs)

        return effectuer_paiement_vente(
            **donnees
        )

    def verifier_aucune_ecriture(self):

        self.mock_create.assert_not_called()

        self.mock_client.assert_not_called()

        self.mock_comptes.assert_not_called()

        self.mock_lignes.assert_not_called()

        self.mock_retrait.assert_not_called()

        self.mock_confirm.assert_not_called()

        self.mock_pdf.assert_not_called()

    # ========================================================
    # 1. CLÉS INVALIDES
    # ========================================================

    def test_cle_absente_refusee(self):

        with self.assertRaises(ValidationError):

            self.effectuer(
                idempotency_key=None
            )

        self.mock_resolve.assert_not_called()

        self.verifier_aucune_ecriture()

    def test_cle_invalide_refusee(self):

        with self.assertRaises(ValidationError):

            self.effectuer(
                idempotency_key="INVALIDE"
            )

        self.mock_resolve.assert_not_called()

        self.verifier_aucune_ecriture()

    # ========================================================
    # 2. REJEU IDENTIQUE
    # ========================================================

    def test_rejeu_identique(self):

        resultat = self.effectuer()

        self.assertEqual(
            resultat,
            self.snapshot,
        )

        self.mock_filter.assert_called_once_with(
            idempotency_key=self.cle
        )

        self.verifier_aucune_ecriture()

    def test_rejeu_facture_deja_payee(self):

        self.facture.status = (
            Facture.STAT_PAYE
        )

        resultat = self.effectuer()

        self.assertEqual(
            resultat,
            self.snapshot,
        )

        self.mock_validate_facture.assert_not_called()

        self.mock_reste.assert_not_called()

        self.verifier_aucune_ecriture()

    def test_rejeu_multiple(self):

        premier = self.effectuer()

        second = self.effectuer()

        troisieme = self.effectuer()

        self.assertEqual(premier, second)

        self.assertEqual(second, troisieme)

        self.verifier_aucune_ecriture()

    # ========================================================
    # 3. CONFLITS D'IDENTITÉ
    # ========================================================

    def test_autre_utilisateur_refuse(self):

        self.existant.created_by_id = 99

        with self.assertRaises(ValidationError):

            self.effectuer()

        self.verifier_aucune_ecriture()

    def test_autre_vente_refusee(self):

        self.existant.vente_id = 999

        with self.assertRaises(ValidationError):

            self.effectuer()

        self.verifier_aucune_ecriture()

    def test_autre_facture_refusee(self):

        self.existant.facture_id = 999

        with self.assertRaises(ValidationError):

            self.effectuer()

        self.verifier_aucune_ecriture()

    # ========================================================
    # 4. CONFLITS D'EMPREINTE
    # ========================================================

    def test_montant_different_refuse(self):

        self.prepared[0]["montant"] = (
            Decimal("160000.00")
        )

        self.mock_prepare.return_value = (
            self.prepared,
            Decimal("160000.00"),
        )

        with self.assertRaises(ValidationError):

            self.effectuer(
                lignes_data=[
                    {
                        "mode": "cash",
                        "montant": "160000.00",
                    }
                ]
            )

        self.verifier_aucune_ecriture()

    def test_mode_different_refuse(self):

        self.prepared[0]["mode"] = (
            SimpleNamespace(code="wave")
        )

        with self.assertRaises(ValidationError):

            self.effectuer(
                lignes_data=[
                    {
                        "mode": "wave",
                        "montant": "150000.00",
                    }
                ]
            )

        self.verifier_aucune_ecriture()

    def test_client_different_refuse(self):

        with self.assertRaises(ValidationError):

            self.effectuer(
                client_data={
                    "nom": "Fall",
                    "prenom": "Aliou",
                }
            )

        self.verifier_aucune_ecriture()

    # ========================================================
    # 5. SNAPSHOT MANQUANT
    # ========================================================

    def test_snapshot_absent_refuse(self):

        self.existant.response_snapshot = None

        with self.assertRaises(ValidationError):

            self.effectuer()

        self.verifier_aucune_ecriture()

    # ========================================================
    # 6. PERMISSIONS
    # ========================================================

    def test_rejeu_utilisateur_non_autorise(self):

        self.mock_permissions.side_effect = (
            ValidationError(
                "Utilisateur non autorisé."
            )
        )

        with self.assertRaises(ValidationError):

            self.effectuer()

        self.mock_filter.assert_not_called()

        self.verifier_aucune_ecriture()

    # ========================================================
    # 7. COMPTE DÉPÔT
    # ========================================================

    def test_rejeu_sans_nouveau_debit(self):

        self.prepared = [
            {
                "mode": self.mode_depot,
                "montant": Decimal("150000.00"),
                "reference": "",
                "provider_reference": "",
                "numero_compte": "DEPOT-001",
            }
        ]

        self.mock_prepare.return_value = (
            self.prepared,
            Decimal("150000.00"),
        )

        self.existant.request_fingerprint = (
            self.empreinte()
        )

        self.snapshot["depot_transaction_ids"] = [
            501
        ]

        resultat = self.effectuer(
            lignes_data=[
                {
                    "mode": "depot",
                    "montant": "150000.00",
                    "numero_compte": "DEPOT-001",
                }
            ]
        )

        self.assertEqual(
            resultat["depot_transaction_ids"],
            [501],
        )

        self.verifier_aucune_ecriture()

    # ========================================================
    # 8. CONFLITS DE CRÉATION
    # ========================================================

    def test_conflit_integrite_meme_demande(self):

        self.facture.status = (
            Facture.STAT_NON_PAYE
        )

        self.facture.stock_consumed = False

        self.mock_filter.return_value.first.side_effect = [
            None,
            self.existant,
        ]

        self.mock_create.side_effect = (
            IntegrityError(
                "Clé unique déjà utilisée."
            )
        )

        with self.assertRaises(ValidationError) as ctx:

            self.effectuer()

        self.assertIn(
            "idempotency_key",
            ctx.exception.message_dict,
        )

        self.mock_create.assert_called_once()

        self.mock_lignes.assert_not_called()

        self.mock_confirm.assert_not_called()

    def test_conflit_integrite_autre_demande(self):

        self.facture.status = (
            Facture.STAT_NON_PAYE
        )

        self.facture.stock_consumed = False

        self.existant.created_by_id = 99

        self.mock_filter.return_value.first.side_effect = [
            None,
            self.existant,
        ]

        self.mock_create.side_effect = (
            IntegrityError(
                "Clé unique déjà utilisée."
            )
        )

        with self.assertRaises(ValidationError) as ctx:

            self.effectuer()

        self.assertIn(
            "idempotency_key",
            ctx.exception.message_dict,
        )

        self.mock_lignes.assert_not_called()

        self.mock_confirm.assert_not_called()

    def test_erreur_integrite_non_liee_a_la_cle(self):

        self.facture.status = (
            Facture.STAT_NON_PAYE
        )

        self.facture.stock_consumed = False

        self.mock_filter.return_value.first.side_effect = [
            None,
            None,
        ]

        self.mock_create.side_effect = (
            IntegrityError(
                "Autre erreur d'intégrité."
            )
        )

        with self.assertRaises(IntegrityError):

            self.effectuer()

        self.mock_lignes.assert_not_called()

        self.mock_confirm.assert_not_called()
        
        

