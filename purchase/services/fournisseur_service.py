# purchase/services/fournisseur_service.py

from __future__ import annotations

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework.exceptions import ValidationError

from backend.utils.telephone import normaliser_telephone
from purchase.models import Fournisseur

# ============================================================
# NORMALISATION DU TÉLÉPHONE
# ============================================================

def normaliser_telephone_fournisseur(telephone):

    try:

        return normaliser_telephone(
            telephone,
            obligatoire=True,
        )

    except DjangoValidationError as exc:

        raise ValidationError({
            "telephone": exc.messages,
        }) from exc


# ============================================================
# RECHERCHE D'UN FOURNISSEUR
# ============================================================

def rechercher_fournisseur(*, telephone):
    """
    Recherche exacte par téléphone normalisé.

    Retourne :
        - Fournisseur si trouvé ;
        - None dans le cas contraire.

    Aucune modification de la base de données.
    """

    telephone = normaliser_telephone_fournisseur(
        telephone
    )

    return Fournisseur.objects.filter(
        telephone=telephone,
    ).first()


# ============================================================
# RÉCUPÉRATION OU CRÉATION DU FOURNISSEUR
# ============================================================

@transaction.atomic
def recuperer_ou_creer_fournisseur(
    *,
    fournisseur_id=None,
    fournisseur_data=None,
):
    """
    Deux possibilités :

    1. Récupérer un fournisseur par son ID.

    2. Rechercher par téléphone :
       - existant : récupérer ;
       - inexistant : créer.

    Ne modifie jamais automatiquement les informations
    d'un fournisseur existant.
    """

    # ========================================================
    # VALIDATION DES PARAMÈTRES
    # ========================================================

    if (
        fournisseur_id is not None
        and fournisseur_data is not None
    ):

        raise ValidationError({
            "fournisseur": (
                "Sélectionnez un fournisseur existant "
                "ou renseignez un nouveau fournisseur, "
                "mais pas les deux."
            )
        })

    if (
        fournisseur_id is None
        and fournisseur_data is None
    ):

        raise ValidationError({
            "fournisseur": (
                "Le fournisseur est obligatoire."
            )
        })

    # ========================================================
    # CAS 1 : FOURNISSEUR EXISTANT PAR ID
    # ========================================================

    if fournisseur_id is not None:

        fournisseur = Fournisseur.objects.filter(
            pk=fournisseur_id,
        ).first()

        if fournisseur is None:

            raise ValidationError({
                "fournisseur_id": (
                    "Fournisseur introuvable."
                )
            })

        return fournisseur

    # ========================================================
    # CAS 2 : FOURNISSEUR PAR TÉLÉPHONE
    # ========================================================

    telephone = normaliser_telephone_fournisseur(
        fournisseur_data.get("telephone")
    )

    fournisseur = Fournisseur.objects.filter(
        telephone=telephone,
    ).first()

    if fournisseur is not None:

        return fournisseur

    # ========================================================
    # INFORMATIONS DU NOUVEAU FOURNISSEUR
    # ========================================================

    nom = (
        fournisseur_data.get("nom") or ""
    ).strip()

    prenom = (
        fournisseur_data.get("prenom") or ""
    ).strip()

    address = (
        fournisseur_data.get("address") or ""
    ).strip()

    if not nom:

        raise ValidationError({
            "fournisseur": {
                "nom": (
                    "Le nom du fournisseur est obligatoire."
                )
            }
        })

    for champ, valeur in (
        ("nom", nom),
        ("prenom", prenom),
        ("address", address),
    ):

        if len(valeur) > 100:

            raise ValidationError({
                "fournisseur": {
                    champ: (
                        "Ce champ ne peut pas dépasser "
                        "100 caractères."
                    )
                }
            })

    # ========================================================
    # CRÉATION SÉCURISÉE
    # ========================================================

    fournisseur, created = (
        Fournisseur.objects.get_or_create(
            telephone=telephone,
            defaults={
                "nom": nom,
                "prenom": prenom,
                "address": address,
            },
        )
    )

    return fournisseur