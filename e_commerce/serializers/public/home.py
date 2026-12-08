# e_commerce/serializers/public/home.py
from rest_framework import serializers

from e_commerce.models import (EcommerceAvantage, EcommerceBanner,
                               EcommerceCategorie, EcommerceHeader,
                               EcommerceTopBar)
from e_commerce.serializers.common.bijouterie import \
    EcommerceBijouterieSerializer
from e_commerce.serializers.common.categorie import \
    EcommerceCategorieSerializer
from e_commerce.serializers.public.catalogue import (
    EcommerceCatalogueHistoriqueSerializer,
    EcommerceCatalogueProduitSerializer, EcommerceProduitListSerializer)

# ============================================================
# TOP BAR PUBLIQUE
# ============================================================

class EcommerceTopBarPublicSerializer(
    serializers.ModelSerializer
):
    """
    Configuration publique de la Top Bar.
    """

    bijouterie = EcommerceBijouterieSerializer(
        read_only=True,
        help_text=(
            "Informations publiques de la "
            "bijouterie de référence."
        ),
    )

    class Meta:
        model = EcommerceTopBar

        fields = [
            "id",
            "message",
            "afficher_boutiques",
            "afficher_aide_contact",
            "active",
            "bijouterie",
        ]

        read_only_fields = fields


# ============================================================
# HEADER PUBLIC
# ============================================================

class EcommerceHeaderPublicSerializer(
    serializers.ModelSerializer
):
    """
    Configuration publique du Header.
    """

    bijouterie = EcommerceBijouterieSerializer(
        read_only=True,
    )

    categories = EcommerceCategorieSerializer(
        many=True,
        read_only=True,
    )

    class Meta:
        model = EcommerceHeader

        fields = [
            "id",
            "bijouterie",
            "slogan",

            # Navigation principale
            "afficher_accueil",
            "afficher_collections",
            "afficher_nouveautes",
            "afficher_promotions",
            "afficher_services",
            "afficher_a_propos",
            "afficher_contact",

            # Catégories
            "categories",

            # Actions utilisateur
            "afficher_recherche",
            "afficher_compte",
            "afficher_favoris",
            "afficher_panier",

            # État
            "active",
        ]

        read_only_fields = fields

# ============================================================
# BANNIÈRE PRINCIPALE — SERIALIZER PUBLIC
# ============================================================

class EcommerceBannerPublicSerializer(
    serializers.ModelSerializer
):
    """
    Présentation publique d'une bannière principale
    du site e-commerce Rio-Gold.
    """

    class Meta:

        model = EcommerceBanner

        fields = [
            "id",
            "titre",
            "sous_titre",
            "description",
            "image",
            "image_mobile",
            "texte_alternatif",
            "texte_bouton",
            "lien_action",
            "texte_position",
            "ordre_affichage",
        ]

        read_only_fields = fields

# ============================================================
# PARAMÈTRES DE LA PAGE D'ACCUEIL
# ============================================================

class EcommerceHomeQuerySerializer(serializers.Serializer):

    bijouterie_id = serializers.IntegerField(
        required=False,
        min_value=1,
        help_text=(
            "Identifiant facultatif de la bijouterie "
            "pour filtrer les produits disponibles."
        ),
    )


# ============================================================
# AVANTAGES — SERIALIZER PUBLIC
# ============================================================

class EcommerceAvantagePublicSerializer(
    serializers.ModelSerializer
):
    """
    Présentation publique des avantages
    du site e-commerce Rio-Gold.
    """

    class Meta:

        model = EcommerceAvantage

        fields = [
            "id",
            "titre",
            "description",
            "icone",
            "ordre_affichage",
        ]

        read_only_fields = fields
        
        


# ============================================================
# CATÉGORIES E-COMMERCE — SERIALIZER PUBLIC
# ============================================================

class EcommerceCategoriePublicSerializer(
    serializers.ModelSerializer
):
    """
    Présentation publique d'une catégorie
    de bijoux sur le site e-commerce Rio-Gold.
    """

    categorie_id = serializers.IntegerField(
        read_only=True,
    )

    nom = serializers.CharField(
        source="nom_affichage",
        read_only=True,
    )

    image = serializers.ImageField(
        source="image_affichage",
        read_only=True,
    )

    texte_alternatif = serializers.SerializerMethodField()

    lien = serializers.CharField(
        source="categorie_url",
        read_only=True,
    )

    class Meta:

        model = EcommerceCategorie

        fields = [
            "id",
            "categorie_id",
            "nom",
            "description",
            "image",
            "texte_alternatif",
            "lien",
            "ordre_affichage",
        ]

        read_only_fields = fields

    # ========================================================
    # TEXTE ALTERNATIF DE L'IMAGE
    # ========================================================

    def get_texte_alternatif(self, obj):

        return (
            obj.texte_alternatif.strip()
            or obj.nom_affichage
        )
        


# ============================================================
# RÉPONSE DE LA PAGE D'ACCUEIL
# ============================================================
# ============================================================
# RÉPONSE DE LA PAGE D'ACCUEIL
# ============================================================

class EcommerceHomeSerializer(
    serializers.Serializer
):
    """
    Données publiques de la page d'accueil
    du site e-commerce Rio-Gold.
    """

    # ========================================================
    # 1. TOP BAR
    # ========================================================

    top_bar = EcommerceTopBarPublicSerializer(
        read_only=True,
        allow_null=True,
    )

    # ========================================================
    # 2. HEADER
    # ========================================================

    header = EcommerceHeaderPublicSerializer(
        read_only=True,
        allow_null=True,
    )

    # ========================================================
    # 3. BANNIÈRES
    # ========================================================

    banners = EcommerceBannerPublicSerializer(
        many=True,
        read_only=True,
    )

    # ========================================================
    # 4. AVANTAGES
    # ========================================================

    avantages = EcommerceAvantagePublicSerializer(
        many=True,
        read_only=True,
    )

    # ========================================================
    # 5. CATÉGORIES
    # ========================================================

    categories = EcommerceCategoriePublicSerializer(
        many=True,
        read_only=True,
    )

    # ========================================================
    # 6. NOTRE SÉLECTION DE BIJOUX
    # ========================================================

    produits_selection = (
        EcommerceCatalogueProduitSerializer(
            many=True,
            read_only=True,
            help_text=(
                "Bijoux sélectionnés pour "
                "la page d'accueil. "
                "Maximum 8 produits."
            ),
        )
    )
    
    # ========================================================
    # 7. NOS ANCIENNES CRÉATIONS ET ARRIVAGES
    # ========================================================

    produits_historiques = (
        EcommerceCatalogueHistoriqueSerializer(
            many=True,
            read_only=True,
            help_text=(
                "Anciennes créations et arrivages. "
                "Maximum 4 produits."
            ),
        )
    )
