# sale/serializers.py
from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import models
from django.db.models import Sum
from rest_framework import serializers

from backend.permissions import (ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER,
                                 ROLE_VENDOR, get_role_name)
from backend.utils.telephone import normaliser_telephone
from purchase.services.qr_code_service import (MAX_PRODUIT_LINE_ID,
                                               decode_qr_content)
from store.models import Bijouterie, MarquePurete, Produit
from store.serializers import BijouterieSerializer
from vendor.models import Vendor

from .models import (Client, ClientBijouterie, Facture, ModePaiement, Vente,
                     VenteAutre, VenteProduit)

# ============================================================
# RÉFÉRENCE DU DOCUMENT POUR LES RÉPONSES API
# ============================================================

def get_numero_document(facture):
    """
    Retourne la référence à afficher dans Angular.

    Proforma :
        numero_proforma.

    Facture définitive :
        numero_facture.

    Ancienne proforma :
        ancien numero_facture.

    Cette fonction ne modifie aucune donnée
    et ne génère aucun numéro.
    """

    if facture is None:
        return None

    if facture.type_facture == Facture.TYPE_PROFORMA:

        return (
            facture.numero_proforma
            or facture.numero_facture
        )

    return facture.numero_facture

# ---- store serializers light ----
class BijouterieSerializer(serializers.ModelSerializer):
    class Meta:
        model = Bijouterie
        fields = ["id", "nom", "telephone_portable_1", "adresse", "nom_de_domaine"]
        ref_name = "BijouterieOut"

class ProduitSerializer(serializers.ModelSerializer):
    class Meta:
        model = Produit
        fields = ["id", "nom", "sku", "slug", "poids", "categorie", "marque", "purete"]
        ref_name = "ProduitOutLight"

# ---- vendor serializer light ----
class VendorSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    email    = serializers.EmailField(source="user.email", read_only=True)
    bijouterie = BijouterieSerializer(read_only=True)

    class Meta:
        model = Vendor
        fields = ["id", "username", "email", "bijouterie"]
        ref_name = "VendorOutLight"
# ----End vendor serializer light ----

class ClientOptionalInSerializer(serializers.Serializer):
    """
    Informations facultatives du client
    lors de la création d'une vente.
    """

    nom = serializers.CharField(
        required=False,
        allow_blank=True,
    )

    prenom = serializers.CharField(
        required=False,
        allow_blank=True,
    )

    telephone = serializers.CharField(
        required=False,
        allow_blank=True,
    )

    def validate(self, attrs):

        nom = (attrs.get("nom") or "").strip()

        prenom = (attrs.get("prenom") or "").strip()

        telephone = (
            attrs.get("telephone") or ""
        ).strip()

        if not nom and not prenom and not telephone:
            return {}

        if not nom or not prenom:
            raise serializers.ValidationError({
                "client": (
                    "Si un client est renseigné, "
                    "son nom et son prénom sont obligatoires."
                )
            })

        return {
            "nom": nom,
            "prenom": prenom,
            "telephone": telephone,
        }
        
        
# ============================================================
# 1. LIGNE DE BIJOU POUR CRÉATION D'UNE VENTE
# ============================================================
class VenteProduitSerializer(serializers.ModelSerializer):
    """
    Serializer de lecture d'une ligne de bijou vendu.
    """

    produit_id = serializers.IntegerField(
        source="produit_line.produit_id",
        read_only=True,
    )

    produit_line_id = serializers.IntegerField(
        read_only=True,
    )

    produit_nom = serializers.CharField(
        source="produit_line.produit.nom",
        read_only=True,
    )

    sku = serializers.CharField(
        source="produit_line.produit.sku",
        read_only=True,
    )

    vendor_id = serializers.IntegerField(
        read_only=True,
    )

    class Meta:
        model = VenteProduit

        fields = [
            "id",
            "produit_id",
            "produit_line_id",
            "produit_nom",
            "sku",
            "vendor_id",
            "quantite",
            "etat_vente",
            "poids_unitaire_vente",
            "pourcentage_occasion",
            "prix_vente_grammes",
            "remise",
            "montant_brut_ht",
            "montant_reduction",
            "montant_ht",
            "montant_total",
        ]

        read_only_fields = fields
# ============================================================
# 2. PRESTATIONS / AUTRES PRODUITS
# ============================================================

class VenteAutreInSerializer(serializers.Serializer):
    """
    Une prestation ou ligne complémentaire de vente.

    Exemples :
    - réparation ;
    - nettoyage ;
    - autre prestation.

    Le montant total est calculé par VenteAutre.
    """

    type_autre = serializers.ChoiceField(
        choices=VenteAutre.TYPE_CHOICES,
        required=True,
    )

    quantite = serializers.IntegerField(
        min_value=1,
        required=False,
        default=1,
    )

    prix_unitaire = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=True,
    )


# =============client bijouterie==============================

class ClientBijouterieSerializer(serializers.ModelSerializer):

    bijouterie_nom = serializers.CharField(
        source="bijouterie.nom",
        read_only=True,
    )

    class Meta:
        model = ClientBijouterie
        fields = [
            "id",
            "client",
            "bijouterie",
            "bijouterie_nom",
            "created_at",
        ]

        read_only_fields = [
            "id",
            "bijouterie_nom",
            "created_at",
        ]

    def validate(self, attrs):
        client = attrs.get(
            "client",
            getattr(self.instance, "client", None),
        )

        bijouterie = attrs.get(
            "bijouterie",
            getattr(self.instance, "bijouterie", None),
        )

        if client and bijouterie:
            qs = ClientBijouterie.objects.filter(
                client=client,
                bijouterie=bijouterie,
            )

            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)

            if qs.exists():
                raise serializers.ValidationError({
                    "bijouterie": (
                        "Ce client est déjà associé "
                        "à cette bijouterie."
                    )
                })

        return attrs


class ClientBijouterieMiniSerializer(serializers.ModelSerializer):

    id = serializers.IntegerField(
        source="bijouterie_id",
        read_only=True,
    )

    nom = serializers.CharField(
        source="bijouterie.nom",
        read_only=True,
    )

    class Meta:
        model = ClientBijouterie
        fields = [
            "id",
            "nom",
        ]


class ClientAvecBijouteriesSerializer(serializers.ModelSerializer):

    bijouteries = ClientBijouterieMiniSerializer(
        source="associations_bijouteries",
        many=True,
        read_only=True,
    )

    class Meta:
        model = Client
        fields = [
            "id",
            "prenom",
            "nom",
            "telephone",
            "cni",
            "address",
            "bijouteries",
            "created_at",
        ]

# ============================================================


# ============================================================
# 3. CRÉATION D'UNE VENTE
# ============================================================

