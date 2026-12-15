# sale/services/client_service.py

from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from backend.utils.telephone import normaliser_telephone
from sale.models import Client
from sale.services.client_bijouterie_service import (
    associer_client_bijouterie, verifier_client_associe)
from store.models import Bijouterie

# ============================================================
# 1. VALIDATION DE LA BIJOUTERIE
# ============================================================

def _verifier_bijouterie(bijouterie):

    if (
        not isinstance(bijouterie, Bijouterie)
        or not bijouterie.pk
    ):
        raise ValidationError({
            "bijouterie": "Une bijouterie valide est obligatoire."
        })

    if not Bijouterie.objects.filter(
        pk=bijouterie.pk
    ).exists():
        raise ValidationError({
            "bijouterie": "Bijouterie introuvable."
        })


# ============================================================
# 2. VALIDATION DES DONNÉES CLIENT
# ============================================================

def _verifier_client_data(client_data):

    if not isinstance(client_data, dict):
        raise ValidationError({
            "client": "Un objet client est attendu."
        })


# ============================================================
# 3. NORMALISATION DES CHAMPS TEXTE
# ============================================================

def _normaliser_texte(value, *, field):

    if value is None:
        return ""

    if not isinstance(value, str):
        raise ValidationError({
            field: "Une chaîne de caractères est attendue."
        })

    return value.strip()


# ============================================================
# 4. VÉRIFICATION DE L'IDENTITÉ DU CLIENT EXISTANT
# ============================================================

def _verifier_identite_client(
    *,
    client,
    client_data,
):
    """
    Vérifie la cohérence des informations fournies.

    Ne modifie jamais automatiquement une fiche existante.
    Cette comparaison ne constitue pas une preuve d'identité.
    """

    for champ in ("nom", "prenom", "cni"):

        valeur_saisie = _normaliser_texte(
            client_data.get(champ),
            field=champ,
        )

        if not valeur_saisie:
            continue

        valeur_existante = str(
            getattr(client, champ, "") or ""
        ).strip()

        if (
            valeur_saisie.casefold()
            != valeur_existante.casefold()
        ):
            raise ValidationError({
                "client": (
                    "Les informations du client "
                    "doivent être vérifiées."
                )
            })


# ============================================================
# 5. RECHERCHER UN CLIENT PAR TÉLÉPHONE
# ============================================================

def rechercher_client_par_telephone(
    *,
    telephone,
    bijouterie,
):
    """
    Recherche un client par son téléphone normalisé.

    Retourne :
        - Client si trouvé et associé à la bijouterie.
        - None si aucun client ne correspond.

    Le service appelant doit avoir préalablement
    vérifié les permissions de l'utilisateur.
    """

    _verifier_bijouterie(bijouterie)

    telephone = normaliser_telephone(
        telephone,
        obligatoire=True,
    )

    try:
        client = Client.objects.get(
            telephone=telephone
        )

    except Client.DoesNotExist:
        return None

    except Client.MultipleObjectsReturned as exc:
        raise ValidationError({
            "telephone": (
                "Plusieurs clients correspondent "
                "à ce numéro de téléphone."
            )
        }) from exc

    verifier_client_associe(
        client=client,
        bijouterie=bijouterie,
    )

    return client


# ============================================================
# 6. CRÉER UN CLIENT
# ============================================================

