# compte_depot/services/client_depot_service.py

from django.core.exceptions import ValidationError
from django.db import connection, transaction

from compte_depot.models import ClientDepot
from sale.models import Client

# ============================================================
# CRÉER UN PROFIL DÉPÔT POUR UN CLIENT COMMERCIAL EXISTANT
# ============================================================

@transaction.atomic
def creer_profil_depot_client_existant(
    client,
    bijouterie,
):
    """
    Crée uniquement le profil ClientDepot d'un client
    commercial existant.

    Garanties :

    - Aucun doublon du client commercial.
    - Aucune modification du parent Client.
    - Verrouillage du client pendant l'opération.
    - Réutilisation du profil dépôt existant.
    - Interdiction de changer automatiquement
      la bijouterie du profil dépôt.

    L'identité du client et les autorisations doivent
    être vérifiées par la couche appelante.
    """

    # ========================================================
    # 1. VALIDATION DES PARAMÈTRES
    # ========================================================

    if not client or not client.pk:

        raise ValidationError({
            "client": (
                "Un client commercial enregistré "
                "est obligatoire."
            )
        })

    if not bijouterie or not bijouterie.pk:

        raise ValidationError({
            "bijouterie": (
                "Une bijouterie enregistrée "
                "est obligatoire."
            )
        })

    # ========================================================
    # 2. VERROUILLAGE DU CLIENT COMMERCIAL
    # ========================================================

    try:

        client = (
            Client.objects
            .select_for_update()
            .get(pk=client.pk)
        )

    except Client.DoesNotExist as exc:

        raise ValidationError({
            "client": "Client commercial introuvable."
        }) from exc

    # ========================================================
    # 3. RECHERCHER UN PROFIL DÉPÔT EXISTANT
    # ========================================================

    profil = (
        ClientDepot.objects
        .select_for_update()
        .filter(pk=client.pk)
        .first()
    )

    # ========================================================
    # 4. PROFIL DÉPÔT DÉJÀ EXISTANT
    # ========================================================

    if profil is not None:

        if profil.bijouterie_id is None:

            raise ValidationError({
                "bijouterie": (
                    "Ce client possède déjà un profil dépôt "
                    "sans bijouterie associée. "
                    "Une vérification est nécessaire."
                )
            })

        if profil.bijouterie_id != bijouterie.pk:

            raise ValidationError({
                "bijouterie": (
                    "Ce client possède déjà un profil "
                    "dépôt dans une autre bijouterie."
                )
            })

        return profil

    # ========================================================
    # 5. RÉCUPÉRATION DU LIEN D'HÉRITAGE DJANGO
    # ========================================================

    parent_link = (
        ClientDepot._meta.get_ancestor_link(Client)
    )

    if parent_link is None:

        raise ValidationError({
            "client": (
                "ClientDepot ne possède pas de lien "
                "d'héritage avec Client."
            )
        })

    # ========================================================
    # 6. RÉCUPÉRATION DES INFORMATIONS SQL
    # ========================================================

    quote = connection.ops.quote_name

    table = quote(
        ClientDepot._meta.db_table
    )

    parent_col = quote(
        parent_link.column
    )

    bijouterie_col = quote(
        ClientDepot._meta.get_field(
            "bijouterie"
        ).column
    )

    photo_field = (
        ClientDepot._meta.get_field("photo")
    )

    photo_col = quote(
        photo_field.column
    )

    photo_default = photo_field.get_default()

    # ========================================================
    # 7. INSERTION UNIQUEMENT DANS LA TABLE ENFANT
    # ========================================================

    with connection.cursor() as cursor:

        cursor.execute(
            f"""
            INSERT INTO {table}
                (
                    {parent_col},
                    {bijouterie_col},
                    {photo_col}
                )
            VALUES (%s, %s, %s)
            """,
            [
                client.pk,
                bijouterie.pk,
                photo_default,
            ],
        )

    # ========================================================
    # 8. RÉCUPÉRATION DU PROFIL CRÉÉ
    # ========================================================

    profil = (
        ClientDepot.objects
        .select_related("bijouterie")
        .get(pk=client.pk)
    )

    # ========================================================
    # 9. RETOUR DU PROFIL
    # ========================================================

    return profil

