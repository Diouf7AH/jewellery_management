from drf_yasg import openapi
from drf_yasg.utils import swagger_serializer_method
from rest_framework import serializers

from e_commerce.models import EcommerceProduit
from stock.models import Stock


class EcommerceProduitListSerializer(serializers.ModelSerializer):

    produit_line_id = serializers.IntegerField(
        source="produit_line.id",
        read_only=True,
    )

    produit_id = serializers.IntegerField(
        source="produit_line.produit.id",
        read_only=True,
    )

    uuid = serializers.UUIDField(
        source="produit_line.produit.uuid",
        read_only=True,
    )

    bijouterie_id = serializers.IntegerField(
        source="bijouterie.id",
        read_only=True,
    )

    bijouterie_nom = serializers.CharField(
        source="bijouterie.nom",
        read_only=True,
    )

    slug = serializers.CharField(
        source="produit_line.produit.slug",
        read_only=True,
    )

    nom = serializers.CharField(
        source="produit_line.produit.nom",
        read_only=True,
    )

    sku = serializers.CharField(
        source="produit_line.produit.sku",
        read_only=True,
    )

    image = serializers.ImageField(
        source="produit_line.produit.image",
        read_only=True,
    )

    poids = serializers.DecimalField(
        source="produit_line.produit.poids",
        max_digits=12,
        decimal_places=2,
        read_only=True,
    )

    purete = serializers.CharField(
        source="produit_line.produit.purete.purete",
        read_only=True,
    )

    prix_gramme = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        read_only=True,
    )

    prix_produit = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        read_only=True,
    )

    stock_disponible = serializers.IntegerField(
        source="en_stock",
        read_only=True,
    )

    class Meta:
        model = Stock

        fields = [
            "id",
            "produit_line_id",
            "produit_id",
            "bijouterie_id",
            "bijouterie_nom",
            "uuid",
            "slug",
            "nom",
            "sku",
            "image",
            "poids",
            "purete",
            "prix_gramme",
            "prix_produit",
            "stock_disponible",
        ]

        read_only_fields = fields
        
        

# ============================================================
# CATALOGUE PUBLIC — NOUVELLE ARCHITECTURE
# ============================================================

class EcommerceCatalogueProduitSerializer(
    serializers.ModelSerializer
):
    """
    Présentation publique d'un produit publié
    sur le site e-commerce Rio-Gold.

    Les informations techniques proviennent
    du modèle Produit.

    Les informations commerciales proviennent
    du modèle EcommerceProduit.

    Les prix et la disponibilité proviennent
    du sélecteur du catalogue public.

    Un seul résultat par produit, indépendamment
    du nombre de lots et de bijouteries.
    """

    # ========================================================
    # 1. IDENTIFICATION
    # ========================================================

    id = serializers.IntegerField(
        source="produit_id",
        read_only=True,
    )

    publication_id = serializers.IntegerField(
        source="pk",
        read_only=True,
    )

    produit_id = serializers.IntegerField(
        read_only=True,
    )

    uuid = serializers.UUIDField(
        source="produit.uuid",
        read_only=True,
    )

    slug = serializers.CharField(
        read_only=True,
    )

    sku = serializers.CharField(
        source="produit.sku",
        read_only=True,
    )

    # ========================================================
    # 2. INFORMATIONS COMMERCIALES
    # ========================================================

    nom = serializers.CharField(
        source="nom_affichage",
        read_only=True,
    )

    description_courte = serializers.CharField(
        read_only=True,
    )

    image = serializers.ImageField(
        read_only=True,
    )

    produit_url = serializers.CharField(
        read_only=True,
    )

    # ========================================================
    # 3. CARACTÉRISTIQUES DU BIJOU
    # ========================================================

    categorie_id = serializers.IntegerField(
        source="produit.categorie_id",
        read_only=True,
    )

    marque_id = serializers.IntegerField(
        source="produit.marque_id",
        read_only=True,
        allow_null=True,
    )

    purete = serializers.CharField(
        source="produit.purete.purete",
        read_only=True,
        allow_null=True,
    )

    poids = serializers.DecimalField(
        source="produit.poids",
        max_digits=12,
        decimal_places=2,
        read_only=True,
    )

    # ========================================================
    # 4. PRIX DU PRODUIT
    # ========================================================

    prix_gramme = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        read_only=True,
        allow_null=True,
    )

    prix_produit = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        read_only=True,
        allow_null=True,
    )

    devise = serializers.SerializerMethodField()

    # ========================================================
    # 5. DISPONIBILITÉ
    # ========================================================

    disponible_en_boutique = (
        serializers.SerializerMethodField()
    )

    disponible_en_ligne = (
        serializers.SerializerMethodField()
    )

    statut_disponibilite = (
        serializers.SerializerMethodField()
    )

    # ========================================================
    # 6. CONFIGURATION
    # ========================================================

    class Meta:

        model = EcommerceProduit

        fields = [

            # Identification
            "id",
            "publication_id",
            "produit_id",
            "uuid",
            "slug",
            "sku",

            # Informations commerciales
            "nom",
            "description_courte",
            "image",
            "produit_url",

            # Caractéristiques
            "categorie_id",
            "marque_id",
            "purete",
            "poids",

            # Prix
            "prix_gramme",
            "prix_produit",
            "devise",

            # Disponibilité
            "disponible_en_boutique",
            "disponible_en_ligne",
            "statut_disponibilite",

            # Affichage
            "nouveaute",
            "vedette",
            "afficher_accueil",
            "ordre_affichage",

            # Publication
            "date_publication",
        ]

        read_only_fields = fields

    # ========================================================
    # 7. DEVISE
    # ========================================================

    @swagger_serializer_method(
    serializer_or_field=serializers.CharField
    )
    def get_devise(self, obj) -> str:

        return "XOF"

    # ========================================================
    # 8. DISPONIBILITÉ EN BOUTIQUE
    # ========================================================

    @swagger_serializer_method(
    serializer_or_field=serializers.BooleanField
    )
    def get_disponible_en_boutique(
        self,
        obj,
    ) -> bool:

        return bool(
            obj.active
            and obj.stock_total > 0
        )

    # ========================================================
    # 9. DISPONIBILITÉ EN LIGNE
    # ========================================================

    @swagger_serializer_method(
    serializer_or_field=serializers.BooleanField
    )
    def get_disponible_en_ligne(
        self,
        obj,
    ) -> bool:

        return False

    # ========================================================
    # 10. STATUT DE DISPONIBILITÉ
    # ========================================================

    @swagger_serializer_method(
        serializer_or_field=serializers.ChoiceField(
            choices=[
                "disponible_en_boutique",
                "historique",
                "indisponible",
            ]
        )
    )
    def get_statut_disponibilite(
        self,
        obj,
    ) -> str:

        if not obj.active:

            return "indisponible"

        if obj.stock_total > 0:

            return "disponible_en_boutique"

        if (
            obj.afficher_historique
            and obj.date_premiere_disponibilite
            is not None
        ):

            return "historique"

        return "indisponible"
    

