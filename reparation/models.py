"""Modèles de réparation Rio-Gold, indépendants des ventes."""

from __future__ import annotations

import uuid
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q, Sum
from django.utils import timezone

from sale.models import ClientBijouterie

ZERO = Decimal("0.00")


# ============================================================
# COMPTEUR DES RÉPARATIONS
# ============================================================

class ReparationCounter(models.Model):
    """Compteur quotidien par bijouterie."""

    bijouterie = models.ForeignKey(
        "store.Bijouterie",
        on_delete=models.PROTECT,
        related_name="compteurs_reparation",
    )

    jour = models.DateField()

    derniere_valeur = models.PositiveIntegerField(
        default=0,
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["bijouterie", "jour"],
                name="uniq_reparation_counter_shop_day",
            ),
        ]

    def __str__(self):
        return (
            f"{self.bijouterie_id} - "
            f"{self.jour} - "
            f"{self.derniere_valeur}"
        )


# ============================================================
# DOSSIER DE NETTOYAGE OU DE RÉPARATION
# ============================================================

class Reparation(models.Model):
    """
    Dossier de nettoyage ou de réparation Rio-Gold.

    Nettoyage :
        Une seule ligne descriptive regroupant tous les bijoux.

    Réparation :
        Une ou plusieurs lignes descriptives.

    Une seule photo globale pour tous les bijoux déposés.

    Le paiement concerne le dossier complet.
    La restitution concerne tous les bijoux du dossier.
    """

    # ========================================================
    # TYPES DE PRESTATIONS
    # ========================================================

    class TypePrestation(models.TextChoices):

        NETTOYAGE = "nettoyage", "Nettoyage"

        REPARATION = "reparation", "Réparation"

    # ========================================================
    # STATUTS
    # ========================================================

    class Statut(models.TextChoices):

        EN_COURS = "en_cours", "En cours"

        PRET_PAYE = "pret_paye", "Prêt et payé"

    # ========================================================
    # IDENTIFICATION
    # ========================================================

    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    numero_reparation = models.CharField(
        max_length=50,
        unique=True,
        editable=False,
        db_index=True,
    )

    type_prestation = models.CharField(
        max_length=20,
        choices=TypePrestation.choices,
        default=TypePrestation.REPARATION,
        db_index=True,
    )

    # ========================================================
    # RELATIONS
    # ========================================================

    bijouterie = models.ForeignKey(
        "store.Bijouterie",
        on_delete=models.PROTECT,
        related_name="reparations",
    )

    client = models.ForeignKey(
        "sale.Client",
        on_delete=models.PROTECT,
        related_name="reparations",
    )

    vendeur = models.ForeignKey(
        "vendor.Vendor",
        on_delete=models.PROTECT,
        related_name="reparations",
        null=True,
        blank=True,
    )
    
    # ========================================================
    # UTILISATEUR AYANT ENREGISTRÉ LA PRESTATION
    # ========================================================

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reparations_creees",
        null=True,
        blank=True,
        editable=False,
    )

    # ========================================================
    # PHOTO GLOBALE DES BIJOUX
    # ========================================================

    photo = models.ImageField(
        upload_to="reparation/photos/%Y/%m/",
        null=True,
        blank=True,
    )

    # ========================================================
    # MONTANT TOTAL
    # ========================================================

    prix_convenu = models.DecimalField(
        max_digits=14,
        decimal_places=2,
    )

    # ========================================================
    # DATES
    # ========================================================

    date_depot = models.DateTimeField(
        default=timezone.now,
        editable=False,
    )

    date_prevue = models.DateField(
        null=True,
        blank=True,
    )

    # ========================================================
    # STATUT
    # ========================================================

    statut = models.CharField(
        max_length=20,
        choices=Statut.choices,
        default=Statut.EN_COURS,
        db_index=True,
    )

    # ========================================================
    # RESTITUTION
    # ========================================================

    date_restitution = models.DateTimeField(
        null=True,
        blank=True,
    )

    restitue_par = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reparations_restituees",
    )

    # ========================================================
    # CONTRAINTES ET INDEX
    # ========================================================

    class Meta:

        ordering = ["-date_depot"]

        constraints = [
            models.CheckConstraint(
                condition=Q(prix_convenu__gt=0),
                name="reparation_prix_positif",
            ),
        ]

        indexes = [
            models.Index(
                fields=["bijouterie", "statut"],
                name="idx_rep_shop_statut",
            ),

            models.Index(
                fields=["bijouterie", "date_depot"],
                name="idx_rep_shop_depot",
            ),
        ]

    # ========================================================
    # REPRÉSENTATION
    # ========================================================

    def __str__(self):

        return (
            self.numero_reparation
            or "Nouvelle réparation"
        )

    # ========================================================
    # MONTANT TOTAL DES BIJOUX
    # ========================================================

    @property
    def montant_total_bijoux(self):
        """
        Retourne la somme des prix des lignes du dossier.
        """

        if not self.pk:

            return ZERO

        total = self.bijoux.aggregate(
            total=Sum("prix_reparation"),
        )["total"]

        return total if total is not None else ZERO

    # ========================================================
    # NOMBRE DE LIGNES
    # ========================================================

    @property
    def nombre_bijoux(self):
        """
        Retourne le nombre de lignes du dossier.

        Pour un nettoyage, une seule ligne peut représenter
        plusieurs bijoux.
        """

        if not self.pk:

            return 0

        return self.bijoux.count()

    # ========================================================
    # PAIEMENT EFFECTUÉ
    # ========================================================

    @property
    def paiement_effectue(self):
        """
        Indique si un paiement existe.
        """

        if not self.pk:

            return False

        return PaiementReparation.objects.filter(
            reparation_id=self.pk,
        ).exists()

    # ========================================================
    # RESTITUTION EFFECTUÉE
    # ========================================================

    @property
    def est_restituee(self):
        """
        Indique si les bijoux ont été restitués.
        """

        return (
            self.date_restitution is not None
            and self.restitue_par_id is not None
        )

    # ========================================================
    # VÉRIFICATION DES BIJOUX ET DU MONTANT TOTAL
    # ========================================================

    def verifier_total_bijoux(self):
        """
        Vérifie la composition du dossier et son montant.

        Nettoyage :
            Exactement une ligne descriptive.

        Réparation :
            Au moins une ligne descriptive.
        """

        if not self.pk:

            raise ValidationError(
                "Le dossier doit être enregistré."
            )

        nombre_lignes = self.bijoux.count()

        # ----------------------------------------------------
        # NETTOYAGE
        # ----------------------------------------------------

        if (
            self.type_prestation
            == self.TypePrestation.NETTOYAGE
        ):

            if nombre_lignes != 1:

                raise ValidationError({
                    "bijoux": (
                        "Un dossier de nettoyage doit "
                        "contenir exactement une ligne "
                        "descriptive."
                    )
                })

        # ----------------------------------------------------
        # RÉPARATION
        # ----------------------------------------------------

        elif (
            self.type_prestation
            == self.TypePrestation.REPARATION
        ):

            if nombre_lignes < 1:

                raise ValidationError({
                    "bijoux": (
                        "Un dossier de réparation doit "
                        "contenir au moins un bijou."
                    )
                })

        else:

            raise ValidationError({
                "type_prestation": (
                    "Type de prestation invalide."
                )
            })

        # ----------------------------------------------------
        # VÉRIFICATION DU MONTANT
        # ----------------------------------------------------

        if self.montant_total_bijoux != self.prix_convenu:

            raise ValidationError({
                "prix_convenu": (
                    "Le montant du dossier ne correspond "
                    "pas au total des lignes."
                )
            })

        return True

    # ========================================================
    # VALIDATIONS
    # ========================================================

    def clean(self):

        super().clean()

        errors = {}
        
        # ====================================================
        # VÉRIFICATION DU CRÉATEUR
        # ====================================================

        if self._state.adding:

            if not self.created_by_id:

                errors["created_by"] = (
                    "Le créateur de la prestation est obligatoire."
                )

            elif not self.created_by.is_active:

                errors["created_by"] = (
                    "Le compte du créateur est désactivé."
                )

        # ====================================================
        # 1. VÉRIFICATION DU VENDEUR À LA CRÉATION
        # ====================================================

        if (
            self._state.adding
            and self.vendeur_id
            and self.bijouterie_id
        ):

            if (
                self.vendeur.bijouterie_id
                != self.bijouterie_id
            ):

                errors["vendeur"] = (
                    "Le vendeur n'appartient pas "
                    "à cette bijouterie."
                )

        # ====================================================
        # 2. ASSOCIATION CLIENT / BIJOUTERIE
        # ====================================================

        if (
            self._state.adding
            and self.client_id
            and self.bijouterie_id
        ):

            association = ClientBijouterie.objects.filter(

                client_id=self.client_id,

                bijouterie_id=self.bijouterie_id,

            ).exists()

            if not association:

                errors["client"] = (
                    "Le client n'est pas associé "
                    "à cette bijouterie."
                )

        # ====================================================
        # 3. VÉRIFICATION DU PRIX CONVENU
        # ====================================================

        if (
            self.prix_convenu is None
            or self.prix_convenu <= ZERO
        ):

            errors["prix_convenu"] = (
                "Le prix convenu doit être positif."
            )

        # ====================================================
        # 4. VÉRIFICATION DES DATES
        # ====================================================

        if (
            self.date_prevue
            and self.date_depot
            and self.date_prevue
            < timezone.localdate(self.date_depot)
        ):

            errors["date_prevue"] = (
                "La date prévue ne peut pas "
                "précéder la date de dépôt."
            )

        # ====================================================
        # 5. RÉCUPÉRATION DU PAIEMENT
        # ====================================================

        paiement = None

        if self.pk:

            paiement = (
                PaiementReparation.objects
                .filter(
                    reparation_id=self.pk,
                )
                .first()
            )

        # ====================================================
        # 6. PROTECTION DES DONNÉES HISTORIQUES
        # ====================================================

        if self.pk:

            ancien = (
                type(self).objects
                .filter(pk=self.pk)
                .values(
                    "vendeur_id",
                    "created_by_id"
                    "bijouterie_id",
                    "client_id",
                    "type_prestation",
                    "prix_convenu",
                    "photo",
                    "statut",
                    "date_restitution",
                    "restitue_par_id",
                )
                .first()
            )

            if ancien:

                # --------------------------------------------
                # PROTECTION DES RELATIONS
                # --------------------------------------------

                for champ in (
                    "vendeur_id",
                    "created_by_id",
                    "bijouterie_id",
                    "client_id",
                ):

                    if getattr(self, champ) != ancien[champ]:

                        errors[
                            champ.removesuffix("_id")
                        ] = (
                            "Cette référence historique "
                            "ne peut pas être modifiée."
                        )

                # --------------------------------------------
                # PROTECTION DU TYPE DE PRESTATION
                # --------------------------------------------

                if (
                    self.type_prestation
                    != ancien["type_prestation"]
                ):

                    errors["type_prestation"] = (
                        "Le type de prestation ne peut pas "
                        "être modifié après enregistrement."
                    )

                # --------------------------------------------
                # PROTECTION DU PRIX APRÈS PAIEMENT
                # --------------------------------------------

                if (
                    paiement is not None
                    and self.prix_convenu
                    != ancien["prix_convenu"]
                ):

                    errors["prix_convenu"] = (
                        "Impossible de modifier le prix "
                        "après paiement."
                    )

                # --------------------------------------------
                # PROTECTION DE LA PHOTO APRÈS PAIEMENT
                # --------------------------------------------

                if (
                    paiement is not None

                    or ancien["statut"]
                    == self.Statut.PRET_PAYE
                ):

                    photo_modifiee = (
                        (self.photo.name or "")
                        != (ancien["photo"] or "")

                        or (
                            self.photo
                            and not self.photo._committed
                        )
                    )

                    if photo_modifiee:

                        errors["photo"] = (
                            "Impossible de modifier "
                            "la photo après paiement."
                        )

                # --------------------------------------------
                # INTERDICTION DE RÉOUVRIR UN DOSSIER PAYÉ
                # --------------------------------------------

                if (
                    ancien["statut"]
                    == self.Statut.PRET_PAYE

                    and self.statut
                    != self.Statut.PRET_PAYE
                ):

                    errors["statut"] = (
                        "Une prestation payée "
                        "ne peut pas être réouverte."
                    )

                # --------------------------------------------
                # PROTECTION DE LA RESTITUTION
                # --------------------------------------------

                if (
                    self.date_restitution
                    != ancien["date_restitution"]
                ):

                    errors["date_restitution"] = (
                        "Cette information historique "
                        "ne peut pas être modifiée."
                    )

                if (
                    self.restitue_par_id
                    != ancien["restitue_par_id"]
                ):

                    errors["restitue_par"] = (
                        "Cette information historique "
                        "ne peut pas être modifiée."
                    )

        # ====================================================
        # 7. COHÉRENCE DU STATUT EN COURS
        # ====================================================

        if self.statut == self.Statut.EN_COURS:

            if paiement is not None:

                errors["statut"] = (
                    "Une prestation payée "
                    "ne peut pas rester en cours."
                )

        # ====================================================
        # 8. COHÉRENCE DU STATUT PRÊT ET PAYÉ
        # ====================================================

        elif self.statut == self.Statut.PRET_PAYE:

            if paiement is None:

                errors["statut"] = (
                    "Le paiement intégral est obligatoire "
                    "pour le statut prêt et payé."
                )

            elif (
                paiement.montant_paye
                != self.prix_convenu
            ):

                errors["statut"] = (
                    "Le paiement doit couvrir exactement "
                    "le montant convenu."
                )

            else:

                try:

                    self.verifier_total_bijoux()

                except ValidationError as exc:

                    errors["prix_convenu"] = exc.messages

        else:

            errors["statut"] = (
                "Statut de prestation invalide."
            )

        # ====================================================
        # 9. PROTECTION À LA CRÉATION
        # ====================================================

        if self._state.adding:

            if (
                self.date_restitution is not None

                or self.restitue_par_id is not None
            ):

                errors["date_restitution"] = (
                    "Les informations de restitution "
                    "ne sont pas autorisées à la création."
                )

        # ====================================================
        # 10. RETOURNER LES ERREURS
        # ====================================================

        if errors:

            raise ValidationError(errors)

    # ========================================================
    # ENREGISTREMENT
    # ========================================================

    def save(self, *args, **kwargs):

        if self._state.adding:

            # Numéro obligatoire.

            if not self.numero_reparation:

                raise ValidationError({
                    "numero_reparation": (
                        "Utilisez le service "
                        "creer_reparation."
                    )
                })

            # Statut initial obligatoire.

            if self.statut != self.Statut.EN_COURS:

                raise ValidationError({
                    "statut": (
                        "Une nouvelle prestation "
                        "doit être en cours."
                    )
                })

        self.full_clean()

        return super().save(*args, **kwargs)


