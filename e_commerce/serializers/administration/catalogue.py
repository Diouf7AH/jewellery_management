# e_commerce/serializers/administration/catalogue.py

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from e_commerce.models import EcommerceProduit
from e_commerce.serializers.common.produit import \
    EcommerceProduitReferenceSerializer
from e_commerce.services.disponibilite_service import get_disponibilite_produit
from e_commerce.services.publication_service import (
    creer_publication_produit, depublier_produit, modifier_publication_produit,
    publier_produit)
from store.models import Bijouterie, Produit

# ============================================================
# SERIALIZER ADMINISTRATIF DES PRODUITS E-COMMERCE
# ============================================================

class EcommerceProduitAdminSerializer(
    serializers.ModelSerializer
):
    """
    Gestion administrative des publications
    commerciales des produits Rio-Gold.

    La gestion du stock reste indépendante
    de la publication e-commerce.
    """

    # ========================================================
    # PRODUIT DE RÉFÉRENCE
    # ========================================================

    produit = serializers.PrimaryKeyRelatedField(
        queryset=Produit.objects.all(),
        help_text=(
            "Identifiant du produit existant "
            "dans l'application store."
        ),
    )

    produit_details = (
        EcommerceProduitReferenceSerializer(
            source="produit",
            read_only=True,
        )
    )

    # ========================================================
    # BIJOUTERIES AUTORISÉES
    # ========================================================

    bijouteries = serializers.PrimaryKeyRelatedField(
        queryset=Bijouterie.objects.all(),
        many=True,
        required=False,
        help_text=(
            "Liste des bijouteries autorisées "
            "pour cette publication."
        ),
    )

    # ========================================================
    # INFORMATIONS COMMERCIALES
    # ========================================================

    nom_affichage = serializers.CharField(
        read_only=True,
    )

    description_affichage = serializers.CharField(
        read_only=True,
    )

    image = serializers.ImageField(
        read_only=True,
    )

    slug = serializers.CharField(
        read_only=True,
    )

    produit_url = serializers.CharField(
        read_only=True,
    )

    est_publie = serializers.BooleanField(
        read_only=True,
    )

    active = serializers.BooleanField(
        required=False,
        help_text=(
            "Active ou désactive la publication "
            "sans modifier les quantités de stock."
        ),
    )

    # ========================================================
    # DISPONIBILITÉ
    # ========================================================

    stock_magasin = serializers.SerializerMethodField()

    stock_libre = serializers.SerializerMethodField()

    stock_ecommerce = serializers.SerializerMethodField()

    stock_vitrine = serializers.SerializerMethodField()

    stock_total = serializers.SerializerMethodField()

    disponible_en_ligne = (
        serializers.SerializerMethodField()
    )

    disponible_en_boutique = (
        serializers.SerializerMethodField()
    )

    # ========================================================
    # META
    # ========================================================

    class Meta:

        model = EcommerceProduit

        fields = [
            "id",
            "uuid",

            # Produit original
            "produit",
            "produit_details",

            # Contenu commercial
            "nom_commercial",
            "description_courte",
            "description",
            "nom_affichage",
            "description_affichage",
            "image",
            "slug",
            "produit_url",

            # Bijouteries
            "bijouteries",

            # Affichage
            "nouveaute",
            "vedette",
            "afficher_accueil",
            "ordre_affichage",

            # Publication
            "active",
            "est_publie",
            "date_publication",

            # Disponibilité
            "stock_magasin",
            "stock_libre",
            "stock_ecommerce",
            "stock_vitrine",
            "stock_total",
            "disponible_en_ligne",
            "disponible_en_boutique",

            # Historique
            "afficher_historique",
            "date_premiere_disponibilite",
            "date_epuisement",

            # SEO
            "meta_title",
            "meta_description",

            # Dates
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "uuid",
            "produit_details",
            "nom_affichage",
            "description_affichage",
            "image",
            "slug",
            "produit_url",
            "est_publie",
            "date_publication",
            "stock_magasin",
            "stock_libre",
            "stock_ecommerce",
            "stock_vitrine",
            "stock_total",
            "disponible_en_ligne",
            "disponible_en_boutique",
            "date_premiere_disponibilite",
            "date_epuisement",
            "created_at",
            "updated_at",
        ]

    # ========================================================
    # UTILISATEUR CONNECTÉ
    # ========================================================

    def _get_user(self):

        request = self.context.get("request")

        if request is None:

            raise PermissionDenied(
                "Utilisateur non identifié."
            )

        return request.user

    # ========================================================
    # CONVERSION DES ERREURS DJANGO
    # ========================================================

    @staticmethod
    def _convertir_erreur_validation(exc):

        if hasattr(exc, "message_dict"):

            return serializers.ValidationError(
                exc.message_dict,
            )

        return serializers.ValidationError(
            exc.messages,
        )

    # ========================================================
    # VALIDATION DU PRODUIT
    # ========================================================

    def validate_produit(self, value):

        if (
            self.instance is not None
            and self.instance.produit_id != value.pk
        ):

            raise serializers.ValidationError(
                "Le produit de référence "
                "ne peut pas être modifié."
            )

        queryset = EcommerceProduit.objects.filter(
            produit_id=value.pk,
        )

        if self.instance is not None:

            queryset = queryset.exclude(
                pk=self.instance.pk,
            )

        if queryset.exists():

            raise serializers.ValidationError(
                "Ce produit possède déjà "
                "une publication e-commerce."
            )

        return value

    # ========================================================
    # VALIDATION GLOBALE
    # ========================================================

    def validate(self, attrs):

        attrs = super().validate(attrs)

        active = attrs.get(
            "active",
            (
                self.instance.active
                if self.instance is not None
                else False
            ),
        )

        if "bijouteries" in attrs:

            possede_bijouteries = bool(
                attrs["bijouteries"]
            )

        elif self.instance is not None:

            possede_bijouteries = (
                self.instance.bijouteries.exists()
            )

        else:

            possede_bijouteries = False

        if active and not possede_bijouteries:

            raise serializers.ValidationError({
                "bijouteries": (
                    "Sélectionnez au moins une "
                    "bijouterie pour publier le produit."
                )
            })

        return attrs

    # ========================================================
    # CALCUL DE LA DISPONIBILITÉ
    # ========================================================

    def _get_disponibilite(self, obj):

        # Éviter de recalculer les stocks pour
        # chaque SerializerMethodField.

        if not hasattr(
            self,
            "_disponibilites_cache",
        ):

            self._disponibilites_cache = {}

        if obj.pk not in self._disponibilites_cache:

            self._disponibilites_cache[obj.pk] = (
                get_disponibilite_produit(obj)
            )

        return self._disponibilites_cache[obj.pk]

    def get_stock_magasin(self, obj):

        return self._get_disponibilite(
            obj
        )["stock_magasin"]

    def get_stock_libre(self, obj):

        return self._get_disponibilite(
            obj
        )["stock_libre"]

    def get_stock_ecommerce(self, obj):

        return self._get_disponibilite(
            obj
        )["stock_ecommerce"]

    def get_stock_vitrine(self, obj):

        return self._get_disponibilite(
            obj
        )["stock_vitrine"]

    def get_stock_total(self, obj):

        return self._get_disponibilite(
            obj
        )["stock_total"]

    def get_disponible_en_ligne(self, obj):

        return bool(
            obj.active
            and self._get_disponibilite(
                obj
            )["disponible_en_ligne"]
        )

    def get_disponible_en_boutique(self, obj):

        return self._get_disponibilite(
            obj
        )["disponible_en_boutique"]

    # ========================================================
    # CRÉATION
    # ========================================================

    @transaction.atomic
    def create(self, validated_data):

        donnees = dict(validated_data)

        user = self._get_user()

        produit = donnees.pop("produit")

        active = donnees.pop(
            "active",
            False,
        )

        bijouteries = donnees.pop(
            "bijouteries",
            [],
        )

        bijouterie_ids = [
            bijouterie.pk
            for bijouterie in bijouteries
        ]

        try:

            publication = creer_publication_produit(
                produit_id=produit.pk,
                user=user,
                bijouterie_ids=bijouterie_ids,
                **donnees,
            )

            if active:

                publication = publier_produit(
                    publication_id=publication.pk,
                    user=user,
                )

            return publication

        except DjangoPermissionDenied as exc:

            raise PermissionDenied(
                str(exc)
            ) from exc

        except DjangoValidationError as exc:

            raise self._convertir_erreur_validation(
                exc
            ) from exc

    # ========================================================
    # MODIFICATION
    # ========================================================

    @transaction.atomic
    def update(self, instance, validated_data):

        donnees = dict(validated_data)

        user = self._get_user()

        # Verrouiller et relire l'état actuel.

        instance = (
            EcommerceProduit.objects
            .select_for_update()
            .get(pk=instance.pk)
        )

        produit = donnees.pop(
            "produit",
            None,
        )

        if (
            produit is not None
            and produit.pk != instance.produit_id
        ):

            raise serializers.ValidationError({
                "produit": (
                    "Le produit de référence "
                    "ne peut pas être modifié."
                )
            })

        active = donnees.pop(
            "active",
            instance.active,
        )

        bijouteries = donnees.pop(
            "bijouteries",
            None,
        )

        bijouterie_ids = (
            [
                bijouterie.pk
                for bijouterie in bijouteries
            ]
            if bijouteries is not None
            else None
        )

        try:

            # Désactiver avant modification si
            # la désactivation est demandée.

            if not active and instance.active:

                instance = depublier_produit(
                    publication_id=instance.pk,
                    user=user,
                )

            # Modifier les informations commerciales.

            instance = modifier_publication_produit(
                publication_id=instance.pk,
                user=user,
                bijouterie_ids=bijouterie_ids,
                **donnees,
            )

            # Activer après modification si nécessaire.

            if active and not instance.active:

                instance = publier_produit(
                    publication_id=instance.pk,
                    user=user,
                )

            # Invalider le cache de disponibilité.

            if hasattr(
                self,
                "_disponibilites_cache",
            ):

                self._disponibilites_cache.pop(
                    instance.pk,
                    None,
                )

            return instance

        except DjangoPermissionDenied as exc:

            raise PermissionDenied(
                str(exc)
            ) from exc

        except DjangoValidationError as exc:

            raise self._convertir_erreur_validation(
                exc
            ) from exc
            
            