from rest_framework import serializers

from store.models import Categorie


class EcommerceCategorieSerializer(serializers.ModelSerializer):

    class Meta:
        model = Categorie

        fields = [
            "id",
            "nom",
            "image",
        ]

        read_only_fields = fields
        
        

