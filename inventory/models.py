# inventory/models.py

from __future__ import annotations

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import models, transaction
from django.db.models import F, Q
from django.utils import timezone

# ============================================================
# TYPES DE MOUVEMENTS
# ============================================================

class MovementType(models.TextChoices):

    PURCHASE_IN = "PURCHASE_IN", "Entrée fournisseur"
    RETURN_IN = "RETURN_IN", "Retour client"

    SALE_OUT = "SALE_OUT", "Vente"

    VENDOR_ASSIGN = "VENDOR_ASSIGN", "Affectation vendeur"
    VENDOR_RETURN = "VENDOR_RETURN", "Retour stock vendeur"

    ECOMMERCE_ASSIGN = "ECOMMERCE_ASSIGN", "Affectation e-commerce"
    ECOMMERCE_RETURN = "ECOMMERCE_RETURN", "Retour stock e-commerce"

    CANCEL_PURCHASE = "CANCEL_PURCHASE", "Annulation achat"

    ADJUSTMENT = "ADJUSTMENT", "Ajustement manuel"


# ============================================================
# EMPLACEMENTS DE STOCK
# ============================================================

class Bucket(models.TextChoices):

    EXTERNAL = "EXTERNAL", "Externe"
    BIJOUTERIE = "BIJOUTERIE", "Stock libre"
    VENDOR = "VENDOR", "Vendeur"
    ECOMMERCE = "ECOMMERCE", "E-commerce"


# ============================================================
# JOURNAL DES MOUVEMENTS D'INVENTAIRE
# ============================================================

