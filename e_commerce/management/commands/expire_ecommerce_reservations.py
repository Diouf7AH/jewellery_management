from __future__ import annotations

import logging

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError
from django.utils import timezone

from e_commerce.models import CommandeEcommerce, EcommerceStockReservation
from e_commerce.services.reservation_service import \
    expirer_reservations_commande

logger = logging.getLogger(__name__)


class Command(BaseCommand):

    help = (
        "Expire les réservations de stock e-commerce "
        "ayant dépassé leur date d'expiration."
    )

    # ========================================================
    # 1. ARGUMENTS DE LA COMMANDE
    # ========================================================

    def add_arguments(self, parser):

        parser.add_argument(
            "--limit",
            type=int,
            default=500,
            help=(
                "Nombre maximum de commandes "
                "à traiter par exécution."
            ),
        )

        parser.add_argument(
            "--dry-run",
            action="store_true",
            help=(
                "Affiche les commandes concernées "
                "sans modifier la base de données."
            ),
        )

    # ========================================================
    # 2. EXÉCUTION
    # ========================================================

    def handle(self, *args, **options):

        limit = options["limit"]
        dry_run = options["dry_run"]

        if limit <= 0:
            raise CommandError(
                "La limite doit être strictement positive."
            )

        now = timezone.now()

        # ====================================================
        # 3. RECHERCHER LES COMMANDES CONCERNÉES
        # ====================================================

        commande_ids = list(
            EcommerceStockReservation.objects
            .filter(
                status=(
                    EcommerceStockReservation.STATUS_ACTIVE
                ),
                expires_at__lte=now,
            )
            .exclude(
                commande_ligne__commande__status=(
                    CommandeEcommerce.STATUS_PAID
                ),
            )
            .order_by(
                "commande_ligne__commande_id",
            )
            .values_list(
                "commande_ligne__commande_id",
                flat=True,
            )
            .distinct()[:limit]
        )

        nombre_commandes = len(commande_ids)

        self.stdout.write(
            f"Commandes à examiner : {nombre_commandes}"
        )

        # ====================================================
        # 4. AUCUNE RÉSERVATION EXPIRÉE
        # ====================================================

        if not commande_ids:

            self.stdout.write(
                self.style.SUCCESS(
                    "Aucune réservation à expirer."
                )
            )

            return

        # ====================================================
        # 5. MODE SIMULATION
        # ====================================================

        if dry_run:

            self.stdout.write(
                self.style.WARNING(
                    "Mode simulation : "
                    "aucune modification en base."
                )
            )

            for commande_id in commande_ids:

                self.stdout.write(
                    f"Commande #{commande_id}"
                )

            return

        # ====================================================
        # 6. COMPTEURS
        # ====================================================

        commandes_traitees = 0
        commandes_ignorees = 0
        reservations_expirees = 0
        quantite_liberee = 0
        erreurs = 0

        # ====================================================
        # 7. TRAITER CHAQUE COMMANDE
        # ====================================================

        for commande_id in commande_ids:

            try:

                resultat = (
                    expirer_reservations_commande(
                        commande_id=commande_id,
                    )
                )

                nombre = resultat[
                    "reservations_modifiees"
                ]

                if nombre == 0:

                    commandes_ignorees += 1

                    continue

                commandes_traitees += 1

                reservations_expirees += nombre

                quantite_liberee += resultat[
                    "quantite_liberee"
                ]

            except (
                ValidationError,
                DatabaseError,
            ) as exc:

                erreurs += 1

                logger.exception(
                    "Erreur d'expiration de la "
                    "commande e-commerce %s",
                    commande_id,
                )

                self.stderr.write(
                    self.style.ERROR(
                        f"Commande #{commande_id} : {exc}"
                    )
                )

        # ====================================================
        # 8. RÉSUMÉ
        # ====================================================

        self.stdout.write(
            "\n========================================"
        )

        self.stdout.write(
            "RÉSUMÉ DES EXPIRATIONS E-COMMERCE"
        )

        self.stdout.write(
            "========================================"
        )

        self.stdout.write(
            f"Commandes examinées : {nombre_commandes}"
        )

        self.stdout.write(
            f"Commandes traitées : {commandes_traitees}"
        )

        self.stdout.write(
            f"Commandes ignorées : {commandes_ignorees}"
        )

        self.stdout.write(
            f"Réservations expirées : {reservations_expirees}"
        )

        self.stdout.write(
            f"Quantité des réservations terminées : "
            f"{quantite_liberee}"
        )

        self.stdout.write(
            f"Erreurs : {erreurs}"
        )

        # ====================================================
        # 9. RÉSULTAT FINAL
        # ====================================================

        if erreurs:

            raise CommandError(
                "Expiration terminée avec "
                f"{erreurs} erreur(s)."
            )

        self.stdout.write(
            self.style.SUCCESS(
                "Expiration des réservations "
                "terminée avec succès."
            )
        )
        
    