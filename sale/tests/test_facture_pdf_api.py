# sale/tests/test_facture_pdf_api.py

from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from django.core.files.storage import FileSystemStorage
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITransactionTestCase

from sale.models import Facture, Paiement
from sale.services.paiement_service import effectuer_paiement_vente
from sale.services.sale_service import create_sale_one_vendor
from sale.tests.factories import (create_bijouterie, create_cashier,
                                  create_manager, create_sale_environment,
                                  create_user, create_vendor)


@override_settings(
    FACTURE_SIGNING_KEY=(
        "test-signature-rio-gold-0123456789abcdef"
    )
)
class FacturePDFAPITests(APITransactionTestCase):

    # ========================================================
    # 1. ENVIRONNEMENT DE TEST
    # ========================================================

    @classmethod
    def initialiser_donnees(self):

        self.env = create_sale_environment(
            quantite_achetee=10,
            quantite_allouee=5,
        )

        self.autre_bijouterie = create_bijouterie()

        self.autre_vendor = create_vendor(
            bijouterie=self.env["bijouterie"],
        )

        self.vendor_externe = create_vendor(
            bijouterie=self.autre_bijouterie,
        )

        self.cashier_externe = create_cashier(
            bijouterie=self.autre_bijouterie,
        )

        self.manager = create_manager(
            bijouteries=[
                self.env["bijouterie"],
            ],
        )

        self.manager_externe = create_manager(
            bijouteries=[
                self.autre_bijouterie,
            ],
        )

        self.utilisateur_simple = create_user()

        self.vendor_desactive = create_vendor(
            bijouterie=self.env["bijouterie"],
            verifie=False,
        )

    def setUp(self):

        super().setUp()

        # ========================================================
        # STOCKAGE TEMPORAIRE DES DOCUMENTS
        # ========================================================

        self.media_temp = TemporaryDirectory()

        self.addCleanup(
            self.media_temp.cleanup
        )

        storage = FileSystemStorage(
            location=self.media_temp.name,
            base_url="/media-test/",
        )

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
        # INITIALISATION DES DONNÉES
        # ========================================================

        self.initialiser_donnees()

    # ========================================================
    # 2. OUTILS DE TEST
    # ========================================================

    def creer_proforma(self):

        vente, facture, _ = create_sale_one_vendor(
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

        return facture

    def creer_facture_payee(
        self,
        *,
        finaliser=True,
    ):

        facture = self.creer_proforma()

        # ========================================================
        # DONNÉES DU PAIEMENT
        # ========================================================

        donnees_paiement = {
            "user": self.env["cashier_user"],
            "numero_facture": facture.numero_facture,
            "lignes_data": [
                {
                    "mode_paiement": "cash",
                    "montant_paye": str(
                        facture.reste_a_payer
                    ),
                }
            ],
            "idempotency_key": uuid4(),
        }

        # ========================================================
        # PAIEMENT AVEC FINALISATION DOCUMENTAIRE
        # ========================================================

        if finaliser:

            effectuer_paiement_vente(
                **donnees_paiement
            )

        # ========================================================
        # PAIEMENT SANS FINALISATION DOCUMENTAIRE
        # ========================================================

        else:

            with patch(
                "sale.services.paiement_service."
                "_generate_final_invoice",
                return_value=None,
            ) as mock_finalisation:

                effectuer_paiement_vente(
                    **donnees_paiement
                )

                mock_finalisation.assert_called_once_with(
                    facture.pk
                )

        # ========================================================
        # VÉRIFICATION DU PAIEMENT
        # ========================================================

        facture.refresh_from_db()

        self.assertEqual(
            facture.status,
            Facture.STAT_PAYE,
        )

        self.assertTrue(
            facture.stock_consumed
        )

        # ========================================================
        # VÉRIFICATION DOCUMENTAIRE
        # ========================================================

        if finaliser:

            self.assertTrue(
                facture.is_locked
            )

            self.assertTrue(
                facture.facture_pdf
            )

        else:

            self.assertFalse(
                facture.is_locked
            )

            self.assertFalse(
                facture.facture_pdf
            )

        return facture

    def url_facture(self, facture):

        return reverse(
            "facture-a5-portrait",
            kwargs={
                "uuid": facture.uuid,
            },
        )

    def telecharger(
        self,
        facture,
        user,
    ):

        self.client.force_authenticate(
            user=user
        )

        return self.client.get(
            self.url_facture(facture)
        )

    def verifier_reponse_pdf(
        self,
        response,
    ):

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response["Content-Type"],
            "application/pdf",
        )

        self.assertIn(
            "attachment",
            response["Content-Disposition"],
        )

        self.assertIn(
            "no-store",
            response["Cache-Control"],
        )

        self.assertEqual(
            response["X-Content-Type-Options"],
            "nosniff",
        )

        self.assertTrue(
            response.streaming
        )

        try:

            contenu = b"".join(
                response.streaming_content
            )

        finally:

            response.close()

        self.assertTrue(
            contenu.startswith(b"%PDF-")
        )

        self.assertTrue(
            contenu.rstrip().endswith(b"%%EOF")
        )

        return contenu

    def verifier_erreur(
        self,
        response,
        status_code,
        code=None,
    ):

        self.assertEqual(
            response.status_code,
            status_code,
        )

        if code is not None:

            self.assertEqual(
                response.data["code"],
                code,
            )

    # ========================================================
    # TEST 01. PROFORMA DYNAMIQUE
    # ========================================================

    def test_telecharger_proforma(self):

        facture = self.creer_proforma()

        response = self.telecharger(
            facture,
            self.env["vendor_user"],
        )

        self.verifier_reponse_pdf(
            response
        )

        facture.refresh_from_db()

        self.assertFalse(
            facture.facture_pdf
        )

        self.assertFalse(
            facture.integrity_hash
        )

        self.assertFalse(
            facture.qr_code_image
        )

        self.assertFalse(
            facture.is_locked
        )

        self.assertFalse(
            facture.stock_consumed
        )

        self.assertFalse(
            Paiement.objects.filter(
                facture=facture,
            ).exists()
        )

    # ========================================================
    # TEST 02. FACTURE DEFINITIVE
    # ========================================================

    def test_telecharger_facture_definitive(self):

        facture = self.creer_facture_payee()

        response = self.telecharger(
            facture,
            self.env["cashier_user"],
        )

        self.verifier_reponse_pdf(
            response
        )

    # ========================================================
    # TEST 03. PDF IDENTIQUE A L'ORIGINAL
    # ========================================================

    def test_pdf_identique_original(self):

        facture = self.creer_facture_payee()

        with facture.facture_pdf.open("rb") as fichier:

            original = fichier.read()

        with patch(
            "sale.views.build_facture_a5_portrait_pdf"
        ) as mock_builder:

            response = self.telecharger(
                facture,
                self.env["cashier_user"],
            )

            contenu = self.verifier_reponse_pdf(
                response
            )

            mock_builder.assert_not_called()

        self.assertEqual(
            contenu,
            original,
        )

    # ========================================================
    # TEST 04. AUTHENTIFICATION OBLIGATOIRE
    # ========================================================

    def test_utilisateur_non_authentifie(self):

        facture = self.creer_proforma()

        response = self.client.get(
            self.url_facture(facture)
        )

        self.verifier_erreur(
            response,
            401,
        )

    # ========================================================
    # TEST 05. AUTRE VENDEUR MEME BIJOUTERIE
    # ========================================================

    def test_autre_vendeur_refuse(self):

        facture = self.creer_proforma()

        response = self.telecharger(
            facture,
            self.autre_vendor.user,
        )

        self.verifier_erreur(
            response,
            403,
            "FACTURE_ACCESS_DENIED",
        )

    # ========================================================
    # TEST 06. MANAGER AUTRE BIJOUTERIE
    # ========================================================

    def test_manager_externe_refuse(self):

        facture = self.creer_proforma()

        response = self.telecharger(
            facture,
            self.manager_externe.user,
        )

        self.verifier_erreur(
            response,
            403,
            "FACTURE_ACCESS_DENIED",
        )

    # ========================================================
    # TEST 07. CAISSIER AUTRE BIJOUTERIE
    # ========================================================

    def test_cashier_externe_refuse(self):

        facture = self.creer_proforma()

        response = self.telecharger(
            facture,
            self.cashier_externe.user,
        )

        self.verifier_erreur(
            response,
            403,
            "FACTURE_ACCESS_DENIED",
        )

    # ========================================================
    # TEST 08. UTILISATEUR SIMPLE
    # ========================================================

    def test_utilisateur_simple_refuse(self):

        facture = self.creer_proforma()

        response = self.telecharger(
            facture,
            self.utilisateur_simple,
        )

        self.verifier_erreur(
            response,
            403,
            "FACTURE_ACCESS_DENIED",
        )

    # ========================================================
    # TEST 09. UUID INEXISTANT
    # ========================================================

    def test_facture_inexistante(self):

        self.client.force_authenticate(
            user=self.env["cashier_user"],
        )

        url = reverse(
            "facture-a5-portrait",
            kwargs={
                "uuid": uuid4(),
            },
        )

        response = self.client.get(url)

        self.verifier_erreur(
            response,
            404,
            "FACTURE_NOT_FOUND",
        )

    # ========================================================
    # TEST 10. PDF ORIGINAL MANQUANT
    # ========================================================

    def test_pdf_original_manquant(self):

        facture = self.creer_facture_payee()

        nom_pdf = facture.facture_pdf.name

        storage = facture.facture_pdf.storage

        storage.delete(nom_pdf)

        response = self.telecharger(
            facture,
            self.env["cashier_user"],
        )

        self.verifier_erreur(
            response,
            404,
            "FACTURE_PDF_NOT_FOUND",
        )

        facture.refresh_from_db()

        self.assertEqual(
            facture.facture_pdf.name,
            nom_pdf,
        )

        self.assertTrue(
            facture.is_locked
        )

        self.assertFalse(
            storage.exists(nom_pdf)
        )

    # ========================================================
    # TEST 11. FACTURE PAYEE NON FINALISEE
    # ========================================================

    def test_facture_non_finalisee(self):

        facture = self.creer_facture_payee(
            finaliser=False,
        )

        response = self.telecharger(
            facture,
            self.env["cashier_user"],
        )

        self.verifier_erreur(
            response,
            409,
            "FACTURE_NOT_FINALIZED",
        )

        facture.refresh_from_db()

        self.assertFalse(
            facture.is_locked
        )

        self.assertFalse(
            facture.facture_pdf
        )

        self.assertEqual(
            facture.status,
            Facture.STAT_PAYE,
        )

    # ========================================================
    # TEST 12. STOCK NON CONSOMME
    # ========================================================

    def test_stock_non_consomme(self):

        facture = self.creer_facture_payee(
            finaliser=False,
        )

        # Simulation d'une incohérence historique.
        Facture.objects.filter(
            pk=facture.pk,
        ).update(
            stock_consumed=False,
        )

        response = self.telecharger(
            facture,
            self.env["cashier_user"],
        )

        self.verifier_erreur(
            response,
            409,
            "FACTURE_STOCK_NOT_CONSUMED",
        )

    # ========================================================
    # TEST 13. TELECHARGEMENTS REPETES
    # ========================================================

    def test_telechargements_repetes(self):

        facture = self.creer_facture_payee()

        etat_initial = Facture.objects.filter(
            pk=facture.pk,
        ).values().get()

        documents = []

        for _ in range(3):

            response = self.telecharger(
                facture,
                self.env["cashier_user"],
            )

            documents.append(
                self.verifier_reponse_pdf(
                    response
                )
            )

        self.assertEqual(
            documents[0],
            documents[1],
        )

        self.assertEqual(
            documents[1],
            documents[2],
        )

        etat_final = Facture.objects.filter(
            pk=facture.pk,
        ).values().get()

        self.assertEqual(
            etat_initial,
            etat_final,
        )

        self.assertEqual(
            Paiement.objects.filter(
                facture=facture,
            ).count(),
            1,
        )

    # ========================================================
    # TEST 14. MANAGER AUTORISE
    # ========================================================

    def test_manager_autorise(self):

        facture = self.creer_facture_payee()

        response = self.telecharger(
            facture,
            self.manager.user,
        )

        self.verifier_reponse_pdf(
            response
        )

    # ========================================================
    # TEST 15. VENDEUR AUTRE BIJOUTERIE
    # ========================================================

    def test_vendor_externe_refuse(self):

        facture = self.creer_facture_payee()

        response = self.telecharger(
            facture,
            self.vendor_externe.user,
        )

        self.verifier_erreur(
            response,
            403,
            "FACTURE_ACCESS_DENIED",
        )

    # ========================================================
    # TEST 16. VENDEUR DESACTIVE
    # ========================================================

    def test_vendor_desactive_refuse(self):

        facture = self.creer_proforma()

        response = self.telecharger(
            facture,
            self.vendor_desactive.user,
        )

        self.verifier_erreur(
            response,
            403,
            "FACTURE_ACCESS_DENIED",
        )

    # ========================================================
    # TEST 17. PROPRIETAIRE DE LA VENTE
    # ========================================================

    def test_vendor_proprietaire_autorise(self):

        facture = self.creer_facture_payee()

        response = self.telecharger(
            facture,
            self.env["vendor_user"],
        )

        self.verifier_reponse_pdf(
            response
        )

    # ========================================================
    # TEST 18. COMPTE UTILISATEUR INACTIF
    # ========================================================

    def test_utilisateur_inactif_refuse(self):

        facture = self.creer_proforma()

        user = self.env["vendor_user"]

        user.is_active = False

        user.save(
            update_fields=["is_active"]
        )

        response = self.telecharger(
            facture,
            user,
        )

        self.verifier_erreur(
            response,
            403,
            "FACTURE_ACCESS_DENIED",
        )
        
        