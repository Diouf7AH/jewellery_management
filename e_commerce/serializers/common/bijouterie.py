from rest_framework import serializers

from store.models import Bijouterie


class EcommerceBijouterieSerializer(serializers.ModelSerializer):

    telephone = serializers.SerializerMethodField(
        help_text="Numéro de téléphone principal de la bijouterie."
    )

    def get_telephone(self, obj):
        return (
            obj.telephone_portable_1
            or obj.telephone_portable_2
            or obj.telephone_portable_3
            or obj.telephone_portable_4
            or obj.telephone_portable_5
            or obj.telephone_fix
            or ""
        )

    class Meta:
        model = Bijouterie

        fields = [
            "id",
            "nom",
            "adresse",
            "telephone",
            "whatsapp",
            "logo_blanc",
            "logo_noir",
            "nom_de_domaine",
            "facebook",
            "instagram",
            "tiktok",
            "youtube",
        ]

        read_only_fields = fields
        

