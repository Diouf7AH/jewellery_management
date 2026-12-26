# reparation/serializers.py

from __future__ import annotations

import json
from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from reparation.models import PaiementReparation, Reparation, ReparationBijou
from reparation.services.reparation_service import creer_reparation

# ============================================================
# BIJOU — LECTURE
# ============================================================

class ReparationBijouSerializer(serializers.ModelSerializer):

    class Meta:

        model = ReparationBijou

        fields = [
            "id",
            "numero_ligne",
            "description_bijou",
            "prix_reparation",
        ]

        read_only_fields = fields

# ============================================================
# BIJOU — CRÉATION
# ============================================================

class ReparationBijouCreateSerializer(serializers.Serializer):

    description_bijou = serializers.CharField(
        allow_blank=False,
        trim_whitespace=True,
    )

    prix_reparation = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )

    def to_internal_value(self, data):

        if isinstance(data, dict) and "photo" in data:

            raise serializers.ValidationError({
                "photo": (
                    "La photo doit être renseignée "
                    "au niveau du dossier."
                )
            })

        return super().to_internal_value(data)
    
# ============================================================
# 3. PAIEMENT — LECTURE
# ============================================================

class PaiementReparationSerializer(serializers.ModelSerializer):

    mode_paiement = serializers.CharField(
        source="mode_paiement.code",
        read_only=True,
    )

    reference = serializers.SerializerMethodField()

    class Meta:
        model = PaiementReparation

        fields = [
            "id",
            "mode_paiement",
            "montant_paye",
            "reference",
            "date_paiement",
        ]

        read_only_fields = fields

    # ========================================================
    # PROTECTION DES INFORMATIONS DU COMPTE DÉPÔT
    # ========================================================

    def get_reference(self, obj):

        if obj.mode_paiement.code == "depot":
            return None

        return obj.reference


# ============================================================
# RÉPARATION ET NETTOYAGE — LISTE DES DOSSIERS
# ============================================================

class ReparationListSerializer(serializers.ModelSerializer):

    bijouterie_nom = serializers.CharField(
        source="bijouterie.nom",
        read_only=True,
    )

    created_by_nom_complet = serializers.SerializerMethodField()

    nombre_bijoux = serializers.SerializerMethodField()

    recu_paiement_disponible = serializers.SerializerMethodField()

    class Meta:

        model = Reparation

        fields = [
            "id",
            "uuid",
            "numero_reparation",
            "type_prestation",
            "bijouterie",
            "bijouterie_nom",
            "client",
            "vendeur",

            # Créateur réel de la prestation.
            "created_by",
            "created_by_nom_complet",

            "nombre_bijoux",
            "prix_convenu",
            "date_depot",
            "date_prevue",
            "statut",
            "recu_paiement_disponible",
        ]

        read_only_fields = fields

    # ========================================================
    # NOM COMPLET DU CRÉATEUR
    # ========================================================

    def get_created_by_nom_complet(self, obj):

        utilisateur = obj.created_by

        if utilisateur is None:

            return None

        prenom = (
            getattr(utilisateur, "first_name", "")
            or getattr(utilisateur, "prenom", "")
            or ""
        ).strip()

        nom = (
            getattr(utilisateur, "last_name", "")
            or getattr(utilisateur, "nom", "")
            or ""
        ).strip()

        nom_complet = f"{prenom} {nom}".strip()

        return nom_complet or None

    # ========================================================
    # NOMBRE DE BIJOUX
    # ========================================================

    def get_nombre_bijoux(self, obj):
        """
        Pour un nettoyage, une seule ligne descriptive
        peut représenter plusieurs bijoux.
        """

        if (
            obj.type_prestation
            == Reparation.TypePrestation.NETTOYAGE
        ):

            return None

        return obj.bijoux.count()

    # ========================================================
    # DISPONIBILITÉ DU REÇU DE PAIEMENT
    # ========================================================

    def get_recu_paiement_disponible(self, obj):

        if obj.statut != Reparation.Statut.PRET_PAYE:

            return False

        try:

            paiement = obj.paiement

        except PaiementReparation.DoesNotExist:

            return False

        return (
            obj.prix_convenu > Decimal("0.00")
            and paiement.montant_paye == obj.prix_convenu
        )


# ============================================================
# RÉPARATION ET NETTOYAGE — DÉTAIL COMPLET
# ============================================================

