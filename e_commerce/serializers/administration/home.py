from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers

from e_commerce.models import (EcommerceAvantage, EcommerceBanner,
                               EcommerceCategorie, EcommerceHeader,
                               EcommerceTopBar)
from e_commerce.serializers.common.categorie import \
    EcommerceCategorieSerializer
from store.models import Categorie

# ============================================================
# TOP BAR — ADMINISTRATION
# ============================================================

class EcommerceTopBarAdminSerializer(
    serializers.ModelSerializer
):
    """
    Gestion administrative de la Top Bar globale.

    La bijouterie de référence reste en lecture seule.
    """

    bijouterie = serializers.PrimaryKeyRelatedField(
        read_only=True,
        help_text="Identifiant de la bijouterie de référence.",
    )

    bijouterie_nom = serializers.CharField(
        source="bijouterie.nom",
        read_only=True,
        help_text="Nom de la bijouterie de référence.",
    )

    class Meta:
        model = EcommerceTopBar

        fields = [
            "id",
            "bijouterie",
            "bijouterie_nom",
            "message",
            "afficher_boutiques",
            "afficher_aide_contact",
            "active",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "bijouterie",
            "bijouterie_nom",
            "created_at",
            "updated_at",
        ]

        extra_kwargs = {
            "message": {
                "help_text": (
                    "Message central affiché dans "
                    "la Top Bar du site."
                ),
            },

            "afficher_boutiques": {
                "help_text": (
                    "Afficher ou masquer le lien "
                    "Nos boutiques."
                ),
            },

            "afficher_aide_contact": {
                "help_text": (
                    "Afficher ou masquer le lien "
                    "Aide & Contact."
                ),
            },

            "active": {
                "help_text": (
                    "Activer ou désactiver la Top Bar."
                ),
            },
        }


# ============================================================
# HEADER — ADMINISTRATION
# ============================================================

class EcommerceHeaderAdminSerializer(
    serializers.ModelSerializer
):
    """
    Consultation et modification de la configuration
    globale du Header e-commerce.
    """

    bijouterie = serializers.PrimaryKeyRelatedField(
        read_only=True,
    )

    bijouterie_nom = serializers.CharField(
        source="bijouterie.nom",
        read_only=True,
    )

    categories = serializers.PrimaryKeyRelatedField(
        queryset=Categorie.objects.all(),
        many=True,
        required=False,
        help_text=(
            "Identifiants des catégories à afficher "
            "dans le menu de navigation."
        ),
    )

    categories_details = EcommerceCategorieSerializer(
        source="categories",
        many=True,
        read_only=True,
    )

    class Meta:
        model = EcommerceHeader

        fields = [
            "id",
            "bijouterie",
            "bijouterie_nom",

            # Identité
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
            "categories_details",

            # Actions utilisateur
            "afficher_recherche",
            "afficher_compte",
            "afficher_favoris",
            "afficher_panier",

            # État
            "active",

            # Historique
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "bijouterie",
            "bijouterie_nom",
            "categories_details",
            "created_at",
            "updated_at",
        ]

        extra_kwargs = {
            "slogan": {
                "help_text": "Slogan principal du site.",
            },

            "active": {
                "help_text": "Activer ou désactiver le Header.",
            },
        }
        


# ============================================================
# BANNIÈRE PRINCIPALE — SERIALIZER ADMINISTRATION
# ============================================================

