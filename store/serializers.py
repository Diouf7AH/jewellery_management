import re
from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import APIException

from backend.permissions import ROLE_VENDOR
from store.models import (Bijouterie, Categorie, Gallery, Marque, MarquePurete,
                          MarquePuretePrixHistory, Modele, Produit, Purete,
                          PureteProtectedError)


class BijouterieSerializer(serializers.ModelSerializer):
    """
    Serializer de gestion des bijouteries RIO-GOLD.

    - Nom obligatoire et unique.
    - Code unique et permanent.
    - NINEA facultatif et unique.
    - RCCM et lieu d'immatriculation associés.
    - TVA configurable par bijouterie.
    - Conservation du taux de TVA configuré.
    """

    taux_tva_effectif = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        read_only=True,
    )

    # ========================================================
    # META
    # ========================================================

    class Meta:
        model = Bijouterie

        fields = [
            # Identification
            "id",
            "nom",
            "code",

            # Contacts
            "telephone_portable_1",
            "telephone_portable_2",
            "telephone_portable_3",
            "telephone_portable_4",
            "telephone_portable_5",
            "telephone_fix",
            "adresse",

            # Informations légales
            "ninea",
            "rccm",
            "lieu_immatriculation_rccm",

            # TVA
            "appliquer_tva",
            "taux_tva",
            "taux_tva_effectif",

            # Logos
            "logo_blanc",
            "logo_noir",

            # Web / réseaux sociaux
            "nom_de_domaine",
            "tiktok",
            "facebook",
            "instagram",

            # Dates
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
            "taux_tva_effectif",
        ]

        extra_kwargs = {
            "nom": {
                "required": True,
                "allow_blank": False,
            },
            "code": {
                "required": False,
                "allow_null": True,
                "allow_blank": True,
                "validators": [],
            },
            "ninea": {
                "required": False,
                "allow_null": True,
                "allow_blank": True,
                "validators": [],
            },
            "rccm": {
                "required": False,
                "allow_null": True,
                "allow_blank": True,
            },
            "lieu_immatriculation_rccm": {
                "required": False,
                "allow_null": True,
                "allow_blank": True,
            },
            "taux_tva": {
                "required": False,
                "allow_null": True,
            },
        }

    # ========================================================
    # VALIDATION DU NOM
    # ========================================================

    def validate_nom(self, value):

        nom = value.strip()

        if not nom:
            raise serializers.ValidationError(
                "Le nom de la bijouterie est obligatoire."
            )

        queryset = Bijouterie.objects.filter(
            nom__iexact=nom
        )

        if self.instance is not None:
            queryset = queryset.exclude(
                pk=self.instance.pk
            )

        if queryset.exists():
            raise serializers.ValidationError(
                "Une bijouterie avec ce nom existe déjà."
            )

        return nom

    # ========================================================
    # VALIDATION DU CODE
    # ========================================================

    def validate_code(self, value):

        code = (
            (value or "").strip().upper()
            or None
        )

        if self.instance is not None:

            ancien_code = self.instance.code

            if ancien_code and code != ancien_code:
                raise serializers.ValidationError(
                    "Le code de la bijouterie est permanent. "
                    "Sa modification ou sa suppression "
                    "est interdite."
                )

        if code is None:
            return None

        if not re.fullmatch(
            r"[A-Z0-9]{1,10}",
            code,
        ):
            raise serializers.ValidationError(
                "Le code doit contenir entre 1 et 10 "
                "caractères, uniquement des lettres "
                "et des chiffres."
            )

        queryset = Bijouterie.objects.filter(
            code__iexact=code
        )

        if self.instance is not None:
            queryset = queryset.exclude(
                pk=self.instance.pk
            )

        if queryset.exists():
            raise serializers.ValidationError(
                "Ce code est déjà utilisé "
                "par une autre bijouterie."
            )

        return code

    # ========================================================
    # VALIDATION DU NINEA
    # ========================================================

    def validate_ninea(self, value):

        ninea = (
            (value or "").strip().upper()
            or None
        )

        if ninea is None:
            return None

        if not re.fullmatch(
            r"[A-Z0-9]+",
            ninea,
        ):
            raise serializers.ValidationError(
                "Le NINEA doit contenir uniquement "
                "des lettres et des chiffres."
            )

        queryset = Bijouterie.objects.filter(
            ninea__iexact=ninea
        )

        if self.instance is not None:
            queryset = queryset.exclude(
                pk=self.instance.pk
            )

        if queryset.exists():
            raise serializers.ValidationError(
                "Ce NINEA est déjà utilisé "
                "par une autre bijouterie."
            )

        return ninea

    # ========================================================
    # NORMALISATION DU RCCM
    # ========================================================

    def validate_rccm(self, value):

        return (
            (value or "").strip().upper()
            or None
        )

    # ========================================================
    # NORMALISATION DU LIEU D'IMMATRICULATION
    # ========================================================

    def validate_lieu_immatriculation_rccm(
        self,
        value,
    ):

        return (
            (value or "").strip()
            or None
        )

    # ========================================================
    # VALIDATION GLOBALE
    # ========================================================

    def validate(self, attrs):

        attrs = super().validate(attrs)

        instance = self.instance

        errors = {}

        # ====================================================
        # RCCM
        # ====================================================

        rccm = attrs.get(
            "rccm",
            getattr(instance, "rccm", None),
        )

        lieu_immatriculation_rccm = attrs.get(
            "lieu_immatriculation_rccm",
            getattr(
                instance,
                "lieu_immatriculation_rccm",
                None,
            ),
        )

        if rccm and not lieu_immatriculation_rccm:

            errors["lieu_immatriculation_rccm"] = (
                "Le lieu d'immatriculation est obligatoire "
                "lorsque le numéro RCCM est renseigné."
            )

        if lieu_immatriculation_rccm and not rccm:

            errors["rccm"] = (
                "Le numéro RCCM est obligatoire "
                "lorsque le lieu d'immatriculation "
                "est renseigné."
            )

        # ====================================================
        # TVA
        # ====================================================

        appliquer_tva = attrs.get(
            "appliquer_tva",
            getattr(
                instance,
                "appliquer_tva",
                False,
            ),
        )

        taux_tva = attrs.get(
            "taux_tva",
            getattr(
                instance,
                "taux_tva",
                None,
            ),
        )

        if appliquer_tva and taux_tva is None:

            errors["taux_tva"] = (
                "Le taux de TVA est obligatoire "
                "lorsque la TVA est activée."
            )

        if taux_tva is not None:

            if not (
                Decimal("0.00")
                <= taux_tva
                <= Decimal("100.00")
            ):
                errors["taux_tva"] = (
                    "Le taux de TVA doit être compris "
                    "entre 0 et 100."
                )

        # ====================================================
        # DÉCLENCHEMENT DES ERREURS
        # ====================================================

        if errors:
            raise serializers.ValidationError(errors)

        return attrs

    # ========================================================
    # CRÉATION
    # ========================================================

    def create(self, validated_data):

        try:

            with transaction.atomic():

                return super().create(
                    validated_data
                )

        except DjangoValidationError as exc:

            raise serializers.ValidationError(
                exc.message_dict
                if hasattr(exc, "message_dict")
                else exc.messages
            ) from exc

        except IntegrityError as exc:

            raise serializers.ValidationError({
                "bijouterie": (
                    "Impossible de créer la bijouterie "
                    "en raison d'un conflit de données."
                )
            }) from exc

    # ========================================================
    # MODIFICATION
    # ========================================================

    def update(self, instance, validated_data):

        try:

            with transaction.atomic():

                instance = (
                    Bijouterie.objects
                    .select_for_update()
                    .get(pk=instance.pk)
                )

                return super().update(
                    instance,
                    validated_data,
                )

        except DjangoValidationError as exc:

            raise serializers.ValidationError(
                exc.message_dict
                if hasattr(exc, "message_dict")
                else exc.messages
            ) from exc

        except IntegrityError as exc:

            raise serializers.ValidationError({
                "bijouterie": (
                    "Impossible de modifier la bijouterie "
                    "en raison d'un conflit de données."
                )
            }) from exc
            

