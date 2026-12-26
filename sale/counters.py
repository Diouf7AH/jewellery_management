# sale/counters.py

from django.core.exceptions import ValidationError
from django.db import connection, models, transaction
from django.db.models import F

from store.models import Bijouterie


class InvoiceCounter(models.Model):
    """
    Compteur chronologique et continu par bijouterie
    et par type de document.

    Règles :
        - Compteur indépendant par bijouterie.
        - Compteur indépendant par type de document.
        - Aucune remise à zéro quotidienne.
        - Aucune remise à zéro annuelle.
        - Incrémentation atomique.
        - Protection contre les accès concurrents.
    """

    # ========================================================
    # TYPES DE DOCUMENTS
    # ========================================================

    TYPE_PROFORMA = "proforma"
    TYPE_FACTURE = "facture"

    DOCUMENT_TYPES = (
        (TYPE_PROFORMA, "Proforma"),
        (TYPE_FACTURE, "Facture définitive"),
    )

    MAX_COUNTER_VALUE = 9_223_372_036_854_775_807

    # ========================================================
    # CHAMPS
    # ========================================================

    bijouterie = models.ForeignKey(
        Bijouterie,
        on_delete=models.PROTECT,
        related_name="invoice_counters",
    )

    document_type = models.CharField(
        max_length=20,
        choices=DOCUMENT_TYPES,
    )

    last_value = models.PositiveBigIntegerField(
        default=0,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    # ========================================================
    # META
    # ========================================================

    class Meta:
        verbose_name = "Compteur de document"
        verbose_name_plural = "Compteurs de documents"

        constraints = [
            models.UniqueConstraint(
                fields=[
                    "bijouterie",
                    "document_type",
                ],
                name="uniq_invoice_counter_shop_type",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    document_type__in=[
                        "proforma",
                        "facture",
                    ]
                ),
                name="ck_invoice_counter_type",
            ),
        ]

    # ========================================================
    # REPRESENTATION
    # ========================================================

    def __str__(self):
        return (
            f"{self.bijouterie.nom} - "
            f"{self.get_document_type_display()} - "
            f"{self.last_value:06d}"
        )

    # ========================================================
    # NUMEROTATION CONTINUE
    # ========================================================

    @classmethod
    def next_number(
        cls,
        bijouterie,
        document_type,
    ) -> int:
        """
        Attribue le prochain numéro de la séquence.

        Cette méthode doit être appelée dans la transaction
        métier qui enregistre le document correspondant.

        En cas d'annulation de cette transaction,
        l'incrémentation est également annulée.
        """

        # ====================================================
        # 1. VALIDATION DE LA BIJOUTERIE
        # ====================================================

        if not bijouterie or not bijouterie.pk:
            raise ValidationError({
                "bijouterie": (
                    "Une bijouterie enregistrée "
                    "est obligatoire."
                )
            })

        # ====================================================
        # 2. VALIDATION DU TYPE DE DOCUMENT
        # ====================================================

        if document_type not in {
            cls.TYPE_PROFORMA,
            cls.TYPE_FACTURE,
        }:
            raise ValidationError({
                "document_type": (
                    "Type de document invalide."
                )
            })
            
        # ====================================================
        # 3. VERIFICATION DE LA TRANSACTION METIER
        # ====================================================

        if not connection.in_atomic_block:

            raise ValidationError({
                "compteur": (
                    "La génération d'un numéro doit être "
                    "effectuée dans une transaction métier."
                )
            })

        # ====================================================
        # 3. TRANSACTION ATOMIQUE
        # ====================================================

        with transaction.atomic():

            # =================================================
            # 4. VERROUILLAGE DE LA BIJOUTERIE
            # =================================================

            try:

                bijouterie_verrouillee = (
                    Bijouterie.objects
                    .select_for_update()
                    .get(pk=bijouterie.pk)
                )

            except Bijouterie.DoesNotExist as exc:

                raise ValidationError({
                    "bijouterie": (
                        "Bijouterie introuvable."
                    )
                }) from exc

            # =================================================
            # 5. VERIFICATION DU CODE PERMANENT
            # =================================================

            if not bijouterie_verrouillee.code:

                raise ValidationError({
                    "bijouterie": (
                        "La bijouterie doit posséder "
                        "un code permanent avant toute "
                        "génération de numéro."
                    )
                })

            # =================================================
            # 6. RECUPERATION OU CREATION DU COMPTEUR
            # =================================================

            counter, _ = (
                cls.objects
                .select_for_update()
                .get_or_create(
                    bijouterie_id=(
                        bijouterie_verrouillee.pk
                    ),
                    document_type=document_type,
                    defaults={
                        "last_value": 0,
                    },
                )
            )

            # =================================================
            # 7. VERIFICATION DE LA LIMITE MAXIMALE
            # =================================================

            if counter.last_value >= cls.MAX_COUNTER_VALUE:

                raise ValidationError({
                    "compteur": (
                        "La capacité maximale du "
                        "compteur est atteinte. "
                        "Contactez l'administrateur."
                    )
                })

            # =================================================
            # 8. INCREMENTATION ATOMIQUE
            # =================================================

            counter.last_value = F("last_value") + 1

            counter.save(
                update_fields=[
                    "last_value",
                    "updated_at",
                ]
            )

            # =================================================
            # 9. RECUPERATION DE LA NOUVELLE VALEUR
            # =================================================

            counter.refresh_from_db(
                fields=["last_value"]
            )

            # =================================================
            # 10. RETOUR DU NUMERO
            # =================================================

            return counter.last_value