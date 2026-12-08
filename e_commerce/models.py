# e_commerce/models.py

import uuid
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, URLValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.text import slugify

TWOPLACES = Decimal("0.01")
ZERO = Decimal("0.00")


# ============================================================
# 1 TOP BAR — PAGE D'ACCUEIL E-COMMERCE
# ============================================================

class EcommerceTopBar(models.Model):
    """
    Barre supérieure de la page d'accueil publique.

    Les coordonnées et les réseaux sociaux sont
    récupérés depuis le modèle Bijouterie.
    """

    # ========================================================
    # BIJOUTERIE
    # ========================================================

    bijouterie = models.OneToOneField(
        "store.Bijouterie",
        on_delete=models.PROTECT,
        related_name="ecommerce_top_bar",
    )

    # ========================================================
    # MESSAGE CENTRAL
    # ========================================================

    message = models.CharField(
        max_length=255,
        default="Bienvenue chez Rio-Gold",
        blank=True,
    )

    # ========================================================
    # LIENS UTILES
    # ========================================================

    afficher_boutiques = models.BooleanField(
        default=True,
    )

    afficher_aide_contact = models.BooleanField(
        default=True,
    )

    # ========================================================
    # ACTIVATION
    # ========================================================

    active = models.BooleanField(
        default=True,
        db_index=True,
    )

    # ========================================================
    # DATES
    # ========================================================

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    # ========================================================
    # META
    # ========================================================

    class Meta:
        verbose_name = "Top Bar e-commerce"
        verbose_name_plural = "Top Bars e-commerce"

        ordering = ["-updated_at", "-pk"]

    def __str__(self):
        return f"Top Bar - {self.bijouterie.nom}"
    

# ============================================================
# 2. HEADER E-COMMERCE
# ============================================================
# ============================================================
# 2. HEADER E-COMMERCE
# ============================================================

class EcommerceHeader(models.Model):
    """
    Configuration unique de l'en-tête principal
    du site e-commerce Rio-Gold.
    """

    # ========================================================
    # CONFIGURATION UNIQUE
    # ========================================================

    singleton_key = models.PositiveSmallIntegerField(
        default=1,
        unique=True,
        editable=False,
    )

    # ========================================================
    # BIJOUTERIE DE RÉFÉRENCE
    # ========================================================

    bijouterie = models.ForeignKey(
        "store.Bijouterie",
        on_delete=models.PROTECT,
        related_name="ecommerce_headers",
    )

    # ========================================================
    # IDENTITÉ VISUELLE
    # ========================================================

    slogan = models.CharField(
        max_length=255,
        default="L'élégance à l'état pur",
        blank=True,
    )

    # ========================================================
    # MENU DE NAVIGATION
    # ========================================================

    afficher_accueil = models.BooleanField(
        default=True,
    )

    afficher_collections = models.BooleanField(
        default=True,
    )

    afficher_nouveautes = models.BooleanField(
        default=True,
    )

    afficher_promotions = models.BooleanField(
        default=True,
    )

    afficher_services = models.BooleanField(
        default=True,
    )

    afficher_a_propos = models.BooleanField(
        default=True,
    )

    afficher_contact = models.BooleanField(
        default=True,
    )

    # ========================================================
    # CATÉGORIES DU MENU
    # ========================================================

    categories = models.ManyToManyField(
        "store.Categorie",
        related_name="ecommerce_headers",
        blank=True,
    )

    # ========================================================
    # OUTILS DE NAVIGATION
    # ========================================================

    afficher_recherche = models.BooleanField(
        default=True,
    )

    afficher_compte = models.BooleanField(
        default=True,
    )

    afficher_favoris = models.BooleanField(
        default=True,
    )

    afficher_panier = models.BooleanField(
        default=True,
    )

    # ========================================================
    # ACTIVATION
    # ========================================================

    active = models.BooleanField(
        default=True,
        db_index=True,
    )

    # ========================================================
    # DATES
    # ========================================================

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    # ========================================================
    # META
    # ========================================================

    class Meta:

        verbose_name = "Header e-commerce"

        verbose_name_plural = "Headers e-commerce"

        constraints = [
            models.CheckConstraint(
                condition=models.Q(singleton_key=1),
                name="ecommerce_header_singleton",
            ),
        ]

    def __str__(self):
        return "Header - Rio-Gold"
    

# ============================================================
# 3 BANNIÈRE PRINCIPALE E-COMMERCE
# ============================================================