# ============================================================
# CATALOGUE PUBLIC — DÉTAIL D'UN PRODUIT
# ============================================================

class EcommerceCatalogueProduitDetailSerializer(
    EcommerceCatalogueProduitSerializer
):
    """
    Présentation détaillée d'un bijou publié
    sur le site e-commerce Rio-Gold.

    Hérite des informations du serializer
    public de liste.

    Ajoute les caractéristiques détaillées
    et les informations de référencement.
    """

    # ========================================================
    # 1. DESCRIPTION COMPLÈTE
    # ========================================================

    description = serializers.CharField(
        source="description_affichage",
        read_only=True,
    )

    # ========================================================
    # 2. CARACTÉRISTIQUES COMPLÉMENTAIRES
    # ========================================================

    modele_id = serializers.IntegerField(
        source="produit.modele_id",
        read_only=True,
        allow_null=True,
    )

    purete_id = serializers.IntegerField(
        source="produit.purete_id",
        read_only=True,
        allow_null=True,
    )

    # ========================================================
    # 3. CATALOGUE HISTORIQUE
    # ========================================================

    date_epuisement = serializers.DateTimeField(
        read_only=True,
        allow_null=True,
    )

    prix_gramme = serializers.SerializerMethodField()

    prix_produit = serializers.SerializerMethodField()
    # ========================================================
    # 4. RÉFÉRENCEMENT SEO
    # ========================================================

    meta_title = serializers.SerializerMethodField()

    meta_description = serializers.SerializerMethodField()

    # ========================================================
    # 5. CONFIGURATION
    # ========================================================

    class Meta(
        EcommerceCatalogueProduitSerializer.Meta
    ):

        fields = [
            *EcommerceCatalogueProduitSerializer.Meta.fields,

            # Description
            "description",

            # Caractéristiques
            "modele_id",
            "purete_id",

            # Historique
            "date_epuisement",

            # SEO
            "meta_title",
            "meta_description",
        ]

        read_only_fields = fields

    # ========================================================
    # 6. TITRE SEO
    # ========================================================
    
    # ========================================================
    # PRIX DU GRAMME
    # ========================================================

    @swagger_serializer_method(
        serializer_or_field=serializers.DecimalField(
            max_digits=14,
            decimal_places=2,
            allow_null=True,
        )
    )
    def get_prix_gramme(self, obj):

        if obj.stock_total <= 0:

            return None

        return serializers.DecimalField(
            max_digits=14,
            decimal_places=2,
            coerce_to_string=True,
        ).to_representation(
            obj.prix_gramme,
        )

    # ========================================================
    # PRIX DU PRODUIT
    # ========================================================

    @swagger_serializer_method(
        serializer_or_field=serializers.DecimalField(
            max_digits=14,
            decimal_places=2,
            allow_null=True,
        )
    )
    def get_prix_produit(self, obj):

        if obj.stock_total <= 0:

            return None

        return serializers.DecimalField(
            max_digits=14,
            decimal_places=2,
            coerce_to_string=True,
        ).to_representation(
            obj.prix_produit,
        )

    # ========================================================
    # 7. DESCRIPTION SEO
    # ========================================================

    @swagger_serializer_method(
        serializer_or_field=serializers.CharField
    )
    def get_meta_description(self, obj) -> str:

        return (
            obj.meta_description.strip()
            or obj.description_courte.strip()
            or f"Découvrez {obj.nom_affichage} chez RIO-GOLD."
        )[:320]
        
        