class EcommerceBannerAdminSerializer(
    serializers.ModelSerializer
):
    """
    Gestion administrative des bannières principales
    du site e-commerce Rio-Gold.
    """

    est_en_cours = serializers.BooleanField(
        read_only=True,
        help_text=(
            "Indique si la bannière est actuellement "
            "visible sur le site public."
        ),
    )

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
            "date_debut",
            "date_fin",
            "ordre_affichage",
            "active",
            "est_en_cours",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "est_en_cours",
            "created_at",
            "updated_at",
        ]

        extra_kwargs = {
            "titre": {
                "help_text": (
                    "Titre principal de la bannière."
                ),
            },
            "sous_titre": {
                "help_text": (
                    "Sous-titre commercial."
                ),
            },
            "description": {
                "help_text": (
                    "Description de la bannière."
                ),
            },
            "image": {
                "help_text": (
                    "Image principale obligatoire. "
                    "Taille maximale : 5 Mo."
                ),
            },
            "image_mobile": {
                "help_text": (
                    "Image mobile facultative. "
                    "Taille maximale : 5 Mo."
                ),
            },
            "texte_alternatif": {
                "help_text": (
                    "Description accessible de l'image."
                ),
            },
            "texte_bouton": {
                "help_text": (
                    "Texte du bouton d'action."
                ),
            },
            "lien_action": {
                "help_text": (
                    "Chemin interne ou URL HTTPS valide."
                ),
            },
            "texte_position": {
                "help_text": (
                    "Position du texte : "
                    "gauche, centre ou droite."
                ),
            },
            "date_debut": {
                "help_text": (
                    "Date facultative de début "
                    "de publication."
                ),
            },
            "date_fin": {
                "help_text": (
                    "Date facultative de fin "
                    "de publication."
                ),
            },
            "ordre_affichage": {
                "help_text": (
                    "Les petites valeurs sont "
                    "affichées en premier."
                ),
            },
            "active": {
                "help_text": (
                    "Active ou désactive la bannière."
                ),
            },
        }

    # ========================================================
    # VALIDATION DE LA TAILLE DES IMAGES
    # ========================================================

    def _validate_image_size(self, image):

        if not image:
            return image

        max_size = 5 * 1024 * 1024

        if image.size > max_size:
            raise serializers.ValidationError(
                "La taille de l'image ne doit pas "
                "dépasser 5 Mo."
            )

        return image

    def validate_image(self, value):

        return self._validate_image_size(value)

    def validate_image_mobile(self, value):

        return self._validate_image_size(value)

    # ========================================================
    # CONVERSION DES ERREURS DJANGO EN ERREURS DRF
    # ========================================================

    @staticmethod
    def _raise_validation_error(exc):

        if hasattr(exc, "message_dict"):

            raise serializers.ValidationError(
                exc.message_dict
            ) from exc

        raise serializers.ValidationError(
            exc.messages
        ) from exc

    # ========================================================
    # VALIDATION GLOBALE
    # ========================================================

    def validate(self, attrs):

        attrs = super().validate(attrs)

        # Récupération des valeurs existantes
        # lors d'une modification partielle.

        if self.instance is not None:

            data = {
                field.name: getattr(
                    self.instance,
                    field.name,
                )
                for field in EcommerceBanner._meta.fields
                if not field.primary_key
            }

            data.update(attrs)

            banner = EcommerceBanner(**data)

        else:

            banner = EcommerceBanner(**attrs)

        # Normalisation des champs facultatifs.

        banner.texte_bouton = (
            banner.texte_bouton or ""
        ).strip() or None

        banner.lien_action = (
            banner.lien_action or ""
        ).strip() or None

        # Réutilisation des validations du modèle.

        try:

            banner.clean()

        except DjangoValidationError as exc:

            self._raise_validation_error(exc)

        # Conservation des valeurs normalisées.

        if "texte_bouton" in attrs:

            attrs["texte_bouton"] = (
                banner.texte_bouton
            )

        if "lien_action" in attrs:

            attrs["lien_action"] = (
                banner.lien_action
            )

        return attrs

    # ========================================================
    # CRÉATION
    # ========================================================

    @transaction.atomic
    def create(self, validated_data):

        try:

            return super().create(
                validated_data
            )

        except DjangoValidationError as exc:

            self._raise_validation_error(exc)

    # ========================================================
    # MODIFICATION
    # ========================================================

    @transaction.atomic
    def update(self, instance, validated_data):

        try:

            return super().update(
                instance,
                validated_data,
            )

        except DjangoValidationError as exc:

            self._raise_validation_error(exc)
            
            

# ============================================================
# AVANTAGES — SERIALIZER ADMINISTRATION
# ============================================================