class EcommerceBanner(models.Model):
    """
    Bannière principale affichée dans le carrousel
    de la page d'accueil e-commerce.
    """

    POSITION_TEXTE = (
        ("gauche", "Gauche"),
        ("centre", "Centre"),
        ("droite", "Droite"),
    )

    # ========================================================
    # CONTENU
    # ========================================================

    titre = models.CharField(
        max_length=200,
        blank=True,
        null=True,
    )

    sous_titre = models.CharField(
        max_length=255,
        blank=True,
        null=True,
    )

    description = models.TextField(
        blank=True,
        null=True,
    )

    # ========================================================
    # IMAGES
    # ========================================================

    image = models.ImageField(
        upload_to="ecommerce/banners/",
    )

    image_mobile = models.ImageField(
        upload_to="ecommerce/banners/mobile/",
        blank=True,
        null=True,
    )

    texte_alternatif = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )

    # ========================================================
    # BOUTON / ACTION
    # ========================================================

    texte_bouton = models.CharField(
        max_length=100,
        blank=True,
        null=True,
    )

    lien_action = models.CharField(
        max_length=500,
        blank=True,
        null=True,
    )

    # ========================================================
    # POSITION DU TEXTE
    # ========================================================

    texte_position = models.CharField(
        max_length=10,
        choices=POSITION_TEXTE,
        default="gauche",
    )

    # ========================================================
    # PROGRAMMATION
    # ========================================================

    date_debut = models.DateTimeField(
        blank=True,
        null=True,
    )

    date_fin = models.DateTimeField(
        blank=True,
        null=True,
    )

    # ========================================================
    # AFFICHAGE
    # ========================================================

    ordre_affichage = models.PositiveIntegerField(
        default=0,
        db_index=True,
    )

    active = models.BooleanField(
        default=True,
        db_index=True,
    )

    # ========================================================
    # DATES
    # ========================================================

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    # ========================================================
    # VALIDATION
    # ========================================================

    def clean(self):
        super().clean()

        errors = {}

        if (
            self.date_debut
            and self.date_fin
            and self.date_fin <= self.date_debut
        ):
            errors["date_fin"] = (
                "La date de fin doit être postérieure "
                "à la date de début."
            )

        if self.texte_bouton and not self.lien_action:
            errors["lien_action"] = (
                "Le lien est obligatoire lorsque "
                "le texte du bouton est renseigné."
            )

        if self.lien_action and not self.texte_bouton:
            errors["texte_bouton"] = (
                "Le texte du bouton est obligatoire "
                "lorsque le lien est renseigné."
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
    # META
    # ========================================================

    class Meta:
        ordering = [
            "ordre_affichage",
            "-created_at",
            "-pk",
        ]

        indexes = [
            models.Index(
                fields=[
                    "active",
                    "ordre_affichage",
                ],
            ),
        ]

        verbose_name = "Bannière e-commerce"
        verbose_name_plural = "Bannières e-commerce"

    def __str__(self):
        return (
            self.titre
            or f"Bannière e-commerce #{self.pk}"
        )
    
    
    # ========================================================
    # VALIDITÉ DE LA PUBLICATION
    # ========================================================

    @property
    def est_en_cours(self):

        now = timezone.now()

        return (
            self.active
            and (
                self.date_debut is None
                or self.date_debut <= now
            )
            and (
                self.date_fin is None
                or now < self.date_fin
            )
        )


# ============================================================
# 4 COLLECTIONS E-COMMERCE
# ============================================================

class EcommerceCollection(models.Model):
    """
    Collection commerciale affichée sur
    le site e-commerce Rio-Gold.

    Une collection peut regrouper plusieurs
    catégories ou une sélection de produits.
    """

    # ========================================================
    # IDENTIFICATION
    # ========================================================

    nom = models.CharField(
        max_length=150,
        unique=True,
    )

    slug = models.SlugField(
        max_length=180,
        unique=True,
        blank=True,
    )

    # ========================================================
    # CONTENU
    # ========================================================

    description = models.TextField(
        blank=True,
        default="",
    )

    image = models.ImageField(
        upload_to="ecommerce/collections/",
        blank=True,
        null=True,
    )

    texte_alternatif = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )

    # ========================================================
    # CATÉGORIES
    # ========================================================

    categories = models.ManyToManyField(
        "store.Categorie",
        related_name="ecommerce_collections",
        blank=True,
    )

    # ========================================================
    # PRODUITS
    # ========================================================

    produits = models.ManyToManyField(
        "store.Produit",
        related_name="ecommerce_collections",
        blank=True,
    )

    # ========================================================
    # BOUTON
    # ========================================================

    texte_bouton = models.CharField(
        max_length=100,
        default="Découvrir",
        blank=True,
    )

    # ========================================================
    # AFFICHAGE
    # ========================================================

    afficher_accueil = models.BooleanField(
        default=False,
        db_index=True,
    )

    afficher_footer = models.BooleanField(
        default=False,
        db_index=True,
    )

    ordre_affichage = models.PositiveIntegerField(
        default=0,
    )

    active = models.BooleanField(
        default=True,
        db_index=True,
    )

    # ========================================================
    # DATES
    # ========================================================

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    # ========================================================
    # URL PUBLIQUE
    # ========================================================

    @property
    def collection_url(self):
        return f"/collections/{self.slug}/"

    # ========================================================
    # VALIDATION
    # ========================================================

    def clean(self):
        super().clean()

        if not self.slug:
            self.slug = slugify(self.nom or "")

        if not self.slug:
            raise ValidationError({
                "slug": (
                    "Impossible de générer "
                    "un slug valide."
                )
            })

    # ========================================================
    # ENREGISTREMENT
    # ========================================================

    def save(self, *args, **kwargs):

        if not self.slug:
            self.slug = slugify(self.nom or "")

        self.full_clean()

        return super().save(*args, **kwargs)

    # ========================================================
    # META
    # ========================================================

    class Meta:

        verbose_name = "Collection e-commerce"
        verbose_name_plural = "Collections e-commerce"

        ordering = [
            "ordre_affichage",
            "-created_at",
            "-pk",
        ]

        indexes = [
            models.Index(
                fields=[
                    "active",
                    "afficher_accueil",
                    "ordre_affichage",
                ],
                name="idx_ecommerce_collection",
            ),

            models.Index(
                fields=[
                    "active",
                    "afficher_footer",
                    "ordre_affichage",
                ],
                name="idx_ecom_collection_footer",
            ),
        ]

    def __str__(self):
        return self.nom
    

# ============================================================
# 5 PROMOTIONS E-COMMERCE
# ============================================================

class EcommercePromotion(models.Model):
    """
    Affiche publicitaire promotionnelle
    du site e-commerce Rio-Gold.

    Ce modèle ne modifie pas les prix de vente.
    """

    # ========================================================
    # CONTENU
    # ========================================================

    titre = models.CharField(
        max_length=200,
        blank=True,
        default="",
    )

    image = models.ImageField(
        upload_to="ecommerce/promotions/",
    )

    texte_alternatif = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )

    # ========================================================
    # PÉRIODE D'AFFICHAGE
    # ========================================================

    date_debut = models.DateTimeField(
        null=True,
        blank=True,
    )

    date_fin = models.DateTimeField(
        null=True,
        blank=True,
    )

    # ========================================================
    # AFFICHAGE
    # ========================================================

    afficher_accueil = models.BooleanField(
        default=True,
        db_index=True,
    )

    ordre_affichage = models.PositiveIntegerField(
        default=0,
    )

    active = models.BooleanField(
        default=True,
        db_index=True,
    )

    # ========================================================
    # DATES
    # ========================================================

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    # ========================================================
    # VALIDITÉ
    # ========================================================

    @property
    def est_en_cours(self):

        now = timezone.now()

        return (
            self.active
            and (
                self.date_debut is None
                or self.date_debut <= now
            )
            and (
                self.date_fin is None
                or now < self.date_fin
            )
        )

    # ========================================================
    # VALIDATION
    # ========================================================

    def clean(self):
        super().clean()

        if (
            self.date_debut
            and self.date_fin
            and self.date_fin <= self.date_debut
        ):
            raise ValidationError({
                "date_fin": (
                    "La date de fin doit être "
                    "postérieure à la date de début."
                )
            })

    # ========================================================
    # ENREGISTREMENT
    # ========================================================

    def save(self, *args, **kwargs):

        self.full_clean()

        return super().save(*args, **kwargs)

    # ========================================================
    # META
    # ========================================================

    class Meta:

        verbose_name = "Promotion e-commerce"
        verbose_name_plural = "Promotions e-commerce"

        ordering = [
            "ordre_affichage",
            "-created_at",
            "-pk",
        ]

        indexes = [
            models.Index(
                fields=[
                    "active",
                    "afficher_accueil",
                    "ordre_affichage",
                ],
                name="idx_ecom_promo_accueil",
            ),
        ]

    def __str__(self):
        return (
            self.titre
            or f"Promotion #{self.pk}"
        )