class ReparationDetailSerializer(ReparationListSerializer):

    bijoux = ReparationBijouSerializer(
        many=True,
        read_only=True,
    )

    photo = serializers.ImageField(
        read_only=True,
    )

    paiement = PaiementReparationSerializer(
        read_only=True,
        default=None,
    )

    montant_total_bijoux = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        read_only=True,
    )

    class Meta(ReparationListSerializer.Meta):

        fields = ReparationListSerializer.Meta.fields + [
            "bijoux",
            "photo",
            "montant_total_bijoux",
            "paiement",
        ]

        read_only_fields = fields


# ============================================================
# CLIENT — CRÉATION
# ============================================================

# ============================================================
# CLIENT — CRÉATION
# ============================================================

class ReparationClientCreateSerializer(serializers.Serializer):

    prenom = serializers.CharField(
        max_length=100,
        allow_blank=False,
        trim_whitespace=True,
    )

    nom = serializers.CharField(
        max_length=100,
        allow_blank=False,
        trim_whitespace=True,
    )

    telephone = serializers.CharField(
        max_length=20,
        allow_blank=False,
        trim_whitespace=True,
    )

# ============================================================
# CRÉATION D'UN NETTOYAGE OU D'UNE RÉPARATION
# ============================================================

class ReparationCreateSerializer(serializers.Serializer):

    type_prestation = serializers.ChoiceField(
        choices=Reparation.TypePrestation.choices,
    )

    bijouterie_id = serializers.IntegerField(
        min_value=1,
        required=False,
    )

    vendeur_id = serializers.IntegerField(
        min_value=1,
        required=False,
    )

    client_id = serializers.IntegerField(
        min_value=1,
        required=False,
    )

    client = ReparationClientCreateSerializer(
        required=False,
    )

    date_prevue = serializers.DateField(
        required=False,
        allow_null=True,
    )

    # Une seule photo globale.

    photo = serializers.ImageField(
        required=False,
        allow_null=True,
    )

    bijoux = ReparationBijouCreateSerializer(
        many=True,
        allow_empty=False,
    )

    # ========================================================
    # VALIDATION DE LA PHOTO
    # ========================================================

    def validate_photo(self, value):

        if value is None:

            return value

        if value.size > 5 * 1024 * 1024:

            raise serializers.ValidationError(
                "La photo ne doit pas dépasser 5 Mo."
            )

        if getattr(value.image, "format", None) not in (
            "JPEG",
            "PNG",
            "WEBP",
        ):

            raise serializers.ValidationError(
                "Formats autorisés : JPEG, PNG et WebP."
            )

        return value

    # ========================================================
    # VALIDATION DU DOSSIER
    # ========================================================

    def validate(self, attrs):

        client_id = attrs.get("client_id")
        client = attrs.get("client")

        # Client existant ou nouveau client.

        if client_id is None and client is None:

            raise serializers.ValidationError({
                "client": (
                    "Veuillez sélectionner un client existant "
                    "ou renseigner un nouveau client."
                )
            })

        if client_id is not None and client is not None:

            raise serializers.ValidationError({
                "client": (
                    "Veuillez fournir client_id ou client, "
                    "mais pas les deux."
                )
            })

        type_prestation = attrs["type_prestation"]
        bijoux = attrs["bijoux"]

        # Nettoyage : une seule ligne descriptive.

        if (
            type_prestation
            == Reparation.TypePrestation.NETTOYAGE
            and len(bijoux) != 1
        ):

            raise serializers.ValidationError({
                "bijoux": (
                    "Un nettoyage doit contenir "
                    "une seule ligne descriptive."
                )
            })

        # Calcul du montant total.

        total = sum(
            (
                bijou["prix_reparation"]
                for bijou in bijoux
            ),
            Decimal("0.00"),
        )

        if not (
            Decimal("0.00")
            < total
            < Decimal("1000000000000")
        ):

            raise serializers.ValidationError({
                "bijoux": (
                    "Le montant total est invalide."
                )
            })

        return attrs

    # ============================================================
    # CRÉATION DU DOSSIER
    # ============================================================

    def create(self, validated_data):

        request = self.context.get("request")

        if request is None:

            raise serializers.ValidationError(
                "Le contexte de la requête est obligatoire."
            )

        try:

            return creer_reparation(

                type_prestation=validated_data[
                    "type_prestation"
                ],

                bijouterie_id=validated_data.get(
                    "bijouterie_id"
                ),

                vendeur_id=validated_data.get(
                    "vendeur_id"
                ),

                client_id=validated_data.get(
                    "client_id"
                ),

                client_data=validated_data.get(
                    "client"
                ),

                date_prevue=validated_data.get(
                    "date_prevue"
                ),

                photo=validated_data.get(
                    "photo"
                ),

                bijoux_data=validated_data["bijoux"],

                user=request.user,
            )

        except DjangoValidationError as exc:

            if hasattr(exc, "message_dict"):

                raise serializers.ValidationError(
                    exc.message_dict
                ) from exc

            raise serializers.ValidationError(
                exc.messages
            ) from exc