class VenteProduitInSerializer(serializers.Serializer):
    """
    Serializer d'entrée pour une ligne de bijou.

    IDENTIFICATION
    --------------

    Deux modes sont autorisés :

    1. Recherche manuelle / SKU :
        produit_line_id = 1254

    2. Recherche automatique par QR Code :
        qr = PL:1254

    Un seul identifiant doit être renseigné.

    L'identification repose exclusivement sur ProduitLine.

    PRIX
    ----

    - prix_vente_grammes facultatif.
    - 0 signifie tarif déterminé par le service.

    RÉDUCTION
    ---------

    - Bijou neuf : remise fixe en FCFA.
    - Bijou d'occasion : réduction calculée
      par le service selon ProduitLine.

    Les montants sont calculés côté serveur.

    Ce serializer ne modifie aucun stock.
    """

    # ========================================================
    # 1. IDENTIFICATION DU BIJOU
    # ========================================================

    produit_line_id = serializers.IntegerField(
        required=False,
        min_value=1,
        max_value=MAX_PRODUIT_LINE_ID,
        help_text=(
            "Identifiant de la ProduitLine "
            "pour une recherche manuelle ou par SKU."
        ),
    )

    qr = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        trim_whitespace=True,
        help_text=(
            "QR Code de la ProduitLine. "
            "Format attendu : PL:<identifiant>. "
            "Exemple : PL:1254."
        ),
    )

    # ========================================================
    # 2. QUANTITÉ
    # ========================================================

    quantite = serializers.IntegerField(
        required=False,
        default=1,
        min_value=1,
    )

    # ========================================================
    # 3. PRIX DE VENTE AU GRAMME
    # ========================================================

    prix_vente_grammes = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        required=False,
        default=Decimal("0.00"),
        allow_null=True,
        min_value=Decimal("0.00"),
    )

    # ========================================================
    # 4. REMISE
    # ========================================================

    remise = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        required=False,
        default=Decimal("0.00"),
        allow_null=True,
        min_value=Decimal("0.00"),
    )

    # ========================================================
    # 5. VALIDATION DU PRIX
    # ========================================================

    def validate_prix_vente_grammes(self, value):

        if value is None:
            return Decimal("0.00")

        return value

    # ========================================================
    # 6. VALIDATION DE LA REMISE
    # ========================================================

    def validate_remise(self, value):

        if value is None:
            return Decimal("0.00")

        return value

    # ========================================================
    # 7. VALIDATION DU QR CODE
    # ========================================================

    def validate_qr(self, value):
        """
        Vérifie le format du QR Code en utilisant
        le service centralisé.

        Exemples acceptés :
            PL:1254
            PL:1000000000

        Exemples refusés :
            PL:0
            PL:ABC
            PL:-5
            PL:001
            PL:<uuid>

        Aucune recherche en base de données
        n'est effectuée à cette étape.
        """

        if value is None:
            return None

        qr = value.strip()

        if not qr:
            return ""

        try:

            decode_qr_content(qr)

        except ValueError as exc:

            raise serializers.ValidationError(
                str(exc)
            ) from exc

        return qr

    # ========================================================
    # 8. VALIDATION GLOBALE
    # ========================================================

    def validate(self, attrs):

        attrs = super().validate(attrs)

        produit_line_id = attrs.get(
            "produit_line_id"
        )

        qr = (
            attrs.get("qr") or ""
        ).strip()

        has_id = produit_line_id is not None

        has_qr = bool(qr)

        # ----------------------------------------------------
        # AUCUN IDENTIFIANT FOURNI
        # ----------------------------------------------------

        if not has_id and not has_qr:

            raise serializers.ValidationError({
                "produit_line_id": (
                    "Fournissez produit_line_id ou qr."
                )
            })

        # ----------------------------------------------------
        # DEUX IDENTIFIANTS FOURNIS
        # ----------------------------------------------------

        if has_id and has_qr:

            raise serializers.ValidationError({
                "qr": (
                    "Fournissez produit_line_id ou qr, "
                    "mais pas les deux simultanément."
                )
            })

        # ----------------------------------------------------
        # IDENTIFICATION PAR QR CODE
        # ----------------------------------------------------

        if has_qr:

            attrs["qr"] = qr

            attrs.pop(
                "produit_line_id",
                None,
            )

        # ----------------------------------------------------
        # IDENTIFICATION MANUELLE
        # ----------------------------------------------------

        else:

            attrs.pop(
                "qr",
                None,
            )

        # ----------------------------------------------------
        # NORMALISATION DES MONTANTS
        # ----------------------------------------------------

        if attrs.get("prix_vente_grammes") is None:

            attrs["prix_vente_grammes"] = Decimal(
                "0.00"
            )

        if attrs.get("remise") is None:

            attrs["remise"] = Decimal(
                "0.00"
            )

        return attrs
    

# ============================================================
# 4. SERIALIZER DE CRÉATION D'UNE VENTE
# ============================================================

class VenteCreateInSerializer(serializers.Serializer):
    """
    Création d'une vente Rio-Gold.

    TYPES DE VENTES AUTORISÉS
    -------------------------

    1. Bijoux uniquement :
        - Création d'une vente.
        - Création d'une facture proforma.
        - Paiement intégral à la caisse.
        - Facture finale après paiement.

    2. Prestations uniquement :
        - Création d'une vente de prestations.
        - Aucune facture.
        - Reçu après paiement.

    VENTES MIXTES
    -------------

    La création de nouvelles ventes mixtes
    (bijoux + prestations) est interdite.

    Les anciennes ventes mixtes restent
    consultables dans le système.

    IDENTIFICATION DES BIJOUX
    -------------------------

    - produit_line_id : recherche manuelle / SKU.
    - qr : scan QR Code au format PL:<id ProduitLine>.

    AUTORISATIONS
    -------------

    - Administrateur : vendor_email obligatoire.
    - Manager : vendor_email obligatoire.
    - Vendeur : utilise son propre profil.
    - Autres rôles : accès interdit.

    RÈGLES DE STOCK
    ---------------

    - Aucune réservation de stock.
    - Aucune consommation de stock à la création.
    - Aucun mouvement SALE_OUT à la création.
    - Consommation uniquement après paiement intégral.

    Les contrôles métier définitifs sont effectués
    dans sale/services/sale_service.py.
    """

    # ========================================================
    # 1. VENDEUR
    # ========================================================

    vendor_email = serializers.EmailField(
        required=False,
        allow_null=True,
        help_text=(
            "Adresse email du vendeur. "
            "Obligatoire pour un administrateur "
            "ou un manager."
        ),
    )

    # ========================================================
    # 2. CLIENT FACULTATIF
    # ========================================================

    client = ClientOptionalInSerializer(
        required=False,
        allow_null=True,
    )

    # ========================================================
    # 3. BIJOUX
    # ========================================================

    produits = VenteProduitInSerializer(
        many=True,
        required=False,
        allow_empty=True,
        allow_null=True,
    )

    # ========================================================
    # 4. PRESTATIONS
    # ========================================================

    autres = VenteAutreInSerializer(
        many=True,
        required=False,
        allow_empty=True,
        allow_null=True,
    )

    # ========================================================
    # 5. VALIDATION GLOBALE
    # ========================================================

    def validate(self, attrs):

        attrs = super().validate(attrs)

        # ====================================================
        # 5.1. RÉCUPÉRATION DES LIGNES
        # ====================================================

        produits = attrs.get("produits") or []

        autres = attrs.get("autres") or []

        # ====================================================
        # 5.2. INTERDICTION DES VENTES VIDES
        # ====================================================

        if not produits and not autres:

            raise serializers.ValidationError({
                "vente": (
                    "La vente doit contenir au moins "
                    "un bijou ou une prestation."
                )
            })

        # ====================================================
        # 5.3. INTERDICTION DES NOUVELLES VENTES MIXTES
        # ====================================================

        if produits and autres:

            raise serializers.ValidationError({
                "vente": (
                    "Les ventes mixtes ne sont plus "
                    "autorisées. Veuillez créer une "
                    "vente de bijoux et une vente de "
                    "prestations séparément."
                )
            })

        # ====================================================
        # 5.4. AUTHENTIFICATION
        # ====================================================

        request = self.context.get(
            "request"
        )

        if (
            request is None
            or not request.user.is_authenticated
        ):

            raise serializers.ValidationError({
                "detail": (
                    "Authentification requise."
                )
            })

        # ====================================================
        # 5.5. RÉCUPÉRATION DU RÔLE
        # ====================================================

        role = (
            get_role_name(request.user) or ""
        ).strip().lower()

        # ====================================================
        # 5.6. ADMINISTRATEUR ET MANAGER
        # ====================================================

        if role in {
            ROLE_ADMIN,
            ROLE_MANAGER,
        }:

            vendor_email = (
                attrs.get("vendor_email") or ""
            ).strip().lower()

            if not vendor_email:

                raise serializers.ValidationError({
                    "vendor_email": (
                        "Le vendeur est obligatoire "
                        "pour un administrateur "
                        "ou un manager."
                    )
                })

            attrs["vendor_email"] = vendor_email

        # ====================================================
        # 5.7. VENDEUR CONNECTÉ
        # ====================================================

        elif role == ROLE_VENDOR:

            # Le vendeur utilise exclusivement
            # son propre profil.
            #
            # Un vendor_email transmis par le vendeur
            # ne permet pas de sélectionner un autre vendeur.

            attrs.pop(
                "vendor_email",
                None,
            )

        # ====================================================
        # 5.8. AUTRES RÔLES
        # ====================================================

        else:

            raise serializers.ValidationError({
                "detail": (
                    "Vous n'êtes pas autorisé "
                    "à créer une vente."
                )
            })

        # ====================================================
        # 5.9. NORMALISATION DU PAYLOAD
        # ====================================================

        attrs["produits"] = produits

        attrs["autres"] = autres

        # ====================================================
        # 5.10. RETOUR
        # ====================================================

        return attrs