# ============================================================
# 6 PUBLICATION DES PRODUITS E-COMMERCE
# ============================================================

class EcommerceProduit(models.Model):
    """
    Configuration de la publication d'un produit
    sur le site e-commerce Rio-Gold.

    Les informations techniques, les prix et
    les stocks proviennent des modèles existants.
    """

    # ========================================================
    # IDENTIFICATION
    # ========================================================

    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    produit = models.OneToOneField(
        "store.Produit",
        on_delete=models.PROTECT,
        related_name="ecommerce_publication",
    )

    # ========================================================
    # CONTENU COMMERCIAL
    # ========================================================

    nom_commercial = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )

    description_courte = models.CharField(
        max_length=500,
        blank=True,
        default="",
    )

    description = models.TextField(
        blank=True,
        default="",
    )

    # ========================================================
    # BIJOUTERIES AUTORISÉES
    # ========================================================

    bijouteries = models.ManyToManyField(
        "store.Bijouterie",
        related_name="ecommerce_produits",
        blank=True,
    )

    # ========================================================
    # AFFICHAGE SUR LE SITE
    # ========================================================

    nouveaute = models.BooleanField(
        default=False,
        db_index=True,
    )

    vedette = models.BooleanField(
        default=False,
        db_index=True,
    )

    afficher_accueil = models.BooleanField(
        default=False,
        db_index=True,
    )

    ordre_affichage = models.PositiveIntegerField(
        default=0,
    )

    active = models.BooleanField(
        default=False,
        db_index=True,
    )
    
    # ========================================================
    # CATALOGUE HISTORIQUE
    # ========================================================

    afficher_historique = models.BooleanField(
        default=True,
        db_index=True,
        help_text=(
            "Autoriser l'affichage du produit dans "
            "le catalogue historique après épuisement du stock."
        ),
    )

    date_epuisement = models.DateTimeField(
        null=True,
        blank=True,
        editable=False,
        help_text="Date du dernier épuisement du stock disponible.",
    )

    date_premiere_disponibilite = models.DateTimeField(
        null=True,
        blank=True,
        editable=False,
        help_text="Première disponibilité du produit publié.",
    )

    # ========================================================
    # RÉFÉRENCEMENT SEO
    # ========================================================

    meta_title = models.CharField(
        max_length=200,
        blank=True,
        default="",
    )

    meta_description = models.CharField(
        max_length=320,
        blank=True,
        default="",
    )

    # ========================================================
    # PUBLICATION
    # ========================================================

    date_publication = models.DateTimeField(
        null=True,
        blank=True,
    )

    # ========================================================
    # DATES
    # ========================================================

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    # ========================================================
    # INFORMATIONS PUBLIQUES
    # ========================================================

    @property
    def nom_affichage(self):
        return (
            self.nom_commercial
            or self.produit.nom
        )

    @property
    def description_affichage(self):
        return (
            self.description
            or self.produit.description
            or ""
        )

    @property
    def slug(self):
        return self.produit.slug

    @property
    def image(self):
        return self.produit.image

    @property
    def produit_url(self):
        return f"/produits/{self.produit.slug}/"

    @property
    def est_publie(self):
        return self.active

    # ========================================================
    # VALIDATION
    # ========================================================

    def clean(self):
        super().clean()

        if self.produit_id and not self.produit.slug:
            raise ValidationError({
                "produit": (
                    "Le produit doit posséder un slug."
                )
            })

    # ========================================================
    # ENREGISTREMENT
    # ========================================================

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    # ========================================================
    # META
    # ========================================================

    class Meta:

        verbose_name = "Produit e-commerce"
        verbose_name_plural = "Produits e-commerce"

        ordering = [
            "ordre_affichage",
            "-date_publication",
            "-pk",
        ]

        indexes = [
            models.Index(
                fields=[
                    "active",
                    "nouveaute",
                    "afficher_accueil",
                    "ordre_affichage",
                ],
                name="idx_ecom_prod_nouveaute",
            ),

            models.Index(
                fields=[
                    "active",
                    "date_publication",
                ],
                name="idx_ecom_prod_publication",
            ),

            models.Index(
                fields=[
                    "active",
                    "vedette",
                ],
                name="idx_ecom_prod_vedette",
            ),
        ]

    def __str__(self):
        return self.nom_affichage


# ============================================================
# 7 AVANTAGES E-COMMERCE
# ============================================================

class EcommerceAvantage(models.Model):
    """
    Élément de réassurance commerciale affiché
    sur le site e-commerce Rio-Gold.
    """

    # ========================================================
    # CONTENU
    # ========================================================

    titre = models.CharField(
        max_length=150,
    )

    description = models.TextField(
        blank=True,
        default="",
    )

    # ========================================================
    # ICÔNE
    # ========================================================

    icone = models.CharField(
        max_length=100,
    )

    # ========================================================
    # AFFICHAGE
    # ========================================================

    afficher_accueil = models.BooleanField(
        default=True,
        db_index=True,
    )

    ordre_affichage = models.PositiveIntegerField(
        default=0,
    )

    active = models.BooleanField(
        default=True,
        db_index=True,
    )

    # ========================================================
    # DATES
    # ========================================================

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    # ========================================================
    # META
    # ========================================================

    class Meta:

        verbose_name = "Avantage e-commerce"
        verbose_name_plural = "Avantages e-commerce"

        ordering = [
            "ordre_affichage",
            "-created_at",
            "-pk",
        ]

        indexes = [
            models.Index(
                fields=[
                    "active",
                    "afficher_accueil",
                    "ordre_affichage",
                ],
                name="idx_ecom_avantage_accueil",
            ),
        ]

    def __str__(self):
        return self.titre