class CategorieSerializer(serializers.ModelSerializer):
    class Meta:
        model = Categorie
        fields = ['id', 'nom', 'image',]


# class TypeSerializer(serializers.ModelSerializer):
    
#     class Meta:
#         model = Type
#         fields = ('id', 'type', 'categorie',)
#         # fields = '__all__'
        
#     def get_categorie(self, obj):
#         categorie = {
#             "id": obj.categorie.id,
#             "nom": obj.categorie.nom,
#             "image": obj.categorie.image.url,
#             "active": obj.categorie.active,
#             "slug": obj.categorie.slug,
#         }
#         return categorie
    
#     def to_representation(self, instance):
#         data = super().to_representation(instance)
#         data['categorie'] = self.get_categorie(instance)
#         return data

class ModeleSerializer(serializers.ModelSerializer):
    # Utilisé pour la création via le nom de catégorie
    categorie = serializers.SlugRelatedField(
        queryset=Categorie.objects.all(),
        slug_field='nom',
        write_only=True
    )
    # Affichage détaillé de la catégorie
    categorie_detail = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = Modele
        fields = ['id', 'modele', 'categorie', 'categorie_detail']

    def get_categorie_detail(self, obj):
        if not obj.categorie:
            return None
        return {
            "id": obj.categorie.id,
            "nom": obj.categorie.nom,
            "image": obj.categorie.image.url if obj.categorie.image else None,
        }

