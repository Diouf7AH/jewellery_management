# reparation/serializers.py

from __future__ import annotations

from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from reparation.models import PaiementReparation, Reparation, ReparationBijou
from reparation.services.reparation_service import creer_reparation

# ============================================================
# 1. BIJOU D'UNE RÉPARATION — LECTURE
# ============================================================

class ReparationBijouSerializer(serializers.ModelSerializer):

    class Meta:
        model = ReparationBijou

        fields = [
            "id",
            "numero_ligne",
            "type_bijou",
            "description_bijou",
            "poids",
            "purete",
            "etat_reception",
            "travail_demande",
            "prix_reparation",
        ]

        read_only_fields = fields


# ============================================================
# 2. LIGNE DE RÉPARATION OU DE NETTOYAGE — CRÉATION
# ============================================================

class ReparationBijouCreateSerializer(serializers.Serializer):

    type_bijou = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        default="",
    )

    description_bijou = serializers.CharField(
        allow_blank=False,
        trim_whitespace=True,
    )

    poids = serializers.DecimalField(
        max_digits=12,
        decimal_places=3,
        required=False,
        allow_null=True,
    )

    purete = serializers.CharField(
        max_length=30,
        required=False,
        allow_blank=True,
        default="",
    )

    etat_reception = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )

    travail_demande = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )

    prix_reparation = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )

    # ========================================================
    # VALIDATION DU POIDS
    # ========================================================

    def validate_poids(self, value):

        if value is not None and value <= 0:

            raise serializers.ValidationError(
                "Le poids doit être supérieur à zéro."
            )

        return value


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
# 4. RÉPARATION ET NETTOYAGE — LISTE DES DOSSIERS
# ============================================================