# ============================================================
# CATÉGORIES E-COMMERCE
# ============================================================

class EcommerceCategorie(models.Model):
    """
    Présentation commerciale d'une catégorie
    existante sur le site e-commerce Rio-Gold.

    Ce modèle ne modifie pas la catégorie utilisée
    dans la gestion interne de la bijouterie.
    """

    # ========================================================
    # CATÉGORIE DE RÉFÉRENCE
    # ========================================================

    categorie = models.OneToOneField(
        "store.Categorie",
        on_delete=models.PROTECT,
        related_name="ecommerce_publication",
    )

    # ========================================================
    # CONTENU COMMERCIAL
    # ========================================================

    titre = models.CharField(
        max_length=150,
        blank=True,
        default="",
    )

    description = models.TextField(
        blank=True,
        default="",
    )

    # ========================================================
    # IMAGE COMMERCIALE
    # ========================================================

    image = models.ImageField(
        upload_to="ecommerce/categories/",
        blank=True,
        null=True,
    )

    texte_alternatif = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )

    # ========================================================
    # AFFICHAGE
    # ========================================================

    afficher_accueil = models.BooleanField(
        default=True,
        db_index=True,
    )

    ordre_affichage = models.PositiveIntegerField(
        default=0,
    )

    active = models.BooleanField(
        default=False,
        db_index=True,
    )

    # ========================================================
    # DATES
    # ========================================================

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    # ========================================================
    # PROPRIÉTÉS
    # ========================================================

    @property
    def nom_affichage(self):

        return (
            self.titre.strip()
            or self.categorie.nom
        )

    @property
    def image_affichage(self):

        return (
            self.image
            or self.categorie.image
        )

    @property
    def categorie_url(self):

        return (
            f"/produits/"
            f"?categorie_id={self.categorie_id}"
        )

    # ========================================================
    # META
    # ========================================================

    class Meta:

        verbose_name = "Catégorie e-commerce"

        verbose_name_plural = "Catégories e-commerce"

        ordering = [
            "ordre_affichage",
            "-created_at",
            "-pk",
        ]

        indexes = [
            models.Index(
                fields=[
                    "active",
                    "afficher_accueil",
                    "ordre_affichage",
                ],
                name="idx_ecom_cat_accueil",
            ),
        ]

    def __str__(self):

        return self.nom_affichage


# ============================================================
# 8 SERVICES E-COMMERCE
# ============================================================

class EcommerceService(models.Model):
    """
    Présentation commerciale des services
    proposés par les bijouteries Rio-Gold.

    Ce modèle ne gère pas les opérations
    de réparation, de vente ou de paiement.
    """

    # ========================================================
    # IDENTIFICATION
    # ========================================================

    nom = models.CharField(
        max_length=150,
        unique=True,
    )

    slug = models.SlugField(
        max_length=180,
        unique=True,
        blank=True,
    )

    # ========================================================
    # CONTENU COMMERCIAL
    # ========================================================

    description_courte = models.CharField(
        max_length=500,
        blank=True,
        default="",
    )

    description = models.TextField(
        blank=True,
        default="",
    )

    # ========================================================
    # IMAGE ET ICÔNE
    # ========================================================

    image = models.ImageField(
        upload_to="ecommerce/services/",
        null=True,
        blank=True,
    )

    texte_alternatif = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )

    icone = models.CharField(
        max_length=100,
        blank=True,
        default="",
    )

    # ========================================================
    # BIJOUTERIES PROPOSANT LE SERVICE
    # ========================================================

    bijouteries = models.ManyToManyField(
        "store.Bijouterie",
        related_name="ecommerce_services",
        blank=True,
    )

    # ========================================================
    # BOUTON / ACTION
    # ========================================================

    texte_bouton = models.CharField(
        max_length=100,
        blank=True,
        default="En savoir plus",
    )

    # ========================================================
    # AFFICHAGE
    # ========================================================

    afficher_accueil = models.BooleanField(
        default=False,
        db_index=True,
    )

    ordre_affichage = models.PositiveIntegerField(
        default=0,
    )

    active = models.BooleanField(
        default=True,
        db_index=True,
    )

    # ========================================================
    # RÉFÉRENCEMENT SEO
    # ========================================================

    meta_title = models.CharField(
        max_length=200,
        blank=True,
        default="",
    )

    meta_description = models.CharField(
        max_length=320,
        blank=True,
        default="",
    )

    # ========================================================
    # DATES
    # ========================================================

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    # ========================================================
    # URL PUBLIQUE
    # ========================================================

    @property
    def service_url(self):
        return f"/services/{self.slug}/"

    # ========================================================
    # VALIDATION
    # ========================================================

    def clean(self):
        super().clean()

        if not self.slug:
            self.slug = slugify(self.nom or "")

        if not self.slug:
            raise ValidationError({
                "slug": "Impossible de générer un slug valide."
            })
    # ========================================================
    # ENREGISTREMENT
    # ========================================================

    def save(self, *args, **kwargs):

        if not self.slug:
            self.slug = slugify(self.nom or "")

        self.full_clean()

        return super().save(*args, **kwargs)

    # ========================================================
    # META
    # ========================================================

    class Meta:

        verbose_name = "Service e-commerce"
        verbose_name_plural = "Services e-commerce"

        ordering = [
            "ordre_affichage",
            "-created_at",
            "-pk",
        ]

        indexes = [
            models.Index(
                fields=[
                    "active",
                    "afficher_accueil",
                    "ordre_affichage",
                ],
                name="idx_ecom_service_accueil",
            ),
        ]

    def __str__(self):
        return self.nom
    
# ============================================================
# FOOTER E-COMMERCE
# ============================================================