# class ModeleSerializer(serializers.ModelSerializer):
#     class Meta:
#         model = Modele
#         fields = ['id', 'modele', 'categorie']
    
#     def get_categorie(self, obj):
#         if not obj.categorie:
#             return None
#         return {
#             "id": obj.categorie.id,
#             "nom": obj.categorie.nom,
#             "image": obj.categorie.image.url if obj.categorie.image else None,
#         }
    
#     def to_representation(self, instance):
#         data = super().to_representation(instance)
#         data['categorie'] = self.get_categorie(instance)
#         return data


# ============================================================
# EXCEPTION API — PURETE PROTEGEE
# ============================================================

class PureteConflictError(APIException):
    status_code = status.HTTP_409_CONFLICT

    default_detail = (
        "Cette opération est interdite sur une pureté protégée."
    )

    default_code = "purete_protegee"


# ============================================================
# SERIALIZER — PURETE
# ============================================================

class PureteSerializer(serializers.ModelSerializer):
    """
    Serializer du référentiel global des puretés RIO-GOLD.

    Règles métier :
    - Matière obligatoire à la création.
    - Unicité du couple matière / pureté.
    - Protection des puretés initiales.
    - Protection des puretés déjà utilisées.
    """

    class Meta:
        model = Purete

        fields = (
            "id",
            "matiere",
            "purete",
        )

        read_only_fields = (
            "id",
        )

        extra_kwargs = {
            "matiere": {
                "required": True,
            },
            "purete": {
                "required": True,
                "allow_blank": False,
            },
        }

        # Validation personnalisée de l'unicité.
        validators = []

    # ========================================================
    # VALIDATION DE LA PURETE
    # ========================================================

    def validate_purete(self, value):

        value = str(value).strip()

        if not value:
            raise serializers.ValidationError(
                "La pureté est obligatoire."
            )

        return value

    # ========================================================
    # VALIDATION GLOBALE
    # ========================================================

    def validate(self, attrs):

        attrs = super().validate(attrs)

        instance = self.instance

        matiere = attrs.get(
            "matiere",
            getattr(instance, "matiere", None),
        )

        purete = attrs.get(
            "purete",
            getattr(instance, "purete", None),
        )

        # Protection des puretés existantes.
        if instance is not None:

            if (
                instance.matiere != matiere
                or instance.purete != purete
            ):
                try:
                    instance.verifier_protection()

                except PureteProtectedError as exc:
                    raise PureteConflictError(
                        detail=exc.messages[0]
                    ) from exc

        # Vérification de l'unicité.
        queryset = Purete.objects.filter(
            matiere=matiere,
            purete__iexact=purete,
        )

        if instance is not None:
            queryset = queryset.exclude(
                pk=instance.pk
            )

        if queryset.exists():
            raise serializers.ValidationError({
                "purete": (
                    "Cette pureté existe déjà "
                    "pour la matière sélectionnée."
                )
            })

        return attrs

    # ========================================================
    # CREATION
    # ========================================================

    def create(self, validated_data):

        try:
            return super().create(validated_data)

        except PureteProtectedError as exc:
            raise PureteConflictError(
                detail=exc.messages[0]
            ) from exc

        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                exc.message_dict
                if hasattr(exc, "message_dict")
                else exc.messages
            ) from exc

        except IntegrityError as exc:
            raise serializers.ValidationError({
                "purete": (
                    "Impossible de créer cette pureté "
                    "en raison d'un conflit de données."
                )
            }) from exc

    # ========================================================
    # MODIFICATION
    # ========================================================

    def update(self, instance, validated_data):

        try:
            return super().update(
                instance,
                validated_data,
            )

        except PureteProtectedError as exc:
            raise PureteConflictError(
                detail=exc.messages[0]
            ) from exc

        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                exc.message_dict
                if hasattr(exc, "message_dict")
                else exc.messages
            ) from exc

        except IntegrityError as exc:
            raise serializers.ValidationError({
                "purete": (
                    "Impossible de modifier cette pureté "
                    "en raison d'un conflit de données."
                )
            }) from exc


# class MarqueSerializer(serializers.ModelSerializer):
    
#     class Meta:
#         model = Marque
#         # fields = ('id', 'marque', 'prix', 'purete', 'creation_date', 'modification_date')
#         fields = '__all__'
        
    
#     def get_purete(self, obj):
#         modele = {
#             "id": obj.purete.id,
#             "purete": obj.purete.purete,
#         }
#         return modele

    
#     def to_representation(self, instance):
#         data = super().to_representation(instance)
#         data['purete'] = self.get_purete(instance)
#         return data