# ============================================================
# PRESTATIONS / AUTRES PRODUITS - SORTIE
# ============================================================

class VenteAutreSerializer(serializers.ModelSerializer):
    type_autre_libelle = serializers.CharField(
        source="get_type_autre_display",
        read_only=True,
    )

    class Meta:
        model = VenteAutre

        fields = [
            "id",
            "type_autre",
            "type_autre_libelle",
            "quantite",
            "prix_unitaire",
            "montant_total",
        ]

        read_only_fields = fields


# ============================================================
# 1. SERIALIZER D'UNE LIGNE DE PRESTATION
# ============================================================

class PrestationLigneInSerializer(serializers.Serializer):
    """
    Serializer d'entrée pour une ligne de prestation.

    - type_prestation : type de prestation.
    - quantite : quantité, minimum 1.
    - prix_unitaire : montant en FCFA.
    - montant_total : calculé côté serveur.

    Le champ type_prestation est converti
    automatiquement en type_autre.
    """

    type_prestation = serializers.ChoiceField(
        source="type_autre",
        choices=VenteAutre.TYPE_CHOICES,
        required=True,
    )

    quantite = serializers.IntegerField(
        min_value=1,
        default=1,
    )

    prix_unitaire = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.01"),
        required=True,
    )
    

# ============================================================
# 2. SERIALIZER DE CRÉATION D'UNE PRESTATION
# ============================================================

class PrestationCreateInSerializer(serializers.Serializer):
    """
    Création d'une vente contenant uniquement
    des prestations.

    Règles :
    - Aucun client demandé à la création.
    - Admin/manager : vendor_email obligatoire.
    - Vendeur : utilise son propre profil.
    - Au moins une prestation obligatoire.
    - Aucun bijou autorisé.
    - Aucun paiement à cette étape.
    """

    vendor_email = serializers.EmailField(
        required=False,
        allow_null=True,
        allow_blank=True,
    )

    autres = PrestationLigneInSerializer(
        many=True,
        required=True,
        allow_empty=False,
    )

    def validate(self, attrs):
        attrs = super().validate(attrs)

        # ====================================================
        # 1. INTERDIRE LES BIJOUX
        # ====================================================

        if "produits" in self.initial_data:
            raise serializers.ValidationError({
                "produits": (
                    "Les bijoux ne sont pas autorisés "
                    "dans une vente de prestations seules."
                )
            })

        # ====================================================
        # 2. CLIENT RENSEIGNÉ UNIQUEMENT AU PAIEMENT
        # ====================================================

        if "client" in self.initial_data:
            raise serializers.ValidationError({
                "client": (
                    "Les informations du client doivent "
                    "être renseignées au moment du paiement."
                )
            })

        # ====================================================
        # 3. AUTHENTIFICATION
        # ====================================================

        request = self.context.get("request")

        if (
            request is None
            or not request.user.is_authenticated
        ):
            raise serializers.ValidationError({
                "detail": "Authentification requise."
            })

        # ====================================================
        # 4. VÉRIFICATION DU RÔLE
        # ====================================================

        role = (
            get_role_name(request.user) or ""
        ).strip().lower()

        if role in {ROLE_ADMIN, ROLE_MANAGER}:

            vendor_email = (
                attrs.get("vendor_email") or ""
            ).strip().lower()

            if not vendor_email:
                raise serializers.ValidationError({
                    "vendor_email": (
                        "Le vendeur est obligatoire "
                        "pour un administrateur "
                        "ou un manager."
                    )
                })

            attrs["vendor_email"] = vendor_email

        elif role == ROLE_VENDOR:

            # Le vendeur connecté utilise son profil.
            attrs.pop("vendor_email", None)

        else:
            raise serializers.ValidationError({
                "detail": (
                    "Vous n'êtes pas autorisé "
                    "à créer une prestation."
                )
            })

        return attrs

# ============================================================
# 1. DÉTAIL D'UNE LIGNE DE PRESTATION
# ============================================================

class PrestationLigneListSerializer(serializers.ModelSerializer):

    type_prestation = serializers.CharField(
        source="type_autre",
        read_only=True,
    )

    libelle_prestation = serializers.CharField(
        source="get_type_autre_display",
        read_only=True,
    )

    class Meta:
        model = VenteAutre

        fields = [
            "id",
            "type_prestation",
            "libelle_prestation",
            "quantite",
            "prix_unitaire",
            "montant_total",
        ]

        read_only_fields = fields


# ============================================================
# 2. LISTE DES PRESTATIONS
# ============================================================

class PrestationListSerializer(serializers.ModelSerializer):

    numero_prestation = serializers.CharField(
        source="numero_vente",
        read_only=True,
    )

    client_id = serializers.IntegerField(read_only=True)
    vendor_id = serializers.IntegerField(read_only=True)
    bijouterie_id = serializers.IntegerField(read_only=True)

    bijouterie_nom = serializers.CharField(
        source="bijouterie.nom",
        read_only=True,
    )

    vendor_email = serializers.EmailField(
        source="vendor.user.email",
        read_only=True,
        allow_null=True,
    )

    prestations = PrestationLigneListSerializer(
        source="autres",
        many=True,
        read_only=True,
    )

    total_paye = serializers.DecimalField(
        source="total_paye_calc",
        max_digits=18,
        decimal_places=2,
        read_only=True,
    )

    reste_a_payer = serializers.SerializerMethodField()
    statut_paiement = serializers.SerializerMethodField()

    class Meta:
        model = Vente

        fields = [
            "id",
            "uuid",
            "numero_prestation",
            "client_id",
            "vendor_id",
            "vendor_email",
            "bijouterie_id",
            "bijouterie_nom",
            "source_vente",
            "montant_total",
            "total_paye",
            "reste_a_payer",
            "statut_paiement",
            "created_at",
            "is_cancelled",
            "prestations",
        ]

        read_only_fields = fields

    def get_reste_a_payer(self, obj):
        montant_total = obj.montant_total or Decimal("0.00")

        total_paye = (
            getattr(obj, "total_paye_calc", None)
            or Decimal("0.00")
        )

        reste = max(
            montant_total - total_paye,
            Decimal("0.00"),
        )

        return f"{reste:.2f}"

    def get_statut_paiement(self, obj):
        montant_total = obj.montant_total or Decimal("0.00")

        total_paye = (
            getattr(obj, "total_paye_calc", None)
            or Decimal("0.00")
        )

        if montant_total > 0 and total_paye >= montant_total:
            return "paye"

        if total_paye > 0:
            return "partiel"

        return "non_paye"
    

# ============================================================
# 1. SERIALIZER D'UNE LIGNE DE PAIEMENT DE PRESTATION
# ============================================================

class PaiementPrestationLigneSerializer(serializers.Serializer):

    # cash, wave, orange_money, bank, depot_client...
    mode_paiement = serializers.CharField(
        max_length=50,
        trim_whitespace=True,
    )

    montant_paye = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )

    reference = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=255,
        default="",
        trim_whitespace=True,
    )

    numero_compte_depot = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=100,
        default="",
        trim_whitespace=True,
    )

    def validate(self, attrs):

        # ====================================================
        # 1. VÉRIFIER LE MODE DE PAIEMENT
        # ====================================================

        code = attrs["mode_paiement"].strip().lower()

        mode = ModePaiement.objects.filter(
            code__iexact=code,
            active=True,
        ).first()

        if mode is None:
            raise serializers.ValidationError({
                "mode_paiement": (
                    "Mode de paiement inexistant "
                    "ou désactivé."
                )
            })

        # ====================================================
        # 2. VÉRIFIER LA RÉFÉRENCE
        # ====================================================

        reference = (
            attrs.get("reference") or ""
        ).strip()

        if mode.necessite_reference and not reference:
            raise serializers.ValidationError({
                "reference": (
                    f"Une référence est obligatoire "
                    f"pour le mode '{mode.nom}'."
                )
            })

        # ====================================================
        # 3. VÉRIFIER LE NUMÉRO DU COMPTE DÉPÔT
        # ====================================================

        numero_compte = (
            attrs.get("numero_compte_depot") or ""
        ).strip()

        if mode.est_mode_depot:

            if not numero_compte:
                raise serializers.ValidationError({
                    "numero_compte_depot": (
                        "Le numéro de compte dépôt "
                        "est obligatoire."
                    )
                })

        elif numero_compte:

            raise serializers.ValidationError({
                "numero_compte_depot": (
                    "Ce champ est réservé au "
                    "paiement par dépôt client."
                )
            })

        # ====================================================
        # 4. NORMALISER LES DONNÉES
        # ====================================================

        attrs["mode_paiement"] = mode.code
        attrs["mode_paiement_id"] = mode.pk
        attrs["reference"] = reference
        attrs["numero_compte_depot"] = numero_compte

        return attrs