class EcommerceFooter(models.Model):
    """
    Configuration générale du pied de page
    du site e-commerce Rio-Gold.

    Les coordonnées, les logos et les réseaux
    sociaux proviennent de la bijouterie.
    """

    # ========================================================
    # BIJOUTERIE DE RÉFÉRENCE
    # ========================================================

    bijouterie = models.ForeignKey(
        "store.Bijouterie",
        on_delete=models.PROTECT,
        related_name="ecommerce_footers",
    )

    # ========================================================
    # PRÉSENTATION
    # ========================================================

    slogan = models.CharField(
        max_length=255,
        blank=True,
        default="L'élégance à l'état pur",
    )

    description = models.TextField(
        blank=True,
        default="",
    )

    copyright = models.CharField(
        max_length=255,
        default="Rio-Gold. Tous droits réservés.",
        blank=True,
    )

    # ========================================================
    # TITRES DES SECTIONS
    # ========================================================

    titre_navigation = models.CharField(
        max_length=100,
        default="Navigation",
    )

    titre_collections = models.CharField(
        max_length=100,
        default="Nos collections",
    )

    titre_service_client = models.CharField(
        max_length=100,
        default="Service client",
    )

    titre_contact = models.CharField(
        max_length=100,
        default="Contact",
    )

    titre_reseaux_sociaux = models.CharField(
        max_length=100,
        default="Suivez-nous",
    )

    titre_modes_paiement = models.CharField(
        max_length=100,
        default="Nos modes de paiement",
    )

    # ========================================================
    # AFFICHAGE DES SECTIONS
    # ========================================================

    afficher_logo = models.BooleanField(
        default=True,
    )

    afficher_navigation = models.BooleanField(
        default=True,
    )

    afficher_collections = models.BooleanField(
        default=True,
    )

    afficher_service_client = models.BooleanField(
        default=True,
    )

    afficher_contact = models.BooleanField(
        default=True,
    )

    afficher_reseaux_sociaux = models.BooleanField(
        default=True,
    )

    afficher_modes_paiement = models.BooleanField(
        default=True,
    )

    afficher_liens_legaux = models.BooleanField(
        default=True,
    )

    afficher_copyright = models.BooleanField(
        default=True,
    )

    # ========================================================
    # ACTIVATION
    # ========================================================

    active = models.BooleanField(
        default=True,
        db_index=True,
    )

    # ========================================================
    # CONFIGURATION UNIQUE
    # ========================================================

    singleton_key = models.PositiveSmallIntegerField(
        default=1,
        unique=True,
        editable=False,
    )

    # ========================================================
    # DATES
    # ========================================================

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    # ========================================================
    # COPYRIGHT
    # ========================================================

    @property
    def copyright_complet(self):

        annee = timezone.localdate().year

        return f"© {annee} {self.copyright}"

    # ========================================================
    # META
    # ========================================================

    class Meta:

        verbose_name = "Footer e-commerce"
        verbose_name_plural = "Footers e-commerce"

        constraints = [
            models.CheckConstraint(
                condition=models.Q(singleton_key=1),
                name="ck_ecom_footer_singleton",
            ),
        ]

    def __str__(self):
        return f"Footer - {self.bijouterie.nom}"
    
    


# ============================================================
# LIENS DU FOOTER E-COMMERCE
# ============================================================
# Cette classe permet à l'administrateur d'ajouter, de modifier, 
# de désactiver et de réorganiser les liens du Footer sans modifier le code


class EcommerceFooterLien(models.Model):
    """
    Lien de navigation affiché dans
    une section du footer e-commerce.
    """

    class Section(models.TextChoices):

        NAVIGATION = (
            "navigation",
            "Navigation",
        )

        SERVICE_CLIENT = (
            "service_client",
            "Service client",
        )

        LEGAL = (
            "legal",
            "Informations légales",
        )

    # ========================================================
    # FOOTER
    # ========================================================

    footer = models.ForeignKey(
        "EcommerceFooter",
        on_delete=models.CASCADE,
        related_name="liens",
    )

    # ========================================================
    # CONTENU
    # ========================================================

    titre = models.CharField(
        max_length=150,
    )

    lien = models.CharField(
        max_length=500,
    )

    section = models.CharField(
        max_length=30,
        choices=Section.choices,
        default=Section.NAVIGATION,
        db_index=True,
    )

    ouvrir_nouvel_onglet = models.BooleanField(
        default=False,
    )

    # ========================================================
    # AFFICHAGE
    # ========================================================

    ordre_affichage = models.PositiveIntegerField(
        default=0,
    )

    active = models.BooleanField(
        default=True,
        db_index=True,
    )

    # ========================================================
    # DATES
    # ========================================================

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    # ========================================================
    # VALIDATION
    # ========================================================

    def clean(self):
        super().clean()

        lien = (self.lien or "").strip()

        # Refuser les caractères de contrôle
        # et les antislashs
        if (
            "\\" in lien
            or any(ord(c) < 32 or ord(c) == 127 for c in lien)
        ):
            raise ValidationError({
                "lien": "Le lien contient des caractères interdits."
            })

        # Autoriser les chemins internes
        if (
            lien.startswith("/")
            and not lien.startswith("//")
        ):
            self.lien = lien
            return

        # Autoriser uniquement les URL externes HTTPS
        try:
            URLValidator(
                schemes=["https"]
            )(lien)

        except ValidationError:
            raise ValidationError({
                "lien": (
                    "Utilisez un chemin interne "
                    "ou une URL HTTPS valide."
                )
            })

        self.lien = lien

    def save(self, *args, **kwargs):

        self.full_clean()

        return super().save(*args, **kwargs)

    # ========================================================
    # META
    # ========================================================

    class Meta:

        verbose_name = "Lien du footer"
        verbose_name_plural = "Liens du footer"

        ordering = [
            "ordre_affichage",
            "pk",
        ]

        constraints = [
            models.UniqueConstraint(
                fields=[
                    "footer",
                    "section",
                    "titre",
                ],
                name="unique_ecom_footer_lien",
            ),
        ]

        indexes = [
            models.Index(
                fields=[
                    "footer",
                    "section",
                    "active",
                    "ordre_affichage",
                ],
                name="idx_ecom_footer_liens",
            ),
        ]

    def __str__(self):
        return self.titre