# ============================================================
# CATALOGUE PUBLIC — ANCIENNES CRÉATIONS
# ============================================================

class EcommerceCatalogueHistoriqueSerializer(
    serializers.ModelSerializer
):
    """
    Présentation publique d'une ancienne
    création ou d'un ancien arrivage.

    Aucun prix de vente n'est exposé.
    Aucune commande n'est autorisée.
    """

    # ========================================================
    # 1. IDENTIFICATION
    # ========================================================

    id = serializers.IntegerField(
        source="produit_id",
        read_only=True,
    )

    publication_id = serializers.IntegerField(
        source="pk",
        read_only=True,
    )

    produit_id = serializers.IntegerField(
        read_only=True,
    )

    uuid = serializers.UUIDField(
        source="produit.uuid",
        read_only=True,
    )

    slug = serializers.CharField(
        read_only=True,
    )

    sku = serializers.CharField(
        source="produit.sku",
        read_only=True,
    )

    # ========================================================
    # 2. INFORMATIONS COMMERCIALES
    # ========================================================

    nom = serializers.CharField(
        source="nom_affichage",
        read_only=True,
    )

    description_courte = serializers.CharField(
        read_only=True,
    )

    image = serializers.ImageField(
        read_only=True,
    )

    produit_url = serializers.CharField(
        read_only=True,
    )

    # ========================================================
    # 3. CARACTÉRISTIQUES DU BIJOU
    # ========================================================

    categorie_id = serializers.IntegerField(
        source="produit.categorie_id",
        read_only=True,
    )

    marque_id = serializers.IntegerField(
        source="produit.marque_id",
        read_only=True,
        allow_null=True,
    )

    purete = serializers.CharField(
        source="produit.purete.purete",
        read_only=True,
        allow_null=True,
    )

    poids = serializers.DecimalField(
        source="produit.poids",
        max_digits=12,
        decimal_places=2,
        read_only=True,
    )

    # ========================================================
    # 4. HISTORIQUE
    # ========================================================

    date_epuisement = serializers.DateTimeField(
        read_only=True,
        allow_null=True,
    )

    disponible_en_boutique = (
        serializers.SerializerMethodField()
    )

    disponible_en_ligne = (
        serializers.SerializerMethodField()
    )

    statut_disponibilite = (
        serializers.SerializerMethodField()
    )

    # ========================================================
    # 5. CONFIGURATION
    # ========================================================

    class Meta:

        model = EcommerceProduit

        fields = [

            # Identification
            "id",
            "publication_id",
            "produit_id",
            "uuid",
            "slug",
            "sku",

            # Informations commerciales
            "nom",
            "description_courte",
            "image",
            "produit_url",

            # Caractéristiques
            "categorie_id",
            "marque_id",
            "purete",
            "poids",

            # Historique
            "date_publication",
            "date_epuisement",

            # Disponibilité
            "disponible_en_boutique",
            "disponible_en_ligne",
            "statut_disponibilite",
        ]

        read_only_fields = fields

    # ========================================================
    # 6. DISPONIBILITÉ EN BOUTIQUE
    # ========================================================

    @swagger_serializer_method(
        serializer_or_field=serializers.BooleanField
    )
    def get_disponible_en_boutique(
        self,
        obj,
    ) -> bool:

        return False

    # ========================================================
    # 7. DISPONIBILITÉ EN LIGNE
    # ========================================================

    @swagger_serializer_method(
        serializer_or_field=serializers.BooleanField
    )
    def get_disponible_en_ligne(
        self,
        obj,
    ) -> bool:

        return False

    # ========================================================
    # 8. STATUT
    # ========================================================

    @swagger_serializer_method(
        serializer_or_field=serializers.ChoiceField(
            choices=["historique"],
        )
    )
    def get_statut_disponibilite(
        self,
        obj,
    ) -> str:

        return "historique"
    
    

# ============================================================
# CATALOGUE PUBLIC — ANCIENNES CRÉATIONS
# ============================================================