# ============================================================
# 2. SERIALIZER DU PAIEMENT DIRECT D'UNE PRESTATION
# ============================================================

class PaiementPrestationSerializer(serializers.Serializer):

    # ====================================================
    # 1. IDENTIFICATION DE LA PRESTATION
    # ====================================================

    numero_prestation = serializers.CharField(
        max_length=100,
        trim_whitespace=True,
    )

    # ====================================================
    # 2. INFORMATIONS DU CLIENT
    # ====================================================

    nom_client = serializers.CharField(
        max_length=150,
        trim_whitespace=True,
    )

    telephone_client = serializers.CharField(
        max_length=30,
        trim_whitespace=True,
    )

    # ====================================================
    # 3. PAIEMENT
    # ====================================================

    lignes = PaiementPrestationLigneSerializer(
        many=True,
        allow_empty=False,
        min_length=1,
        max_length=1,
    )

    # ====================================================
    # 4. VALIDATIONS
    # ====================================================

    def validate_numero_prestation(self, value):
        numero = value.strip()

        if not numero:
            raise serializers.ValidationError(
                "Le numéro de prestation est obligatoire."
            )

        return numero

    def validate_nom_client(self, value):
        nom = value.strip()

        if not nom:
            raise serializers.ValidationError(
                "Le nom du client est obligatoire."
            )

        return nom

    def validate_telephone_client(self, value):
        telephone = value.strip()

        if not telephone:
            raise serializers.ValidationError(
                "Le téléphone du client est obligatoire."
            )

        return telephone

    def validate(self, attrs):

        lignes = attrs["lignes"]

        if len(lignes) != 1:
            raise serializers.ValidationError({
                "lignes": (
                    "Le paiement d'une prestation "
                    "doit contenir exactement "
                    "un seul mode de paiement."
                )
            })

        attrs["montant_paiement"] = lignes[0]["montant_paye"]

        return attrs


# ============================================================
# FACTURE - SORTIE
# ============================================================

class FactureSerializer(serializers.ModelSerializer):
    """
    Serializer de lecture des factures Rio-Gold.

    Gère :
    - Vente et client
    - Bijoux vendus
    - Prestations et articles complémentaires
    - Remises sur les bijoux
    - TVA et frais de transaction
    - Paiements et reste à payer
    - Statut réel du règlement
    - Verrouillage de la facture
    - État de consommation du stock

    Les montants financiers sont calculés côté serveur.

    Les relations préchargées par select_related() et
    prefetch_related() sont réutilisées automatiquement.
    """

    uuid = serializers.UUIDField(
        read_only=True,
    )
    
    numero_facture = serializers.SerializerMethodField()

    # ========================================================
    # INFORMATIONS DE LA BIJOUTERIE
    # ========================================================

    bijouterie = serializers.SerializerMethodField()

    # ========================================================
    # INFORMATIONS DE VENTE
    # ========================================================

    vente = serializers.SerializerMethodField()

    client = serializers.SerializerMethodField()

    produits = serializers.SerializerMethodField()

    prestations = serializers.SerializerMethodField()

    # ========================================================
    # MONTANTS CALCULÉS
    # ========================================================

    remise_totale = serializers.SerializerMethodField()

    total_prestations = serializers.SerializerMethodField()

    total_paye = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        read_only=True,
        coerce_to_string=True,
    )

    reste_a_payer = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        read_only=True,
        coerce_to_string=True,
    )

    est_reglee = serializers.SerializerMethodField()

    # ========================================================
    # VERROUILLAGE
    # ========================================================

    is_locked = serializers.BooleanField(
        read_only=True,
    )

    locked_at = serializers.DateTimeField(
        format="%Y-%m-%d %H:%M:%S",
        read_only=True,
        allow_null=True,
    )

    # ========================================================
    # STOCK
    # ========================================================

    stock_consumed = serializers.BooleanField(
        read_only=True,
    )

    # ========================================================
    # DATE
    # ========================================================

    date_creation = serializers.DateTimeField(
        format="%Y-%m-%d %H:%M:%S",
        read_only=True,
    )

    # ========================================================
    # META
    # ========================================================

    class Meta:
        model = Facture

        fields = [
            "id",
            "uuid",
            "numero_facture",

            "bijouterie",
            "vente",
            "client",

            "produits",
            "prestations",

            "type_facture",

            "montant_ht",
            "appliquer_tva",
            "taux_tva",
            "montant_tva",
            "frais_transaction",
            "montant_total",

            "remise_totale",
            "total_prestations",

            "total_paye",
            "reste_a_payer",

            "status",
            "est_reglee",

            "is_locked",
            "locked_at",

            "stock_consumed",

            "date_creation",
        ]

        read_only_fields = fields

    # ========================================================
    # HELPERS
    # ========================================================

    @staticmethod
    def _somme(lignes, champ):
        """
        Additionne les montants d'une collection déjà chargée.
        """

        return sum(
            (
                getattr(ligne, champ, None)
                or Decimal("0.00")
                for ligne in lignes
            ),
            Decimal("0.00"),
        )

    @staticmethod
    def _lignes_vente(vente):
        """
        Réutilise le cache de prefetch_related si présent.
        """

        return vente.lignes.all()

    @staticmethod
    def _lignes_prestations(vente):
        """
        Réutilise le cache de prefetch_related si présent.
        """

        return vente.autres.all()

    # ========================================================
    # BIJOUTERIE
    # ========================================================

    def get_bijouterie(self, obj):
        bijouterie = obj.bijouterie

        if bijouterie is None:
            return None

        return {
            "id": bijouterie.pk,
            "nom": bijouterie.nom,
        }

    # ========================================================
    # VENTE
    # ========================================================

    def get_vente(self, obj):
        vente = obj.vente

        if vente is None:
            return None

        return {
            "id": vente.pk,
            "uuid": str(vente.uuid),
            "numero_vente": vente.numero_vente,
        }
        
    # ========================================================
    # RÉFÉRENCE DU DOCUMENT
    # ========================================================

    def get_numero_facture(self, obj):

        return get_numero_document(obj)

    # ========================================================
    # CLIENT
    # ========================================================

    def get_client(self, obj):
        vente = obj.vente

        if vente is None:
            return None

        client = vente.client

        if client is None:
            return None

        return {
            "id": client.pk,
            "nom": getattr(client, "nom", None),
            "prenom": getattr(client, "prenom", None),
            "telephone": getattr(client, "telephone", None),
        }

    # ========================================================
    # BIJOUX VENDUS
    # ========================================================

    def get_produits(self, obj):
        vente = obj.vente

        if vente is None:
            return []

        lignes = self._lignes_vente(vente)

        return VenteProduitSerializer(
            lignes,
            many=True,
            context=self.context,
        ).data

    # ========================================================
    # PRESTATIONS / AUTRES PRODUITS
    # ========================================================

    def get_prestations(self, obj):
        vente = obj.vente

        if vente is None:
            return []

        lignes = self._lignes_prestations(vente)

        return VenteAutreSerializer(
            lignes,
            many=True,
            context=self.context,
        ).data

    # ========================================================
    # REMISE TOTALE SUR LES BIJOUX
    # ========================================================

    def get_remise_totale(self, obj):
        vente = obj.vente

        if vente is None:
            return "0.00"

        total = self._somme(
            self._lignes_vente(vente),
            "montant_reduction",
        )

        return f"{total:.2f}"

    # ========================================================
    # TOTAL DES PRESTATIONS
    # ========================================================

    def get_total_prestations(self, obj):
        vente = obj.vente

        if vente is None:
            return "0.00"

        total = self._somme(
            self._lignes_prestations(vente),
            "montant_total",
        )

        return f"{total:.2f}"

    # ========================================================
    # FACTURE RÉGLÉE
    # ========================================================

    def get_est_reglee(self, obj):
        return obj.est_reglee()