class CommandeEcommerce(models.Model):

    STATUS_PENDING = "pending"
    STATUS_PAID = "paid"
    STATUS_FAILED = "failed"
    STATUS_CANCELLED = "cancelled"

    STATUS_CHOICES = [
        (STATUS_PENDING, "En attente"),
        (STATUS_PAID, "Payée"),
        (STATUS_FAILED, "Échouée"),
        (STATUS_CANCELLED, "Annulée"),
    ]

    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        db_index=True,
    )

    # --------------------------------------------------------
    # Bijouterie dont le stock sera utilisé
    # --------------------------------------------------------

    bijouterie = models.ForeignKey(
        "store.Bijouterie",
        on_delete=models.PROTECT,
        related_name="commandes_ecommerce",
    )

    # --------------------------------------------------------
    # Client
    # --------------------------------------------------------

    # client = models.ForeignKey(
    #     "sale.Client",
    #     on_delete=models.PROTECT,
    #     related_name="commandes_ecommerce",
    #     null=True,
    #     blank=True,
    # )
    
    client = models.ForeignKey(
        "sale.Client",
        on_delete=models.PROTECT,
        related_name="commandes_ecommerce",
    )

    nom_client = models.CharField(
        max_length=150,
    )

    telephone_client = models.CharField(
        max_length=30,
    )

    email_client = models.EmailField()

    adresse_livraison = models.TextField()  

    # --------------------------------------------------------
    # Statut
    # --------------------------------------------------------

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
        db_index=True,
    )

    # --------------------------------------------------------
    # Montants
    # --------------------------------------------------------

    appliquer_tva = models.BooleanField(
        default=False,
    )

    taux_tva = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        default=None,
    )

    montant_tva = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    montant_total = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="Total HT des produits.",
    )

    frais_transaction = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    montant_a_payer = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="montant_total + montant_tva + frais_transaction",
    )

    

    # --------------------------------------------------------
    # Vente ERP
    # Créée UNIQUEMENT après paiement confirmé
    # --------------------------------------------------------

    vente = models.OneToOneField(
        "sale.Vente",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="commande_ecommerce",
    )

    # --------------------------------------------------------
    # Facture ERP
    # Créée UNIQUEMENT après paiement confirmé
    # --------------------------------------------------------

    facture = models.OneToOneField(
        "sale.Facture",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="commande_ecommerce",
    )

    # --------------------------------------------------------
    # Dates
    # --------------------------------------------------------

    created_at = models.DateTimeField(
        auto_now_add=True,
    )
    updated_at = models.DateTimeField(
        auto_now=True,
    )

    paid_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["-created_at"]

        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["bijouterie", "status"]),
            models.Index(fields=["created_at"]),
            models.Index(fields=["telephone_client"]),
        ]

    
    def recalculer_totaux(self):
        montant_ht = Decimal(
            str(self.montant_total or ZERO)
        )

        frais = Decimal(
            str(self.frais_transaction or ZERO)
        )

        montant_tva = ZERO

        if self.appliquer_tva:
            taux = Decimal(
                str(self.taux_tva or ZERO)
            )

            montant_tva = (
                montant_ht
                * taux
                / Decimal("100")
            ).quantize(
                TWOPLACES,
                rounding=ROUND_HALF_UP,
            )

        self.montant_tva = montant_tva

        self.montant_a_payer = (
            montant_ht
            + montant_tva
            + frais
        ).quantize(
            TWOPLACES,
            rounding=ROUND_HALF_UP,
        )

        return self.montant_a_payer


    def __str__(self):
        return f"Commande E-commerce {self.uuid} - {self.status}"

    @property
    def est_payee(self):
        return self.status == self.STATUS_PAID


# ============================================================
# LIGNES DE COMMANDE
# ============================================================
class CommandeEcommerceLigne(models.Model):

    commande = models.ForeignKey(
        CommandeEcommerce,
        on_delete=models.CASCADE,
        related_name="lignes",
    )

    produit_line = models.ForeignKey(
        "purchase.ProduitLine",
        on_delete=models.PROTECT,
        related_name="lignes_ecommerce",
    )

    produit = models.ForeignKey(
        "store.Produit",
        on_delete=models.PROTECT,
        related_name="lignes_ecommerce",
    )

    quantite = models.PositiveIntegerField(
        default=1,validators=[MinValueValidator(1),],)

    prix_gramme = models.DecimalField(
        max_digits=14,
        decimal_places=2,
    )

    montant_total = models.DecimalField(
        max_digits=14,
        decimal_places=2,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        ordering = ["id"]

        indexes = [
            models.Index(fields=["commande"]),
            models.Index(fields=["produit_line"]),
            models.Index(fields=["produit"]),
        ]

    def __str__(self):
        return (
            f"{self.commande.uuid} - "
            f"{self.produit} x {self.quantite}"
        )

# ============================================================
# PAIEMENT E-COMMERCE
# ============================================================

class PaiementEcommerce(models.Model):

    # --------------------------------------------------------
    # Moyens de paiement
    # --------------------------------------------------------

    MODE_WAVE = "wave"
    MODE_ORANGE = "orange_money"
    MODE_CARTE = "carte"

    MODE_CHOICES = [
        (MODE_WAVE, "Wave"),
        (MODE_ORANGE, "Orange Money"),
        (MODE_CARTE, "Carte bancaire"),
    ]

    # --------------------------------------------------------
    # Statuts
    # --------------------------------------------------------

    STATUS_PENDING = "pending"
    STATUS_SUCCESS = "success"
    STATUS_FAILED = "failed"
    STATUS_CANCELLED = "cancelled"

    STATUS_CHOICES = [
        (STATUS_PENDING, "En attente"),
        (STATUS_SUCCESS, "Réussi"),
        (STATUS_FAILED, "Échoué"),
        (STATUS_CANCELLED, "Annulé"),
    ]

    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        db_index=True,
    )

    commande = models.ForeignKey(
        CommandeEcommerce,
        on_delete=models.CASCADE,
        related_name="paiements",
    )

    mode = models.CharField(
        max_length=30,
        choices=MODE_CHOICES,
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
        db_index=True,
    )

    # --------------------------------------------------------
    # Montants
    # --------------------------------------------------------

    montant = models.DecimalField(
        max_digits=14,
        decimal_places=2,
    )

    frais_transaction = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    # --------------------------------------------------------
    # Références paiement
    # --------------------------------------------------------

    reference_paiement = models.CharField(
        max_length=150,
        blank=True,
        null=True,
        db_index=True,
    )

    transaction_id = models.CharField(
        max_length=150,
        blank=True,
        null=True,
        db_index=True,
    )

    provider_reference = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        db_index=True,
    )

    # --------------------------------------------------------
    # Checkout
    # --------------------------------------------------------

    checkout_url = models.URLField(
        blank=True,
        null=True,
    )

    payment_token = models.CharField(
        max_length=255,
        blank=True,
        null=True,
    )

    # --------------------------------------------------------
    # confirmation_paiement
    # --------------------------------------------------------

    callback_received = models.BooleanField(
        default=False,
    )

    raw_response = models.JSONField(
        default=dict,
        blank=True,
    )

    # --------------------------------------------------------
    # Dates
    # --------------------------------------------------------

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    confirmed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["-created_at"]

        indexes = [
            models.Index(fields=["commande", "status"]),
            models.Index(fields=["mode", "status"]),
            models.Index(fields=["created_at"]),
        ]

    def __str__(self):
        return (
            f"{self.mode} - "
            f"{self.status} - "
            f"{self.montant} FCFA"
        )