class ReparationListSerializer(serializers.ModelSerializer):

    bijouterie_nom = serializers.CharField(
        source="bijouterie.nom",
        read_only=True,
    )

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
            "nombre_bijoux",
            "prix_convenu",
            "date_depot",
            "date_prevue",
            "statut",
            "recu_paiement_disponible",
        ]

        read_only_fields = fields

    # ========================================================
    # NOMBRE DE BIJOUX
    # ========================================================

    def get_nombre_bijoux(self, obj):
        """
        Retourne le nombre de bijoux pour une réparation.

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
        """
        Le reçu est disponible uniquement lorsque :

        - Le dossier possède le statut PRET_PAYE.
        - Un paiement est enregistré.
        - Le montant payé correspond au prix convenu.

        Les permissions d'accès au reçu sont contrôlées
        dans les vues API.
        """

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
# 5. RÉPARATION ET NETTOYAGE — DÉTAIL COMPLET
# ============================================================

class ReparationDetailSerializer(ReparationListSerializer):

    bijoux = ReparationBijouSerializer(
        many=True,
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
            "montant_total_bijoux",
            "paiement",
        ]

        read_only_fields = fields


class ReparationClientCreateSerializer(serializers.Serializer):

    prenom = serializers.CharField(
        allow_blank=False,
        trim_whitespace=True,
    )

    nom = serializers.CharField(
        allow_blank=False,
        trim_whitespace=True,
    )

    telephone = serializers.CharField(
        allow_blank=False,
        trim_whitespace=True,
    )


# ============================================================
# 6. CRÉATION D'UN DOSSIER DE RÉPARATION OU DE NETTOYAGE
# ============================================================

# ============================================================
# CLIENT — CRÉATION POUR UNE PRESTATION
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

class ReparationCreateSerializer(serializers.Serializer):

    type_prestation = serializers.ChoiceField(
        choices=Reparation.TypePrestation.choices,
    )

    bijouterie_id = serializers.IntegerField(
        min_value=1,
    )

    client_id = serializers.IntegerField(
        min_value=1,
        required=False,
    )

    client = ReparationClientCreateSerializer(
        required=False,
    )

    vendeur_id = serializers.IntegerField(
        min_value=1,
    )

    date_prevue = serializers.DateField(
        required=False,
        allow_null=True,
    )

    bijoux = ReparationBijouCreateSerializer(
        many=True,
        allow_empty=False,
    )

    # ========================================================
    # VALIDATION DES DONNÉES
    # ========================================================

    def validate(self, attrs):

        client_id = attrs.get("client_id")
        client = attrs.get("client")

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

        # ====================================================
        # 1. NETTOYAGE
        # ====================================================

        if (
            type_prestation
            == Reparation.TypePrestation.NETTOYAGE
        ):

            if len(bijoux) != 1:

                raise serializers.ValidationError({
                    "bijoux": (
                        "Un nettoyage doit contenir "
                        "une seule ligne descriptive."
                    )
                })

            ligne = bijoux[0]

            erreurs = {}

            # ------------------------------------------------
            # Champs interdits pour un nettoyage
            # ------------------------------------------------

            for champ in (
                "type_bijou",
                "purete",
                "etat_reception",
            ):

                if ligne.get(champ):

                    erreurs[champ] = (
                        "Ce champ ne doit pas être "
                        "renseigné pour un nettoyage."
                    )

            # ------------------------------------------------
            # Le poids ne doit pas être renseigné
            # ------------------------------------------------

            if ligne.get("poids") is not None:

                erreurs["poids"] = (
                    "Le poids ne doit pas être "
                    "renseigné pour un nettoyage."
                )

            # ------------------------------------------------
            # Travail demandé
            # ------------------------------------------------

            if ligne.get("travail_demande") not in (
                "",
                "Nettoyage",
            ):

                erreurs["travail_demande"] = (
                    "Le travail demandé doit être Nettoyage."
                )

            # ------------------------------------------------
            # Retourner les erreurs
            # ------------------------------------------------

            if erreurs:

                raise serializers.ValidationError({
                    "bijoux": [erreurs]
                })

            # ------------------------------------------------
            # Affectation automatique du travail demandé
            # ------------------------------------------------

            ligne["travail_demande"] = "Nettoyage"

        # ====================================================
        # 2. RÉPARATION
        # ====================================================

        elif (
            type_prestation
            == Reparation.TypePrestation.REPARATION
        ):

            erreurs_bijoux = []

            for bijou in bijoux:

                erreurs = {}

                champs_obligatoires = (
                    "type_bijou",
                    "purete",
                    "etat_reception",
                    "travail_demande",
                )

                # --------------------------------------------
                # Vérifier les champs obligatoires
                # --------------------------------------------

                for champ in champs_obligatoires:

                    if not bijou.get(champ):

                        erreurs[champ] = (
                            "Ce champ est obligatoire "
                            "pour une réparation."
                        )

                # --------------------------------------------
                # Vérifier le poids
                # --------------------------------------------

                if bijou.get("poids") is None:

                    erreurs["poids"] = (
                        "Le poids est obligatoire "
                        "pour une réparation."
                    )

                erreurs_bijoux.append(erreurs)

            # ------------------------------------------------
            # Retourner les erreurs de chaque bijou
            # ------------------------------------------------

            if any(erreurs_bijoux):

                raise serializers.ValidationError({
                    "bijoux": erreurs_bijoux
                })

        # ====================================================
        # 3. VÉRIFICATION DU MONTANT TOTAL
        # ====================================================

        total = sum(
            (
                bijou["prix_reparation"]
                for bijou in bijoux
            ),
            Decimal("0.00"),
        )

        if total <= Decimal("0.00"):

            raise serializers.ValidationError({
                "bijoux": (
                    "Le montant total doit être positif."
                )
            })

        return attrs

    # ========================================================
    # CRÉATION DU DOSSIER
    # ========================================================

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
            bijouterie_id=validated_data[
                "bijouterie_id"
            ],
            client_id=validated_data.get(
                "client_id"
            ),
            client_data=validated_data.get(
                "client"
            ),
            vendeur_id=validated_data[
                "vendeur_id"
            ],
            date_prevue=validated_data.get(
                "date_prevue"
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
