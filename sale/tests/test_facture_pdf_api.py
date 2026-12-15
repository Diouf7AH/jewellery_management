# sale/tests/test_facture_pdf_api.py

from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from django.core.files.storage import FileSystemStorage
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITransactionTestCase
from rest_framework_simplejwt.tokens import AccessToken

from backend.roles import AUTH_SCOPE_PUBLIC, AUTH_SCOPE_STAFF, get_auth_scope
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

        # ====================================================
        # STOCKAGE TEMPORAIRE DES DOCUMENTS
        # ====================================================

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

        # ====================================================
        # INITIALISATION DES DONNÉES
        # ====================================================

        self.initialiser_donnees()

        # ====================================================
        # VÉRIFICATION DES PROFILS STAFF
        # ====================================================

        utilisateurs_staff = (
            self.env["vendor_user"],
            self.env["cashier_user"],
            self.manager.user,
            self.manager_externe.user,
            self.autre_vendor.user,
            self.vendor_externe.user,
            self.cashier_externe.user,
        )

        for user in utilisateurs_staff:

            user.refresh_from_db()

            self.assertEqual(
                get_auth_scope(user),
                AUTH_SCOPE_STAFF,
                msg=(
                    "Profil de test non éligible "
                    f"à l'espace Staff : {user.pk}"
                ),
            )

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

        # ====================================================
        # DONNÉES DU PAIEMENT
        # ====================================================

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

        # ====================================================
        # PAIEMENT AVEC FINALISATION DOCUMENTAIRE
        # ====================================================

        if finaliser:

            effectuer_paiement_vente(
                **donnees_paiement
            )

        # ====================================================
        # PAIEMENT SANS FINALISATION DOCUMENTAIRE
        # ====================================================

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

        # ====================================================
        # VÉRIFICATION DU PAIEMENT
        # ====================================================

        facture.refresh_from_db()

        self.assertEqual(
            facture.status,
            Facture.STAT_PAYE,
        )

        self.assertTrue(
            facture.stock_consumed
        )

        # ====================================================
        # VÉRIFICATION DOCUMENTAIRE
        # ====================================================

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

    # ========================================================
    # 3. URL DE TÉLÉCHARGEMENT
    # ========================================================

    def url_facture(self, facture):

        return reverse(
            "facture-a5-portrait",
            kwargs={
                "uuid": facture.uuid,
            },
        )

    # ========================================================
    # 4. AUTHENTIFICATION JWT POUR LES TESTS
    # ========================================================

    def authentifier_staff(
        self,
        user,
        *,
        scope=AUTH_SCOPE_STAFF,
    ):

        token = AccessToken.for_user(user)

        token["auth_scope"] = scope

        self.client.force_authenticate(
            user=user,
            token=token,
        )

    # ========================================================
    # 5. TÉLÉCHARGEMENT
    # ========================================================

    def telecharger(
        self,
        facture,
        user,
    ):

        self.authentifier_staff(user)

        return self.client.get(
            self.url_facture(facture)
        )

    # ========================================================
    # 6. VÉRIFICATION D'UNE RÉPONSE PDF
    # ========================================================

    def verifier_reponse_pdf(
        self,
        response,
    ):

        self.assertEqual(
            response.status_code,
            200,
            msg=repr(
                getattr(response, "data", None)
            ),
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

    # ========================================================
    # 7. VÉRIFICATION D'UNE ERREUR MÉTIER
    # ========================================================

    def verifier_erreur(
        self,
        response,
        status_code,
        code=None,
    ):

        data = getattr(
            response,
            "data",
            None,
        )

        self.assertEqual(
            response.status_code,
            status_code,
            msg=repr(data),
        )

        if code is not None:

            self.assertIsInstance(
                data,
                dict,
            )

            self.assertIn(
                "code",
                data,
                msg=repr(data),
            )

            self.assertEqual(
                data["code"],
                code,
            )

    # ========================================================
    # 8. VÉRIFICATION D'UN REFUS DE PERMISSION DRF
    # ========================================================

    def verifier_refus_permission(
        self,
        response,
    ):

        self.verifier_erreur(
            response,
            403,
        )

        self.assertIn(
            "detail",
            response.data,
        )

        self.assertEqual(
            response.data["detail"].code,
            "permission_denied",
        )

    # ========================================================
    # TEST 01. PROFORMA A5 INTERDITE
    # ========================================================

    def test_telecharger_proforma_a5_refusee(self):

        facture = self.creer_proforma()

        etat_initial = Facture.objects.filter(
            pk=facture.pk,
        ).values().get()

        response = self.telecharger(
            facture,
            self.env["vendor_user"],
        )

        self.verifier_erreur(
            response,
            400,
            "PROFORMA_A5_NOT_ALLOWED",
        )

        facture.refresh_from_db()

        self.assertEqual(
            facture.type_facture,
            Facture.TYPE_PROFORMA,
        )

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

        etat_final = Facture.objects.filter(
            pk=facture.pk,
        ).values().get()

        self.assertEqual(
            etat_initial,
            etat_final,
        )

    # ========================================================
    # TEST 02. FACTURE DÉFINITIVE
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
    # TEST 03. PDF IDENTIQUE À L'ORIGINAL
    # ========================================================

    def test_pdf_identique_original(self):

        facture = self.creer_facture_payee()

        nom_pdf = facture.facture_pdf.name

        etat_initial = Facture.objects.filter(
            pk=facture.pk,
        ).values().get()

        with facture.facture_pdf.open("rb") as fichier:

            original = fichier.read()

        with patch(
            "sale.services.facture_pdf_service."
            "build_facture_a5_portrait_pdf",
            side_effect=AssertionError(
                "Le PDF original ne doit pas être régénéré."
            ),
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

        facture.refresh_from_db()

        self.assertEqual(
            facture.facture_pdf.name,
            nom_pdf,
        )

        etat_final = Facture.objects.filter(
            pk=facture.pk,
        ).values().get()

        self.assertEqual(
            etat_initial,
            etat_final,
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
    # TEST 05. AUTRE VENDEUR DE LA MÊME BIJOUTERIE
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
    # TEST 06. MANAGER D'UNE AUTRE BIJOUTERIE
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
    # TEST 07. CAISSIER D'UNE AUTRE BIJOUTERIE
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
    # TEST 08. UTILISATEUR SIMPLE AVEC JWT PUBLIC
    # ========================================================

    def test_utilisateur_simple_refuse(self):

        facture = self.creer_proforma()

        self.authentifier_staff(
            self.utilisateur_simple,
            scope=AUTH_SCOPE_PUBLIC,
        )

        response = self.client.get(
            self.url_facture(facture)
        )

        self.verifier_refus_permission(
            response
        )

    # ========================================================
    # TEST 09. UUID INEXISTANT
    # ========================================================

    def test_facture_inexistante(self):

        self.authentifier_staff(
            self.env["cashier_user"]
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
    # TEST 11. FACTURE PAYÉE NON FINALISÉE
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
    # TEST 12. STOCK NON CONSOMMÉ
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

        facture.refresh_from_db()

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
    # TEST 13. TÉLÉCHARGEMENTS RÉPÉTÉS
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
    # TEST 14. MANAGER AUTORISÉ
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
    # TEST 15. VENDEUR D'UNE AUTRE BIJOUTERIE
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
    # TEST 16. VENDEUR NON VÉRIFIÉ
    # ========================================================

    def test_vendor_desactive_refuse(self):

        facture = self.creer_proforma()

        response = self.telecharger(
            facture,
            self.vendor_desactive.user,
        )

        self.verifier_refus_permission(
            response
        )

    # ========================================================
    # TEST 17. VENDEUR PROPRIÉTAIRE DE LA VENTE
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

        self.verifier_refus_permission(
            response
        )

    # ========================================================
    # TEST 19. FACTURE DÉFINITIVE NON PAYÉE
    # ========================================================

    def test_facture_definitive_non_payee_refusee(self):

        facture = self.creer_proforma()

        # Simulation d'une incohérence documentaire.

        Facture.objects.filter(
            pk=facture.pk,
        ).update(
            type_facture=Facture.TYPE_FACTURE,
        )

        facture.refresh_from_db()

        response = self.telecharger(
            facture,
            self.env["cashier_user"],
        )

        self.verifier_erreur(
            response,
            409,
            "FACTURE_NOT_PAID",
        )

    # ========================================================
    # TEST 20. PDF ORIGINAL INVALIDE
    # ========================================================

    def test_pdf_original_invalide_refuse(self):

        facture = self.creer_facture_payee()

        nom_pdf = facture.facture_pdf.name

        storage = facture.facture_pdf.storage

        contenu_invalide = b"DOCUMENT PDF INVALIDE"

        # Altération volontaire du fichier temporaire de test.

        with storage.open(nom_pdf, "wb") as fichier:

            fichier.write(
                contenu_invalide
            )

        response = self.telecharger(
            facture,
            self.env["cashier_user"],
        )

        self.verifier_erreur(
            response,
            500,
            "FACTURE_PDF_READ_FAILED",
        )

        # Vérifier qu'aucune régénération n'a été effectuée.

        with storage.open(nom_pdf, "rb") as fichier:

            self.assertEqual(
                fichier.read(),
                contenu_invalide,
            )

        facture.refresh_from_db()

        self.assertTrue(
            facture.is_locked
        )

        self.assertEqual(
            facture.facture_pdf.name,
            nom_pdf,
        )

    # ========================================================
    # TEST 21. FACTURE SANS SIGNATURE HMAC
    # ========================================================

    def test_facture_sans_signature_refusee(self):

        facture = self.creer_facture_payee()

        Facture.objects.filter(
            pk=facture.pk,
        ).update(
            integrity_hash="",
        )

        facture.refresh_from_db()

        response = self.telecharger(
            facture,
            self.env["cashier_user"],
        )

        self.verifier_erreur(
            response,
            409,
            "FACTURE_NOT_FINALIZED",
        )

    # ========================================================
    # TEST 22. FACTURE SANS QR OFFICIEL
    # ========================================================

    def test_facture_sans_qr_refusee(self):

        facture = self.creer_facture_payee()

        Facture.objects.filter(
            pk=facture.pk,
        ).update(
            qr_code_image="",
        )

        facture.refresh_from_db()

        response = self.telecharger(
            facture,
            self.env["cashier_user"],
        )

        self.verifier_erreur(
            response,
            409,
            "FACTURE_NOT_FINALIZED",
        )

    # ========================================================
    # TEST 23. FACTURE NON VERROUILLÉE
    # ========================================================

    def test_facture_non_verrouillee_refusee(self):

        facture = self.creer_facture_payee()

        Facture.objects.filter(
            pk=facture.pk,
        ).update(
            is_locked=False,
        )

        facture.refresh_from_db()

        response = self.telecharger(
            facture,
            self.env["cashier_user"],
        )

        self.verifier_erreur(
            response,
            409,
            "FACTURE_NOT_FINALIZED",
        )

    # ========================================================
    # TEST 24. DATE DE SIGNATURE MANQUANTE
    # ========================================================

    def test_facture_sans_date_signature_refusee(self):

        facture = self.creer_facture_payee()

        Facture.objects.filter(
            pk=facture.pk,
        ).update(
            signed_at=None,
        )

        facture.refresh_from_db()

        response = self.telecharger(
            facture,
            self.env["cashier_user"],
        )

        self.verifier_erreur(
            response,
            409,
            "FACTURE_NOT_FINALIZED",
        )

    # ========================================================
    # TEST 25. DATE DE VERROUILLAGE MANQUANTE
    # ========================================================

    def test_facture_sans_date_verrouillage_refusee(self):

        facture = self.creer_facture_payee()

        Facture.objects.filter(
            pk=facture.pk,
        ).update(
            locked_at=None,
        )

        facture.refresh_from_db()

        response = self.telecharger(
            facture,
            self.env["cashier_user"],
        )

        self.verifier_erreur(
            response,
            409,
            "FACTURE_NOT_FINALIZED",
        )