# ============================================================
# LIVRAISON E-COMMERCE
# ============================================================

class LivraisonEcommerce(models.Model):

    STATUS_PREPARATION = "en_preparation"
    STATUS_EXPEDIE = "expedie"
    STATUS_LIVRE = "livre"
    STATUS_ANNULE = "annule"

    STATUS_CHOICES = [
        (STATUS_PREPARATION, "En préparation"),
        (STATUS_EXPEDIE, "Expédié"),
        (STATUS_LIVRE, "Livré"),
        (STATUS_ANNULE, "Annulé"),
    ]

    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        db_index=True,
    )

    commande = models.OneToOneField(
        CommandeEcommerce,
        on_delete=models.CASCADE,
        related_name="livraison",
    )

    status = models.CharField(
        max_length=30,
        choices=STATUS_CHOICES,
        default=STATUS_PREPARATION,
        db_index=True,
    )

    adresse_livraison = models.TextField()

    telephone_client = models.CharField(
        max_length=30,
    )

    transporteur = models.CharField(
        max_length=150,
        blank=True,
        null=True,
    )

    numero_suivi = models.CharField(
        max_length=150,
        blank=True,
        null=True,
    )

    note = models.TextField(
        blank=True,
        null=True,
    )

    prepared_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    shipped_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    delivered_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    cancelled_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return (
            f"Livraison {self.commande.uuid} - "
            f"{self.status}"
        )
        

# ============================================================
# NOUVEAUX ARRIVAGES E-COMMERCE
# ============================================================