class MarqueSerializer(serializers.ModelSerializer):
    # Utilisé pour la création via le nom de catégorie
    purete = serializers.SlugRelatedField(
        queryset=Purete.objects.all(),
        slug_field='purete',
        write_only=True
    )
    # Affichage détaillé de la catégorie
    purete_detail = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = Marque
        fields = ['id', 'marque', 'purete', 'purete_detail']
        # fields = ['id', 'marque', 'prix', 'purete', 'purete_detail']
    
    def get_purete_detail(self, obj):
        if not obj.purete:
            return None
        return {
                "id": obj.purete.id,
                "purete": obj.purete.purete
            }


class MarqueListSerializer(serializers.Serializer):
    marque = serializers.CharField()
    puretes = serializers.ListField()


class PuretePrixSerializer(serializers.Serializer):

    purete_id = serializers.IntegerField()

    matiere = serializers.CharField(
        read_only=True,
    )

    purete = serializers.CharField(
        read_only=True,
    )

    prix = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
    )


class MarqueListSerializer(serializers.Serializer):

    marque = serializers.CharField()

    puretes = PuretePrixSerializer(
        many=True,
    )


class PuretePrixInputSerializer(serializers.Serializer):
    purete_id = serializers.IntegerField()
    prix = serializers.DecimalField(max_digits=10, decimal_places=2)

    def validate_prix(self, value):
        """S'assure que le prix est positif ou nul."""
        if value < 0:
            raise serializers.ValidationError("Le prix doit être supérieur ou égal à 0.")
        return value


class MarquePureteSerializer(serializers.Serializer):
    # modele = serializers.CharField(max_length=100)
    marque = serializers.CharField(max_length=100)
    puretes = PuretePrixInputSerializer(many=True)

    # def validate_modele(self, value):
    #     """Nettoie et formate le nom du modèle."""
    #     return value.strip().title()

    def validate_marque(self, value):
        """Nettoie et formate le nom de la marque."""
        return value.strip().title()

    def validate(self, data):
        """Validation globale."""
        if not data.get("puretes"):
            raise serializers.ValidationError({"puretes": "Au moins une pureté est requise."})

        # Vérifie que les purete_id sont uniques dans la requête
        ids = [p["purete_id"] for p in data["puretes"]]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError({"puretes": "Les pureté_id doivent être uniques."})

        return data

#marque purete

class GallerySerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = Gallery
        fields = [
            "id",
            "image_url",
            "active",
            "date",
        ]

    def get_image_url(self, obj):
        if not obj.image:
            return None

        request = self.context.get("request")

        if request:
            return request.build_absolute_uri(obj.image.url)

        return obj.image.url