@transaction.atomic
def creer_client(
    *,
    client_data,
    bijouterie,
    telephone_obligatoire=False,
):
    """
    Crée un nouveau client commercial.

    Crée également son association initiale
    à la bijouterie.

    Ne crée aucun compte dépôt, aucune vente,
    aucune facture et aucune réparation.
    """

    _verifier_bijouterie(bijouterie)

    _verifier_client_data(client_data)

    nom = _normaliser_texte(
        client_data.get("nom"),
        field="nom",
    )

    prenom = _normaliser_texte(
        client_data.get("prenom"),
        field="prenom",
    )

    telephone = normaliser_telephone(
        client_data.get("telephone"),
        obligatoire=telephone_obligatoire,
    )

    cni = _normaliser_texte(
        client_data.get("cni"),
        field="cni",
    ) or None

    address = _normaliser_texte(
        client_data.get("address"),
        field="address",
    ) or None

    # --------------------------------------------------------
    # Nom et prénom obligatoires
    # --------------------------------------------------------

    if not nom:
        raise ValidationError({
            "nom": "Le nom est obligatoire."
        })

    if not prenom:
        raise ValidationError({
            "prenom": "Le prénom est obligatoire."
        })

    # --------------------------------------------------------
    # Préparer le client
    # --------------------------------------------------------

    client = Client(
        nom=nom,
        prenom=prenom,
        telephone=telephone,
        cni=cni,
        address=address,
    )

    # --------------------------------------------------------
    # Validation complète du modèle
    # --------------------------------------------------------

    client.full_clean()

    # --------------------------------------------------------
    # Enregistrement sécurisé
    # --------------------------------------------------------

    try:

        with transaction.atomic():

            client.save(force_insert=True)

    except IntegrityError as exc:

        raise ValidationError({
            "client": (
                "Impossible de créer le client. "
                "Une information unique est peut-être "
                "déjà utilisée. Relancez la recherche."
            )
        }) from exc

    # --------------------------------------------------------
    # Association initiale du nouveau client
    # --------------------------------------------------------

    associer_client_bijouterie(
        client=client,
        bijouterie=bijouterie,
        identite_verifiee=True,
    )

    return client


# ============================================================
# 7. RÉCUPÉRER OU CRÉER UN CLIENT
# ============================================================

@transaction.atomic
def recuperer_ou_creer_client(
    *,
    client_data,
    bijouterie,
    telephone_obligatoire=False,
):
    """
    Récupère un client existant ou crée un nouveau client.

    Ordre de recherche :

        1. Identifiant du client.
        2. Téléphone normalisé.
        3. Création d'un nouveau client.

    Retourne :
        (client, created)

    created = True  : nouveau client.
    created = False : client existant.
    """

    _verifier_bijouterie(bijouterie)

    _verifier_client_data(client_data)

    client_id = client_data.get("id")

    telephone = normaliser_telephone(
        client_data.get("telephone"),
        obligatoire=False,
    )

    # ========================================================
    # 7.1. RECHERCHE PAR IDENTIFIANT
    # ========================================================

    if client_id not in (None, ""):

        if (
            isinstance(client_id, bool)
            or not str(client_id).isascii()
            or not str(client_id).isdecimal()
            or int(client_id) <= 0
        ):
            raise ValidationError({
                "client_id": "Identifiant client invalide."
            })

        try:

            client = (
                Client.objects
                .select_for_update()
                .get(pk=int(client_id))
            )

        except Client.DoesNotExist as exc:

            raise ValidationError({
                "client": "Client introuvable."
            }) from exc

        verifier_client_associe(
            client=client,
            bijouterie=bijouterie,
        )

        telephone_existant = normaliser_telephone(
            client.telephone,
            obligatoire=telephone_obligatoire,
        )

        if (
            telephone is not None
            and telephone != telephone_existant
        ):
            raise ValidationError({
                "telephone": (
                    "Le téléphone ne correspond pas "
                    "au client sélectionné."
                )
            })

        _verifier_identite_client(
            client=client,
            client_data=client_data,
        )

        return client, False

    # ========================================================
    # 7.2. VÉRIFICATION DU TÉLÉPHONE OBLIGATOIRE
    # ========================================================

    telephone = normaliser_telephone(
        telephone,
        obligatoire=telephone_obligatoire,
    )

    # ========================================================
    # 7.3. RECHERCHE PAR TÉLÉPHONE
    # ========================================================

    if telephone:

        try:

            client = (
                Client.objects
                .select_for_update()
                .get(telephone=telephone)
            )

        except Client.DoesNotExist:

            client = None

        except Client.MultipleObjectsReturned as exc:

            raise ValidationError({
                "telephone": (
                    "Plusieurs clients correspondent "
                    "à ce numéro de téléphone."
                )
            }) from exc

        if client is not None:

            verifier_client_associe(
                client=client,
                bijouterie=bijouterie,
            )

            _verifier_identite_client(
                client=client,
                client_data=client_data,
            )

            return client, False

    # ========================================================
    # 7.4. CRÉATION DU NOUVEAU CLIENT
    # ========================================================

    donnees_creation = {
        **client_data,
        "telephone": telephone,
    }

    client = creer_client(
        client_data=donnees_creation,
        bijouterie=bijouterie,
        telephone_obligatoire=telephone_obligatoire,
    )

    return client, True