# ============================================================
# FACTURE - DÉTAIL
# ============================================================

class FactureDetailSerializer(FactureSerializer):
    """
    Détail complet d'une facture Rio-Gold.
    """

    pass

class FactureListSerializer(serializers.ModelSerializer):
    """
    Liste optimisée des factures Rio-Gold.

    Lecture seule.
    Compatible avec la pagination et le préchargement.
    """

    uuid = serializers.UUIDField(read_only=True)
    numero_facture = serializers.SerializerMethodField()
    bijouterie = serializers.SerializerMethodField()
    vente = serializers.SerializerMethodField()
    client = serializers.SerializerMethodField()
    produits = serializers.SerializerMethodField()

    total_paye = serializers.SerializerMethodField()
    reste_a_payer = serializers.SerializerMethodField()

    is_locked = serializers.BooleanField(read_only=True)

    locked_at = serializers.DateTimeField(
        format="%Y-%m-%d %H:%M:%S",
        read_only=True,
        allow_null=True,
    )

    stock_consumed = serializers.BooleanField(read_only=True)

    date_creation = serializers.DateTimeField(
        format="%Y-%m-%d %H:%M:%S",
        read_only=True,
    )

    class Meta:
        model = Facture

        fields = [
            "id",
            "uuid",
            "numero_facture",
            "bijouterie",
            "vente",
            "client",
            "produits",
            "type_facture",
            "montant_ht",
            "taux_tva",
            "montant_tva",
            "montant_total",
            "total_paye",
            "reste_a_payer",
            "status",
            "is_locked",
            "locked_at",
            "stock_consumed",
            "date_creation",
        ]

        read_only_fields = fields

    # ========================================================
    # HELPERS
    # ========================================================

    def _total_paye_decimal(self, obj):
        """
        Utilise l'agrégation fournie par la vue.

        Repli sur le modèle si ce serializer est employé
        dans une autre vue sans agrégation.
        """

        montants = self.context.get(
            "totaux_paiements"
        )

        if montants is not None:
            return Decimal(
                str(
                    montants.get(
                        obj.pk,
                        Decimal("0.00"),
                    )
                )
            )

        return Decimal(str(obj.total_paye))

    # ========================================================
    # BIJOUTERIE
    # ========================================================

    def get_bijouterie(self, obj):
        b = obj.bijouterie

        if b is None:
            return None

        return {
            "id": b.pk,
            "nom": b.nom,
        }

    # ========================================================
    # VENTE
    # ========================================================

    def get_vente(self, obj):
        v = obj.vente

        if v is None:
            return None

        return {
            "id": v.pk,
            "numero_vente": v.numero_vente,
        }

    # ========================================================
    # RÉFÉRENCE DU DOCUMENT
    # ========================================================

    def get_numero_facture(self, obj):

        return get_numero_document(obj)
    
    # ========================================================
    # CLIENT
    # ========================================================

    def get_client(self, obj):
        v = obj.vente

        if v is None:
            return None

        c = v.client

        if c is None:
            return None

        return {
            "id": c.pk,
            "nom": getattr(c, "nom", None),
            "prenom": getattr(c, "prenom", None),
            "telephone": getattr(c, "telephone", None),
        }

    # ========================================================
    # PRODUITS
    # ========================================================

    def get_produits(self, obj):
        v = obj.vente

        if v is None:
            return []

        return VenteProduitSerializer(
            v.lignes.all(),
            many=True,
            context=self.context,
        ).data

    # ========================================================
    # PAIEMENTS
    # ========================================================

    def get_total_paye(self, obj):
        total = self._total_paye_decimal(obj)

        return f"{total:.2f}"

    def get_reste_a_payer(self, obj):
        montants = self.context.get(
            "totaux_paiements"
        )

        if montants is None:
            return f"{Decimal(str(obj.reste_a_payer)):.2f}"

        total = self._total_paye_decimal(obj)

        reste = max(
            Decimal("0.00"),
            Decimal(str(obj.montant_total)) - total,
        )

        return f"{reste:.2f}"


class VenteListSerializer(serializers.ModelSerializer):
    """
    Liste des ventes Rio-Gold.

    Compatible avec :
    - Bijoux uniquement.
    - Bijoux et prestations.
    - Prestations uniquement.
    """

    uuid = serializers.UUIDField(
        read_only=True,
    )

    client = serializers.SerializerMethodField()

    type_vente = serializers.SerializerMethodField()

    produits = VenteProduitSerializer(
        source="lignes",
        many=True,
        read_only=True,
    )

    prestations = VenteAutreSerializer(
        source="autres",
        many=True,
        read_only=True,
    )

    facture = serializers.SerializerMethodField()

    class Meta:
        model = Vente

        fields = [
            "id",
            "uuid",
            "numero_vente",
            "type_vente",
            "created_at",
            "montant_total",
            "client",
            "facture",
            "produits",
            "prestations",
        ]

        read_only_fields = fields

        ref_name = "VenteList_V2"

    # ========================================================
    # TYPE DE VENTE
    # ========================================================

    def get_type_vente(self, obj):

        has_produits = bool(obj.lignes.all())
        has_prestations = bool(obj.autres.all())

        if has_produits and has_prestations:
            return "mixte"

        if has_produits:
            return "bijoux"

        if has_prestations:
            return "prestations"

        return None

    # ========================================================
    # CLIENT
    # ========================================================

    def get_client(self, obj):

        client = getattr(obj, "client", None)

        if client is None:
            return None

        return {
            "prenom": client.prenom,
            "nom": client.nom,
            "telephone": client.telephone,
        }

    # ========================================================
    # FACTURE
    # ========================================================

    # ========================================================
    # FACTURE
    # ========================================================

    def get_facture(self, obj):

        facture = getattr(
            obj,
            "facture_vente",
            None,
        )

        if facture is None:
            return None

        return {

            "id": facture.pk,

            "numero_facture": get_numero_document(
                facture
            ),

            "type_facture": facture.type_facture,

            "status": facture.status,

            "montant_ht": str(
                facture.montant_ht
            ),

            "montant_tva": (
                str(facture.montant_tva)
                if facture.montant_tva is not None
                else None
            ),

            "montant_total": str(
                facture.montant_total
            ),
        }

# ---------------------------------------------------
# Vente detail
# ---------------------------------------------------

