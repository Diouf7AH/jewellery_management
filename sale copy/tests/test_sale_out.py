# sale/tests/test_sale_out.py

from decimal import Decimal
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.test import TestCase

from inventory.models import Bucket, InventoryMovement, MovementType
from sale.models import Facture, Paiement, PaiementLigne
from sale.services.confirm_service import confirm_sale_out_from_vendor
from sale.services.paiement_service import effectuer_paiement_vente
from sale.services.sale_service import create_sale_one_vendor
from sale.tests.factories import create_sale_environment


class SaleOutIntegrationTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.env = create_sale_environment(
            quantite_achetee=10,
            quantite_allouee=5,
        )

    # ========================================================
    # OUTILS DE TEST
    # ========================================================

    def creer_vente(self, quantite=2):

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
                        "quantite": quantite,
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
        montant=None,
        lignes=None,
        cle=None,
    ):

        if cle is None:
            cle = uuid4()

        if lignes is None:

            if montant is None:
                montant = facture.reste_a_payer

            lignes = [
                {
                    "mode_paiement": "cash",
                    "montant_paye": str(montant),
                }
            ]

        return effectuer_paiement_vente(
            user=self.env["cashier_user"],
            numero_facture=facture.numero_facture,
            lignes_data=lignes,
            idempotency_key=cle,
        )

    def mouvements_sale_out(self, vente=None):

        queryset = InventoryMovement.objects.filter(
            movement_type=MovementType.SALE_OUT,
            produit_line=self.env["produit_line"],
        )

        if vente is not None:
            queryset = queryset.filter(
                vente=vente,
            )

        return queryset

    def verifier_stock(self, *, vendue):

        produit_line = self.env["produit_line"]
        stock = self.env["stock"]
        vendor_stock = self.env["vendor_stock"]

        produit_line.refresh_from_db()
        stock.refresh_from_db()
        vendor_stock.refresh_from_db()

        # Quantité historique achetée.
        self.assertEqual(
            produit_line.quantite,
            10,
        )

        # Stock magasin non affecté.
        self.assertEqual(
            stock.en_stock,
            5,
        )

        # Quantité affectée au vendeur.
        self.assertEqual(
            vendor_stock.quantite_allouee,
            5,
        )

        # Quantité réellement vendue.
        self.assertEqual(
            vendor_stock.quantite_vendue,
            vendue,
        )

        self.assertEqual(
            vendor_stock.quantite_disponible,
            5 - vendue,
        )

    def verifier_facture_non_payee(self, facture):

        facture.refresh_from_db()

        self.assertEqual(
            facture.status,
            Facture.STAT_NON_PAYE,
        )

        self.assertEqual(
            facture.type_facture,
            Facture.TYPE_PROFORMA,
        )

        self.assertFalse(
            facture.stock_consumed,
        )

        self.assertEqual(
            facture.total_paye,
            Decimal("0.00"),
        )

        self.assertFalse(
            Paiement.objects.filter(
                facture=facture,
            ).exists()
        )

    # ========================================================
    # 1. CREATION PROFORMA SANS CONSOMMATION
    # ========================================================

    def test_creation_proforma_sans_consommation(self):

        vente, facture, audit = self.creer_vente(
            quantite=2,
        )

        self.assertIsNotNone(vente.pk)
        self.assertIsNotNone(facture.pk)

        self.assertEqual(audit, 0)

        self.assertEqual(
            facture.montant_total,
            Decimal("300000.00"),
        )

        self.verifier_facture_non_payee(facture)

        self.verifier_stock(vendue=0)

        self.assertFalse(
            self.mouvements_sale_out().exists()
        )

    # ========================================================
    # 2. PLUSIEURS PROFORMAS SANS RESERVATION
    # ========================================================

    def test_plusieurs_proformas_sans_reservation(self):

        vente1, facture1, _ = self.creer_vente(
            quantite=5,
        )

        vente2, facture2, _ = self.creer_vente(
            quantite=5,
        )

        self.assertNotEqual(
            vente1.pk,
            vente2.pk,
        )

        self.assertNotEqual(
            facture1.pk,
            facture2.pk,
        )

        self.verifier_facture_non_payee(facture1)
        self.verifier_facture_non_payee(facture2)

        self.verifier_stock(vendue=0)

        self.assertFalse(
            self.mouvements_sale_out().exists()
        )

    # ========================================================
    # 3. PAIEMENT PARTIEL REFUSE
    # ========================================================

    def test_paiement_partiel_refuse(self):

        vente, facture, _ = self.creer_vente()

        with self.assertRaises(ValidationError):

            self.payer(
                facture,
                montant=Decimal("100000.00"),
            )

        self.verifier_facture_non_payee(facture)

        self.verifier_stock(vendue=0)

        self.assertFalse(
            self.mouvements_sale_out(vente).exists()
        )

    # ========================================================
    # 4. PAIEMENT SUPERIEUR AU TOTAL REFUSE
    # ========================================================

    def test_paiement_excessif_refuse(self):

        vente, facture, _ = self.creer_vente()

        with self.assertRaises(ValidationError):

            self.payer(
                facture,
                montant=Decimal("350000.00"),
            )

        self.verifier_facture_non_payee(facture)

        self.verifier_stock(vendue=0)

        self.assertFalse(
            self.mouvements_sale_out(vente).exists()
        )

    # ========================================================
    # 5. PAIEMENT INTEGRAL EN ESPECES
    # ========================================================

    def test_paiement_integral_cash(self):

        vente, facture, _ = self.creer_vente(
            quantite=2,
        )

        self.payer(
            facture,
            montant=Decimal("300000.00"),
        )

        facture.refresh_from_db()

        self.assertEqual(
            facture.status,
            Facture.STAT_PAYE,
        )

        self.assertEqual(
            facture.type_facture,
            Facture.TYPE_FACTURE,
        )

        self.assertTrue(
            facture.stock_consumed,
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
            facture.est_reglee(),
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

        self.verifier_stock(vendue=2)

        self.assertEqual(
            self.mouvements_sale_out(vente).count(),
            1,
        )

    # ========================================================
    # 6. PAIEMENT INTEGRAL MULTIMODE
    # ========================================================

    def test_paiement_integral_multimode(self):

        vente, facture, _ = self.creer_vente()

        self.payer(
            facture,
            lignes=[
                {
                    "mode_paiement": "cash",
                    "montant_paye": "100000.00",
                },
                {
                    "mode_paiement": "wave",
                    "montant_paye": "200000.00",
                    "reference": "WAVE-TEST-001",
                    "provider_reference": "WAVE-TEST-001",
                },
            ],
        )

        facture.refresh_from_db()

        self.assertEqual(
            facture.status,
            Facture.STAT_PAYE,
        )

        self.assertTrue(
            facture.stock_consumed,
        )

        self.assertEqual(
            facture.total_paye,
            Decimal("300000.00"),
        )

        self.assertEqual(
            Paiement.objects.filter(
                facture=facture,
            ).count(),
            1,
        )

        lignes = PaiementLigne.objects.filter(
            paiement__facture=facture,
        )

        self.assertEqual(
            lignes.count(),
            2,
        )

        montants = {
            ligne.mode_paiement.code: ligne.montant_paye
            for ligne in lignes
        }

        self.assertEqual(
            montants,
            {
                "cash": Decimal("100000.00"),
                "wave": Decimal("200000.00"),
            },
        )

        self.verifier_stock(vendue=2)

        self.assertEqual(
            self.mouvements_sale_out(vente).count(),
            1,
        )

    # ========================================================
    # 7. CONTROLE DU MOUVEMENT SALE_OUT
    # ========================================================

    def test_mouvement_sale_out_complet(self):

        vente, facture, _ = self.creer_vente(
            quantite=2,
        )

        self.payer(facture)

        mouvement = self.mouvements_sale_out(
            vente
        ).get()

        self.assertEqual(
            mouvement.movement_type,
            MovementType.SALE_OUT,
        )

        self.assertEqual(
            mouvement.qty,
            2,
        )

        self.assertEqual(
            mouvement.vendor_id,
            self.env["vendor"].pk,
        )

        self.assertEqual(
            mouvement.produit_line_id,
            self.env["produit_line"].pk,
        )

        self.assertEqual(
            mouvement.produit_id,
            self.env["produit"].pk,
        )

        self.assertEqual(
            mouvement.facture_id,
            facture.pk,
        )

        self.assertEqual(
            mouvement.vente_id,
            vente.pk,
        )

        self.assertEqual(
            mouvement.vente_ligne_id,
            vente.lignes.get().pk,
        )

        self.assertEqual(
            mouvement.lot_id,
            self.env["lot"].pk,
        )

        self.assertTrue(
            mouvement.stock_consumed,
        )

        self.assertTrue(
            mouvement.is_locked,
        )

        self.assertTrue(
            mouvement.sale_out_unique_key,
        )

        self.assertEqual(
            mouvement.created_by_id,
            self.env["cashier_user"].pk,
        )

    # ========================================================
    # 8. DOUBLE CONSOMMATION INTERDITE
    # ========================================================

    def test_double_consommation_interdite(self):

        vente, facture, _ = self.creer_vente()

        self.payer(facture)

        facture.refresh_from_db()

        resultat = confirm_sale_out_from_vendor(
            facture=facture,
            by_user=self.env["cashier_user"],
        )

        self.assertEqual(
            resultat["created"],
            0,
        )

        self.verifier_stock(vendue=2)

        self.assertEqual(
            self.mouvements_sale_out(vente).count(),
            1,
        )

    # ========================================================
    # 9. REJEU IDEMPOTENT DU PAIEMENT
    # ========================================================

    def test_rejeu_idempotent_paiement(self):

        vente, facture, _ = self.creer_vente()

        cle = uuid4()

        lignes = [
            {
                "mode_paiement": "cash",
                "montant_paye": "300000.00",
            }
        ]

        resultat1 = self.payer(
            facture,
            lignes=lignes,
            cle=cle,
        )

        resultat2 = self.payer(
            facture,
            lignes=lignes,
            cle=cle,
        )

        self.assertEqual(
            resultat1,
            resultat2,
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
            self.mouvements_sale_out(vente).count(),
            1,
        )

        self.verifier_stock(vendue=2)

    # ========================================================
    # 10. STOCK INSUFFISANT AU MOMENT DU PAIEMENT
    # ========================================================

    def test_stock_insuffisant_au_paiement(self):

        vente1, facture1, _ = self.creer_vente(
            quantite=5,
        )

        vente2, facture2, _ = self.creer_vente(
            quantite=5,
        )

        # Les deux proformas sont valides.
        # Aucun stock n'est réservé.

        self.verifier_stock(vendue=0)

        # La première facture consomme tout
        # le stock disponible du vendeur.

        self.payer(facture1)

        self.verifier_stock(vendue=5)

        # La deuxième facture ne peut plus
        # être payée faute de stock.

        with self.assertRaises(ValidationError):

            self.payer(facture2)

        self.verifier_facture_non_payee(facture2)

        self.assertFalse(
            self.mouvements_sale_out(vente2).exists()
        )

        self.assertFalse(
            PaiementLigne.objects.filter(
                paiement__facture=facture2,
            ).exists()
        )

        self.assertEqual(
            self.mouvements_sale_out(vente1).count(),
            1,
        )

        self.assertEqual(
            self.mouvements_sale_out().count(),
            1,
        )

        self.verifier_stock(vendue=5)
        
        