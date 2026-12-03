# sale/tests/test_paiement_concurrence.py

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import close_old_connections, connection, connections
from django.test import TransactionTestCase, override_settings

from compte_depot.models import CompteDepotTransaction
from compte_depot.services.depot_retrait_services import effectuer_depot
from inventory.models import InventoryMovement, MovementType
from sale.models import Facture, Paiement, PaiementLigne
from sale.services.paiement_service import effectuer_paiement_vente
from sale.services.sale_service import create_sale_one_vendor
from sale.tests.factories import (create_cashier, create_client_depot,
                                  create_compte_depot, create_sale_environment)

D = Decimal
User = get_user_model()


@override_settings(
    COMPTE_DEPOT_DEPOT_MINIMUM=5000,
    COMPTE_DEPOT_RETRAIT_MINIMUM=5,
    COMPTE_DEPOT_RETRAIT_MULTIPLE=5,
)
class PaiementConcurrenceTests(TransactionTestCase):

    # ========================================================
    # 1. INITIALISATION
    # ========================================================

    def setUp(self):

        if connection.vendor != "mysql":
            self.skipTest(
                "Ces tests nécessitent MySQL."
            )

        if not connection.features.supports_transactions:
            self.skipTest(
                "Transactions non supportées."
            )

        if not connection.features.has_select_for_update:
            self.skipTest(
                "SELECT FOR UPDATE non supporté."
            )

        self.env = create_sale_environment(
            quantite_achetee=10,
            quantite_allouee=5,
        )

        self.cashier2 = create_cashier(
            bijouterie=self.env["bijouterie"],
        )

        self.client_depot = create_client_depot(
            bijouterie=self.env["bijouterie"],
        )

        self.compte = create_compte_depot(
            client=self.client_depot,
            created_by=self.env["cashier_user"],
        )

    # ========================================================
    # 2. OUTILS DE TEST
    # ========================================================

    def deposer(self, montant):

        tx = effectuer_depot(
            compte_id=self.compte.pk,
            montant=D(str(montant)),
            user=self.env["cashier_user"],
            reference=f"DEPOT-TEST-{uuid4().hex}",
            commentaire="Test de concurrence",
        )

        self.compte.refresh_from_db()

        return tx

    def creer_vente(self, quantite=2):

        vente, facture, audit = create_sale_one_vendor(
            user=self.env["vendor_user"],
            role="vendor",
            payload={
                "client": {
                    "id": self.client_depot.pk,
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

        self.assertEqual(audit, 0)

        self.assertFalse(
            facture.stock_consumed,
        )

        self.assertEqual(
            facture.montant_total,
            D("150000.00") * quantite,
        )

        return vente, facture

    def ligne_cash(self, montant):

        return {
            "mode_paiement": "cash",
            "montant_paye": str(montant),
        }

    def ligne_depot(self, montant):

        return {
            "mode_paiement": "depot",
            "montant_paye": str(montant),
            "numero_compte_depot": (
                self.compte.numero_compte
            ),
        }

    def demande(
        self,
        facture,
        lignes,
        user=None,
        cle=None,
    ):

        if user is None:
            user = self.env["cashier_user"]

        if cle is None:
            cle = uuid4()

        return {
            "user_id": user.pk,
            "numero_facture": facture.numero_facture,
            "lignes": lignes,
            "cle": cle,
        }

    # ========================================================
    # 3. EXECUTION DANS UN THREAD
    # ========================================================

    @staticmethod
    def executer_paiement(demande, barriere):

        close_old_connections()

        try:

            user = User.objects.get(
                pk=demande["user_id"],
            )

            # Identifier la connexion MySQL du thread.

            with connection.cursor() as cursor:

                cursor.execute(
                    "SELECT CONNECTION_ID()"
                )

                connexion_id = cursor.fetchone()[0]

            # Attendre que les deux threads soient prêts.

            barriere.wait(timeout=15)

            try:

                resultat = effectuer_paiement_vente(
                    user=user,
                    numero_facture=(
                        demande["numero_facture"]
                    ),
                    lignes_data=demande["lignes"],
                    idempotency_key=demande["cle"],
                )

                return {
                    "succes": True,
                    "resultat": resultat,
                    "connexion_id": connexion_id,
                }

            except ValidationError as exc:

                return {
                    "succes": False,
                    "erreur": str(exc),
                    "connexion_id": connexion_id,
                }

        finally:

            # Chaque thread ferme sa propre connexion.

            connections.close_all()

    # ========================================================
    # 4. LANCER DEUX PAIEMENTS CONCURRENTS
    # ========================================================

    def executer_concurrence(
        self,
        demande1,
        demande2,
    ):

        barriere = Barrier(2)

        with ThreadPoolExecutor(
            max_workers=2,
        ) as executor:

            future1 = executor.submit(
                self.executer_paiement,
                demande1,
                barriere,
            )

            future2 = executor.submit(
                self.executer_paiement,
                demande2,
                barriere,
            )

            resultat1 = future1.result(
                timeout=60,
            )

            resultat2 = future2.result(
                timeout=60,
            )

        # Les deux threads doivent réellement utiliser
        # des connexions MySQL différentes.

        self.assertNotEqual(
            resultat1["connexion_id"],
            resultat2["connexion_id"],
        )

        return [
            resultat1,
            resultat2,
        ]

    # ========================================================
    # 5. VERIFICATIONS COMMUNES
    # ========================================================

    def verifier_resultats(
        self,
        resultats,
        succes,
        echecs,
    ):

        acceptes = [
            resultat
            for resultat in resultats
            if resultat["succes"]
        ]

        refuses = [
            resultat
            for resultat in resultats
            if not resultat["succes"]
        ]

        self.assertEqual(
            len(acceptes),
            succes,
            msg=str(resultats),
        )

        self.assertEqual(
            len(refuses),
            echecs,
            msg=str(resultats),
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

        self.assertGreaterEqual(
            vendor_stock.quantite_disponible,
            0,
        )

    def verifier_solde(self, attendu):

        self.compte.refresh_from_db()

        self.assertEqual(
            self.compte.solde,
            D(str(attendu)),
        )

        self.assertGreaterEqual(
            self.compte.solde,
            D("0.00"),
        )

    def retraits(self):

        return CompteDepotTransaction.objects.filter(
            compte=self.compte,
            type_transaction=(
                CompteDepotTransaction.TYPE_RETRAIT
            ),
        )

    def mouvements(self):

        return InventoryMovement.objects.filter(
            movement_type=MovementType.SALE_OUT,
            produit_line=self.env["produit_line"],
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
            self.mouvements().filter(
                vente_id=facture.vente_id,
            ).count(),
            1,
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
            self.mouvements().filter(
                vente_id=facture.vente_id,
            ).exists()
        )

    def verifier_une_seule_facture_payee(
        self,
        facture1,
        facture2,
    ):

        facture1.refresh_from_db()
        facture2.refresh_from_db()

        payees = [
            facture
            for facture in [facture1, facture2]
            if facture.status == Facture.STAT_PAYE
        ]

        non_payees = [
            facture
            for facture in [facture1, facture2]
            if facture.status == Facture.STAT_NON_PAYE
        ]

        self.assertEqual(
            len(payees),
            1,
        )

        self.assertEqual(
            len(non_payees),
            1,
        )

        self.verifier_facture_payee(
            payees[0],
        )

        self.verifier_facture_non_payee(
            non_payees[0],
        )

    # ========================================================
    # TEST 1
    # DEUX CAISSIERS - MEME FACTURE
    # ========================================================

    def test_deux_caissiers_meme_facture(self):

        vente, facture = self.creer_vente(
            quantite=2,
        )

        demande1 = self.demande(
            facture,
            [
                self.ligne_cash("300000.00"),
            ],
            user=self.env["cashier_user"],
        )

        demande2 = self.demande(
            facture,
            [
                self.ligne_cash("300000.00"),
            ],
            user=self.cashier2.user,
        )

        resultats = self.executer_concurrence(
            demande1,
            demande2,
        )

        self.verifier_resultats(
            resultats,
            succes=1,
            echecs=1,
        )

        self.verifier_facture_payee(facture)

        self.verifier_stock(vendue=2)

        self.assertEqual(
            PaiementLigne.objects.filter(
                paiement__facture=facture,
            ).count(),
            1,
        )

        self.assertEqual(
            self.mouvements().count(),
            1,
        )

    # ========================================================
    # TEST 2
    # DEUX FACTURES - DERNIER BIJOU DISPONIBLE
    # ========================================================

    def test_deux_factures_dernier_bijou(self):

        # Vendre quatre bijoux sur les cinq disponibles.

        _, facture_initiale = self.creer_vente(
            quantite=4,
        )

        effectuer_paiement_vente(
            user=self.env["cashier_user"],
            numero_facture=(
                facture_initiale.numero_facture
            ),
            lignes_data=[
                self.ligne_cash("600000.00"),
            ],
            idempotency_key=uuid4(),
        )

        self.verifier_stock(vendue=4)

        # Deux proformas pour le dernier bijou.
        # Aucune réservation lors de leur création.

        _, facture1 = self.creer_vente(
            quantite=1,
        )

        _, facture2 = self.creer_vente(
            quantite=1,
        )

        demande1 = self.demande(
            facture1,
            [
                self.ligne_cash("150000.00"),
            ],
            user=self.env["cashier_user"],
        )

        demande2 = self.demande(
            facture2,
            [
                self.ligne_cash("150000.00"),
            ],
            user=self.cashier2.user,
        )

        resultats = self.executer_concurrence(
            demande1,
            demande2,
        )

        self.verifier_resultats(
            resultats,
            succes=1,
            echecs=1,
        )

        self.verifier_une_seule_facture_payee(
            facture1,
            facture2,
        )

        self.verifier_stock(vendue=5)

        self.assertEqual(
            self.mouvements().count(),
            2,
        )

    # ========================================================
    # TEST 3
    # MEME COMPTE DEPOT - SOLDE INSUFFISANT
    # ========================================================

    def test_compte_depot_solde_insuffisant_concurrent(self):

        self.deposer("500000.00")

        _, facture1 = self.creer_vente(
            quantite=2,
        )

        _, facture2 = self.creer_vente(
            quantite=2,
        )

        demande1 = self.demande(
            facture1,
            [
                self.ligne_depot("300000.00"),
            ],
            user=self.env["cashier_user"],
        )

        demande2 = self.demande(
            facture2,
            [
                self.ligne_depot("300000.00"),
            ],
            user=self.cashier2.user,
        )

        resultats = self.executer_concurrence(
            demande1,
            demande2,
        )

        self.verifier_resultats(
            resultats,
            succes=1,
            echecs=1,
        )

        self.verifier_une_seule_facture_payee(
            facture1,
            facture2,
        )

        self.verifier_solde("200000.00")

        self.verifier_stock(vendue=2)

        self.assertEqual(
            self.retraits().count(),
            1,
        )

        tx = self.retraits().get()

        self.assertEqual(
            tx.solde_avant,
            D("500000.00"),
        )

        self.assertEqual(
            tx.solde_apres,
            D("200000.00"),
        )

        self.assertEqual(
            self.mouvements().count(),
            1,
        )

    # ========================================================
    # TEST 4
    # MEME CLE - MEME DEMANDE
    # ========================================================

    def test_rejeu_idempotent_concurrent(self):

        self.deposer("500000.00")

        _, facture = self.creer_vente(
            quantite=2,
        )

        cle = uuid4()

        demande1 = self.demande(
            facture,
            [
                self.ligne_depot("300000.00"),
            ],
            cle=cle,
        )

        demande2 = self.demande(
            facture,
            [
                self.ligne_depot("300000.00"),
            ],
            cle=cle,
        )

        resultats = self.executer_concurrence(
            demande1,
            demande2,
        )

        # Les deux demandes doivent recevoir
        # la même réponse, sans double paiement.

        self.verifier_resultats(
            resultats,
            succes=2,
            echecs=0,
        )

        self.assertEqual(
            resultats[0]["resultat"],
            resultats[1]["resultat"],
        )

        self.verifier_facture_payee(facture)

        self.verifier_solde("200000.00")

        self.verifier_stock(vendue=2)

        self.assertEqual(
            Paiement.objects.filter(
                idempotency_key=cle,
            ).count(),
            1,
        )

        self.assertEqual(
            self.retraits().count(),
            1,
        )

        self.assertEqual(
            self.mouvements().count(),
            1,
        )

    # ========================================================
    # TEST 5
    # MEME CLE - DEUX DEMANDES DIFFERENTES
    # ========================================================

    def test_meme_cle_demandes_differentes(self):

        _, facture1 = self.creer_vente(
            quantite=2,
        )

        _, facture2 = self.creer_vente(
            quantite=2,
        )

        cle = uuid4()

        demande1 = self.demande(
            facture1,
            [
                self.ligne_cash("300000.00"),
            ],
            cle=cle,
        )

        demande2 = self.demande(
            facture2,
            [
                self.ligne_cash("300000.00"),
            ],
            cle=cle,
        )

        resultats = self.executer_concurrence(
            demande1,
            demande2,
        )

        self.verifier_resultats(
            resultats,
            succes=1,
            echecs=1,
        )

        self.verifier_une_seule_facture_payee(
            facture1,
            facture2,
        )

        self.verifier_stock(vendue=2)

        self.assertEqual(
            Paiement.objects.filter(
                idempotency_key=cle,
            ).count(),
            1,
        )

        self.assertEqual(
            self.mouvements().count(),
            1,
        )

    # ========================================================
    # TEST 6
    # MEME COMPTE DEPOT - SOLDE SUFFISANT
    # ========================================================

    def test_deux_paiements_depot_solde_suffisant(self):

        self.deposer("1000000.00")

        _, facture1 = self.creer_vente(
            quantite=2,
        )

        _, facture2 = self.creer_vente(
            quantite=2,
        )

        demande1 = self.demande(
            facture1,
            [
                self.ligne_depot("300000.00"),
            ],
            user=self.env["cashier_user"],
        )

        demande2 = self.demande(
            facture2,
            [
                self.ligne_depot("300000.00"),
            ],
            user=self.cashier2.user,
        )

        resultats = self.executer_concurrence(
            demande1,
            demande2,
        )

        self.verifier_resultats(
            resultats,
            succes=2,
            echecs=0,
        )

        self.verifier_facture_payee(facture1)

        self.verifier_facture_payee(facture2)

        self.verifier_solde("400000.00")

        self.verifier_stock(vendue=4)

        self.assertEqual(
            self.retraits().count(),
            2,
        )

        self.assertEqual(
            self.mouvements().count(),
            2,
        )

        transactions = list(
            self.retraits().order_by("pk")
        )

        self.assertEqual(
            transactions[0].solde_avant,
            D("1000000.00"),
        )

        self.assertEqual(
            transactions[0].solde_apres,
            D("700000.00"),
        )

        self.assertEqual(
            transactions[1].solde_avant,
            D("700000.00"),
        )

        self.assertEqual(
            transactions[1].solde_apres,
            D("400000.00"),
        )

        for tx in transactions:

            self.assertEqual(
                tx.montant,
                D("300000.00"),
            )

            self.assertEqual(
                tx.statut,
                CompteDepotTransaction.STAT_TERMINE,
            )

            self.assertEqual(
                PaiementLigne.objects.filter(
                    transaction_depot=tx,
                ).count(),
                1,
            )
            
            