# ============================================================
# TRAITEMENT JSON ET MULTIPART
# ============================================================

def get_reparation_create_data(request):
    """
    JSON :
        Création d'un dossier sans fichier.

    Multipart :
        data : informations du dossier au format JSON.
        photo : une seule photo globale facultative.
    """

    content_type = (
        request.content_type or ""
    ).split(";", 1)[0].strip().lower()

    # ========================================================
    # 1. REQUÊTE JSON
    # ========================================================

    if content_type != "multipart/form-data":

        return request.data

    # ========================================================
    # 2. RÉCUPÉRATION DES DONNÉES MULTIPART
    # ========================================================

    form = request.data

    valeurs = form.getlist("data")

    if (
        len(valeurs) != 1
        or not isinstance(valeurs[0], str)
    ):

        raise serializers.ValidationError({
            "data": (
                "Un seul champ data contenant "
                "le JSON est obligatoire."
            )
        })

    # ========================================================
    # 3. CONVERSION DU JSON
    # ========================================================

    try:

        data = json.loads(valeurs[0])

    except (TypeError, ValueError) as exc:

        raise serializers.ValidationError({
            "data": "Les données JSON sont invalides."
        }) from exc

    if not isinstance(data, dict):

        raise serializers.ValidationError({
            "data": "Un objet JSON est attendu."
        })

    # ========================================================
    # 4. VÉRIFICATION DES CHAMPS AUTORISÉS
    # ========================================================

    if set(form.keys()) - {"data", "photo"}:

        raise serializers.ValidationError({
            "data": (
                "Seuls les champs multipart "
                "data et photo sont autorisés."
            )
        })

    if data.get("photo") is not None:

        raise serializers.ValidationError({
            "photo": (
                "Envoyez la photo comme fichier multipart."
            )
        })

    # ========================================================
    # 5. RÉCUPÉRATION DE LA PHOTO GLOBALE
    # ========================================================

    if "photo" in form:

        fichiers = request.FILES.getlist("photo")

        if (
            len(fichiers) != 1
            or len(form.getlist("photo")) != 1
        ):

            raise serializers.ValidationError({
                "photo": (
                    "Une seule photo globale est autorisée."
                )
            })

        data["photo"] = fichiers[0]

    # ========================================================
    # 6. RETOURNER LES DONNÉES
    # ========================================================

    return data


# ============================================================
# 7. PAIEMENT — UNE SEULE LIGNE
# ============================================================

class PaiementReparationLigneSerializer(serializers.Serializer):

    mode_paiement = serializers.CharField(
        max_length=50,
    )

    montant_paye = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )

    numero_compte_depot = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )

    reference = serializers.CharField(
        max_length=150,
        required=False,
        allow_blank=True,
        default="",
    )


# ============================================================
# 8. PAIEMENT INTÉGRAL — NETTOYAGE ET RÉPARATION
# ============================================================

class PaiementReparationCreateSerializer(serializers.Serializer):

    lignes = PaiementReparationLigneSerializer(
        many=True,
        allow_empty=False,
    )

    idempotency_key = serializers.UUIDField()

    # ========================================================
    # VALIDATION DES LIGNES DE PAIEMENT
    # ========================================================

    def validate_lignes(self, value):

        # ====================================================
        # 1. UN SEUL MODE DE PAIEMENT
        # ====================================================

        if len(value) != 1:

            raise serializers.ValidationError(
                "Le paiement d'une prestation de "
                "nettoyage ou de réparation doit utiliser "
                "exactement un seul mode de paiement."
            )

        ligne = value[0]

        mode_paiement = ligne["mode_paiement"]

        numero_compte = ligne.get(
            "numero_compte_depot",
            "",
        )

        # ====================================================
        # 2. PAIEMENT PAR COMPTE DÉPÔT
        # ====================================================

        if mode_paiement == "depot":

            if not numero_compte:

                raise serializers.ValidationError(
                    "Le numéro de compte dépôt "
                    "est obligatoire."
                )

        # ====================================================
        # 3. AUTRES MODES DE PAIEMENT
        # ====================================================

        elif numero_compte:

            raise serializers.ValidationError(
                "Le numéro de compte dépôt ne doit "
                "être renseigné que pour un paiement "
                "par compte dépôt."
            )

        return value