class VenteDetailSerializer(serializers.ModelSerializer):
    """
    Détail complet d'une vente Rio-Gold.

    - Bijoux depuis VenteProduit.
    - Prestations depuis VenteAutre.
    - Produit identifié par ProduitLine.
    - Facture facultative.
    - Montants calculés côté serveur.
    """

    client = serializers.SerializerMethodField()
    produits = serializers.SerializerMethodField()
    prestations = serializers.SerializerMethodField()
    vente = serializers.SerializerMethodField()
    facture = serializers.SerializerMethodField()

    total_remise = serializers.SerializerMethodField()
    total_ht = serializers.SerializerMethodField()
    total_autres = serializers.SerializerMethodField()
    total_ttc = serializers.SerializerMethodField()
    totaux = serializers.SerializerMethodField()

    bijouterie = BijouterieSerializer(
        read_only=True,
    )

    class Meta:
        model = Vente

        ref_name = "VenteDetailOut_V3"

        fields = [
            "id",
            "uuid",
            "client",
            "produits",
            "prestations",
            "vente",
            "facture",
            "bijouterie",
            "montant_total",
            "total_autres",
            "total_ttc",
            "total_remise",
            "total_ht",
            "totaux",
        ]

        read_only_fields = fields

    # ========================================================
    # HELPERS
    # ========================================================

    def _lignes(self, obj):
        cache = getattr(
            obj,
            "_prefetched_objects_cache",
            {},
        )

        if "lignes" in cache:
            return cache["lignes"]

        return obj.lignes.all()

    def _prestations(self, obj):
        cache = getattr(
            obj,
            "_prefetched_objects_cache",
            {},
        )

        if "autres" in cache:
            return cache["autres"]

        return obj.autres.all()

    def _str_or_none(self, value):
        return str(value) if value is not None else None

    def _somme(self, lignes, champ):
        return sum(
            (
                getattr(ligne, champ, None)
                or Decimal("0.00")
                for ligne in lignes
            ),
            Decimal("0.00"),
        )

    # ========================================================
    # CLIENT
    # ========================================================

    def get_client(self, obj):
        client = getattr(obj, "client", None)

        if client is None:
            return None

        return {
            "id": client.pk,
            "nom": client.nom,
            "prenom": client.prenom,
            "telephone": client.telephone,
        }

    # ========================================================
    # BIJOUX
    # ========================================================

    def get_produits(self, obj):
        lignes = self._lignes(obj)

        return VenteProduitSerializer(
            lignes,
            many=True,
            context=self.context,
        ).data

    # ========================================================
    # PRESTATIONS
    # ========================================================

    def get_prestations(self, obj):
        lignes = self._prestations(obj)

        return VenteAutreSerializer(
            lignes,
            many=True,
            context=self.context,
        ).data

    # ========================================================
    # VENTE
    # ========================================================

    def get_vente(self, obj):
        return {
            "id": obj.pk,
            "uuid": str(obj.uuid),
            "numero_vente": obj.numero_vente,
            "created_at": (
                obj.created_at.strftime(
                    "%Y-%m-%d %H:%M:%S"
                )
                if obj.created_at
                else None
            ),
        }

    # ========================================================
    # FACTURE
    # ========================================================

    # ========================================================
    # FACTURE
    # ========================================================

    def get_facture(self, obj):

        facture = getattr(
            obj,
            "facture_vente",
            None,
        )

        if facture is None:
            return None

        return {

            "id": facture.pk,

            "uuid": str(
                facture.uuid
            ),

            "numero_facture": get_numero_document(
                facture
            ),

            "type_facture": (
                facture.type_facture
            ),

            "status": facture.status,

            "montant_ht": str(
                facture.montant_ht
            ),

            "appliquer_tva": (
                facture.appliquer_tva
            ),

            "taux_tva": self._str_or_none(
                facture.taux_tva
            ),

            "montant_tva": self._str_or_none(
                facture.montant_tva
            ),

            "frais_transaction": str(
                facture.frais_transaction
            ),

            "montant_total": str(
                facture.montant_total
            ),

            "total_paye": str(
                facture.total_paye
            ),

            "reste_a_payer": str(
                facture.reste_a_payer
            ),

            "est_reglee": facture.est_reglee(),

            "is_locked": facture.is_locked,

            "stock_consumed": (
                facture.stock_consumed
            ),
        }

    # ========================================================
    # REMISE TOTALE
    # ========================================================

    def get_total_remise(self, obj):
        lignes = self._lignes(obj)

        total = self._somme(
            lignes,
            "montant_reduction",
        )

        return f"{total:.2f}"

    # ========================================================
    # TOTAL PRESTATIONS
    # ========================================================

    def get_total_autres(self, obj):
        prestations = self._prestations(obj)

        total = self._somme(
            prestations,
            "montant_total",
        )

        return f"{total:.2f}"

    # ========================================================
    # TOTAL HT
    # ========================================================

    def get_total_ht(self, obj):
        lignes = self._lignes(obj)
        prestations = self._prestations(obj)

        total_bijoux = self._somme(
            lignes,
            "montant_total",
        )

        total_prestations = self._somme(
            prestations,
            "montant_total",
        )

        return f"{total_bijoux + total_prestations:.2f}"

    # ========================================================
    # TOTAL TTC
    # ========================================================

    def get_total_ttc(self, obj):
        facture = getattr(
            obj,
            "facture_vente",
            None,
        )

        if facture is not None:
            return str(facture.montant_total)

        # Prestations seules : aucune facture.
        return str(
            obj.montant_total or Decimal("0.00")
        )

    # ========================================================
    # RÉCAPITULATIF FINANCIER
    # ========================================================

    def get_totaux(self, obj):
        lignes = self._lignes(obj)
        prestations = self._prestations(obj)

        facture = getattr(
            obj,
            "facture_vente",
            None,
        )

        total_bijoux = self._somme(
            lignes,
            "montant_total",
        )

        remise_totale = self._somme(
            lignes,
            "montant_reduction",
        )

        total_prestations = self._somme(
            prestations,
            "montant_total",
        )

        montant_ht_vente = (
            total_bijoux + total_prestations
        )

        return {
            "montant_ht_lignes": f"{total_bijoux:.2f}",
            "remise_totale": f"{remise_totale:.2f}",
            "autres_total": f"{total_prestations:.2f}",
            "montant_total_lignes": f"{montant_ht_vente:.2f}",

            "montant_ht_facture": (
                str(facture.montant_ht)
                if facture
                else None
            ),

            "taux_tva": (
                self._str_or_none(facture.taux_tva)
                if facture
                else None
            ),

            "montant_tva": (
                self._str_or_none(facture.montant_tva)
                if facture
                else None
            ),

            "frais_transaction": (
                str(facture.frais_transaction)
                if facture
                else None
            ),

            "montant_total_facture": (
                str(facture.montant_total)
                if facture
                else None
            ),
        }

class VenteProduitDetailSerializer(VenteProduitSerializer):
    """
    Détail d'une ligne de bijou vendu.
    """

    class Meta(VenteProduitSerializer.Meta):
        ref_name = "VenteProduitDetailOut"

class VenteOutWrapperSerializer(serializers.Serializer):
    facture = FactureSerializer()
    vente   = VenteDetailSerializer()

    class Meta:
        ref_name = "VenteCreateOut"
        
        
# -----Serializers de sortie avec HT/TTC, vendor et bijouterie-----------
class ClientInSerializer(serializers.Serializer):
    """
    Informations du client transmises au paiement.

    - Client facultatif si déjà associé à la vente.
    - Téléphone facultatif pour un paiement ordinaire.
    - Identification du compte dépôt par son numéro.
    - Association automatique du titulaire si la vente
      ne possède pas encore de client.
    - Contrôles métier effectués par le service.
    """

    id = serializers.IntegerField(
        required=False,
        min_value=1,
        help_text="Identifiant d'un client existant.",
    )

    nom = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        trim_whitespace=True,
    )

    prenom = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        trim_whitespace=True,
    )

    telephone = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        trim_whitespace=True,
    )
# ============================================================
# 1. LIGNE DE PAIEMENT MULTIMODE
# ============================================================

class PaiementModeItemSerializer(serializers.Serializer):
    """
    Une ligne de paiement d'une facture Rio-Gold.

    Le mode et le montant conservent les noms
    utilisés dans le contrat API Angular.

    Le numéro de compte dépôt est obligatoire
    pour un paiement par compte dépôt.
    """

    mode = serializers.CharField(
        required=True,
        allow_blank=False,
        max_length=50,
        trim_whitespace=True,
        help_text="Code du mode de paiement.",
    )

    montant = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.01"),
        required=True,
        help_text="Montant du paiement en FCFA.",
    )

    reference = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        trim_whitespace=True,
        max_length=255,
        help_text="Référence de paiement.",
    )

    provider_reference = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        trim_whitespace=True,
        max_length=255,
        help_text="Référence du fournisseur de paiement.",
    )

    numero_compte_depot = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        max_length=30,
        trim_whitespace=True,
        help_text=(
            "Numéro du compte dépôt à débiter. "
            "Obligatoire lorsque mode='depot'. "
            "Ne doit pas être renseigné pour les autres "
            "modes de paiement. "
            "La recherche s'effectue exclusivement "
            "par numéro de compte, jamais par téléphone."
        ),
    )

    # ========================================================
    # NORMALISATION DU MODE
    # ========================================================

    def validate_mode(self, value):
        return value.strip().lower()

    # ========================================================
    # VALIDATION DU MONTANT
    # ========================================================

    def validate_montant(self, value):

        if not value.is_finite() or value <= Decimal("0.00"):
            raise serializers.ValidationError(
                "Le montant doit être strictement positif."
            )

        return value

    # ========================================================
    # VALIDATION GLOBALE
    # ========================================================

    def validate(self, attrs):

        attrs = super().validate(attrs)

        attrs["reference"] = (
            attrs.get("reference") or ""
        ).strip()

        attrs["provider_reference"] = (
            attrs.get("provider_reference") or ""
        ).strip()

        attrs["numero_compte_depot"] = (
            attrs.get("numero_compte_depot") or ""
        ).strip()

        return attrs
    
    
# ============================================================
# 2. PAIEMENT MULTIMODE D'UNE FACTURE
# ============================================================