class EcommerceCatalogueHistoriqueSerializer(
    serializers.ModelSerializer
):
    """
    Présentation publique d'une ancienne
    création ou d'un ancien arrivage.

    Aucun prix de vente n'est exposé.
    Aucune commande n'est autorisée.
    """

    # ========================================================
    # 1. IDENTIFICATION
    # ========================================================

    id = serializers.IntegerField(
        source="produit_id",
        read_only=True,
    )

    publication_id = serializers.IntegerField(
        source="pk",
        read_only=True,
    )

    produit_id = serializers.IntegerField(
        read_only=True,
    )

    uuid = serializers.UUIDField(
        source="produit.uuid",
        read_only=True,
    )

    slug = serializers.CharField(
        read_only=True,
    )

    sku = serializers.CharField(
        source="produit.sku",
        read_only=True,
    )

    # ========================================================
    # 2. INFORMATIONS COMMERCIALES
    # ========================================================

    nom = serializers.CharField(
        source="nom_affichage",
        read_only=True,
    )

    description_courte = serializers.CharField(
        read_only=True,
    )

    image = serializers.ImageField(
        read_only=True,
    )

    produit_url = serializers.CharField(
        read_only=True,
    )

    # ========================================================
    # 3. CARACTÉRISTIQUES DU BIJOU
    # ========================================================

    categorie_id = serializers.IntegerField(
        source="produit.categorie_id",
        read_only=True,
    )

    marque_id = serializers.IntegerField(
        source="produit.marque_id",
        read_only=True,
        allow_null=True,
    )

    purete = serializers.CharField(
        source="produit.purete.purete",
        read_only=True,
        allow_null=True,
    )

    poids = serializers.DecimalField(
        source="produit.poids",
        max_digits=12,
        decimal_places=2,
        read_only=True,
    )

    # ========================================================
    # 4. HISTORIQUE
    # ========================================================

    date_epuisement = serializers.DateTimeField(
        read_only=True,
        allow_null=True,
    )

    disponible_en_boutique = (
        serializers.SerializerMethodField()
    )

    disponible_en_ligne = (
        serializers.SerializerMethodField()
    )

    statut_disponibilite = (
        serializers.SerializerMethodField()
    )

    # ========================================================
    # 5. CONFIGURATION
    # ========================================================

    class Meta:

        model = EcommerceProduit

        fields = [

            # Identification
            "id",
            "publication_id",
            "produit_id",
            "uuid",
            "slug",
            "sku",

            # Informations commerciales
            "nom",
            "description_courte",
            "image",
            "produit_url",

            # Caractéristiques
            "categorie_id",
            "marque_id",
            "purete",
            "poids",

            # Historique
            "date_publication",
            "date_epuisement",

            # Disponibilité
            "disponible_en_boutique",
            "disponible_en_ligne",
            "statut_disponibilite",
        ]

        read_only_fields = fields

    # ========================================================
    # 6. DISPONIBILITÉ EN BOUTIQUE
    # ========================================================

    @swagger_serializer_method(
        serializer_or_field=serializers.BooleanField
    )
    def get_disponible_en_boutique(
        self,
        obj,
    ) -> bool:

        return False

    # ========================================================
    # 7. DISPONIBILITÉ EN LIGNE
    # ========================================================

    @swagger_serializer_method(
        serializer_or_field=serializers.BooleanField
    )
    def get_disponible_en_ligne(
        self,
        obj,
    ) -> bool:

        return False

    # ========================================================
    # 8. STATUT
    # ========================================================

    @swagger_serializer_method(
        serializer_or_field=serializers.ChoiceField(
            choices=["historique"],
        )
    )
    def get_statut_disponibilite(
        self,
        obj,
    ) -> str:

        return "historique"
    

# ============================================================
# PARAMÈTRES DU CATALOGUE HISTORIQUE
# ============================================================

class EcommerceCatalogueHistoriqueQuerySerializer(
    serializers.Serializer
):

    recherche = serializers.CharField(
        required=False,
        max_length=150,
        allow_blank=False,
        trim_whitespace=True,
        help_text="Nom ou référence SKU du bijou.",
    )

    bijouterie_id = serializers.IntegerField(
        required=False,
        min_value=1,
        help_text="Bijouterie associée à la publication.",
    )

    categorie_id = serializers.IntegerField(
        required=False,
        min_value=1,
        help_text="Identifiant de la catégorie.",
    )

    marque_id = serializers.IntegerField(
        required=False,
        min_value=1,
        help_text="Identifiant de la marque.",
    )

    modele_id = serializers.IntegerField(
        required=False,
        min_value=1,
        help_text="Identifiant du modèle.",
    )

    purete_id = serializers.IntegerField(
        required=False,
        min_value=1,
        help_text="Identifiant de la pureté.",
    )
    
    