# ============================================================
# POURCENTAGES OCCASION AUTORISÉS
# ============================================================
class ProduitSerializer(serializers.ModelSerializer):
    """
    Serializer du catalogue Rio-Gold.

    Identité du produit :
        categorie + modele + marque
        + purete + poids + taille

    Fonctionnement :
        - Création : recherche ou création sans doublon.
        - Produit existant : retourne sa référence.
        - Modification : identité non modifiable.
        - Lecture : relations détaillées, prix et galerie.

    L'état neuf/occasion est géré dans ProduitLine.
    """

    # ========================================================
    # 1. IDENTIFIANTS DES RELATIONS
    # ========================================================

    categorie_id = serializers.PrimaryKeyRelatedField(
        queryset=Categorie.objects.all(),
        source="categorie",
        required=True,
    )

    modele_id = serializers.PrimaryKeyRelatedField(
        queryset=Modele.objects.all(),
        source="modele",
        required=False,
        allow_null=True,
    )

    marque_id = serializers.PrimaryKeyRelatedField(
        queryset=Marque.objects.all(),
        source="marque",
        required=True,
    )

    purete_id = serializers.PrimaryKeyRelatedField(
        queryset=Purete.objects.all(),
        source="purete",
        required=True,
    )

    # ========================================================
    # 2. IDENTIFIANTS EN LECTURE
    # ========================================================

    id = serializers.IntegerField(
        read_only=True,
    )

    uuid = serializers.UUIDField(
        read_only=True,
    )

    sku = serializers.CharField(
        read_only=True,
    )

    slug = serializers.SlugField(
        read_only=True,
    )

    # ========================================================
    # 3. DÉTAILS DES RELATIONS
    # ========================================================

    categorie_detail = serializers.SerializerMethodField()

    modele_detail = serializers.SerializerMethodField()

    marque_detail = serializers.SerializerMethodField()

    purete_detail = serializers.SerializerMethodField()

    # ========================================================
    # 4. PRIX DE VENTE AU GRAMME
    # ========================================================

    prix_vente_gramme = serializers.SerializerMethodField()

    # ========================================================
    # 5. URL DU PRODUIT
    # ========================================================

    produit_url = serializers.SerializerMethodField()

    # ========================================================
    # 6. GALERIE
    # ========================================================

    # Lecture des images existantes.
    gallery = GallerySerializer(
        source="produit_gallery",
        many=True,
        read_only=True,
    )

    # Réception des nouvelles images.
    gallery_images = serializers.ListField(
        child=serializers.ImageField(),
        write_only=True,
        required=False,
        allow_empty=True,
    )

    # ========================================================
    # 7. META
    # ========================================================

    class Meta:
        model = Produit

        fields = (
            # Identifiants
            "id",
            "uuid",
            "sku",
            "slug",

            # Relations
            "categorie_id",
            "modele_id",
            "marque_id",
            "purete_id",

            # Caractéristiques
            "poids",
            "taille",
            "matiere",
            "genre",

            # Informations
            "nom",
            "description",
            "image",

            # Informations calculées
            "prix_vente_gramme",
            "produit_url",

            # Galerie
            "gallery",
            "gallery_images",

            # Détails des relations
            "categorie_detail",
            "modele_detail",
            "marque_detail",
            "purete_detail",
        )

        read_only_fields = (
            "id",
            "uuid",
            "sku",
            "slug",
        )

        extra_kwargs = {
            "nom": {
                "required": False,
                "allow_blank": True,
            },
            "description": {
                "required": False,
                "allow_null": True,
                "allow_blank": True,
            },
            "image": {
                "required": False,
                "allow_null": True,
            },
            "taille": {
                "required": False,
                "allow_null": True,
            },
            "matiere": {
                "required": False,
            },
            "genre": {
                "required": False,
            },
        }

    # ========================================================
    # 8. VALIDATION GLOBALE
    # ========================================================

    def validate(self, attrs):
        """
        Vérifie :
        - le poids ;
        - la taille ;
        - la cohérence catégorie / modèle ;
        - l'immuabilité des six caractéristiques.

        La recherche du produit existant est effectuée
        dans create(), et non ici.
        """

        attrs = super().validate(attrs)

        errors = {}

        instance = self.instance

        # ----------------------------------------------------
        # VALEURS EFFECTIVES
        # ----------------------------------------------------

        categorie = attrs.get(
            "categorie",
            getattr(instance, "categorie", None),
        )

        modele = attrs.get(
            "modele",
            getattr(instance, "modele", None),
        )

        marque = attrs.get(
            "marque",
            getattr(instance, "marque", None),
        )

        purete = attrs.get(
            "purete",
            getattr(instance, "purete", None),
        )
        
        matiere = attrs.get(
            "matiere",
            getattr(instance, "matiere", "or"),
        )

        poids = attrs.get(
            "poids",
            getattr(instance, "poids", None),
        )

        taille = attrs.get(
            "taille",
            getattr(instance, "taille", None),
        )

        # ----------------------------------------------------
        # POIDS
        # ----------------------------------------------------

        if poids is not None and poids <= Decimal("0.00"):
            errors["poids"] = (
                "Le poids doit être strictement "
                "supérieur à zéro."
            )

        # ----------------------------------------------------
        # TAILLE
        # ----------------------------------------------------

        if taille is not None and taille < Decimal("0.00"):
            errors["taille"] = (
                "La taille ne peut pas être négative."
            )

        # ----------------------------------------------------
        # COHÉRENCE CATÉGORIE / MODÈLE
        # ----------------------------------------------------

        if categorie is not None and modele is not None:

            if modele.categorie_id != categorie.pk:
                errors["modele_id"] = (
                    "Le modèle sélectionné n'appartient "
                    "pas à la catégorie du produit."
                )
        
        
        # ----------------------------------------------------
        # COHERENCE MATIERE / PURETE
        # ----------------------------------------------------

        if purete is not None and matiere in ("or", "argent"):

            if purete.matiere != matiere:

                errors["purete_id"] = (
                    "La pureté sélectionnée ne correspond pas "
                    "à la matière du produit."
                )
        
        
        # ----------------------------------------------------
        # PROTECTION DE L'IDENTITÉ EN MODIFICATION
        # ----------------------------------------------------

        if instance is not None:

            valeurs_actuelles = (
                instance.categorie_id,
                instance.modele_id,
                instance.marque_id,
                instance.purete_id,
                instance.poids,
                instance.taille,
            )

            valeurs_nouvelles = (
                categorie.pk if categorie else None,
                modele.pk if modele else None,
                marque.pk if marque else None,
                purete.pk if purete else None,
                poids,
                taille,
            )

            if valeurs_actuelles != valeurs_nouvelles:
                errors["produit"] = (
                    "Impossible de modifier les six "
                    "caractéristiques d'identification "
                    "d'un produit existant. "
                    "Veuillez créer une nouvelle "
                    "référence catalogue."
                )

        if errors:
            raise serializers.ValidationError(errors)

        return attrs

    # ========================================================
    # 9. CRÉATION OU RÉCUPÉRATION
    # ========================================================

    def create(self, validated_data):
        """
        Création d'un produit avec ses images.

        Si le produit existe déjà :
        - retourne le produit existant ;
        - ne crée aucun doublon ;
        - ne modifie pas sa galerie.
        """

        data = validated_data.copy()

        # Extraire les images de la galerie.
        gallery_images = data.pop(
            "gallery_images",
            [],
        )

        # Extraire les relations.
        categorie = data.pop("categorie")
        modele = data.pop("modele", None)
        marque = data.pop("marque")
        purete = data.pop("purete")

        poids = data.pop("poids")
        taille = data.pop("taille", None)

        try:
            with transaction.atomic():

                # Création ou récupération du produit.
                produit, created = (
                    Produit.get_or_create_catalogue(
                        categorie_id=categorie.pk,
                        modele_id=(
                            modele.pk if modele else None
                        ),
                        marque_id=marque.pk,
                        purete_id=purete.pk,
                        poids=poids,
                        taille=taille,
                        **data,
                    )
                )

                # Enregistrer la galerie uniquement
                # si le produit vient d'être créé.
                if created:
                    for image in gallery_images:
                        Gallery.objects.create(
                            produit=produit,
                            image=image,
                            active=True,
                        )

        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                exc.message_dict
                if hasattr(exc, "message_dict")
                else exc.messages
            )

        except IntegrityError:
            raise serializers.ValidationError({
                "produit": (
                    "Impossible d'enregistrer le produit "
                    "en raison d'un conflit d'unicité. "
                    "Veuillez réessayer ou vérifier "
                    "les références existantes."
                )
            })

        self.produit_created = created

        return produit

        # ========================================================
    # 10. MISE À JOUR
    # ========================================================

    def update(self, instance, validated_data):
        """
        Met à jour les informations du produit.

        Les nouvelles images sont ajoutées à la galerie.
        Les anciennes images sont conservées.

        Les six caractéristiques d'identification
        restent protégées par validate().
        """

        data = validated_data.copy()

        # Extraire les nouvelles images.
        gallery_images = data.pop(
            "gallery_images",
            [],
        )

        try:
            with transaction.atomic():

                # Mettre à jour le produit.
                produit = super().update(
                    instance,
                    data,
                )

                # Ajouter les nouvelles images.
                for image in gallery_images:
                    Gallery.objects.create(
                        produit=produit,
                        image=image,
                        active=True,
                    )

                # Actualiser le cache des relations.
                if hasattr(
                    produit,
                    "_prefetched_objects_cache",
                ):
                    produit._prefetched_objects_cache.pop(
                        "produit_gallery",
                        None,
                    )

                return produit

        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                exc.message_dict
                if hasattr(exc, "message_dict")
                else exc.messages
            )

        except IntegrityError:
            raise serializers.ValidationError({
                "produit": (
                    "Impossible de mettre à jour "
                    "le produit en raison d'un "
                    "conflit d'unicité."
                )
            })


    # ========================================================
    # 11. DÉTAIL CATÉGORIE
    # ========================================================

    def get_categorie_detail(self, obj):
        if not obj.categorie_id:
            return None

        return {
            "id": obj.categorie.id,
            "nom": obj.categorie.nom,
        }

    # ========================================================
    # 12. DÉTAIL MODÈLE
    # ========================================================

    def get_modele_detail(self, obj):
        if not obj.modele_id:
            return None

        return {
            "id": obj.modele.id,
            "modele": obj.modele.modele,
        }

    # ========================================================
    # 13. DÉTAIL MARQUE
    # ========================================================

    def get_marque_detail(self, obj):
        if not obj.marque_id:
            return None

        return {
            "id": obj.marque.id,
            "marque": obj.marque.marque,
        }

    # ========================================================
    # 14. DÉTAIL PURETÉ
    # ========================================================

    def get_purete_detail(self, obj):

        if not obj.purete_id:
            return None

        return {
            "id": obj.purete.id,
            "matiere": obj.purete.matiere,
            "purete": obj.purete.purete,
        }

    # ========================================================
    # 15. URL DU PRODUIT
    # ========================================================

    def get_produit_url(self, obj):
        return obj.produit_url

    # ========================================================
    # 16. PRIX DE VENTE AU GRAMME
    # ========================================================

    def get_prix_vente_gramme(self, obj):
        """
        Récupère le prix de vente au gramme
        depuis MarquePurete.
        """

        if not obj.marque_id or not obj.purete_id:
            return None

        tarif = (
            MarquePurete.objects
            .filter(
                marque_id=obj.marque_id,
                purete_id=obj.purete_id,
            )
            .first()
        )

        if tarif is None:
            return None

        prix = getattr(
            tarif,
            "prix",
            None,
        )

        if prix is None:
            return None

        return str(prix)