class InventoryMovement(models.Model):

    produit = models.ForeignKey(
        "store.Produit",
        on_delete=models.PROTECT,
        related_name="movements",
    )

    movement_type = models.CharField(
        max_length=32,
        choices=MovementType.choices,
        db_index=True,
    )

    qty = models.PositiveIntegerField()

    unit_cost = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )

    lot = models.ForeignKey(
        "purchase.Lot",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="inventory_movements",
    )

    reason = models.TextField(
        null=True,
        blank=True,
    )

    # ========================================================
    # SOURCE
    # ========================================================

    src_bucket = models.CharField(
        max_length=16,
        choices=Bucket.choices,
        null=True,
        blank=True,
    )

    src_bijouterie = models.ForeignKey(
        "store.Bijouterie",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="movements_as_source",
    )

    # ========================================================
    # DESTINATION
    # ========================================================

    dst_bucket = models.CharField(
        max_length=16,
        choices=Bucket.choices,
        null=True,
        blank=True,
    )

    dst_bijouterie = models.ForeignKey(
        "store.Bijouterie",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="movements_as_destination",
    )

    # ========================================================
    # ACHAT / LOT
    # ========================================================

    produit_line = models.ForeignKey(
        "purchase.ProduitLine",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="inventory_movements",
    )

    achat = models.ForeignKey(
        "purchase.Achat",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movements",
    )

    # ========================================================
    # PROTECTION CONTRE LES DOUBLES SORTIES
    # ========================================================

    sale_out_unique_key = models.CharField(
        max_length=100,
        unique=True,
        null=True,
        blank=True,
        editable=False,
        db_index=False,
        help_text=(
            "Clé unique des mouvements SALE_OUT. "
            "NULL pour les autres types de mouvements."
        ),
    )

    # ========================================================
    # VENTE / FACTURE
    # ========================================================

    facture = models.ForeignKey(
        "sale.Facture",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movements",
    )

    vente = models.ForeignKey(
        "sale.Vente",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movements",
        db_index=True,
    )

    vente_ligne = models.ForeignKey(
        "sale.VenteProduit",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movements",
    )

    # ========================================================
    # VENDEUR
    # ========================================================

    vendor = models.ForeignKey(
        "vendor.Vendor",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="movements",
    )

    # ========================================================
    # CONTRÔLE ET TRAÇABILITÉ
    # ========================================================

    stock_consumed = models.BooleanField(
        default=False,
        db_index=True,
    )

    is_locked = models.BooleanField(
        default=False,
        db_index=True,
    )

    occurred_at = models.DateTimeField(
        default=timezone.now,
        db_index=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inventory_movements_created",
    )

    # ========================================================
    # MÉTADONNÉES
    # ========================================================

    class Meta:

        ordering = [
            "-occurred_at",
            "-id",
        ]

        indexes = [
            models.Index(
                fields=["movement_type", "occurred_at"],
                name="inv_mov_type_date_idx",
            ),
            models.Index(
                fields=["facture"],
                name="inv_mov_facture_idx",
            ),
            models.Index(
                fields=["vente"],
                name="inv_mov_vente_idx",
            ),
            models.Index(
                fields=["produit", "occurred_at"],
                name="inv_mov_produit_date_idx",
            ),
            models.Index(
                fields=["src_bijouterie"],
                name="inv_mov_src_shop_idx",
            ),
            models.Index(
                fields=["dst_bijouterie"],
                name="inv_mov_dst_shop_idx",
            ),
            models.Index(
                fields=["vendor", "occurred_at"],
                name="inv_mov_vendor_date_idx",
            ),
            models.Index(
                fields=["movement_type", "vendor"],
                name="inv_mov_type_vendor_idx",
            ),
            models.Index(
                fields=["vente_ligne", "movement_type"],
                name="inv_mov_sale_line_type_idx",
            ),
            models.Index(
                fields=["produit_line", "movement_type"],
                name="inv_mov_pline_type_idx",
            ),
        ]

        constraints = [

            # ================================================
            # 1. QUANTITÉ STRICTEMENT POSITIVE
            # ================================================

            models.CheckConstraint(
                condition=Q(qty__gt=0),
                name="inv_move_qty_gt_0",
            ),

            # ================================================
            # 2. BIJOUTERIE SOURCE
            # ================================================

            models.CheckConstraint(
                condition=(
                    ~Q(src_bucket=Bucket.BIJOUTERIE)
                    | Q(src_bijouterie_id__isnull=False)
                ),
                name="inv_move_src_bijouterie_required",
            ),

            # ================================================
            # 3. BIJOUTERIE DESTINATION
            # ================================================

            models.CheckConstraint(
                condition=(
                    ~Q(dst_bucket=Bucket.BIJOUTERIE)
                    | Q(dst_bijouterie_id__isnull=False)
                ),
                name="inv_move_dst_bijouterie_required",
            ),

            # ================================================
            # 4. PURCHASE_IN
            # EXTERNAL -> BIJOUTERIE
            # ================================================

            models.CheckConstraint(
                condition=(
                    ~Q(
                        movement_type=MovementType.PURCHASE_IN
                    )
                    | (
                        Q(src_bucket__isnull=False)
                        & Q(dst_bucket__isnull=False)
                        & Q(src_bucket=Bucket.EXTERNAL)
                        & Q(dst_bucket=Bucket.BIJOUTERIE)
                        & Q(dst_bijouterie_id__isnull=False)
                        & Q(produit_line_id__isnull=False)
                        & Q(lot_id__isnull=False)
                    )
                ),
                name="ck_purchase_in_external_to_shop",
            ),

            # ================================================
            # 5. VENDOR_ASSIGN
            # BIJOUTERIE -> VENDOR
            # ================================================

            models.CheckConstraint(
                condition=(
                    ~Q(
                        movement_type=MovementType.VENDOR_ASSIGN
                    )
                    | (
                        Q(src_bucket__isnull=False)
                        & Q(dst_bucket__isnull=False)
                        & Q(src_bucket=Bucket.BIJOUTERIE)
                        & Q(dst_bucket=Bucket.VENDOR)
                        & Q(src_bijouterie_id__isnull=False)
                        & Q(dst_bijouterie_id__isnull=False)
                        & Q(vendor_id__isnull=False)
                        & Q(produit_line_id__isnull=False)
                        & Q(lot_id__isnull=False)
                    )
                ),
                name="ck_vendor_assign_shop_to_vendor",
            ),

            # ================================================
            # 6. VENDOR_RETURN
            # VENDOR -> BIJOUTERIE
            # ================================================

            models.CheckConstraint(
                condition=(
                    ~Q(
                        movement_type=MovementType.VENDOR_RETURN
                    )
                    | (
                        Q(src_bucket__isnull=False)
                        & Q(dst_bucket__isnull=False)
                        & Q(src_bucket=Bucket.VENDOR)
                        & Q(dst_bucket=Bucket.BIJOUTERIE)
                        & Q(src_bijouterie_id__isnull=False)
                        & Q(dst_bijouterie_id__isnull=False)
                        & Q(
                            src_bijouterie_id=F(
                                "dst_bijouterie_id"
                            )
                        )
                        & Q(vendor_id__isnull=False)
                        & Q(produit_line_id__isnull=False)
                        & Q(lot_id__isnull=False)
                        & Q(vente_id__isnull=True)
                        & Q(vente_ligne_id__isnull=True)
                        & Q(facture_id__isnull=True)
                        & Q(stock_consumed=False)
                    )
                ),
                name="ck_vendor_return_to_shop",
            ),

            # ================================================
            # 7. ECOMMERCE_ASSIGN
            # BIJOUTERIE -> ECOMMERCE
            # ================================================

            models.CheckConstraint(
                condition=(
                    ~Q(
                        movement_type=MovementType.ECOMMERCE_ASSIGN
                    )
                    | (
                        Q(src_bucket__isnull=False)
                        & Q(dst_bucket__isnull=False)
                        & Q(src_bucket=Bucket.BIJOUTERIE)
                        & Q(dst_bucket=Bucket.ECOMMERCE)
                        & Q(src_bijouterie_id__isnull=False)
                        & Q(dst_bijouterie_id__isnull=False)
                        & Q(
                            src_bijouterie_id=F(
                                "dst_bijouterie_id"
                            )
                        )
                        & Q(vendor_id__isnull=True)
                        & Q(produit_line_id__isnull=False)
                        & Q(lot_id__isnull=False)
                        & Q(vente_id__isnull=True)
                        & Q(vente_ligne_id__isnull=True)
                        & Q(facture_id__isnull=True)
                        & Q(stock_consumed=False)
                    )
                ),
                name="ck_ecommerce_assign",
            ),

            # ================================================
            # 8. ECOMMERCE_RETURN
            # ECOMMERCE -> BIJOUTERIE
            # ================================================

            models.CheckConstraint(
                condition=(
                    ~Q(
                        movement_type=MovementType.ECOMMERCE_RETURN
                    )
                    | (
                        Q(src_bucket__isnull=False)
                        & Q(dst_bucket__isnull=False)
                        & Q(src_bucket=Bucket.ECOMMERCE)
                        & Q(dst_bucket=Bucket.BIJOUTERIE)
                        & Q(src_bijouterie_id__isnull=False)
                        & Q(dst_bijouterie_id__isnull=False)
                        & Q(
                            src_bijouterie_id=F(
                                "dst_bijouterie_id"
                            )
                        )
                        & Q(vendor_id__isnull=True)
                        & Q(produit_line_id__isnull=False)
                        & Q(lot_id__isnull=False)
                        & Q(vente_id__isnull=True)
                        & Q(vente_ligne_id__isnull=True)
                        & Q(facture_id__isnull=True)
                        & Q(stock_consumed=False)
                    )
                ),
                name="ck_ecommerce_return",
            ),

            # ================================================
            # 9. SALE_OUT
            #
            # VENDOR -> EXTERNAL
            # ECOMMERCE -> EXTERNAL
            # ================================================

            models.CheckConstraint(
                condition=(
                    ~Q(
                        movement_type=MovementType.SALE_OUT
                    )
                    | (
                        Q(src_bucket__isnull=False)
                        & Q(dst_bucket__isnull=False)
                        & Q(dst_bucket=Bucket.EXTERNAL)
                        & Q(vente_id__isnull=False)
                        & Q(vente_ligne_id__isnull=False)
                        & Q(produit_line_id__isnull=False)
                        & (
                            (
                                Q(src_bucket=Bucket.VENDOR)
                                & Q(vendor_id__isnull=False)
                            )
                            |
                            (
                                Q(src_bucket=Bucket.ECOMMERCE)
                                & Q(vendor_id__isnull=True)
                                & Q(
                                    src_bijouterie_id__isnull=False
                                )
                            )
                        )
                    )
                ),
                name="ck_sale_out_to_external",
            ),

            # ================================================
            # 10. RETURN_IN
            # EXTERNAL -> BIJOUTERIE
            # ================================================

            models.CheckConstraint(
                condition=(
                    ~Q(
                        movement_type=MovementType.RETURN_IN
                    )
                    | (
                        Q(src_bucket__isnull=False)
                        & Q(dst_bucket__isnull=False)
                        & Q(src_bucket=Bucket.EXTERNAL)
                        & Q(dst_bucket=Bucket.BIJOUTERIE)
                        & Q(dst_bijouterie_id__isnull=False)
                        & Q(vente_id__isnull=False)
                        & Q(vente_ligne_id__isnull=False)
                        & Q(produit_line_id__isnull=False)
                    )
                ),
                name="ck_return_in_external_to_shop",
            ),

            # ================================================
            # 11. CANCEL_PURCHASE
            # BIJOUTERIE -> EXTERNAL
            # ================================================

            models.CheckConstraint(
                condition=(
                    ~Q(
                        movement_type=MovementType.CANCEL_PURCHASE
                    )
                    | (
                        Q(src_bucket__isnull=False)
                        & Q(dst_bucket__isnull=False)
                        & Q(src_bucket=Bucket.BIJOUTERIE)
                        & Q(dst_bucket=Bucket.EXTERNAL)
                        & Q(src_bijouterie_id__isnull=False)
                        & Q(produit_line_id__isnull=False)
                    )
                ),
                name="ck_cancel_purchase_shop_to_external",
            ),

            # ================================================
            # 12. ADJUSTMENT
            # ================================================

            models.CheckConstraint(
                condition=(
                    ~Q(
                        movement_type=MovementType.ADJUSTMENT
                    )
                    | (
                        Q(src_bucket__isnull=False)
                        & Q(dst_bucket__isnull=False)
                        & (
                            (
                                Q(src_bucket=Bucket.EXTERNAL)
                                & Q(dst_bucket=Bucket.BIJOUTERIE)
                                & Q(
                                    dst_bijouterie_id__isnull=False
                                )
                            )
                            |
                            (
                                Q(src_bucket=Bucket.BIJOUTERIE)
                                & Q(dst_bucket=Bucket.EXTERNAL)
                                & Q(
                                    src_bijouterie_id__isnull=False
                                )
                            )
                        )
                    )
                ),
                name="ck_adjustment",
            ),
        ]

    # ========================================================
    # REPRÉSENTATION
    # ========================================================

    def __str__(self):

        def side(bucket, bijouterie_id):

            if (
                bucket in (
                    Bucket.BIJOUTERIE,
                    Bucket.ECOMMERCE,
                )
                and bijouterie_id
            ):
                return f"{bucket}({bijouterie_id})"

            if bucket == Bucket.VENDOR and self.vendor_id:
                return f"{bucket}({self.vendor_id})"

            return bucket or "-"

        return (
            f"[{self.movement_type}] "
            f"produit#{self.produit_id} "
            f"{side(self.src_bucket, self.src_bijouterie_id)} → "
            f"{side(self.dst_bucket, self.dst_bijouterie_id)} "
            f"qty={self.qty}"
        )

    # ========================================================
    # VALIDATION GÉNÉRALE
    # ========================================================

    def clean(self):

        super().clean()

        errors = {}

        if not self.produit_id:
            errors["produit"] = "Produit requis."

        if self.movement_type not in MovementType.values:
            errors["movement_type"] = (
                "Type de mouvement non pris en charge."
            )

        if (
            self.qty is None
            or isinstance(self.qty, bool)
            or not isinstance(self.qty, int)
            or self.qty <= 0
        ):
            errors["qty"] = (
                "La quantité doit être un entier "
                "strictement supérieur à zéro."
            )

        if self.src_bucket not in Bucket.values:
            errors["src_bucket"] = (
                "Un emplacement source valide est obligatoire."
            )

        if self.dst_bucket not in Bucket.values:
            errors["dst_bucket"] = (
                "Un emplacement destination valide est obligatoire."
            )

        internal_buckets = (
            Bucket.BIJOUTERIE,
            Bucket.VENDOR,
            Bucket.ECOMMERCE,
        )

        if (
            self.src_bucket in internal_buckets
            and not self.src_bijouterie_id
        ):
            errors["src_bijouterie"] = (
                "La bijouterie source est obligatoire "
                "pour un emplacement interne."
            )

        if (
            self.dst_bucket in internal_buckets
            and not self.dst_bijouterie_id
        ):
            errors["dst_bijouterie"] = (
                "La bijouterie destination est obligatoire "
                "pour un emplacement interne."
            )

        if errors:
            raise ValidationError(errors)

        # Validation selon le type de mouvement.

        movement_type = self.movement_type

        if movement_type == MovementType.PURCHASE_IN:
            self._validate_purchase_in()

        elif movement_type == MovementType.VENDOR_ASSIGN:
            self._validate_vendor_assign()

        elif movement_type == MovementType.VENDOR_RETURN:
            self._validate_vendor_return()

        elif movement_type == MovementType.ECOMMERCE_ASSIGN:
            self._validate_ecommerce_assign()

        elif movement_type == MovementType.ECOMMERCE_RETURN:
            self._validate_ecommerce_return()

        elif movement_type == MovementType.SALE_OUT:
            self._validate_sale_out()

        elif movement_type == MovementType.RETURN_IN:
            self._validate_return_in()

        elif movement_type == MovementType.CANCEL_PURCHASE:
            self._validate_cancel_purchase()

        elif movement_type == MovementType.ADJUSTMENT:
            self._validate_adjustment()

        self._validate_relations()

    # ========================================================
    # VALIDATION PURCHASE_IN
    # ========================================================

    def _validate_purchase_in(self):

        errors = {}

        if self.src_bucket != Bucket.EXTERNAL:
            errors["src_bucket"] = (
                "PURCHASE_IN doit partir de EXTERNAL."
            )

        if self.dst_bucket != Bucket.BIJOUTERIE:
            errors["dst_bucket"] = (
                "PURCHASE_IN doit arriver dans BIJOUTERIE."
            )

        if not self.dst_bijouterie_id:
            errors["dst_bijouterie"] = (
                "Bijouterie destination requise."
            )

        if not self.produit_line_id:
            errors["produit_line"] = (
                "ProduitLine requise."
            )

        if not self.lot_id:
            errors["lot"] = "Lot requis."

        if errors:
            raise ValidationError(errors)

    # ========================================================
    # VALIDATION VENDOR_ASSIGN
    # ========================================================

    def _validate_vendor_assign(self):

        errors = {}

        if self.src_bucket != Bucket.BIJOUTERIE:
            errors["src_bucket"] = (
                "VENDOR_ASSIGN doit partir de BIJOUTERIE."
            )

        if self.dst_bucket != Bucket.VENDOR:
            errors["dst_bucket"] = (
                "VENDOR_ASSIGN doit arriver dans VENDOR."
            )

        if not self.src_bijouterie_id:
            errors["src_bijouterie"] = (
                "Bijouterie source requise."
            )

        if not self.dst_bijouterie_id:
            errors["dst_bijouterie"] = (
                "Bijouterie destination requise."
            )

        if not self.vendor_id:
            errors["vendor"] = "Vendeur requis."

        if not self.produit_line_id:
            errors["produit_line"] = "ProduitLine requise."

        if not self.lot_id:
            errors["lot"] = "Lot requis."

        if (
            self.src_bijouterie_id
            and self.dst_bijouterie_id
            and self.src_bijouterie_id
            != self.dst_bijouterie_id
        ):
            errors["dst_bijouterie"] = (
                "L'affectation doit être effectuée "
                "dans la même bijouterie."
            )

        if self.vendor_id:

            try:
                vendor_bijouterie_id = (
                    self.vendor.bijouterie_id
                )

            except ObjectDoesNotExist:
                errors["vendor"] = (
                    "Le vendeur sélectionné est introuvable."
                )

            else:

                if (
                    self.src_bijouterie_id
                    and vendor_bijouterie_id
                    != self.src_bijouterie_id
                ):
                    errors["vendor"] = (
                        "Le vendeur n'appartient pas "
                        "à la bijouterie source."
                    )

                if (
                    self.dst_bijouterie_id
                    and vendor_bijouterie_id
                    != self.dst_bijouterie_id
                ):
                    errors["vendor"] = (
                        "Le vendeur n'appartient pas "
                        "à la bijouterie destination."
                    )

        if errors:
            raise ValidationError(errors)

    # ========================================================
    # VALIDATION VENDOR_RETURN
    # ========================================================

    def _validate_vendor_return(self):
        """
        Retour du stock vendeur vers le stock libre.

        VENDOR -> BIJOUTERIE
        """

        errors = {}

        if self.src_bucket != Bucket.VENDOR:
            errors["src_bucket"] = (
                "VENDOR_RETURN doit partir de VENDOR."
            )

        if self.dst_bucket != Bucket.BIJOUTERIE:
            errors["dst_bucket"] = (
                "VENDOR_RETURN doit arriver dans BIJOUTERIE."
            )

        if not self.src_bijouterie_id:
            errors["src_bijouterie"] = (
                "La bijouterie source est obligatoire."
            )

        if not self.dst_bijouterie_id:
            errors["dst_bijouterie"] = (
                "La bijouterie destination est obligatoire."
            )

        if (
            self.src_bijouterie_id
            and self.dst_bijouterie_id
            and self.src_bijouterie_id
            != self.dst_bijouterie_id
        ):
            errors["dst_bijouterie"] = (
                "Le retour doit être effectué "
                "dans la même bijouterie."
            )

        if not self.vendor_id:
            errors["vendor"] = (
                "Le vendeur est obligatoire."
            )

        else:

            try:
                vendor_bijouterie_id = (
                    self.vendor.bijouterie_id
                )

            except ObjectDoesNotExist:
                errors["vendor"] = (
                    "Le vendeur sélectionné est introuvable."
                )

            else:

                if (
                    self.src_bijouterie_id
                    and vendor_bijouterie_id
                    != self.src_bijouterie_id
                ):
                    errors["vendor"] = (
                        "Le vendeur n'appartient pas "
                        "à la bijouterie source."
                    )

                if (
                    self.dst_bijouterie_id
                    and vendor_bijouterie_id
                    != self.dst_bijouterie_id
                ):
                    errors["vendor"] = (
                        "Le vendeur n'appartient pas "
                        "à la bijouterie destination."
                    )

        if not self.produit_line_id:
            errors["produit_line"] = (
                "La ProduitLine est obligatoire."
            )

        if not self.lot_id:
            errors["lot"] = (
                "Le lot est obligatoire."
            )

        if self.vente_id:
            errors["vente"] = (
                "Un retour du stock vendeur ne doit pas "
                "être associé à une vente."
            )

        if self.vente_ligne_id:
            errors["vente_ligne"] = (
                "Un retour du stock vendeur ne doit pas "
                "être associé à une ligne de vente."
            )

        if self.facture_id:
            errors["facture"] = (
                "Un retour du stock vendeur ne doit pas "
                "être associé à une facture."
            )

        if self.stock_consumed:
            errors["stock_consumed"] = (
                "Un retour du stock vendeur ne constitue "
                "pas une consommation définitive du stock."
            )

        if errors:
            raise ValidationError(errors)

    # ========================================================
    # VALIDATION ECOMMERCE_ASSIGN
    # ========================================================

    def _validate_ecommerce_assign(self):
        """
        Affectation du stock libre vers le stock e-commerce.

        BIJOUTERIE -> ECOMMERCE

        La modification des quantités est effectuée
        dans le service transactionnel.
        """

        errors = {}

        if self.src_bucket != Bucket.BIJOUTERIE:
            errors["src_bucket"] = (
                "ECOMMERCE_ASSIGN doit partir de BIJOUTERIE."
            )

        if self.dst_bucket != Bucket.ECOMMERCE:
            errors["dst_bucket"] = (
                "ECOMMERCE_ASSIGN doit arriver dans ECOMMERCE."
            )

        if not self.src_bijouterie_id:
            errors["src_bijouterie"] = (
                "La bijouterie source est obligatoire."
            )

        if not self.dst_bijouterie_id:
            errors["dst_bijouterie"] = (
                "La bijouterie destination est obligatoire."
            )

        if (
            self.src_bijouterie_id
            and self.dst_bijouterie_id
            and self.src_bijouterie_id
            != self.dst_bijouterie_id
        ):
            errors["dst_bijouterie"] = (
                "L'affectation du stock e-commerce doit "
                "être effectuée dans la même bijouterie."
            )

        if not self.produit_line_id:
            errors["produit_line"] = (
                "La ProduitLine est obligatoire."
            )

        if not self.lot_id:
            errors["lot"] = (
                "Le lot est obligatoire."
            )

        if self.vendor_id:
            errors["vendor"] = (
                "Une affectation au stock e-commerce "
                "ne doit pas être associée à un vendeur."
            )

        if self.vente_id:
            errors["vente"] = (
                "Une affectation au stock e-commerce "
                "ne doit pas être associée à une vente."
            )

        if self.vente_ligne_id:
            errors["vente_ligne"] = (
                "Une affectation au stock e-commerce "
                "ne doit pas être associée à une ligne de vente."
            )

        if self.facture_id:
            errors["facture"] = (
                "Une affectation au stock e-commerce "
                "ne doit pas être associée à une facture."
            )

        if self.stock_consumed:
            errors["stock_consumed"] = (
                "Une affectation au stock e-commerce "
                "ne constitue pas une consommation "
                "définitive du stock."
            )

        if errors:
            raise ValidationError(errors)

    # ========================================================
    # VALIDATION ECOMMERCE_RETURN
    # ========================================================

    def _validate_ecommerce_return(self):
        """
        Retour du stock e-commerce vers le stock libre.

        ECOMMERCE -> BIJOUTERIE

        La protection des quantités réservées est effectuée
        dans le service transactionnel.
        """

        errors = {}

        if self.src_bucket != Bucket.ECOMMERCE:
            errors["src_bucket"] = (
                "ECOMMERCE_RETURN doit partir de ECOMMERCE."
            )

        if self.dst_bucket != Bucket.BIJOUTERIE:
            errors["dst_bucket"] = (
                "ECOMMERCE_RETURN doit arriver dans BIJOUTERIE."
            )

        if not self.src_bijouterie_id:
            errors["src_bijouterie"] = (
                "La bijouterie source est obligatoire."
            )

        if not self.dst_bijouterie_id:
            errors["dst_bijouterie"] = (
                "La bijouterie destination est obligatoire."
            )

        if (
            self.src_bijouterie_id
            and self.dst_bijouterie_id
            and self.src_bijouterie_id
            != self.dst_bijouterie_id
        ):
            errors["dst_bijouterie"] = (
                "Le retour du stock e-commerce doit "
                "être effectué dans la même bijouterie."
            )

        if not self.produit_line_id:
            errors["produit_line"] = (
                "La ProduitLine est obligatoire."
            )

        if not self.lot_id:
            errors["lot"] = (
                "Le lot est obligatoire."
            )

        if self.vendor_id:
            errors["vendor"] = (
                "Un retour du stock e-commerce ne doit "
                "pas être associé à un vendeur."
            )

        if self.vente_id:
            errors["vente"] = (
                "Un retour du stock e-commerce ne doit "
                "pas être associé à une vente."
            )

        if self.vente_ligne_id:
            errors["vente_ligne"] = (
                "Un retour du stock e-commerce ne doit "
                "pas être associé à une ligne de vente."
            )

        if self.facture_id:
            errors["facture"] = (
                "Un retour du stock e-commerce ne doit "
                "pas être associé à une facture."
            )

        if self.stock_consumed:
            errors["stock_consumed"] = (
                "Un retour du stock e-commerce ne constitue "
                "pas une consommation définitive du stock."
            )

        if errors:
            raise ValidationError(errors)

    # ========================================================
    # VALIDATION SALE_OUT
    # ========================================================

    def _validate_sale_out(self):
        """
        Valide les sorties définitives de stock.

        Vente physique :
            VENDOR -> EXTERNAL

        Vente e-commerce :
            ECOMMERCE -> EXTERNAL
        """

        errors = {}

        if self.src_bucket not in (
            Bucket.VENDOR,
            Bucket.ECOMMERCE,
        ):
            errors["src_bucket"] = (
                "SALE_OUT doit partir de VENDOR "
                "ou de ECOMMERCE."
            )

        if self.dst_bucket != Bucket.EXTERNAL:
            errors["dst_bucket"] = (
                "SALE_OUT doit arriver vers EXTERNAL."
            )

        if not self.src_bijouterie_id:
            errors["src_bijouterie"] = (
                "La bijouterie source est obligatoire."
            )

        # Vente physique.

        if self.src_bucket == Bucket.VENDOR:

            if not self.vendor_id:
                errors["vendor"] = (
                    "Le vendeur est obligatoire "
                    "pour une vente physique."
                )

            else:

                try:
                    vendor_bijouterie_id = (
                        self.vendor.bijouterie_id
                    )

                except ObjectDoesNotExist:
                    errors["vendor"] = (
                        "Le vendeur sélectionné est introuvable."
                    )

                else:

                    if (
                        self.src_bijouterie_id
                        and vendor_bijouterie_id
                        != self.src_bijouterie_id
                    ):
                        errors["vendor"] = (
                            "Le vendeur n'appartient pas "
                            "à la bijouterie source."
                        )

        # Vente e-commerce.

        elif self.src_bucket == Bucket.ECOMMERCE:

            if self.vendor_id:
                errors["vendor"] = (
                    "Une vente e-commerce ne doit pas "
                    "être associée à un vendeur."
                )

        if not self.vente_id:
            errors["vente"] = "Vente requise."

        if not self.vente_ligne_id:
            errors["vente_ligne"] = (
                "Ligne de vente requise."
            )

        if not self.produit_line_id:
            errors["produit_line"] = (
                "ProduitLine requise."
            )

        if errors:
            raise ValidationError(errors)

        # Protection contre les doubles sorties.

        duplicate_exists = (
            InventoryMovement.objects
            .filter(
                movement_type=MovementType.SALE_OUT,
                vente_ligne_id=self.vente_ligne_id,
                produit_line_id=self.produit_line_id,
            )
            .exclude(pk=self.pk)
            .exists()
        )

        if duplicate_exists:
            raise ValidationError({
                "non_field_errors": (
                    "Un mouvement SALE_OUT existe déjà "
                    "pour cette ligne de vente "
                    "et cette ProduitLine."
                )
            })

    # ========================================================
    # VALIDATION RETURN_IN
    # ========================================================

    def _validate_return_in(self):
        """
        Retour client vers le stock libre.

        EXTERNAL -> BIJOUTERIE

        La quantité retournée ne doit pas dépasser
        la quantité initialement vendue.
        """

        errors = {}

        if self.src_bucket != Bucket.EXTERNAL:
            errors["src_bucket"] = (
                "RETURN_IN doit partir de EXTERNAL."
            )

        if self.dst_bucket != Bucket.BIJOUTERIE:
            errors["dst_bucket"] = (
                "RETURN_IN doit arriver dans BIJOUTERIE."
            )

        if not self.dst_bijouterie_id:
            errors["dst_bijouterie"] = (
                "Bijouterie destination requise."
            )

        if not self.vente_id:
            errors["vente"] = "Vente requise."

        if not self.vente_ligne_id:
            errors["vente_ligne"] = (
                "Ligne de vente requise."
            )

        if not self.produit_line_id:
            errors["produit_line"] = (
                "ProduitLine requise."
            )

        if errors:
            raise ValidationError(errors)

        # Recherche de la sortie initiale.

        sale_out_queryset = (
            InventoryMovement.objects.filter(
                movement_type=MovementType.SALE_OUT,
                vente_ligne_id=self.vente_ligne_id,
                produit_line_id=self.produit_line_id,
                vendor_id=self.vendor_id,
            )
        )

        sold_qty = (
            sale_out_queryset
            .aggregate(total=models.Sum("qty"))
            .get("total")
            or 0
        )

        if sold_qty <= 0:
            raise ValidationError({
                "vente_ligne": (
                    "Aucun mouvement SALE_OUT correspondant "
                    "à cette ligne de vente."
                )
            })

        # Quantités déjà retournées.

        returned_qty = (
            InventoryMovement.objects
            .filter(
                movement_type=MovementType.RETURN_IN,
                vente_ligne_id=self.vente_ligne_id,
                produit_line_id=self.produit_line_id,
                vendor_id=self.vendor_id,
            )
            .exclude(pk=self.pk)
            .aggregate(total=models.Sum("qty"))
            .get("total")
            or 0
        )

        if returned_qty + self.qty > sold_qty:
            raise ValidationError({
                "qty": (
                    "La quantité totale retournée "
                    "ne peut pas dépasser "
                    f"la quantité vendue ({sold_qty})."
                )
            })

    # ========================================================
    # VALIDATION CANCEL_PURCHASE
    # ========================================================

    def _validate_cancel_purchase(self):

        errors = {}

        if self.src_bucket != Bucket.BIJOUTERIE:
            errors["src_bucket"] = (
                "CANCEL_PURCHASE doit partir de BIJOUTERIE."
            )

        if self.dst_bucket != Bucket.EXTERNAL:
            errors["dst_bucket"] = (
                "CANCEL_PURCHASE doit arriver vers EXTERNAL."
            )

        if not self.src_bijouterie_id:
            errors["src_bijouterie"] = (
                "Bijouterie source requise."
            )

        if not self.produit_line_id:
            errors["produit_line"] = (
                "ProduitLine requise."
            )

        if not (self.reason or "").strip():
            errors["reason"] = (
                "La raison de l'annulation est obligatoire."
            )

        if errors:
            raise ValidationError(errors)

    # ========================================================
    # VALIDATION ADJUSTMENT
    # ========================================================

    def _validate_adjustment(self):

        positive_adjustment = (
            self.src_bucket == Bucket.EXTERNAL
            and self.dst_bucket == Bucket.BIJOUTERIE
            and self.dst_bijouterie_id
        )

        negative_adjustment = (
            self.src_bucket == Bucket.BIJOUTERIE
            and self.dst_bucket == Bucket.EXTERNAL
            and self.src_bijouterie_id
        )

        if not positive_adjustment and not negative_adjustment:
            raise ValidationError({
                "movement_type": (
                    "ADJUSTMENT doit être EXTERNAL → BIJOUTERIE "
                    "ou BIJOUTERIE → EXTERNAL."
                )
            })

        if not self.produit_line_id:
            raise ValidationError({
                "produit_line": (
                    "ProduitLine requise pour un ajustement."
                )
            })

        if not (self.reason or "").strip():
            raise ValidationError({
                "reason": (
                    "Une justification est obligatoire "
                    "pour un ajustement."
                )
            })

    # ========================================================
    # VALIDATION DES RELATIONS
    # ========================================================

    def _validate_relations(self):
        """
        Vérifie la cohérence des relations :

        - ProduitLine -> Produit
        - ProduitLine -> Lot
        - VenteProduit -> Vente
        - VenteProduit -> ProduitLine
        - Facture -> Vente
        """

        errors = {}

        # ProduitLine / Produit.

        if self.produit_line_id:

            if self.produit_line.produit_id != self.produit_id:
                errors["produit_line"] = (
                    "La ProduitLine ne correspond pas "
                    "au produit du mouvement."
                )

        # ProduitLine / Lot.

        if (
            self.produit_line_id
            and self.lot_id
            and self.produit_line.lot_id != self.lot_id
        ):
            errors["lot"] = (
                "Le lot ne correspond pas à la ProduitLine."
            )

        # Ligne de vente / Vente.

        if (
            self.vente_ligne_id
            and self.vente_id
            and self.vente_ligne.vente_id != self.vente_id
        ):
            errors["vente"] = (
                "La ligne de vente ne correspond pas à la vente."
            )

        # Ligne de vente / ProduitLine exacte.

        if self.vente_ligne_id:

            if not self.vente_ligne.produit_line_id:
                errors["vente_ligne"] = (
                    "La ligne de vente ne possède "
                    "pas de ProduitLine."
                )

            elif (
                self.produit_line_id
                and self.vente_ligne.produit_line_id
                != self.produit_line_id
            ):
                errors["produit_line"] = (
                    "La ProduitLine du mouvement est "
                    "différente de celle sélectionnée "
                    "lors de la vente."
                )

            elif (
                self.produit_id
                and self.vente_ligne.produit_line.produit_id
                != self.produit_id
            ):
                errors["produit"] = (
                    "Le produit du mouvement ne correspond "
                    "pas au produit de la ligne de vente."
                )

        # Facture / Vente.

        if (
            self.facture_id
            and self.vente_id
            and self.facture.vente_id != self.vente_id
        ):
            errors["facture"] = (
                "La facture ne correspond pas à la vente."
            )

        if errors:
            raise ValidationError(errors)

    # ========================================================
    # COÛT TOTAL
    # ========================================================

    @property
    def total_cost(self) -> Decimal:

        return (
            Decimal(self.qty or 0)
            * Decimal(self.unit_cost or 0)
        )

    # ========================================================
    # ENREGISTREMENT
    # ========================================================

    def save(self, *args, **kwargs):
        """
        Enregistre un mouvement d'inventaire.

        Garanties :
        - Protection des mouvements verrouillés.
        - Complétion des relations ProduitLine, lot et achat.
        - Récupération de la vente depuis la ligne de vente.
        - Clé unique des mouvements SALE_OUT.
        - Validation métier avant enregistrement.
        """

        # ====================================================
        # 1. PROTECTION DES MOUVEMENTS VERROUILLÉS
        # ====================================================

        if self.pk:

            locked_in_db = (
                type(self).objects
                .filter(
                    pk=self.pk,
                    is_locked=True,
                )
                .exists()
            )

            if locked_in_db or self.is_locked:
                raise ValidationError(
                    "Mouvement verrouillé. "
                    "Créez un mouvement inverse."
                )

        # ====================================================
        # 2. COMPLÉTER LES RELATIONS PRODUITLINE
        # ====================================================

        if self.produit_line_id:

            produit_line_lot_id = (
                self.produit_line.lot_id
            )

            if not self.lot_id and produit_line_lot_id:
                self.lot_id = produit_line_lot_id

            if (
                self.lot_id
                and produit_line_lot_id
                and self.lot_id != produit_line_lot_id
            ):
                raise ValidationError({
                    "lot": (
                        "Le lot ne correspond pas "
                        "à produit_line.lot."
                    )
                })

            if self.lot_id and not self.achat_id:

                lot_achat_id = getattr(
                    self.produit_line.lot,
                    "achat_id",
                    None,
                )

                if lot_achat_id:
                    self.achat_id = lot_achat_id

        # ====================================================
        # 3. COMPLÉTER LA VENTE
        # ====================================================

        if self.vente_ligne_id and not self.vente_id:

            self.vente_id = (
                self.vente_ligne.vente_id
            )

        # ====================================================
        # 4. DATE DU MOUVEMENT
        # ====================================================

        if self.occurred_at is None:
            self.occurred_at = timezone.now()

        # ====================================================
        # 5. CLÉ UNIQUE SALE_OUT
        # ====================================================

        if self.movement_type == MovementType.SALE_OUT:

            if (
                not self.vente_ligne_id
                or not self.produit_line_id
            ):
                raise ValidationError({
                    "sale_out_unique_key": (
                        "SALE_OUT nécessite une ligne de vente "
                        "et une ProduitLine."
                    )
                })

            self.sale_out_unique_key = (
                f"{self.vente_ligne_id}:{self.produit_line_id}"
            )

        else:

            self.sale_out_unique_key = None

        # ====================================================
        # 6. VALIDATION MÉTIER
        # ====================================================

        self.full_clean()

        # ====================================================
        # 7. ENREGISTREMENT
        # ====================================================

        return super().save(*args, **kwargs)

    # ========================================================
    # VERROUILLAGE DU MOUVEMENT
    # ========================================================

    def freeze(self, by_user=None):
        """
        Verrouille un mouvement d'inventaire.

        Le verrouillage est effectué de manière atomique.
        Un mouvement déjà verrouillé n'est pas modifié.
        """

        if not self.pk:
            raise ValidationError(
                "Impossible de verrouiller "
                "un mouvement non enregistré."
            )

        with transaction.atomic():

            movement = (
                type(self).objects
                .select_for_update()
                .get(pk=self.pk)
            )

            if movement.is_locked:

                self.is_locked = True

                return

            update_fields = ["is_locked"]

            movement.is_locked = True

            if by_user and not movement.created_by_id:

                movement.created_by = by_user

                update_fields.append("created_by")

            super(InventoryMovement, movement).save(
                update_fields=update_fields
            )

            self.is_locked = True

            self.created_by_id = movement.created_by_id


