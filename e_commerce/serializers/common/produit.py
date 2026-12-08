# e_commerce/serializers/common/produit.py

from rest_framework import serializers

from store.models import Produit

# ============================================================
# INFORMATIONS TECHNIQUES DU PRODUIT
# ============================================================

class EcommerceProduitReferenceSerializer(
    serializers.ModelSerializer
):
    """
    Informations originales du produit.

    Les caractéristiques techniques proviennent
    exclusivement de l'application store.

    Serializer commun en lecture seule.
    """

    categorie_nom = serializers.CharField(
        source="categorie.nom",
        read_only=True,
    )

    modele_nom = serializers.CharField(
        source="modele.modele",
        read_only=True,
        allow_null=True,
    )

    marque_nom = serializers.CharField(
        source="marque.marque",
        read_only=True,
    )

    purete_nom = serializers.CharField(
        source="purete.purete",
        read_only=True,
    )

    produit_url = serializers.CharField(
        read_only=True,
    )

    class Meta:

        model = Produit

        fields = [
            "id",
            "uuid",
            "sku",
            "slug",
            "nom",
            "image",
            "description",
            "categorie",
            "categorie_nom",
            "modele",
            "modele_nom",
            "marque",
            "marque_nom",
            "purete",
            "purete_nom",
            "matiere",
            "genre",
            "poids",
            "taille",
            "produit_url",
        ]

        read_only_fields = fields
        
        