# ============================================================
# SERIALIZER POUR LA DOCUMENTATION SWAGGER
# ============================================================

class ProduitSwaggerSerializer(ProduitSerializer):
    """
    Serializer réservé à la documentation Swagger 2.0.

    La liste des fichiers gallery_images est exclue
    du schéma, mais reste disponible dans l'API réelle.
    """

    gallery_images = None

    class Meta(ProduitSerializer.Meta):
        fields = tuple(
            field
            for field in ProduitSerializer.Meta.fields
            if field != "gallery_images"
        )


class ProduitRechercheSerializer(serializers.ModelSerializer):
    categorie_id = serializers.IntegerField(read_only=True)
    categorie_nom = serializers.CharField(
        source="categorie.nom",
        read_only=True,
    )

    modele_id = serializers.IntegerField(read_only=True)
    modele_nom = serializers.CharField(
        source="modele.modele",
        read_only=True,
        allow_null=True,
    )

    marque_id = serializers.IntegerField(read_only=True)
    marque_nom = serializers.CharField(
        source="marque.marque",
        read_only=True,
    )

    purete_id = serializers.IntegerField(read_only=True)
    purete_nom = serializers.CharField(
        source="purete.purete",
        read_only=True,
    )
    purete_matiere = serializers.CharField(
        source="purete.matiere",
        read_only=True,
    )

    class Meta:
        model = Produit

        fields = [
            "id",
            "uuid",
            "sku",
            "nom",
            "categorie_id",
            "categorie_nom",
            "modele_id",
            "modele_nom",
            "marque_id",
            "marque_nom",
            "purete_id",
            "purete_nom",
            "purete_matiere",
            "poids",
            "taille",
            "matiere",
            "genre",
            "image",
        ]

        read_only_fields = fields
        

