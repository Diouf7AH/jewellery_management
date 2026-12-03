# sale/tests/test_paiement_depot_integration.py

from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings

from compte_depot.models import CompteDepotTransaction
from compte_depot.services.depot_retrait_services import effectuer_depot
from inventory.models import InventoryMovement, MovementType
from sale.models import ClientBijouterie, Facture, Paiement, PaiementLigne
from sale.services.paiement_service import effectuer_paiement_vente
from sale.services.sale_service import create_sale_one_vendor
from sale.tests.factories import (create_bijouterie, create_client_depot,
                                  create_compte_depot, create_sale_environment)

D = Decimal


@override_settings(
    COMPTE_DEPOT_DEPOT_MINIMUM=5000,
    COMPTE_DEPOT_RETRAIT_MINIMUM=5,
    COMPTE_DEPOT_RETRAIT_MULTIPLE=5,
)
class PaiementDepotIntegrationTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.env = create_sale_environment(
            quantite_achetee=10,
            quantite_allouee=5,
        )

        cls.client_depot = create_client_depot(
            bijouterie=cls.env["bijouterie"],
        )

        cls.compte = create_compte_depot(
            client=cls.client_depot,
            created_by=cls.env["cashier_user"],
        )

    # ========================================================
    # OUTILS DE TEST
    # ========================================================

    def deposer(self, montant, compte=None):

        if compte is None:
            compte = self.compte

        tx = effectuer_depot(
            compte_id=compte.pk,
            montant=D(str(montant)),
            user=self.env["cashier_user"],
            reference=f"DEPOT-TEST-{uuid4().hex}",
            commentaire="Dépôt pour test d'intégration",
        )

        compte.refresh_from_db()

        return tx

    def creer_vente(
        self,
        quantite=2,
        client=None,
        *,
        sans_client=False,
    ):

        if not sans_client and client is None:
            client = self.client_depot

        payload = {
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
        }

        if not sans_client:
            payload["client"] = {
                "id": client.pk,
            }

        vente, facture, audit = create_sale_one_vendor(
            user=self.env["vendor_user"],
            role="vendor",
            payload=payload,
        )

        if sans_client:
            self.assertIsNone(vente.client_id)
        else:
            self.assertEqual(
                vente.client_id,
                client.pk,
            )

        self.assertEqual(
            facture.montant_total,
            D("150000.00") * quantite,
        )

        self.assertEqual(audit, 0)

        return vente, facture
    
    
    def ligne_depot(self, montant, compte=None):

        if compte is None:
            compte = self.compte

        return {
            "mode_paiement": "depot",
            "montant_paye": str(montant),
            "numero_compte_depot": compte.numero_compte,
        }

    def ligne_cash(self, montant):

        return {
            "mode_paiement": "cash",
            "montant_paye": str(montant),
        }

    def payer(
        self,
        facture,
        lignes,
        cle=None,
        *,
        client_data=None,
    ):

        if cle is None:
            cle = uuid4()

        return effectuer_paiement_vente(
            user=self.env["cashier_user"],
            numero_facture=facture.numero_facture,
            lignes_data=lignes,
            client_data=client_data,
            idempotency_key=cle,
        )
        
        
    def retraits(self, compte=None):

        if compte is None:
            compte = self.compte

        return CompteDepotTransaction.objects.filter(
            compte=compte,
            type_transaction=(
                CompteDepotTransaction.TYPE_RETRAIT
            ),
        )

    def mouvements(self, vente=None):

        queryset = InventoryMovement.objects.filter(
            movement_type=MovementType.SALE_OUT,
            produit_line=self.env["produit_line"],
        )

        if vente is not None:
            queryset = queryset.filter(
                vente=vente,
            )

        return queryset

    def verifier_solde(self, attendu, compte=None):

        if compte is None:
            compte = self.compte

        compte.refresh_from_db()

        self.assertEqual(
            compte.solde,
            D(str(attendu)),
        )
        
    def verifier_client_vente(
        self,
        vente,
        client=None,
    ):

        vente.refresh_from_db()

        if client is None:

            self.assertIsNone(
                vente.client_id,
            )

        else:

            self.assertEqual(
                vente.client_id,
                client.pk,
            )

    def verifier_stock(self, vendue):

        produit_line = self.env["produit_line"]
        stock = self.env["stock"]
        vendor_stock = self.env["vendor_stock"]

        produit_line.refresh_from_db()
        stock.refresh_from_db()
        vendor_stock.refresh_from_db()

        self.assertEqual(
            produit_line.quantite,
            10,
        )

        self.assertEqual(
            stock.en_stock,
            5,
        )

        self.assertEqual(
            vendor_stock.quantite_allouee,
            5,
        )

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
            D("0.00"),
        )

        self.assertEqual(
            facture.reste_a_payer,
            facture.montant_total,
        )

        self.assertFalse(
            Paiement.objects.filter(
                facture=facture,
            ).exists()
        )

        self.assertFalse(
            PaiementLigne.objects.filter(
                paiement__facture=facture,
            ).exists()
        )

        self.assertFalse(
            self.mouvements(facture.vente).exists()
        )

    def verifier_facture_payee(self, facture):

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

        self.assertTrue(
            facture.est_reglee(),
        )

        self.assertEqual(
            facture.total_paye,
            facture.montant_total,
        )

        self.assertEqual(
            facture.reste_a_payer,
            D("0.00"),
        )

        self.assertEqual(
            Paiement.objects.filter(
                facture=facture,
            ).count(),
            1,
        )

        self.assertEqual(
            self.mouvements(facture.vente).count(),
            1,
        )
        
    def verifier_refus_sans_client(
        self,
        *,
        vente,
        facture,
        solde,
        compte=None,
        vendue=0,
    ):

        self.verifier_client_vente(vente)

        self.verifier_solde(
            solde,
            compte=compte,
        )

        self.verifier_facture_non_payee(
            facture,
        )

    def verifier_retrait(
        self,
        *,
        facture,
        montant,
        solde_avant,
        solde_apres,
    ):

        tx = self.retraits().get()

        self.assertEqual(
            tx.montant,
            D(str(montant)),
        )

        self.assertEqual(
            tx.solde_avant,
            D(str(solde_avant)),
        )

        self.assertEqual(
            tx.solde_apres,
            D(str(solde_apres)),
        )

        self.assertEqual(
            tx.statut,
            CompteDepotTransaction.STAT_TERMINE,
        )

        self.assertEqual(
            tx.user_id,
            self.env["cashier_user"].pk,
        )

        self.assertEqual(
            tx.reference,
            f"FACTURE-{facture.numero_facture}",
        )

        ligne = PaiementLigne.objects.get(
            paiement__facture=facture,
            mode_paiement__code="depot",
        )

        self.assertEqual(
            ligne.compte_depot_id,
            self.compte.pk,
        )

        self.assertEqual(
            ligne.transaction_depot_id,
            tx.pk,
        )

        self.assertEqual(
            ligne.montant_paye,
            tx.montant,
        )

        return tx

    # ========================================================
    # 1. DEPOT INDEPENDANT SANS RESERVATION
    # ========================================================

    def test_depot_independant_sans_reservation(self):

        tx = self.deposer("500000.00")

        self.verifier_solde("500000.00")

        self.assertEqual(
            tx.type_transaction,
            CompteDepotTransaction.TYPE_DEPOT,
        )

        self.assertEqual(
            tx.statut,
            CompteDepotTransaction.STAT_TERMINE,
        )

        self.assertEqual(
            tx.montant,
            D("500000.00"),
        )

        self.assertEqual(
            tx.solde_avant,
            D("0.00"),
        )

        self.assertEqual(
            tx.solde_apres,
            D("500000.00"),
        )

        self.assertEqual(
            self.compte.transactions.count(),
            1,
        )

        self.assertFalse(
            Paiement.objects.filter(
                vente__client_id=self.client_depot.pk,
            ).exists()
        )

        self.assertFalse(
            Facture.objects.filter(
                vente__client_id=self.client_depot.pk,
            ).exists()
        )

        self.assertFalse(
            self.retraits().exists()
        )

        self.assertFalse(
            self.mouvements().exists()
        )
        
        self.assertFalse(
            Paiement.objects.filter(
                vente__client_id=self.client_depot.pk,
            ).exists()
        )

        self.assertFalse(
            Facture.objects.filter(
                vente__client_id=self.client_depot.pk,
            ).exists()
        )

        self.verifier_stock(vendue=0)

    # ========================================================
    # 2. DEPOT APRES CREATION DE PROFORMA
    # ========================================================

    def test_depot_apres_creation_proforma(self):

        vente, facture = self.creer_vente()

        self.deposer("500000.00")

        self.verifier_solde("500000.00")

        self.verifier_facture_non_payee(facture)

        self.verifier_stock(vendue=0)

        self.assertFalse(
            self.retraits().exists()
        )

        # Une deuxième proforma peut utiliser
        # la totalité du stock vendeur.

        _, facture2 = self.creer_vente(
            quantite=5,
        )

        self.verifier_facture_non_payee(facture2)

        self.verifier_stock(vendue=0)

    # ========================================================
    # 3. PAIEMENT INTEGRAL PAR COMPTE DEPOT
    # ========================================================

    def test_paiement_integral_depot(self):

        self.deposer("500000.00")

        vente, facture = self.creer_vente()

        self.payer(
            facture,
            [
                self.ligne_depot("300000.00"),
            ],
        )

        self.verifier_solde("200000.00")

        self.verifier_facture_payee(facture)

        self.verifier_stock(vendue=2)

        self.verifier_retrait(
            facture=facture,
            montant="300000.00",
            solde_avant="500000.00",
            solde_apres="200000.00",
        )

        self.assertEqual(
            self.compte.transactions.count(),
            2,
        )

    # ========================================================
    # 4. PAIEMENT DEPOT + ESPECES
    # ========================================================

    def test_paiement_depot_et_cash(self):

        self.deposer("500000.00")

        vente, facture = self.creer_vente()

        self.payer(
            facture,
            [
                self.ligne_depot("200000.00"),
                self.ligne_cash("100000.00"),
            ],
        )

        self.verifier_solde("300000.00")

        self.verifier_facture_payee(facture)

        self.verifier_stock(vendue=2)

        self.verifier_retrait(
            facture=facture,
            montant="200000.00",
            solde_avant="500000.00",
            solde_apres="300000.00",
        )

        lignes = PaiementLigne.objects.filter(
            paiement__facture=facture,
        )

        self.assertEqual(
            lignes.count(),
            2,
        )

        cash = lignes.get(
            mode_paiement__code="cash",
        )

        self.assertEqual(
            cash.montant_paye,
            D("100000.00"),
        )

        self.assertIsNone(
            cash.compte_depot_id,
        )

        self.assertIsNone(
            cash.transaction_depot_id,
        )

    # ========================================================
    # 5. PAIEMENT PARTIEL REFUSE
    # ========================================================

    def test_paiement_partiel_depot_refuse(self):

        self.deposer("500000.00")

        vente, facture = self.creer_vente()

        with self.assertRaises(ValidationError):

            self.payer(
                facture,
                [
                    self.ligne_depot("100000.00"),
                ],
            )

        self.verifier_solde("500000.00")

        self.verifier_facture_non_payee(facture)

        self.verifier_stock(vendue=0)

        self.assertFalse(
            self.retraits().exists()
        )

        self.assertEqual(
            self.compte.transactions.count(),
            1,
        )

    # ========================================================
    # 6. SOLDE INSUFFISANT
    # ========================================================

    def test_solde_insuffisant(self):

        self.deposer("100000.00")

        vente, facture = self.creer_vente()

        with self.assertRaises(ValidationError) as erreur:

            self.payer(
                facture,
                [
                    self.ligne_depot("300000.00"),
                ],
            )

        self.assertIn(
            "compte_depot",
            erreur.exception.message_dict,
        )

        self.verifier_solde("100000.00")

        self.verifier_facture_non_payee(facture)

        self.verifier_stock(vendue=0)

        self.assertFalse(
            self.retraits().exists()
        )

    # ========================================================
    # 7. COMPTE D'UN AUTRE CLIENT
    # ========================================================

    def test_compte_autre_client_refuse(self):

        self.deposer("500000.00")

        autre_client = create_client_depot(
            bijouterie=self.env["bijouterie"],
        )

        vente, facture = self.creer_vente(
            client=autre_client,
        )

        with self.assertRaises(ValidationError) as erreur:

            self.payer(
                facture,
                [
                    self.ligne_depot("300000.00"),
                ],
            )

        self.assertIn(
            "numero_compte",
            erreur.exception.message_dict,
        )

        self.assertIn(
            "client de la vente",
            str(erreur.exception),
        )

        self.verifier_solde("500000.00")

        self.verifier_facture_non_payee(facture)

        self.verifier_stock(vendue=0)

        self.assertFalse(
            self.retraits().exists()
        )

    # ========================================================
    # 8. COMPTE D'UNE AUTRE BIJOUTERIE
    # ========================================================

    def test_compte_autre_bijouterie_refuse(self):

        autre_bijouterie = create_bijouterie()

        autre_client = create_client_depot(
            bijouterie=autre_bijouterie,
        )

        autre_compte = create_compte_depot(
            client=autre_client,
            created_by=self.env["cashier_user"],
        )

        # Le client commercial est également
        # autorisé dans la bijouterie de la vente.

        ClientBijouterie.objects.get_or_create(
            client=autre_client,
            bijouterie=self.env["bijouterie"],
        )

        self.deposer(
            "500000.00",
            compte=autre_compte,
        )

        vente, facture = self.creer_vente(
            client=autre_client,
        )

        with self.assertRaises(ValidationError) as erreur:

            self.payer(
                facture,
                [
                    self.ligne_depot(
                        "300000.00",
                        compte=autre_compte,
                    ),
                ],
            )

        self.assertIn(
            "numero_compte",
            erreur.exception.message_dict,
        )

        self.assertIn(
            "Compte dépôt introuvable dans cette bijouterie.",
            erreur.exception.message_dict["numero_compte"],
        )

        self.verifier_solde(
            "500000.00",
            compte=autre_compte,
        )

        self.verifier_facture_non_payee(facture)

        self.verifier_stock(vendue=0)

        self.assertFalse(
            self.retraits(
                compte=autre_compte,
            ).exists()
        )

    # ========================================================
    # 9. STOCK INSUFFISANT APRES DEBIT
    # ========================================================

    def test_rollback_depot_stock_insuffisant(self):

        self.deposer("1000000.00")

        vente1, facture1 = self.creer_vente(
            quantite=5,
        )

        vente2, facture2 = self.creer_vente(
            quantite=2,
        )

        # La première facture épuise le stock
        # vendeur sans utiliser le compte dépôt.

        self.payer(
            facture1,
            [
                self.ligne_cash("750000.00"),
            ],
        )

        self.verifier_stock(vendue=5)

        self.verifier_facture_payee(facture1)

        # Le service de paiement doit annuler
        # le retrait si le stock est insuffisant.

        with self.assertRaises(ValidationError):

            self.payer(
                facture2,
                [
                    self.ligne_depot("300000.00"),
                ],
            )

        self.verifier_solde("1000000.00")

        self.verifier_facture_non_payee(facture2)

        self.verifier_facture_payee(facture1)

        self.verifier_stock(vendue=5)

        self.assertFalse(
            self.retraits().exists()
        )

        self.assertEqual(
            self.compte.transactions.count(),
            1,
        )

        self.assertEqual(
            self.mouvements().count(),
            1,
        )

    # ========================================================
    # 10. ECHEC DU MOUVEMENT SALE_OUT
    # ========================================================

    def test_rollback_echec_mouvement_sale_out(self):

        self.deposer("500000.00")

        vente, facture = self.creer_vente()

        cle = uuid4()

        def echec_mouvement(*args, **kwargs):

            # Vérifier que le débit et la consommation
            # ont réellement eu lieu avant l'échec.

            self.verifier_solde("200000.00")

            self.assertEqual(
                self.retraits().count(),
                1,
            )

            self.verifier_stock(vendue=2)

            raise ValidationError(
                "Echec SALE_OUT volontaire pour test."
            )

        with patch(
            "sale.services.confirm_service."
            "create_sale_out_consumption",
            side_effect=echec_mouvement,
        ) as mock_mouvement:

            with self.assertRaisesMessage(
                ValidationError,
                "Echec SALE_OUT volontaire",
            ):

                self.payer(
                    facture,
                    [
                        self.ligne_depot("300000.00"),
                    ],
                    cle=cle,
                )

            mock_mouvement.assert_called_once()

        # Toutes les modifications doivent
        # avoir été annulées.

        self.verifier_solde("500000.00")

        self.verifier_facture_non_payee(facture)

        self.verifier_stock(vendue=0)

        self.assertFalse(
            self.retraits().exists()
        )

        self.assertFalse(
            self.mouvements().exists()
        )

        self.assertFalse(
            Paiement.objects.filter(
                idempotency_key=cle,
            ).exists()
        )

        self.assertEqual(
            self.compte.transactions.count(),
            1,
        )

        # La même clé doit pouvoir être réutilisée
        # puisque le premier paiement a été annulé.

        self.payer(
            facture,
            [
                self.ligne_depot("300000.00"),
            ],
            cle=cle,
        )

        self.verifier_solde("200000.00")

        self.verifier_facture_payee(facture)

        self.verifier_stock(vendue=2)

        self.assertEqual(
            self.retraits().count(),
            1,
        )

    # ========================================================
    # 11. REJEU IDEMPOTENT
    # ========================================================

    def test_rejeu_idempotent_sans_double_debit(self):

        self.deposer("500000.00")

        vente, facture = self.creer_vente()

        cle = uuid4()

        lignes = [
            self.ligne_depot("300000.00"),
        ]

        resultat1 = self.payer(
            facture,
            lignes,
            cle=cle,
        )

        resultat2 = self.payer(
            facture,
            lignes,
            cle=cle,
        )

        self.assertEqual(
            resultat1,
            resultat2,
        )

        self.verifier_solde("200000.00")

        self.verifier_facture_payee(facture)

        self.verifier_stock(vendue=2)

        self.verifier_retrait(
            facture=facture,
            montant="300000.00",
            solde_avant="500000.00",
            solde_apres="200000.00",
        )

        self.assertEqual(
            self.compte.transactions.count(),
            2,
        )

        self.assertEqual(
            PaiementLigne.objects.filter(
                paiement__facture=facture,
            ).count(),
            1,
        )

    # ========================================================
    # 12. NOUVEAU PAIEMENT D'UNE FACTURE PAYEE
    # ========================================================

    def test_nouveau_paiement_facture_payee_refuse(self):

        self.deposer("1000000.00")

        vente, facture = self.creer_vente()

        cle1 = uuid4()
        cle2 = uuid4()

        lignes = [
            self.ligne_depot("300000.00"),
        ]

        self.payer(
            facture,
            lignes,
            cle=cle1,
        )

        with self.assertRaises(ValidationError):

            self.payer(
                facture,
                lignes,
                cle=cle2,
            )

        self.verifier_solde("700000.00")

        self.verifier_facture_payee(facture)

        self.verifier_stock(vendue=2)

        self.verifier_retrait(
            facture=facture,
            montant="300000.00",
            solde_avant="1000000.00",
            solde_apres="700000.00",
        )

        self.assertFalse(
            Paiement.objects.filter(
                idempotency_key=cle2,
            ).exists()
        )

        self.assertEqual(
            self.compte.transactions.count(),
            2,
        )
        
    
    # ========================================================
    # 13. PAIEMENT DEPOT SANS CLIENT INITIAL
    # ========================================================

    def test_depot_sans_client_initial(self):

        self.deposer("500000.00")

        vente, facture = self.creer_vente(
            sans_client=True,
        )

        self.verifier_client_vente(vente)

        self.verifier_facture_non_payee(facture)

        self.verifier_stock(vendue=0)

        resultat = self.payer(
            facture,
            [
                self.ligne_depot("300000.00"),
            ],
        )

        self.assertTrue(resultat["success"])

        self.verifier_client_vente(
            vente,
            self.client_depot,
        )

        self.verifier_solde("200000.00")

        self.verifier_facture_payee(facture)

        self.verifier_stock(vendue=2)

        self.verifier_retrait(
            facture=facture,
            montant="300000.00",
            solde_avant="500000.00",
            solde_apres="200000.00",
        )

        self.assertEqual(
            self.compte.transactions.count(),
            2,
        )
        
    
     # ========================================================
    # 14. DEPOT + CASH SANS CLIENT INITIAL
    # ========================================================

    def test_depot_cash_sans_client_initial(self):

        self.deposer("500000.00")

        vente, facture = self.creer_vente(
            sans_client=True,
        )

        self.payer(
            facture,
            [
                self.ligne_depot("200000.00"),
                self.ligne_cash("100000.00"),
            ],
        )

        self.verifier_client_vente(
            vente,
            self.client_depot,
        )

        self.verifier_solde("300000.00")

        self.verifier_facture_payee(facture)

        self.verifier_stock(vendue=2)

        self.verifier_retrait(
            facture=facture,
            montant="200000.00",
            solde_avant="500000.00",
            solde_apres="300000.00",
        )

        lignes = PaiementLigne.objects.filter(
            paiement__facture=facture,
        )

        self.assertEqual(lignes.count(), 2)

        cash = lignes.get(
            mode_paiement__code="cash",
        )

        self.assertEqual(
            cash.montant_paye,
            D("100000.00"),
        )

        self.assertIsNone(
            cash.compte_depot_id,
        )

        self.assertIsNone(
            cash.transaction_depot_id,
        )
        
    
     # ========================================================
    # 15. NUMERO DE COMPTE INEXISTANT
    # ========================================================

    def test_depot_numero_inexistant_sans_client(self):

        self.deposer("500000.00")

        vente, facture = self.creer_vente(
            sans_client=True,
        )

        ligne = self.ligne_depot("300000.00")

        ligne["numero_compte_depot"] = (
            "INEXISTANT-001"
        )

        with self.assertRaises(ValidationError) as erreur:

            self.payer(
                facture,
                [ligne],
            )

        self.assertIn(
            "numero_compte",
            erreur.exception.message_dict,
        )

        self.verifier_refus_sans_client(
            vente=vente,
            facture=facture,
            solde="500000.00",
        )
        
    
     # ========================================================
    # 16. AUTRE BIJOUTERIE SANS CLIENT INITIAL
    # ========================================================

    def test_depot_autre_bijouterie_sans_client(self):

        autre_bijouterie = create_bijouterie()

        autre_client = create_client_depot(
            bijouterie=autre_bijouterie,
        )

        autre_compte = create_compte_depot(
            client=autre_client,
            created_by=self.env["cashier_user"],
        )

        ClientBijouterie.objects.get_or_create(
            client=autre_client,
            bijouterie=self.env["bijouterie"],
        )

        self.deposer(
            "500000.00",
            compte=autre_compte,
        )

        vente, facture = self.creer_vente(
            sans_client=True,
        )

        with self.assertRaises(ValidationError) as erreur:

            self.payer(
                facture,
                [
                    self.ligne_depot(
                        "300000.00",
                        compte=autre_compte,
                    ),
                ],
            )

        self.assertIn(
            "Compte dépôt introuvable dans cette bijouterie.",
            erreur.exception.message_dict["numero_compte"],
        )

        self.verifier_refus_sans_client(
            vente=vente,
            facture=facture,
            solde="500000.00",
            compte=autre_compte,
        )

        self.verifier_solde("0.00")
        
    
     # ========================================================
    # 17. SOLDE INSUFFISANT SANS CLIENT INITIAL
    # ========================================================

    def test_depot_solde_insuffisant_sans_client(self):

        self.deposer("100000.00")

        vente, facture = self.creer_vente(
            sans_client=True,
        )

        with self.assertRaises(ValidationError) as erreur:

            self.payer(
                facture,
                [
                    self.ligne_depot("300000.00"),
                ],
            )

        self.assertIn(
            "compte_depot",
            erreur.exception.message_dict,
        )

        self.verifier_refus_sans_client(
            vente=vente,
            facture=facture,
            solde="100000.00",
        )
        
    
    # ========================================================
    # 18. INFORMATIONS CLIENT INCOMPATIBLES
    # ========================================================

    def test_depot_client_data_incompatible(self):

        self.deposer("500000.00")

        vente, facture = self.creer_vente(
            sans_client=True,
        )

        autre_client = create_client_depot(
            bijouterie=self.env["bijouterie"],
        )

        cas_invalides = [
            {
                "id": autre_client.pk,
            },
            {
                "nom": "NOM-INCOMPATIBLE",
            },
            {
                "prenom": "PRENOM-INCOMPATIBLE",
            },
            {
                "telephone": "000000000",
            },
        ]

        for client_data in cas_invalides:

            with self.subTest(
                client_data=client_data,
            ):

                with self.assertRaises(
                    ValidationError
                ) as erreur:

                    self.payer(
                        facture,
                        [
                            self.ligne_depot(
                                "300000.00",
                            ),
                        ],
                        client_data=client_data,
                    )

                self.assertIn(
                    "client",
                    erreur.exception.message_dict,
                )

                self.verifier_refus_sans_client(
                    vente=vente,
                    facture=facture,
                    solde="500000.00",
                )
                
        
    # ========================================================
    # 19. TITULAIRE NON ASSOCIE A LA BIJOUTERIE
    # ========================================================

    def test_depot_titulaire_non_associe(self):

        self.deposer("500000.00")

        vente, facture = self.creer_vente(
            sans_client=True,
        )

        associations = ClientBijouterie.objects.filter(
            client=self.client_depot,
            bijouterie=self.env["bijouterie"],
        )

        associations.delete()

        self.assertFalse(
            associations.exists(),
        )

        with self.assertRaises(ValidationError):

            self.payer(
                facture,
                [
                    self.ligne_depot("300000.00"),
                ],
            )

        self.verifier_refus_sans_client(
            vente=vente,
            facture=facture,
            solde="500000.00",
        )

        self.assertFalse(
            associations.exists(),
        )
        
    
     # ========================================================
    # 20. ROLLBACK STOCK ET ASSOCIATION CLIENT
    # ========================================================

    def test_depot_rollback_stock_sans_client(self):

        self.deposer("1000000.00")

        vente1, facture1 = self.creer_vente(
            quantite=5,
        )

        vente2, facture2 = self.creer_vente(
            quantite=2,
            sans_client=True,
        )

        # La première vente épuise le stock vendeur.

        self.payer(
            facture1,
            [
                self.ligne_cash("750000.00"),
            ],
        )

        self.verifier_stock(vendue=5)

        self.verifier_facture_payee(facture1)

        self.verifier_client_vente(vente2)

        cle = uuid4()

        # Le paiement de la deuxième facture
        # doit échouer et être entièrement annulé.

        with self.assertRaises(ValidationError):

            self.payer(
                facture2,
                [
                    self.ligne_depot("300000.00"),
                ],
                cle=cle,
            )

        self.verifier_refus_sans_client(
            vente=vente2,
            facture=facture2,
            solde="1000000.00",
            vendue=5,
        )

        self.verifier_facture_payee(facture1)

        self.assertFalse(
            Paiement.objects.filter(
                idempotency_key=cle,
            ).exists()
        )

        self.assertEqual(
            self.mouvements().count(),
            1,
        )

        self.assertEqual(
            self.compte.transactions.count(),
            1,
        )
        
    
    # ========================================================
    # 21. REJEU IDEMPOTENT SANS CLIENT INITIAL
    # ========================================================

    def test_depot_rejeu_sans_client_initial(self):

        self.deposer("500000.00")

        vente, facture = self.creer_vente(
            sans_client=True,
        )

        cle = uuid4()

        lignes = [
            self.ligne_depot("300000.00"),
        ]

        resultat1 = self.payer(
            facture,
            lignes,
            cle=cle,
        )

        self.verifier_client_vente(
            vente,
            self.client_depot,
        )

        resultat2 = self.payer(
            facture,
            lignes,
            cle=cle,
        )

        self.assertEqual(
            resultat1,
            resultat2,
        )

        self.verifier_client_vente(
            vente,
            self.client_depot,
        )

        self.verifier_solde("200000.00")

        self.verifier_facture_payee(facture)

        self.verifier_stock(vendue=2)

        self.verifier_retrait(
            facture=facture,
            montant="300000.00",
            solde_avant="500000.00",
            solde_apres="200000.00",
        )

        self.assertEqual(
            self.retraits().count(),
            1,
        )

        self.assertEqual(
            Paiement.objects.filter(
                idempotency_key=cle,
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
            self.compte.transactions.count(),
            2,
        )
        
        
    
    # ========================================================
    # 22. PAIEMENT PARTIEL SANS CLIENT INITIAL
    # ========================================================

    def test_depot_partiel_sans_client_refuse(self):

        self.deposer("500000.00")

        vente, facture = self.creer_vente(
            sans_client=True,
        )

        with self.assertRaises(ValidationError) as erreur:

            self.payer(
                facture,
                [
                    self.ligne_depot("100000.00"),
                ],
            )

        self.assertIn(
            "paiement",
            erreur.exception.message_dict,
        )

        self.verifier_refus_sans_client(
            vente=vente,
            facture=facture,
            solde="500000.00",
        )
        
    
    