class PaiementMultiModeSerializer(serializers.Serializer):
    """
    Paiement multimode d'une facture Rio-Gold.

    Pour les ventes de bijoux et les ventes mixtes
    réalisées en magasin :

    - Paiement intégral du reste à payer.
    - Aucun nouveau paiement partiel.
    - Plusieurs modes de paiement autorisés.
    - Clé d'idempotence obligatoire.
    - Consommation du stock au paiement intégral.

    Ce serializer valide les données d'entrée.

    Les permissions métier, les contrôles financiers,
    les verrouillages et l'idempotence sont gérés
    par le service de paiement.
    """

    # ========================================================
    # 1. IDENTIFICATION DE LA FACTURE
    # ========================================================

    numero_facture = serializers.CharField(
        required=True,
        allow_blank=False,
        trim_whitespace=True,
        help_text=(
            "Numéro de proforma ou numéro "
            "de facture utilisé pour identifier "
            "le document à régler."
        ),
    )

    # ========================================================
    # 2. IDEMPOTENCE
    # ========================================================

    idempotency_key = serializers.UUIDField(
        required=True,
        help_text=(
            "Clé UUID unique de l'opération de paiement. "
            "Réutiliser la même clé en cas de nouvelle "
            "tentative de la même opération."
        ),
    )

    # ========================================================
    # 3. INFORMATIONS DU CLIENT
    # ========================================================

    client = ClientInSerializer(
        required=False,
        allow_null=True,
    )

    # ========================================================
    # 4. LIGNES DE PAIEMENT
    # ========================================================

    lignes = PaiementModeItemSerializer(
        many=True,
        allow_empty=False,
        required=True,
    )

    # ========================================================
    # 5. VALIDATION GLOBALE
    # ========================================================

    def validate(self, attrs):

        attrs = super().validate(attrs)

        lignes = attrs["lignes"]

        modes_utilises = set()

        total_paiement = Decimal("0.00")

        # ====================================================
        # VALIDATION DES LIGNES
        # ====================================================

        for index, ligne in enumerate(lignes, start=1):

            mode = ligne["mode"]

            montant = ligne["montant"]

            # ------------------------------------------------
            # INTERDIRE LES MODES EN DOUBLE
            # ------------------------------------------------

            if mode in modes_utilises:

                raise serializers.ValidationError({
                    "lignes": (
                        f"Le mode '{mode}' apparaît "
                        "plusieurs fois."
                    )
                })

            modes_utilises.add(mode)

            # ------------------------------------------------
            # CALCUL DU TOTAL
            # ------------------------------------------------

            total_paiement += montant

        # ====================================================
        # VALIDATION DU TOTAL
        # ====================================================

        if total_paiement <= Decimal("0.00"):

            raise serializers.ValidationError({
                "lignes": (
                    "Le montant total doit être "
                    "strictement positif."
                )
            })

        # ====================================================
        # RESULTAT
        # ====================================================

        attrs["total_paiement"] = total_paiement

        return attrs
    

class PaiementLigneResponseSerializer(serializers.Serializer):
    """
    Serializer de sortie d'une ligne de paiement.

    Compatible avec les paiements multimodes
    et les paiements par compte dépôt.
    """

    id = serializers.IntegerField()

    mode_paiement = serializers.CharField()

    montant_paye = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        coerce_to_string=True,
    )

    reference = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
    )

    provider_reference = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
    )

    numero_compte = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
    )


class FacturePaiementResponseSerializer(serializers.Serializer):
    """
    Informations de la facture après encaissement
    partiel ou intégral.
    """

    id = serializers.IntegerField()

    uuid = serializers.UUIDField()

    numero_facture = serializers.CharField()

    type_facture = serializers.CharField()

    status = serializers.CharField()

    montant_total = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        coerce_to_string=True,
    )

    total_paye = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        coerce_to_string=True,
    )

    reste_a_payer = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        coerce_to_string=True,
    )

    stock_consumed = serializers.BooleanField()
    

class StockAuditResponseSerializer(serializers.Serializer):
    created = serializers.IntegerField(default=0)
    already = serializers.IntegerField(default=0)
    lines_done = serializers.IntegerField(default=0)
    

class VentePaiementResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    uuid = serializers.UUIDField()
    numero_vente = serializers.CharField()
    montant_total = serializers.DecimalField(max_digits=14, decimal_places=2)

class ClientPaiementResponseSerializer(serializers.Serializer):
    """
    Informations du client après encaissement
    partiel ou intégral d'une facture.
    """

    id = serializers.IntegerField()

    nom = serializers.CharField()

    prenom = serializers.CharField()

    telephone = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
    )

class PaiementFactureMultiModeResponseSerializer(
    serializers.Serializer
):
    """
    Réponse d'un paiement multimode
    effectué avec succès.
    """

    status = serializers.ChoiceField(
        choices=["success"],
        help_text="Résultat de l'opération de paiement.",
    )

    message = serializers.CharField()

    paiement_id = serializers.IntegerField()

    vente = VentePaiementResponseSerializer(
        required=False,
        allow_null=True,
    )

    facture = FacturePaiementResponseSerializer()

    client = ClientPaiementResponseSerializer(
        required=False,
        allow_null=True,
    )

    lignes = PaiementLigneResponseSerializer(
        many=True,
    )

    stock = StockAuditResponseSerializer()

    facture_pdf_url = serializers.URLField(
        required=False,
        allow_null=True,
        help_text=(
            "URL sécurisée du PDF original. "
            "Null si la finalisation documentaire "
            "n'est pas terminée."
        ),
    )

    facture_download_url = serializers.URLField(
        required=False,
        allow_null=True,
        help_text=(
            "URL sécurisée de téléchargement. "
            "Identique à facture_pdf_url."
        ),
    )
    
# ============================================================
# IDENTIFICATION OU CRÉATION DU CLIENT
# ============================================================

class ClientInputSerializer(serializers.Serializer):
    """
    Identification ou création d'un client.

    Client existant :
    - identification par ID ;
    - ou identification par téléphone.

    Nouveau client :
    - nom obligatoire ;
    - prénom obligatoire ;
    - téléphone facultatif.

    La recherche et la création sont centralisées
    dans sale/services/client_service.py.
    """

    id = serializers.IntegerField(
        required=False,
        min_value=1,
    )

    nom = serializers.CharField(
        max_length=100,
        required=False,
        trim_whitespace=True,
    )

    prenom = serializers.CharField(
        max_length=100,
        required=False,
        trim_whitespace=True,
    )

    telephone = serializers.CharField(
        max_length=50,
        required=False,
        allow_blank=True,
        allow_null=True,
        trim_whitespace=True,
    )

    cni = serializers.CharField(
        max_length=50,
        required=False,
        allow_blank=True,
        allow_null=True,
    )

    address = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
        allow_null=True,
    )

    # ========================================================
    # 1. NORMALISATION DU TÉLÉPHONE
    # ========================================================

    def validate_telephone(self, value):

        try:

            return normaliser_telephone(
                value,
                obligatoire=False,
            )

        except DjangoValidationError as exc:

            raise serializers.ValidationError(
                exc.messages
            ) from exc

    # ========================================================
    # 2. VALIDATION DES DONNÉES CLIENT
    # ========================================================

    def validate(self, attrs):

        attrs = super().validate(attrs)

        # Objet vide : conserver le client actuel.
        if not attrs:
            return attrs

        # Identification par ID.
        if attrs.get("id") is not None:
            return attrs

        # Identification ou création par téléphone.
        if attrs.get("telephone"):
            return attrs

        # Création d'un client sans téléphone.
        errors = {}

        if not attrs.get("nom"):
            errors["nom"] = (
                "Le nom est obligatoire."
            )

        if not attrs.get("prenom"):
            errors["prenom"] = (
                "Le prénom est obligatoire."
            )

        if errors:
            raise serializers.ValidationError(
                errors
            )

        return attrs