# class HistoriquePrixSerializer(serializers.ModelSerializer):
#     marque = MarqueSerializer()

#     class Meta:
#         model = MarquePuretePrixHistory
#         fields = '__all__'


class MarquePuretePrixUpdateItemSerializer(
    serializers.Serializer
):

    marque = serializers.CharField(
        label="Nom de la marque",
    )

    purete_id = serializers.PrimaryKeyRelatedField(
        queryset=Purete.objects.all(),
        source="purete",
        label="Identifiant de la pureté",
    )

    prix = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.00"),
        label="Prix journalier",
    )

    def validate_marque(self, value):

        value = (value or "").strip()

        if not value:
            raise serializers.ValidationError(
                "La marque est obligatoire."
            )

        return value

# class CommercialSettingsSerializer(serializers.Serializer):
#     bijouterie_id = serializers.IntegerField(
#         label="ID de la bijouterie",
#         help_text="Identifiant de la bijouterie à configurer",
#     )

#     appliquer_tva = serializers.BooleanField(
#         required=False,
#         label="Activer TVA",
#         help_text="Active ou désactive l'application de la TVA pour la bijouterie",
#     )

#     taux_tva = serializers.DecimalField(
#         max_digits=5,
#         decimal_places=2,
#         required=False,
#         allow_null=True,
#         label="Taux TVA (%)",
#         help_text="Taux de TVA à appliquer (ex: 18.00). Ignoré si TVA désactivée.",
#     )

#     prix_marque_purete = MarquePuretePrixUpdateItemSerializer(
#         many=True,
#         required=False,
#         label="Liste des prix journaliers",
#         help_text="Liste des prix à mettre à jour pour chaque combinaison marque/pureté"
#     )

#     def validate_taux_tva(self, value):
#         if value is None:
#             return value
#         if value < 0:
#             raise serializers.ValidationError("Le taux TVA ne peut pas être négatif.")
#         if value > 100:
#             raise serializers.ValidationError("Le taux TVA ne peut pas dépasser 100%.")
#         return value

#     def validate(self, attrs):
#         appliquer_tva = attrs.get("appliquer_tva")
#         taux_tva = attrs.get("taux_tva")

#         if appliquer_tva is True and taux_tva is None:
#             raise serializers.ValidationError({
#                 "taux_tva": "Le taux TVA est requis lorsque la TVA est activée."
#             })

#         return attrs 


class MarquePuretePrixHistorySerializer(serializers.ModelSerializer):
    marque_nom = serializers.CharField(source="marque.marque", read_only=True)
    purete_nom = serializers.CharField(source="purete.purete", read_only=True)
    purete_matiere = serializers.CharField(
        source="purete.matiere",
        read_only=True,
    )
    bijouterie_nom = serializers.CharField(source="bijouterie.nom", read_only=True)
    modifier_par_username = serializers.CharField(source="modifier_par.username", read_only=True)

    class Meta:
        model = MarquePuretePrixHistory
        fields = [
            "id",
            "marque_purete",
            "marque",
            "marque_nom",
            "purete",
            "purete_nom",
            "purete",
            "purete_nom",
            "purete_matiere",
            "bijouterie",
            "bijouterie_nom",
            "ancien_prix",
            "nouveau_prix",
            "modifier_par",
            "modifier_par_username",
            "date_modification",
            "source",
            "note",
        ]
    