class EcommerceAvantageAdminSerializer(
    serializers.ModelSerializer
):
    """
    Gestion administrative des avantages
    du site e-commerce Rio-Gold.
    """

    class Meta:

        model = EcommerceAvantage

        fields = [
            "id",
            "titre",
            "description",
            "icone",
            "afficher_accueil",
            "ordre_affichage",
            "active",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]

        extra_kwargs = {
            "titre": {
                "help_text": (
                    "Titre commercial de l'avantage."
                ),
            },
            "description": {
                "help_text": (
                    "Description commerciale "
                    "de l'avantage."
                ),
            },
            "icone": {
                "help_text": (
                    "Identifiant de l'icône. "
                    "Exemple : gem, shield-check, "
                    "truck ou headset."
                ),
            },
            "afficher_accueil": {
                "help_text": (
                    "Afficher cet avantage "
                    "sur la page d'accueil."
                ),
            },
            "ordre_affichage": {
                "help_text": (
                    "Les petites valeurs sont "
                    "affichées en premier."
                ),
            },
            "active": {
                "help_text": (
                    "Active ou désactive l'avantage."
                ),
            },
        }

    # ========================================================
    # VALIDATION DE L'ICÔNE
    # ========================================================

    def validate_icone(self, value):

        value = value.strip().lower()

        icones_autorisees = {
            "gem",
            "shield-check",
            "truck",
            "headset",
            "award",
            "gift",
            "credit-card",
            "package-check",
        }

        if value not in icones_autorisees:

            raise serializers.ValidationError(
                "Cette icône n'est pas autorisée."
            )

        return value
    


# ============================================================
# CATÉGORIES E-COMMERCE — SERIALIZER ADMINISTRATIF
# ============================================================

class EcommerceCategorieAdminSerializer(
    serializers.ModelSerializer
):
    """
    Gestion administrative des publications
    commerciales des catégories de bijoux.
    """

    # ========================================================
    # CATÉGORIE DE RÉFÉRENCE
    # ========================================================

    categorie = serializers.PrimaryKeyRelatedField(
        queryset=Categorie.objects.all(),
        help_text=(
            "Identifiant de la catégorie existante "
            "dans l'application store."
        ),
    )

    categorie_details = EcommerceCategorieSerializer(
        source="categorie",
        read_only=True,
    )

    # ========================================================
    # INFORMATIONS D'AFFICHAGE
    # ========================================================

    nom_affichage = serializers.CharField(
        read_only=True,
    )

    image_affichage = serializers.ImageField(
        read_only=True,
    )

    lien = serializers.CharField(
        source="categorie_url",
        read_only=True,
    )

    # ========================================================
    # META
    # ========================================================

    class Meta:

        model = EcommerceCategorie

        fields = [
            "id",
            "categorie",
            "categorie_details",
            "titre",
            "description",
            "image",
            "texte_alternatif",
            "nom_affichage",
            "image_affichage",
            "lien",
            "afficher_accueil",
            "ordre_affichage",
            "active",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "categorie_details",
            "nom_affichage",
            "image_affichage",
            "lien",
            "created_at",
            "updated_at",
        ]

        extra_kwargs = {

            "titre": {
                "help_text": (
                    "Titre commercial facultatif. "
                    "Si vide, le nom de la catégorie "
                    "existante sera utilisé."
                ),
            },

            "description": {
                "help_text": (
                    "Description commerciale "
                    "de la catégorie."
                ),
            },

            "image": {
                "help_text": (
                    "Image commerciale facultative. "
                    "Taille maximale : 5 Mo."
                ),
            },

            "texte_alternatif": {
                "help_text": (
                    "Description alternative "
                    "de l'image."
                ),
            },

            "afficher_accueil": {
                "help_text": (
                    "Autorise l'affichage de la "
                    "catégorie sur la page d'accueil."
                ),
            },

            "ordre_affichage": {
                "help_text": (
                    "Position de la catégorie "
                    "dans la liste publique."
                ),
            },

            "active": {
                "help_text": (
                    "Active ou désactive la "
                    "publication e-commerce."
                ),
            },
        }

    # ========================================================
    # VALIDATION DE LA CATÉGORIE
    # ========================================================

    def validate_categorie(self, value):

        # Empêcher le changement de catégorie
        # après la création de la publication.

        if (
            self.instance is not None
            and self.instance.categorie_id != value.pk
        ):

            raise serializers.ValidationError(
                "La catégorie de référence "
                "ne peut pas être modifiée."
            )

        # Empêcher les publications en double.

        queryset = EcommerceCategorie.objects.filter(
            categorie=value,
        )

        if self.instance is not None:

            queryset = queryset.exclude(
                pk=self.instance.pk,
            )

        if queryset.exists():

            raise serializers.ValidationError(
                "Cette catégorie possède déjà "
                "une publication e-commerce."
            )

        return value

    # ========================================================
    # VALIDATION DE L'IMAGE
    # ========================================================

    def validate_image(self, value):

        if value is None:
            return value

        taille_maximale = 5 * 1024 * 1024

        if value.size > taille_maximale:

            raise serializers.ValidationError(
                "La taille de l'image "
                "ne doit pas dépasser 5 Mo."
            )

        return value
    

