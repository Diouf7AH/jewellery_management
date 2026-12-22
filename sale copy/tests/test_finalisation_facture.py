# sale/tests/test_finalisation_facture.py

from decimal import Decimal
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage
from django.test import TestCase, override_settings

from inventory.models import InventoryMovement, MovementType
from sale.models import Facture, Paiement, PaiementLigne
from sale.services.facture_hash_service import (generate_facture_hash,
                                                verify_facture_hash)
from sale.services.facture_pdf_service import generate_facture_pdf
from sale.services.facture_qr_service import generate_facture_qr
from sale.services.paiement_service import (_generate_final_invoice,
                                            effectuer_paiement_vente)
from sale.services.sale_service import create_sale_one_vendor
from sale.tests.factories import create_sale_environment

SERVICE = "sale.services.paiement_service"


@override_settings(
    FACTURE_SIGNING_KEY=(
        "test-signature-rio-gold-0123456789abcdef"
    )
)
class FinalisationFactureTests(TestCase):

    # ========================================================
    # 1. ENVIRONNEMENT DE TEST
    # ========================================================

    @classmethod
    def setUpTestData(cls):

        cls.env = create_sale_environment(
            quantite_achetee=10,
            quantite_allouee=5,
        )

    def setUp(self):

        # Stockage temporaire réservé aux tests.
        self.media_temp = TemporaryDirectory()

        self.addCleanup(
            self.media_temp.cleanup
        )

        storage = FileSystemStorage(
            location=self.media_temp.name,
            base_url="/media-test/",
        )

        # Isolation explicite des fichiers documentaires.
        for nom_champ in (
            "qr_code_image",
            "facture_pdf",
        ):

            champ = Facture._meta.get_field(
                nom_champ
            )

            patcher = patch.object(
                champ,
                "storage",
                storage,
            )

            patcher.start()

            self.addCleanup(
                patcher.stop
            )

    # ========================================================
    # 2. OUTILS DE TEST
    # ========================================================

    def creer_vente(self):

        return create_sale_one_vendor(
            user=self.env["vendor_user"],
            role="vendor",
            payload={
                "client": {
                    "id": self.env["client"].pk,
                },
                "produits": [
                    {
                        "produit_line_id": (
                            self.env["produit_line"].pk
                        ),
                        "quantite": 2,
                        "prix_vente_grammes": "50000.00",
                        "remise": "0.00",
                    }
                ],
                "autres": [],
            },
        )

    def payer(
        self,
        facture,
        *,
        finaliser=True,
    ):

        with self.captureOnCommitCallbacks(
            execute=finaliser
        ):

            resultat = effectuer_paiement_vente(
                user=self.env["cashier_user"],
                numero_facture=facture.numero_facture,
                lignes_data=[
                    {
                        "mode_paiement": "cash",
                        "montant_paye": str(
                            facture.reste_a_payer
                        ),
                    }
                ],
                idempotency_key=uuid4(),
            )

        facture.refresh_from_db()

        return resultat

    def creer_facture_payee(
        self,
        *,
        finaliser=True,
    ):

        vente, facture, _ = self.creer_vente()

        self.payer(
            facture,
            finaliser=finaliser,
        )

        return facture

    def lire_fichier(self, fichier):

        self.assertTrue(fichier.name)

        self.assertTrue(
            fichier.storage.exists(
                fichier.name
            )
        )

        with fichier.storage.open(
            fichier.name,
            "rb",
        ) as document:

            return document.read()

    def verifier_paiement(self, facture):

        facture.refresh_from_db()

        self.assertEqual(
            facture.status,
            Facture.STAT_PAYE,
        )

        self.assertEqual(
            facture.type_facture,
            Facture.TYPE_FACTURE,
        )

        self.assertEqual(
            facture.total_paye,
            Decimal("300000.00"),
        )

        self.assertEqual(
            facture.reste_a_payer,
            Decimal("0.00"),
        )

        self.assertTrue(
            facture.est_reglee()
        )

        self.assertTrue(
            facture.stock_consumed
        )

        self.assertEqual(
            Paiement.objects.filter(
                facture=facture,
            ).count(),
            1,
        )

        self.assertEqual(
            PaiementLigne.objects.filter(
                paiement__facture=facture,
            ).count(),
            1,
        )

        self.assertEqual(
            InventoryMovement.objects.filter(
                facture=facture,
                movement_type=MovementType.SALE_OUT,
            ).count(),
            1,
        )

        vendor_stock = self.env["vendor_stock"]

        vendor_stock.refresh_from_db()

        self.assertEqual(
            vendor_stock.quantite_vendue,
            2,
        )

    def verifier_documents_absents(
        self,
        facture,
    ):

        facture.refresh_from_db()

        self.assertFalse(
            facture.integrity_hash
        )

        self.assertIsNone(
            facture.signed_at
        )

        self.assertFalse(
            facture.qr_code_image
        )

        self.assertFalse(
            facture.facture_pdf
        )

        self.assertFalse(
            facture.is_locked
        )

        self.assertIsNone(
            facture.locked_at
        )

    def verifier_documents_finalises(
        self,
        facture,
    ):

        facture.refresh_from_db()

        self.assertTrue(
            facture.integrity_hash
        )

        self.assertEqual(
            len(facture.integrity_hash),
            64,
        )

        self.assertIsNotNone(
            facture.signed_at
        )

        self.assertTrue(
            verify_facture_hash(facture)
        )

        qr_content = self.lire_fichier(
            facture.qr_code_image
        )

        self.assertTrue(
            qr_content.startswith(
                b"\x89PNG\r\n\x1a\n"
            )
        )

        pdf_content = self.lire_fichier(
            facture.facture_pdf
        )

        self.assertTrue(
            pdf_content.startswith(b"%PDF-")
        )

        self.assertTrue(
            facture.is_locked
        )

        self.assertIsNotNone(
            facture.locked_at
        )

    # ========================================================
    # TEST 01. FINALISATION COMPLETE APRES PAIEMENT
    # ========================================================

    def test_finalisation_complete(self):

        facture = self.creer_facture_payee()

        self.verifier_paiement(facture)

        self.verifier_documents_finalises(
            facture
        )

    # ========================================================
    # TEST 02. SIGNATURE HMAC VALIDE
    # ========================================================

    def test_signature_hmac_valide(self):

        facture = self.creer_facture_payee(
            finaliser=False,
        )

        signature = generate_facture_hash(
            facture
        )

        facture.refresh_from_db()

        self.assertEqual(
            facture.integrity_hash,
            signature,
        )

        self.assertRegex(
            signature,
            r"^[a-f0-9]{64}$",
        )

        self.assertIsNotNone(
            facture.signed_at
        )

        self.assertTrue(
            verify_facture_hash(facture)
        )

        # Une autre clé ne doit pas valider
        # la signature existante.
        with self.settings(
            FACTURE_SIGNING_KEY=(
                "autre-cle-test-rio-gold-0123456789"
            )
        ):

            self.assertFalse(
                verify_facture_hash(facture)
            )

        self.assertTrue(
            verify_facture_hash(facture)
        )

    # ========================================================
    # TEST 03. GENERATION REELLE DU QR CODE
    # ========================================================

    def test_generation_qr_code(self):

        facture = self.creer_facture_payee(
            finaliser=False,
        )

        generate_facture_hash(facture)

        facture.refresh_from_db()

        generate_facture_qr(facture)

        facture.refresh_from_db()

        contenu = self.lire_fichier(
            facture.qr_code_image
        )

        self.assertTrue(
            contenu.startswith(
                b"\x89PNG\r\n\x1a\n"
            )
        )

        self.assertFalse(
            facture.facture_pdf
        )

        self.assertFalse(
            facture.is_locked
        )

    # ========================================================
    # TEST 04. GENERATION REELLE DU PDF
    # ========================================================

    def test_generation_pdf_definitif(self):

        facture = self.creer_facture_payee(
            finaliser=False,
        )

        generate_facture_hash(facture)

        facture.refresh_from_db()

        generate_facture_qr(facture)

        facture.refresh_from_db()

        generate_facture_pdf(facture)

        facture.refresh_from_db()

        contenu = self.lire_fichier(
            facture.facture_pdf
        )

        self.assertTrue(
            contenu.startswith(b"%PDF-")
        )

        self.assertTrue(
            contenu.rstrip().endswith(
                b"%%EOF"
            )
        )

        self.assertTrue(
            facture.facture_pdf.name.endswith(
                ".pdf"
            )
        )

        self.assertFalse(
            facture.is_locked
        )

    # ========================================================
    # TEST 05. FINALISATION IDEMPOTENTE
    # ========================================================

    def test_finalisation_idempotente(self):

        facture = self.creer_facture_payee()

        self.verifier_documents_finalises(
            facture
        )

        signature = facture.integrity_hash

        signed_at = facture.signed_at

        locked_at = facture.locked_at

        nom_qr = facture.qr_code_image.name

        nom_pdf = facture.facture_pdf.name

        contenu_qr = self.lire_fichier(
            facture.qr_code_image
        )

        contenu_pdf = self.lire_fichier(
            facture.facture_pdf
        )

        with (
            patch(
                f"{SERVICE}.generate_facture_hash"
            ) as mock_hash,
            patch(
                f"{SERVICE}.generate_facture_qr"
            ) as mock_qr,
            patch(
                f"{SERVICE}.generate_facture_pdf"
            ) as mock_pdf,
        ):

            _generate_final_invoice(
                facture.pk
            )

            mock_hash.assert_not_called()

            mock_qr.assert_not_called()

            mock_pdf.assert_not_called()

        facture.refresh_from_db()

        self.assertEqual(
            facture.integrity_hash,
            signature,
        )

        self.assertEqual(
            facture.signed_at,
            signed_at,
        )

        self.assertEqual(
            facture.locked_at,
            locked_at,
        )

        self.assertEqual(
            facture.qr_code_image.name,
            nom_qr,
        )

        self.assertEqual(
            facture.facture_pdf.name,
            nom_pdf,
        )

        self.assertEqual(
            self.lire_fichier(
                facture.qr_code_image
            ),
            contenu_qr,
        )

        self.assertEqual(
            self.lire_fichier(
                facture.facture_pdf
            ),
            contenu_pdf,
        )

        self.verifier_paiement(facture)

    # ========================================================
    # TEST 06. PROFORMA NON PAYEE REFUSEE
    # ========================================================

    def test_proforma_non_payee_refusee(self):

        vente, facture, _ = self.creer_vente()

        for generateur in (
            generate_facture_hash,
            generate_facture_qr,
            generate_facture_pdf,
        ):

            with self.subTest(
                generateur=generateur.__name__
            ):

                with self.assertRaises(
                    ValidationError
                ):

                    generateur(facture)

        with self.assertLogs(
            SERVICE,
            level="ERROR",
        ):

            _generate_final_invoice(
                facture.pk
            )

        self.verifier_documents_absents(
            facture
        )

        self.assertEqual(
            facture.status,
            Facture.STAT_NON_PAYE,
        )

        self.assertFalse(
            Paiement.objects.filter(
                facture=facture,
            ).exists()
        )

    # ========================================================
    # TEST 07. STOCK NON CONSOMME
    # ========================================================

    def test_stock_non_consomme_refuse(self):

        facture = self.creer_facture_payee(
            finaliser=False,
        )

        # Simulation volontaire d'une incohérence
        # historique dans la base de test.
        Facture.objects.filter(
            pk=facture.pk,
        ).update(
            stock_consumed=False,
        )

        facture.refresh_from_db()

        for generateur in (
            generate_facture_hash,
            generate_facture_qr,
            generate_facture_pdf,
        ):

            with self.subTest(
                generateur=generateur.__name__
            ):

                with self.assertRaises(
                    ValidationError
                ) as erreur:

                    generateur(facture)

                self.assertIn(
                    "stock",
                    erreur.exception.message_dict,
                )

        with self.assertLogs(
            SERVICE,
            level="ERROR",
        ):

            _generate_final_invoice(
                facture.pk
            )

        self.verifier_documents_absents(
            facture
        )

    # ========================================================
    # TEST 08. REMPLACEMENT SIGNATURE INTERDIT
    # ========================================================

    def test_remplacement_signature_interdit(self):

        facture = self.creer_facture_payee(
            finaliser=False,
        )

        signature = generate_facture_hash(
            facture
        )

        facture.refresh_from_db()

        signed_at = facture.signed_at

        with self.assertRaises(
            ValidationError
        ) as erreur:

            generate_facture_hash(
                facture
            )

        self.assertIn(
            "integrity_hash",
            erreur.exception.message_dict,
        )

        facture.refresh_from_db()

        self.assertEqual(
            facture.integrity_hash,
            signature,
        )

        self.assertEqual(
            facture.signed_at,
            signed_at,
        )

    # ========================================================
    # TEST 09. FACTURE VERROUILLEE NON MODIFIABLE
    # ========================================================

    def test_facture_verrouillee_non_modifiable(self):

        facture = self.creer_facture_payee()

        self.verifier_documents_finalises(
            facture
        )

        signature = facture.integrity_hash

        facture.integrity_hash = "0" * 64

        with self.assertRaises(
            ValidationError
        ):

            facture.save(
                update_fields=[
                    "integrity_hash",
                ]
            )

        facture.refresh_from_db()

        self.assertEqual(
            facture.integrity_hash,
            signature,
        )

        self.assertTrue(
            facture.is_locked
        )

        self.assertTrue(
            verify_facture_hash(facture)
        )

    # ========================================================
    # TEST 10. ECHEC PDF SANS ANNULATION DU PAIEMENT
    # ========================================================

    def test_echec_pdf_conserve_paiement(self):

        vente, facture, _ = self.creer_vente()

        with patch(
            f"{SERVICE}.generate_facture_pdf",
            side_effect=OSError(
                "Erreur de stockage simulée."
            ),
        ) as mock_pdf:

            with self.assertLogs(
                SERVICE,
                level="ERROR",
            ):

                self.payer(facture)

            mock_pdf.assert_called_once()

        self.verifier_paiement(facture)

        # La transaction documentaire est annulée.
        self.verifier_documents_absents(
            facture
        )

    # ========================================================
    # TEST 11. REPRISE APRES ECHEC DOCUMENTAIRE
    # ========================================================

    def test_reprise_apres_echec_documentaire(self):

        vente, facture, _ = self.creer_vente()

        with patch(
            f"{SERVICE}.generate_facture_pdf",
            side_effect=OSError(
                "Erreur temporaire simulée."
            ),
        ):

            with self.assertLogs(
                SERVICE,
                level="ERROR",
            ):

                self.payer(facture)

        self.verifier_paiement(facture)

        self.verifier_documents_absents(
            facture
        )

        # Reprise documentaire uniquement.
        _generate_final_invoice(
            facture.pk
        )

        self.verifier_documents_finalises(
            facture
        )

        # Aucun deuxième paiement ni SALE_OUT.
        self.verifier_paiement(facture)

    # ========================================================
    # TEST 12. PDF ORIGINAL MANQUANT
    # ========================================================

    def test_pdf_original_manquant(self):

        facture = self.creer_facture_payee()

        self.verifier_documents_finalises(
            facture
        )

        nom_pdf = facture.facture_pdf.name

        storage = facture.facture_pdf.storage

        locked_at = facture.locked_at

        signature = facture.integrity_hash

        # Suppression uniquement dans le stockage
        # temporaire du test.
        storage.delete(nom_pdf)

        self.assertFalse(
            storage.exists(nom_pdf)
        )

        with self.assertRaises(
            ValidationError
        ) as erreur:

            generate_facture_pdf(
                facture
            )

        self.assertIn(
            "facture_pdf",
            erreur.exception.message_dict,
        )

        with patch(
            f"{SERVICE}.generate_facture_pdf"
        ) as mock_pdf:

            with self.assertLogs(
                SERVICE,
                level="ERROR",
            ):

                _generate_final_invoice(
                    facture.pk
                )

            mock_pdf.assert_not_called()

        facture.refresh_from_db()

        self.assertEqual(
            facture.facture_pdf.name,
            nom_pdf,
        )

        self.assertFalse(
            storage.exists(nom_pdf)
        )

        self.assertEqual(
            facture.integrity_hash,
            signature,
        )

        self.assertEqual(
            facture.locked_at,
            locked_at,
        )

        self.assertTrue(
            facture.is_locked
        )

        self.verifier_paiement(facture)
        
        