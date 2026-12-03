# sale/tests/test_creation_vente.py

from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.core.exceptions import ValidationError
from django.test import TestCase

from sale.services import sale_service as service

# ============================================================
# TESTS DE CRÉATION DES VENTES RIO-GOLD
# ============================================================

class CreationVenteTests(TestCase):

    # ========================================================
    # 1. CONFIGURATION
    # ========================================================

    def start_patch(self, target):

        patcher = patch.object(
            service,
            target,
        )

        mock = patcher.start()

        self.addCleanup(patcher.stop)

        return mock

    def setUp(self):

        # ----------------------------------------------------
        # UTILISATEUR
        # ----------------------------------------------------

        self.user = SimpleNamespace(
            pk=7,
        )

        # ----------------------------------------------------
        # BIJOUTERIE
        # ----------------------------------------------------

        self.bijouterie = SimpleNamespace(
            pk=3,
            appliquer_tva=False,
            taux_tva=Decimal("0.00"),
        )

        # ----------------------------------------------------
        # VENDEUR
        # ----------------------------------------------------

        self.vendor = SimpleNamespace(
            pk=9,
            verifie=True,
            bijouterie_id=3,
        )

        # ----------------------------------------------------
        # VENTE
        # ----------------------------------------------------

        self.vente = MagicMock()

        self.vente.pk = 42

        self.vente.montant_total = Decimal(
            "150000.00"
        )

        # ----------------------------------------------------
        # FACTURE
        # ----------------------------------------------------

        self.facture = SimpleNamespace(
            pk=50,
            type_facture=service.Facture.TYPE_PROFORMA,
            status=service.Facture.STAT_NON_PAYE,
            stock_consumed=False,
        )

        # ----------------------------------------------------
        # PRODUIT
        # ----------------------------------------------------

        self.produit = SimpleNamespace(
            marque_id=None,
            purete_id=None,
        )

        # ----------------------------------------------------
        # ACHAT ET LOT
        # ----------------------------------------------------

        self.achat = SimpleNamespace(
            bijouterie_id=self.bijouterie.pk,
        )

        self.lot = SimpleNamespace(
            pk=4,
            achat=self.achat,
        )

        # ----------------------------------------------------
        # LIGNE DE LOT
        # ----------------------------------------------------

        self.produit_line = SimpleNamespace(
            pk=15,
            produit=self.produit,
            lot_id=4,
            lot=self.lot,
            poids_unitaire_achat=Decimal("3.00"),
            pourcentage_occasion=Decimal("0.00"),
            etat="N",
        )

        # ----------------------------------------------------
        # MOCK : RÉSOLUTION DU VENDEUR
        # ----------------------------------------------------

        self.mock_resolve_vendor = self.start_patch(
            "resolve_vendor_and_bijouterie_for_sale"
        )

        self.mock_resolve_vendor.return_value = (
            self.vendor,
            self.bijouterie,
        )

        # ----------------------------------------------------
        # MOCK : CONSTRUCTEUR VENTE
        # ----------------------------------------------------

        self.mock_vente = self.start_patch(
            "Vente"
        )

        self.mock_vente.return_value = (
            self.vente
        )

        # ----------------------------------------------------
        # MOCK : RÉSOLUTION DU PRODUIT
        # ----------------------------------------------------

        self.mock_resolve_produit = self.start_patch(
            "resolve_produit_line_for_sale"
        )

        self.mock_resolve_produit.return_value = (
            self.produit_line
        )

        # ----------------------------------------------------
        # MOCK : CONTRÔLE DU STOCK
        # ----------------------------------------------------

        self.mock_stock = self.start_patch(
            "ensure_vendor_stock_available"
        )

        self.mock_stock.return_value = None

        # ----------------------------------------------------
        # MOCK : ORM PRODUIT LINE
        # ----------------------------------------------------

        self.mock_produit_line = self.start_patch(
            "ProduitLine"
        )

        self.mock_produit_line.objects.select_related.return_value.filter.side_effect = (
            lambda *, pk__in: [
                ligne
                for ligne in [self.produit_line]
                if ligne.pk in pk__in
            ]
        )

        # ----------------------------------------------------
        # MOCK : CRÉATION DES BIJOUX
        # ----------------------------------------------------

        patcher = patch.object(
            service.VenteProduit.objects,
            "create",
        )

        self.mock_vente_produit = patcher.start()

        self.addCleanup(patcher.stop)

        # ----------------------------------------------------
        # MOCK : CRÉATION DES PRESTATIONS
        # ----------------------------------------------------

        patcher = patch.object(
            service.VenteAutre.objects,
            "create",
        )

        self.mock_vente_autre = patcher.start()

        self.addCleanup(patcher.stop)

        # ----------------------------------------------------
        # MOCK : CRÉATION DE LA FACTURE
        # ----------------------------------------------------

        patcher = patch.object(
            service.Facture.objects,
            "create",
        )

        self.mock_facture = patcher.start()

        self.mock_facture.return_value = (
            self.facture
        )

        self.addCleanup(patcher.stop)

    # ========================================================
    # 2. HELPERS
    # ========================================================

    def creer(
        self,
        *,
        produits=None,
        autres=None,
    ):

        return service.create_sale_one_vendor(
            user=self.user,
            role="vendor",
            payload={
                "produits": produits or [],
                "autres": autres or [],
            },
        )

    def bijou(
        self,
        *,
        quantite=1,
    ):

        return {
            "produit_line_id": 15,
            "quantite": quantite,
            "prix_vente_grammes": "50000.00",
            "remise": "0.00",
        }

    def prestation(self):

        return {
            "type_autre": (
                service.VenteAutre.TYPE_CHOICES[0][0]
            ),
            "quantite": 1,
            "prix_unitaire": "10000.00",
        }

    # ========================================================
    # 3. PRESTATIONS UNIQUEMENT
    # ========================================================

    def test_prestations_seules_sans_facture(self):

        vente, facture, audit = self.creer(
            autres=[self.prestation()]
        )

        self.assertIs(
            vente,
            self.vente,
        )

        self.assertIsNone(facture)

        self.assertEqual(audit, 0)

        self.mock_vente_autre.assert_called_once()

        self.mock_facture.assert_not_called()

        self.mock_vente_produit.assert_not_called()

        self.mock_stock.assert_not_called()

        self.vente.save.assert_called_once_with(
            prefixe_operation="PREST"
        )

    # ========================================================
    # 4. BIJOUX UNIQUEMENT
    # ========================================================

    def test_bijoux_seuls_creent_proforma(self):

        vente, facture, audit = self.creer(
            produits=[self.bijou()]
        )

        self.assertIs(
            vente,
            self.vente,
        )

        self.assertIs(
            facture,
            self.facture,
        )

        self.assertEqual(audit, 0)

        self.mock_vente_produit.assert_called_once()

        self.mock_facture.assert_called_once()

        self.mock_vente_autre.assert_not_called()

        kwargs = self.mock_facture.call_args.kwargs

        self.assertEqual(
            kwargs["type_facture"],
            service.Facture.TYPE_PROFORMA,
        )

        self.assertEqual(
            kwargs["status"],
            service.Facture.STAT_NON_PAYE,
        )

        self.assertFalse(
            kwargs["stock_consumed"]
        )

        self.vente.save.assert_called_once_with(
            prefixe_operation="VENTE"
        )

    # ========================================================
    # 5. VENTE MIXTE
    # ========================================================

    def test_vente_mixte_cree_une_proforma(self):

        vente, facture, audit = self.creer(
            produits=[self.bijou()],
            autres=[self.prestation()],
        )

        self.assertIs(
            vente,
            self.vente,
        )

        self.assertIs(
            facture,
            self.facture,
        )

        self.assertEqual(audit, 0)

        self.mock_vente_produit.assert_called_once()

        self.mock_vente_autre.assert_called_once()

        self.mock_facture.assert_called_once()

        self.assertFalse(
            self.mock_facture.call_args.kwargs[
                "stock_consumed"
            ]
        )

    # ========================================================
    # 6. VENTE VIDE
    # ========================================================

    def test_vente_vide_refusee(self):

        with self.assertRaises(ValidationError):

            self.creer()

        self.mock_vente.assert_not_called()

        self.mock_facture.assert_not_called()

    # ========================================================
    # 7. STOCK INSUFFISANT
    # ========================================================

    def test_stock_insuffisant_refuse(self):

        self.mock_stock.side_effect = (
            ValidationError(
                "Stock vendeur insuffisant."
            )
        )

        with self.assertRaises(ValidationError):

            self.creer(
                produits=[self.bijou()]
            )

        self.mock_stock.assert_called_once()

        self.mock_vente.assert_not_called()

        self.mock_vente_produit.assert_not_called()

        self.mock_facture.assert_not_called()

    # ========================================================
    # 8. QUANTITÉ INVALIDE
    # ========================================================

    def test_quantite_invalide_refusee(self):

        with self.assertRaises(ValidationError):

            self.creer(
                produits=[
                    self.bijou(quantite=0)
                ]
            )

        self.mock_vente.assert_not_called()

        self.mock_facture.assert_not_called()

    # ========================================================
    # 9. CONTRÔLE DE DISPONIBILITÉ
    # ========================================================

    def test_verification_disponibilite_stock(self):

        self.creer(
            produits=[
                self.bijou(quantite=2)
            ]
        )

        self.mock_stock.assert_called_once_with(
            vendor=self.vendor,
            bijouterie=self.bijouterie,
            produit_line=self.produit_line,
            quantite=2,
        )

    # ========================================================
    # 10. FACTURE SANS CONSOMMATION DE STOCK
    # ========================================================

    def test_proforma_stock_non_consomme(self):

        _, facture, audit = self.creer(
            produits=[self.bijou()]
        )

        self.assertFalse(
            facture.stock_consumed
        )

        self.assertEqual(audit, 0)

        self.assertFalse(
            self.mock_facture.call_args.kwargs[
                "stock_consumed"
            ]
        )

    # ========================================================
    # 11. VALIDATION ET ENREGISTREMENT
    # ========================================================

    def test_validation_et_enregistrement_vente(self):

        self.creer(
            produits=[self.bijou()]
        )

        self.mock_vente.assert_called_once_with(
            client=None,
            created_by=self.user,
            bijouterie=self.bijouterie,
            vendor=self.vendor,
        )

        self.vente.full_clean.assert_called_once()

        self.vente.save.assert_called_once()

    # ========================================================
    # 12. RECALCUL DU TOTAL
    # ========================================================

    def test_recalcul_total_vente(self):

        self.creer(
            produits=[self.bijou()]
        )

        self.vente.mettre_a_jour_montant_total.assert_called_once()

        self.vente.refresh_from_db.assert_called_once()

        self.assertEqual(
            self.mock_facture.call_args.kwargs[
                "montant_ht"
            ],
            Decimal("150000.00"),
        )

    # ========================================================
    # 13. TVA DÉSACTIVÉE
    # ========================================================

    def test_facture_sans_tva(self):

        self.creer(
            produits=[self.bijou()]
        )

        kwargs = self.mock_facture.call_args.kwargs

        self.assertFalse(
            kwargs["appliquer_tva"]
        )

        self.assertEqual(
            kwargs["taux_tva"],
            Decimal("0.00"),
        )

    # ========================================================
    # 14. TVA ACTIVÉE
    # ========================================================

    def test_facture_avec_tva(self):

        self.bijouterie.appliquer_tva = True

        self.bijouterie.taux_tva = Decimal(
            "18.00"
        )

        self.creer(
            produits=[self.bijou()]
        )

        kwargs = self.mock_facture.call_args.kwargs

        self.assertTrue(
            kwargs["appliquer_tva"]
        )

        self.assertEqual(
            kwargs["taux_tva"],
            Decimal("18.00"),
        )

    # ========================================================
    # 15. TVA ACTIVÉE SANS TAUX
    # ========================================================

    def test_tva_activee_sans_taux_refusee(self):

        self.bijouterie.appliquer_tva = True

        self.bijouterie.taux_tva = None

        with self.assertRaises(ValidationError):

            self.creer(
                produits=[self.bijou()]
            )

        self.mock_facture.assert_not_called()
        
        