class EcommerceBannerNouveauArrivage(models.Model):

    TYPE_IMAGE = "image"
    TYPE_VIDEO = "video"

    TYPE_MEDIA_CHOICES = [
        (TYPE_IMAGE, "Image"),
        (TYPE_VIDEO, "Vidéo"),
    ]

    titre = models.CharField(
        max_length=200,
        blank=True,
        null=True,
    )

    sous_titre = models.CharField(
        max_length=255,
        blank=True,
        null=True,
    )

    description = models.TextField(
        blank=True,
        null=True,
    )

    type_media = models.CharField(
        max_length=20,
        choices=TYPE_MEDIA_CHOICES,
        default=TYPE_IMAGE,
        db_index=True,
    )

    image = models.ImageField(
        upload_to="ecommerce/nouveaux_arrivages/images/",
        blank=True,
        null=True,
    )

    video = models.FileField(
        upload_to="ecommerce/nouveaux_arrivages/videos/",
        blank=True,
        null=True,
    )

    texte_bouton = models.CharField(
        max_length=100,
        blank=True,
        null=True,
    )

    lien_action = models.CharField(
        max_length=500,
        blank=True,
        null=True,
    )

    ordre_affichage = models.PositiveIntegerField(
        default=0,
        db_index=True,
    )

    active = models.BooleanField(
        default=True,
        db_index=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    def clean(self):
        super().clean()

        errors = {}

        # ====================================================
        # VALIDATION DU MÉDIA IMAGE
        # ====================================================

        if self.type_media == self.TYPE_IMAGE:

            if not self.image:
                errors["image"] = (
                    "Une image est obligatoire "
                    "pour un média de type image."
                )

            if self.video:
                errors["video"] = (
                    "Une vidéo ne doit pas être définie "
                    "pour un média de type image."
                )

        # ====================================================
        # VALIDATION DU MÉDIA VIDÉO
        # ====================================================

        elif self.type_media == self.TYPE_VIDEO:

            if not self.video:
                errors["video"] = (
                    "Une vidéo est obligatoire "
                    "pour un média de type vidéo."
                )

            if self.image:
                errors["image"] = (
                    "Une image ne doit pas être définie "
                    "pour un média de type vidéo."
                )

        # ====================================================
        # NORMALISATION DU BOUTON ET DU LIEN
        # ====================================================

        self.texte_bouton = (
            self.texte_bouton or ""
        ).strip() or None

        self.lien_action = (
            self.lien_action or ""
        ).strip() or None

        # ====================================================
        # VALIDATION DU BOUTON
        # ====================================================

        if self.texte_bouton and not self.lien_action:
            errors["lien_action"] = (
                "Le lien est obligatoire lorsque "
                "le texte du bouton est renseigné."
            )

        if self.lien_action and not self.texte_bouton:
            errors["texte_bouton"] = (
                "Le texte du bouton est obligatoire "
                "lorsque le lien est renseigné."
            )

        # ====================================================
        # SÉCURISATION DU LIEN
        # ====================================================

        if self.lien_action:

            lien = self.lien_action

            if (
                "\\" in lien
                or any(
                    ord(c) < 32 or ord(c) == 127
                    for c in lien
                )
            ):
                errors["lien_action"] = (
                    "Le lien contient des caractères interdits."
                )

            elif not (
                lien.startswith("/")
                and not lien.startswith("//")
            ):
                try:
                    URLValidator(
                        schemes=["https"]
                    )(lien)

                except ValidationError:
                    errors["lien_action"] = (
                        "Utilisez un chemin interne "
                        "ou une URL HTTPS valide."
                    )

        # ====================================================
        # ERREURS
        # ====================================================

        if errors:
            raise ValidationError(errors)
                
    
    def save(self, *args, **kwargs):

        self.full_clean()

        return super().save(*args, **kwargs)

    class Meta:
        ordering = [
            "ordre_affichage",
            "-created_at",
        ]

        indexes = [
            models.Index(
                fields=[
                    "active",
                    "ordre_affichage",
                ]
            ),
        ]

        verbose_name = "Nouveau arrivage e-commerce"
        verbose_name_plural = "Nouveaux arrivages e-commerce"

    def __str__(self):
        return (
            self.titre
            or f"Nouveau arrivage #{self.pk}"
        )
        


# ============================================================
# RÉSERVATION DU STOCK E-COMMERCE
# ============================================================

class EcommerceStockReservation(models.Model):
    """
    Réservation temporaire du stock magasin pour une
    ligne de commande e-commerce.

    Règles métier :
    - Aucun stock vendeur ne peut être réservé.
    - La réservation ne diminue pas Stock.en_stock.
    - Le stock physique est diminué uniquement après
      confirmation du paiement intégral.
    - Une réservation possède une durée limitée.
    - Les réservations terminées restent dans l'historique.
    """

    # ========================================================
    # 1. STATUTS
    # ========================================================

    STATUS_ACTIVE = "active"
    STATUS_CONSUMED = "consumed"
    STATUS_RELEASED = "released"
    STATUS_EXPIRED = "expired"

    STATUS_CHOICES = [
        (STATUS_ACTIVE, "Active"),
        (STATUS_CONSUMED, "Consommée"),
        (STATUS_RELEASED, "Libérée"),
        (STATUS_EXPIRED, "Expirée"),
    ]

    # ========================================================
    # 2. LIGNE DE COMMANDE
    # ========================================================

    commande_ligne = models.OneToOneField(
        "e_commerce.CommandeEcommerceLigne",
        on_delete=models.PROTECT,
        related_name="reservation_stock",
    )

    # ========================================================
    # 3. STOCK MAGASIN
    # ========================================================

    stock = models.ForeignKey(
        "stock.Stock",
        on_delete=models.PROTECT,
        related_name="reservations_ecommerce",
    )

    # ========================================================
    # 4. QUANTITÉ RÉSERVÉE
    # ========================================================

    quantite = models.PositiveIntegerField(
        validators=[
            MinValueValidator(1),
        ],
    )

    # ========================================================
    # 5. STATUT
    # ========================================================

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_ACTIVE,
    )

    # ========================================================
    # 6. EXPIRATION
    # ========================================================

    expires_at = models.DateTimeField()

    # ========================================================
    # 7. DATES DE TRAITEMENT
    # ========================================================

    consumed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    released_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    # ========================================================
    # 8. TRAÇABILITÉ
    # ========================================================

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    # ========================================================
    # 9. CONFIGURATION
    # ========================================================

    class Meta:

        verbose_name = "Réservation de stock e-commerce"

        verbose_name_plural = (
            "Réservations de stock e-commerce"
        )

        ordering = ["-created_at"]

        indexes = [
            models.Index(
                fields=[
                    "stock",
                    "status",
                    "expires_at",
                ],
            ),
            models.Index(
                fields=[
                    "status",
                    "expires_at",
                ],
            ),
        ]

        constraints = [

            # Quantité strictement positive
            models.CheckConstraint(
                condition=Q(quantite__gt=0),
                name="ecom_reservation_qty_gt_0",
            ),

            # Cohérence du statut et des dates
            models.CheckConstraint(
                condition=(
                    Q(
                        status="active",
                        consumed_at__isnull=True,
                        released_at__isnull=True,
                    )
                    |
                    Q(
                        status="consumed",
                        consumed_at__isnull=False,
                        released_at__isnull=True,
                    )
                    |
                    Q(
                        status__in=[
                            "released",
                            "expired",
                        ],
                        consumed_at__isnull=True,
                        released_at__isnull=False,
                    )
                ),
                name="ecom_reservation_status_dates",
            ),
        ]

    # ========================================================
    # 10. VALIDATION MÉTIER
    # ========================================================

    def clean(self):

        super().clean()

        erreurs = {}

        if self.quantite is not None:

            if self.quantite <= 0:
                erreurs["quantite"] = (
                    "La quantité réservée doit être "
                    "strictement positive."
                )

        if self.commande_ligne_id and self.stock_id:

            ligne = self.commande_ligne
            stock = self.stock

            # Vérifier la ligne de lot
            if (
                stock.produit_line_id
                != ligne.produit_line_id
            ):
                erreurs["stock"] = (
                    "Le stock ne correspond pas "
                    "à la ligne de produit commandée."
                )

            # Vérifier la bijouterie
            elif (
                stock.bijouterie_id
                != ligne.commande.bijouterie_id
            ):
                erreurs["stock"] = (
                    "Le stock ne correspond pas "
                    "à la bijouterie de la commande."
                )

            # Vérifier le produit
            elif (
                stock.produit_line.produit_id
                != ligne.produit_id
            ):
                erreurs["stock"] = (
                    "Le stock ne correspond pas "
                    "au produit commandé."
                )

            # Vérifier la quantité
            if self.quantite != ligne.quantite:

                erreurs["quantite"] = (
                    "La quantité réservée doit "
                    "correspondre à la quantité commandée."
                )

        if (
            self._state.adding
            and self.status != self.STATUS_ACTIVE
        ):
            erreurs["status"] = (
                "Une nouvelle réservation "
                "doit être active."
            )

        if (
            self._state.adding
            and self.expires_at is not None
            and self.expires_at <= timezone.now()
        ):
            erreurs["expires_at"] = (
                "La date d'expiration doit "
                "être située dans le futur."
            )

        if erreurs:
            raise ValidationError(erreurs)

    # ========================================================
    # 11. PROPRIÉTÉS
    # ========================================================

    @property
    def est_active(self):

        return (
            self.status == self.STATUS_ACTIVE
            and self.expires_at is not None
            and self.expires_at > timezone.now()
        )

    @property
    def est_expiree(self):

        return (
            self.status == self.STATUS_EXPIRED
            or (
                self.status == self.STATUS_ACTIVE
                and self.expires_at is not None
                and self.expires_at <= timezone.now()
            )
        )

    @property
    def commande_id(self):

        return self.commande_ligne.commande_id

    @property
    def bijouterie_id(self):

        return self.stock.bijouterie_id

    @property
    def produit_line_id(self):

        return self.stock.produit_line_id

    # ========================================================
    # 12. ENREGISTREMENT
    # ========================================================

    def save(self, *args, **kwargs):

        self.full_clean()

        super().save(*args, **kwargs)

    # ========================================================
    # 13. REPRÉSENTATION
    # ========================================================

    def __str__(self):

        return (
            f"Réservation #{self.pk} - "
            f"Commande #{self.commande_id} - "
            f"Quantité : {self.quantite} - "
            f"{self.get_status_display()}"
        )
    