# ============================================================
# PROTECTION CONTRE LES AJUSTEMENTS DE STOCK EN DOUBLE
# ============================================================

class InventoryAdjustmentIdempotence(models.Model):
    """
    Protection contre les doubles ajustements de stock.

    Une clé UUID correspond à une seule opération.

    La réponse originale est conservée afin de permettre
    la répétition sécurisée d'une requête sans modifier
    une nouvelle fois le stock magasin.
    """

    # ========================================================
    # 1. IDENTIFICATION DE LA REQUÊTE
    # ========================================================

    idempotency_key = models.UUIDField(
        unique=True,
        editable=False,
    )

    request_fingerprint = models.CharField(
        max_length=64,
        editable=False,
    )

    # ========================================================
    # 2. UTILISATEUR
    # ========================================================

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="inventory_adjustment_requests",
        editable=False,
    )

    # ========================================================
    # 3. MOUVEMENT D'INVENTAIRE
    # ========================================================

    movement = models.OneToOneField(
        "inventory.InventoryMovement",
        on_delete=models.PROTECT,
        related_name="adjustment_idempotence",
        null=True,
        blank=True,
        editable=False,
    )

    # ========================================================
    # 4. RÉPONSE ORIGINALE
    # ========================================================

    response_snapshot = models.JSONField(
        null=True,
        blank=True,
        editable=False,
    )

    code_http = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        editable=False,
    )

    # ========================================================
    # 5. TRAÇABILITÉ
    # ========================================================

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    # ========================================================
    # 6. MÉTADONNÉES
    # ========================================================

    class Meta:

        verbose_name = (
            "Idempotence d'ajustement de stock"
        )

        verbose_name_plural = (
            "Idempotences des ajustements de stock"
        )

        ordering = ["-created_at"]

        indexes = [
            models.Index(
                fields=["created_at"],
            ),
        ]

    # ========================================================
    # 7. REPRÉSENTATION
    # ========================================================

    def __str__(self):

        return str(self.idempotency_key)
    