class MarquePuretePrixEvolutionPointSerializer(serializers.Serializer):
    date = serializers.DateTimeField(format="%Y-%m-%d %H:%M:%S")
    prix = serializers.DecimalField(max_digits=12, decimal_places=2)

# class MarquePuretePrixEvolutionPointSerializer(serializers.Serializer):
#     date = serializers.DateTimeField()
#     prix = serializers.DecimalField(max_digits=14, decimal_places=2)
#     marque = serializers.CharField(required=False)
#     purete = serializers.CharField(required=False)
#     source = serializers.CharField(required=False, allow_null=True)
    
# pour le backend/bijouteries.py
class BijouterieMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = Bijouterie
        fields = [
            "id",
            "nom",
        ]
        read_only_fields = fields
        
        
# ============================================================
# LISTE DES PRODUITS — STOCKS ET VENTES ANNUELLES
# ============================================================

class ProduitListSerializer(ProduitSerializer):
    """
    Serializer de consultation des produits.

    Admin / Manager :
        - stock_magasin
        - stock_vendeur
        - stock_ecommerce
        - stock_total
        - quantite_vendue_annee
        - annee

    Vendeur :
        - stock_disponible
        - quantite_vendue_annee
        - annee

    Les images et les caractéristiques du produit
    sont héritées de ProduitSerializer.
    """

    # ========================================================
    # STOCKS ADMINISTRATEUR / MANAGER
    # ========================================================

    stock_magasin = serializers.IntegerField(
        read_only=True,
    )

    stock_vendeur = serializers.IntegerField(
        read_only=True,
    )

    stock_ecommerce = serializers.IntegerField(
        read_only=True,
    )

    stock_total = serializers.IntegerField(
        read_only=True,
    )

    # ========================================================
    # STOCK PERSONNEL DU VENDEUR
    # ========================================================

    stock_disponible = serializers.IntegerField(
        read_only=True,
    )

    # ========================================================
    # VENTES ANNUELLES
    # ========================================================

    quantite_vendue_annee = serializers.IntegerField(
        read_only=True,
    )

    annee = serializers.IntegerField(
        read_only=True,
    )

    # ========================================================
    # EXCLUSION DES CHAMPS D'ÉCRITURE
    # ========================================================

    gallery_images = None

    # ========================================================
    # META
    # ========================================================

    class Meta(ProduitSerializer.Meta):

        fields = tuple(
            field
            for field in ProduitSerializer.Meta.fields
            if field != "gallery_images"
        ) + (
            "stock_magasin",
            "stock_vendeur",
            "stock_ecommerce",
            "stock_total",
            "stock_disponible",
            "quantite_vendue_annee",
            "annee",
        )

        read_only_fields = fields

    # ========================================================
    # AFFICHAGE SELON LE RÔLE
    # ========================================================

    def get_fields(self):

        fields = super().get_fields()

        is_manager_view = self.context.get(
            "is_manager_view",
            False,
        )

        if is_manager_view is True:

            fields.pop(
                "stock_disponible",
                None,
            )

        else:

            for field in (
                "stock_magasin",
                "stock_vendeur",
                "stock_ecommerce",
                "stock_total",
            ):
                fields.pop(field, None)

        return fields
    
    

# ============================================================
# VALIDATION DES FILTRES DE LA LISTE DES PRODUITS
# ============================================================

class ProduitListFilterSerializer(serializers.Serializer):
    """
    Validation des paramètres de consultation
    de la liste des produits.

    Filtres disponibles :
        - search
        - marque_id
        - bijouterie_id
        - annee

    Les restrictions liées aux rôles et aux bijouteries
    autorisées sont contrôlées dans ProduitListAPIView.
    """

    search = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=255,
        trim_whitespace=True,
    )

    marque_id = serializers.IntegerField(
        required=False,
        min_value=1,
        max_value=9223372036854775807,
    )

    bijouterie_id = serializers.IntegerField(
        required=False,
        min_value=1,
        max_value=9223372036854775807,
    )

    annee = serializers.IntegerField(
        required=False,
        min_value=1,
    )

    # ========================================================
    # VALIDATION DE L'ANNÉE
    # ========================================================

    def validate_annee(self, value):

        annee_actuelle = timezone.localdate().year

        if value > annee_actuelle:
            raise serializers.ValidationError(
                "L'année ne peut pas être supérieure "
                "à l'année en cours."
            )

        return value