# ============================================================
# BIJOUX D'UN NETTOYAGE OU D'UNE RÉPARATION
# ============================================================
# ============================================================
# BIJOUX D'UN NETTOYAGE OU D'UNE RÉPARATION
# ============================================================

class ReparationBijou(models.Model):
    """
    Ligne d'un dossier de nettoyage ou de réparation.

    Nettoyage :
        Une seule ligne descriptive avec un prix global.

    Réparation :
        Une ou plusieurs lignes descriptives.

    La photo globale est enregistrée dans Reparation.
    """

    reparation = models.ForeignKey(
        "reparation.Reparation",
        on_delete=models.PROTECT,
        related_name="bijoux",
    )

    numero_ligne = models.PositiveIntegerField()

    description_bijou = models.TextField()

    prix_reparation = models.DecimalField(
        max_digits=14,
        decimal_places=2,
    )

    # ========================================================
    # CONTRAINTES
    # ========================================================

    class Meta:

        ordering = ["numero_ligne"]

        constraints = [
            models.UniqueConstraint(
                fields=["reparation", "numero_ligne"],
                name="uniq_reparation_bijou_ligne",
            ),

            models.CheckConstraint(
                condition=Q(numero_ligne__gt=0),
                name="reparation_bijou_ligne_positive",
            ),

            models.CheckConstraint(
                condition=Q(prix_reparation__gt=0),
                name="reparation_bijou_prix_positif",
            ),
        ]

    def __str__(self):

        return (
            f"{self.reparation.numero_reparation} "
            f"- Ligne {self.numero_ligne}"
        )

    # ========================================================
    # VALIDATIONS
    # ========================================================

    def clean(self):

        super().clean()

        errors = {}

        # Numéro de ligne.

        if (
            self.numero_ligne is None
            or self.numero_ligne <= 0
        ):
            errors["numero_ligne"] = (
                "Le numéro de ligne doit être positif."
            )

        # Description.

        if not (self.description_bijou or "").strip():

            errors["description_bijou"] = (
                "La description est obligatoire."
            )

        # Prix.

        if (
            self.prix_reparation is None
            or self.prix_reparation <= ZERO
        ):
            errors["prix_reparation"] = (
                "Le prix doit être positif."
            )

        # Protection des références historiques.

        if self.pk:

            ancien = (
                type(self).objects
                .filter(pk=self.pk)
                .values(
                    "reparation_id",
                    "numero_ligne",
                )
                .first()
            )

            if ancien:

                if (
                    self.reparation_id
                    != ancien["reparation_id"]
                ):
                    errors["reparation"] = (
                        "Impossible de déplacer une ligne "
                        "vers un autre dossier."
                    )

                if (
                    self.numero_ligne
                    != ancien["numero_ligne"]
                ):
                    errors["numero_ligne"] = (
                        "Le numéro de ligne est immuable."
                    )

        # Validation du dossier.

        if self.reparation_id:

            reparation = self.reparation

            if (
                reparation.type_prestation
                == Reparation.TypePrestation.NETTOYAGE
            ):

                if self.numero_ligne != 1:

                    errors["numero_ligne"] = (
                        "Un nettoyage doit utiliser "
                        "uniquement la ligne numéro 1."
                    )

                lignes = type(self).objects.filter(
                    reparation_id=self.reparation_id,
                )

                if self.pk:

                    lignes = lignes.exclude(pk=self.pk)

                if lignes.exists():

                    errors["reparation"] = (
                        "Un nettoyage ne peut contenir "
                        "qu'une seule ligne descriptive."
                    )

            elif (
                reparation.type_prestation
                != Reparation.TypePrestation.REPARATION
            ):

                errors["reparation"] = (
                    "Type de prestation invalide."
                )

            # Protection après paiement.

            if (
                reparation.statut
                == Reparation.Statut.PRET_PAYE

                or PaiementReparation.objects.filter(
                    reparation_id=self.reparation_id,
                ).exists()
            ):

                errors["reparation"] = (
                    "Impossible d'ajouter ou de modifier "
                    "une ligne après paiement."
                )

        if errors:

            raise ValidationError(errors)

    # ========================================================
    # ENREGISTREMENT
    # ========================================================

    def save(self, *args, **kwargs):

        self.full_clean()

        return super().save(*args, **kwargs)

    # ========================================================
    # SUPPRESSION
    # ========================================================

    def delete(self, *args, **kwargs):

        if (
            self.reparation.statut
            == Reparation.Statut.PRET_PAYE

            or PaiementReparation.objects.filter(
                reparation_id=self.reparation_id,
            ).exists()
        ):

            raise ValidationError(
                "Impossible de supprimer une ligne "
                "après paiement."
            )

        return super().delete(*args, **kwargs)