# ==========================================================
# UPDATE VENTE AVANT PAIEMENT
# ==========================================================
class UpdateVenteProduitItemSerializer(serializers.Serializer):
    """
    Modification d'une ligne de bijou avant paiement.

    Identification exacte :
    - produit_line_id : recherche manuelle ;
    - qr : scan du QR code ProduitLine.

    Un seul identifiant est autorisé.

    Règles :
    - Quantité strictement positive.
    - Prix de vente au gramme positif ou nul.
    - Remise positive ou nulle.
    - Le pourcentage occasion est géré par le backend.
    - Aucun mouvement SALE_OUT ici.
    """

    produit_line_id = serializers.IntegerField(
        required=False,
        min_value=1,
    )

    qr = serializers.CharField(
        required=False,
        allow_blank=False,
        trim_whitespace=True,
    )

    quantite = serializers.IntegerField(
        required=True,
        min_value=1,
    )

    prix_vente_grammes = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        required=False,
        default=Decimal("0.00"),
        min_value=Decimal("0.00"),
    )

    remise = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        required=False,
        default=Decimal("0.00"),
        min_value=Decimal("0.00"),
    )

    # ========================================================
    # VALIDATION
    # ========================================================

    def validate(self, attrs):
        attrs = super().validate(attrs)

        produit_line_id = attrs.get("produit_line_id")
        qr = attrs.get("qr")

        # 1. Identifiant obligatoire
        if produit_line_id is None and not qr:
            raise serializers.ValidationError({
                "produit_line": (
                    "Vous devez fournir produit_line_id ou qr."
                )
            })

        # 2. Un seul identifiant autorisé
        if produit_line_id is not None and qr:
            raise serializers.ValidationError({
                "produit_line": (
                    "Fournissez uniquement un identifiant : "
                    "produit_line_id ou qr."
                )
            })

        return attrs
    

class UpdateVenteProduitSerializer(serializers.Serializer):
    vendor_email = serializers.EmailField(required=False)

    client = ClientInputSerializer(required=False)

    produits = UpdateVenteProduitItemSerializer(many=True)

    reason = serializers.CharField(
        required=False,
        allow_blank=True,
        default="Modification vente avant paiement",
    )

    def validate_produits(self, value):
        if not value:
            raise serializers.ValidationError(
                "La liste des produits ne peut pas être vide."
            )
        return value


# ==========================================================
# CANCEL PROFORMA
# ==========================================================

class CancelProformaVenteSerializer(serializers.Serializer):
    reason = serializers.CharField(
        required=False,
        allow_blank=True,
        default="Annulation vente proforma avant paiement",
    )


# ==========================================================
# RETOUR CLIENT APRÈS PAIEMENT
# ==========================================================

class RetourVenteProduitItemSerializer(serializers.Serializer):
    vente_ligne_id = serializers.IntegerField()
    quantite = serializers.IntegerField(min_value=1)


class RetourVenteProduitSerializer(serializers.Serializer):
    produits = RetourVenteProduitItemSerializer(
        many=True,
        required=False,
    )

    reason = serializers.CharField(
        required=False,
        allow_blank=True,
        default="Retour client sous 72h",
    )

    def validate_produits(self, value):
        """
        Si produits est absent ou vide :
        retour complet.

        Si produits est fourni :
        retour partiel.
        """
        return value



# ============================================================
# LISTE COMMUNE — FACTURES ET PRESTATIONS
# ============================================================

class OperationAPayerSerializer(serializers.Serializer):

    id = serializers.IntegerField()

    type_operation = serializers.ChoiceField(
        choices=[
            "facture",
            "prestation",
        ],
    )

    numero_operation = serializers.CharField()

    numero_facture = serializers.CharField(
        allow_null=True,
    )

    numero_prestation = serializers.CharField(
        allow_null=True,
    )

    vente_id = serializers.IntegerField()

    facture_uuid = serializers.UUIDField(
        allow_null=True,
    )

    client = serializers.DictField(
        allow_null=True,
    )

    bijouterie = serializers.DictField()

    montant_total = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
    )

    total_paye = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
    )

    reste_a_payer = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
    )

    status = serializers.ChoiceField(
        choices=[
            "non_paye",
            "partiel",
            "paye",
        ],
    )

    date_creation = serializers.DateTimeField()
    
    

# ============================================================
# SERIALIZERS DE REPONSE — CREATION VENTE
# ============================================================


# ============================================================
# 1. FACTURE PROFORMA
# ============================================================

class FactureProformaResponseSerializer(serializers.Serializer):

    facture_id = serializers.IntegerField()

    uuid = serializers.UUIDField(
        help_text="UUID utilisé pour télécharger le PDF A5."
    )

    numero_facture = serializers.CharField(
        help_text=(
            "Référence du document. "
            "Pour une proforma, contient "
            "le numéro de proforma."
        ),
    )

    type_facture = serializers.CharField()

    status_facture = serializers.CharField()

    montant_ht = serializers.CharField()

    appliquer_tva = serializers.BooleanField()

    taux_tva = serializers.CharField(
        allow_null=True,
    )

    montant_tva = serializers.CharField(
        allow_null=True,
    )

    montant_total = serializers.CharField()


# ============================================================
# 2. LIGNE DE BIJOU
# ============================================================

class VenteProduitCreateItemResponseSerializer(
    serializers.Serializer
):

    ligne_id = serializers.IntegerField()

    produit_line_id = serializers.IntegerField()

    produit_line_uuid = serializers.UUIDField()

    produit_id = serializers.IntegerField()

    produit_nom = serializers.CharField()

    sku = serializers.CharField(
        allow_null=True,
        allow_blank=True,
    )

    etat = serializers.ChoiceField(
        choices=["N", "O"],
    )

    quantite = serializers.IntegerField()

    poids_unitaire_vente = serializers.CharField()

    prix_vente_grammes = serializers.CharField()

    montant_ht = serializers.CharField()

    pourcentage_occasion = serializers.CharField()

    reduction_occasion = serializers.CharField()

    montant_reduction = serializers.CharField()

    remise = serializers.CharField()

    montant_total = serializers.CharField()


# ============================================================
# 3. LIGNE DE PRESTATION
# ============================================================

class VenteAutreCreateItemResponseSerializer(
    serializers.Serializer
):

    id = serializers.IntegerField()

    type_prestation = serializers.CharField()

    libelle_prestation = serializers.CharField()

    quantite = serializers.IntegerField()

    prix_unitaire = serializers.CharField()

    montant_total = serializers.CharField()


# ============================================================
# 4. BIJOUTERIE
# ============================================================

class VenteCreateBijouterieResponseSerializer(
    serializers.Serializer
):

    id = serializers.IntegerField()

    nom = serializers.CharField()


# ============================================================
# 5. CLIENT
# ============================================================

class VenteCreateClientResponseSerializer(
    serializers.Serializer
):

    id = serializers.IntegerField(
        allow_null=True,
    )

    nom = serializers.CharField(
        allow_null=True,
        allow_blank=True,
    )

    prenom = serializers.CharField(
        allow_null=True,
        allow_blank=True,
    )

    telephone = serializers.CharField(
        allow_null=True,
        allow_blank=True,
    )


# ============================================================
# 6. REPONSE COMPLETE DE CREATION
# ============================================================

class VenteCreateResponseSerializer(
    serializers.Serializer
):
    """
    Réponse de création d'une vente de bijoux
    ou d'une vente mixte.

    Ce serializer documente la réponse HTTP 201.
    Aucun paiement ni mouvement SALE_OUT
    n'est effectué à cette étape.
    """

    message = serializers.CharField()

    vente_id = serializers.IntegerField()

    numero_vente = serializers.CharField()

    numero_prestation = serializers.CharField(
        allow_null=True,
        help_text="Toujours null dans ce circuit de vente.",
    )

    type_vente = serializers.ChoiceField(
        choices=["bijoux", "mixte"],
    )

    paiement_direct = serializers.BooleanField(
        help_text="Toujours false à la création.",
    )

    paiement_effectue = serializers.BooleanField(
        help_text="Toujours false à la création.",
    )

    recu_paiement = serializers.JSONField(
        allow_null=True,
        help_text="Toujours null à la création.",
    )

    montant_total_vente = serializers.CharField()

    facture = FactureProformaResponseSerializer()

    audit_created = serializers.BooleanField()

    bijouterie = (
        VenteCreateBijouterieResponseSerializer()
    )

    client = VenteCreateClientResponseSerializer()

    produits = (
        VenteProduitCreateItemResponseSerializer(
            many=True,
        )
    )

    autres = (
        VenteAutreCreateItemResponseSerializer(
            many=True,
        )
    )