# ============================================================
# PAIEMENT D'UNE RÉPARATION
# ============================================================

class PaiementReparation(models.Model):
    """
    Un dossier = au maximum un paiement intégral.

    Un paiement = un seul mode.

    Aucun paiement partiel.
    """

    reparation = models.OneToOneField(
        "reparation.Reparation",
        on_delete=models.PROTECT,
        related_name="paiement",
    )

    mode_paiement = models.ForeignKey(
        "sale.ModePaiement",
        on_delete=models.PROTECT,
        related_name="paiements_reparation",
    )

    montant_paye = models.DecimalField(
        max_digits=14,
        decimal_places=2,
    )

    compte_depot = models.ForeignKey(
        "compte_depot.CompteDepot",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )

    transaction_depot = models.ForeignKey(
        "compte_depot.CompteDepotTransaction",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )

    reference = models.CharField(
        max_length=150,
        blank=True,
    )

    idempotency_key = models.UUIDField(
        unique=True,
    )

    request_fingerprint = models.CharField(
        max_length=64,
    )

    response_snapshot = models.JSONField(
        null=True,
        blank=True,
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="paiements_reparation",
    )

    date_paiement = models.DateTimeField(
        default=timezone.now,
    )

    class Meta:
        ordering = ["-date_paiement"]

        constraints = [
            models.CheckConstraint(
                condition=Q(montant_paye__gt=0),
                name="paiement_reparation_montant_positif",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        compte_depot__isnull=True,
                        transaction_depot__isnull=True,
                    )
                    | Q(
                        compte_depot__isnull=False,
                        transaction_depot__isnull=False,
                    )
                ),
                name="paiement_rep_depot_transaction_coherents",
            ),
        ]

    def __str__(self):
        return (
            "Paiement réparation "
            f"{self.reparation.numero_reparation}"
        )

    def clean(self):
        super().clean()

        errors = {}

        if self.reparation_id:
            reparation = self.reparation

            if (
                self.montant_paye is not None
                and self.montant_paye
                != reparation.prix_convenu
            ):
                errors["montant_paye"] = (
                    "Le paiement doit couvrir exactement "
                    "le prix convenu."
                )

            if self._state.adding:

                if (
                    reparation.statut
                    != Reparation.Statut.EN_COURS
                ):

                    errors["reparation"] = (
                        "Seule une prestation en cours "
                        "peut être payée."
                    )

                try:

                    reparation.verifier_total_bijoux()

                except ValidationError as exc:

                    errors["reparation"] = exc.messages

        if self.mode_paiement_id:
            mode = self.mode_paiement

            if self._state.adding and not mode.active:
                errors["mode_paiement"] = (
                    "Ce mode de paiement est inactif."
                )

            if mode.code == "depot":
                if (
                    not self.compte_depot_id
                    or not self.transaction_depot_id
                ):
                    errors["compte_depot"] = (
                        "Le mode dépôt exige un compte "
                        "et une transaction de retrait."
                    )

            elif (
                self.compte_depot_id
                or self.transaction_depot_id
            ):
                errors["mode_paiement"] = (
                    "Un compte dépôt n'est autorisé "
                    "qu'avec le mode dépôt."
                )

            if (
                self._state.adding
                and mode.necessite_reference
                and not self.reference.strip()
            ):
                errors["reference"] = (
                    "Une référence est obligatoire."
                )

        if (
            self.compte_depot_id
            and self.transaction_depot_id
        ):
            transaction = self.transaction_depot

            if (
                transaction.compte_id
                != self.compte_depot_id
            ):
                errors["transaction_depot"] = (
                    "La transaction ne correspond pas "
                    "au compte dépôt."
                )

            elif (
                transaction.type_transaction
                != transaction.TYPE_RETRAIT
            ):
                errors["transaction_depot"] = (
                    "La transaction doit être un retrait."
                )

            elif (
                transaction.statut
                != transaction.STAT_TERMINE
            ):
                errors["transaction_depot"] = (
                    "Le retrait doit être terminé."
                )

            elif (
                transaction.montant
                != self.montant_paye
            ):
                errors["transaction_depot"] = (
                    "Le retrait doit correspondre "
                    "au montant payé."
                )

            if (
                self.reparation_id
                and self.compte_depot.client_id
                != self.reparation.client_id
            ):
                errors["compte_depot"] = (
                    "Ce compte dépôt n'appartient pas "
                    "au client."
                )

        if (
            bool(self.compte_depot_id)
            != bool(self.transaction_depot_id)
        ):
            errors["compte_depot"] = (
                "Le compte dépôt et sa transaction "
                "doivent être renseignés ensemble."
            )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            ancien = type(self).objects.filter(
                pk=self.pk
            ).values(
                "reparation_id",
                "mode_paiement_id",
                "montant_paye",
                "compte_depot_id",
                "transaction_depot_id",
                "reference",
                "idempotency_key",
                "request_fingerprint",
                "created_by_id",
                "date_paiement",
            ).first()

            if ancien:
                for champ, valeur in ancien.items():
                    if getattr(self, champ) != valeur:
                        raise ValidationError(
                            "Les informations d'un paiement "
                            "validé sont immuables."
                        )

        self.full_clean()

        return super().save(*args, **kwargs)

