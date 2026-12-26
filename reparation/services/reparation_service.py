# reparation/services/reparation_service.py

"""
Services métier des nettoyages et réparations Rio-Gold.

Responsabilités :
- Création d'un dossier de prestation.
- Numérotation quotidienne par bijouterie.
- Vérification des autorisations.
- Vérification de l'association client / bijouterie.
- Vérification du vendeur.
- Validation des lignes de prestation.
- Calcul du montant total.

Statuts :
- EN_COURS : prestation enregistrée et non payée.
- PRET_PAYE : prestation intégralement payée.

Le dossier est créé avec le statut EN_COURS.

Le passage au statut PRET_PAYE est effectué exclusivement
par le service de paiement après encaissement intégral.
"""

from __future__ import annotations

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from backend.roles import (ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER, ROLE_VENDOR,
                           get_role_name)
from reparation.models import Reparation, ReparationBijou, ReparationCounter
from sale.models import Client, ClientBijouterie
from sale.services.montant_service import money_strict
from store.models import Bijouterie
from vendor.models import Vendor

# ============================================================
# RÔLES AUTORISÉS
# ============================================================

ROLES_CREATION = {
    ROLE_ADMIN,
    ROLE_MANAGER,
    ROLE_VENDOR,
}

ROLES_CONSULTATION = {
    ROLE_ADMIN,
    ROLE_MANAGER,
    ROLE_VENDOR,
    ROLE_CASHIER,
}

ROLES_TICKET_DEPOT = {
    ROLE_ADMIN,
    ROLE_MANAGER,
    ROLE_VENDOR,
}

ROLES_PAIEMENT = {
    ROLE_ADMIN,
    ROLE_MANAGER,
    ROLE_CASHIER,
}

ROLES_RECU_PAIEMENT = {
    ROLE_ADMIN,
    ROLE_MANAGER,
    ROLE_CASHIER,
}

def verifier_permission_reparation(
    *,
    user,
    bijouterie,
    roles_autorises,
):
    """
    Vérifie :
    - l'authentification ;
    - l'activation du compte utilisateur ;
    - le rôle autorisé pour l'opération ;
    - l'activation du profil professionnel ;
    - l'accès à la bijouterie concernée.
    """

    # ========================================================
    # 1. AUTHENTIFICATION
    # ========================================================

    if user is None or not user.is_authenticated:

        raise ValidationError({
            "permission": "Authentification obligatoire."
        })

    if not user.is_active:

        raise ValidationError({
            "permission": "Compte utilisateur désactivé."
        })

    # ========================================================
    # 2. BIJOUTERIE
    # ========================================================

    if bijouterie is None or bijouterie.pk is None:

        raise ValidationError({
            "bijouterie": "Bijouterie obligatoire."
        })

    # ========================================================
    # 3. RÔLE AUTORISÉ
    # ========================================================

    role = (
        get_role_name(user) or ""
    ).strip().lower()

    if role not in roles_autorises:

        raise ValidationError({
            "permission": (
                "Votre rôle ne permet pas cette opération."
            )
        })

    # ========================================================
    # 4. ADMINISTRATEUR
    # ========================================================

    if role == ROLE_ADMIN:

        # Accès global uniquement si le rôle administrateur
        # est autorisé pour cette opération.

        return

    # ========================================================
    # 5. MANAGER
    # ========================================================

    if role == ROLE_MANAGER:

        manager = getattr(
            user,
            "staff_manager_profile",
            None,
        )

        if not manager or not manager.verifie:

            raise ValidationError({
                "permission": (
                    "Profil manager introuvable "
                    "ou désactivé."
                )
            })

        if not manager.bijouteries.filter(
            pk=bijouterie.pk,
        ).exists():

            raise ValidationError({
                "permission": (
                    "Accès à cette bijouterie interdit."
                )
            })

        return

    # ========================================================
    # 6. VENDEUR
    # ========================================================

    if role == ROLE_VENDOR:

        vendor = getattr(
            user,
            "staff_vendor_profile",
            None,
        )

        if not (
            vendor
            and vendor.verifie
            and vendor.bijouterie_id
        ):

            raise ValidationError({
                "permission": (
                    "Profil vendeur introuvable, "
                    "désactivé ou sans bijouterie."
                )
            })

        if vendor.bijouterie_id != bijouterie.pk:

            raise ValidationError({
                "permission": (
                    "Accès à cette bijouterie interdit."
                )
            })

        return

    # ========================================================
    # 7. CAISSIER
    # ========================================================

    if role == ROLE_CASHIER:

        cashier = getattr(
            user,
            "staff_cashier_profile",
            None,
        )

        if not (
            cashier
            and cashier.verifie
            and cashier.bijouterie_id
        ):

            raise ValidationError({
                "permission": (
                    "Profil caissier introuvable, "
                    "désactivé ou sans bijouterie."
                )
            })

        if cashier.bijouterie_id != bijouterie.pk:

            raise ValidationError({
                "permission": (
                    "Accès à cette bijouterie interdit."
                )
            })

        return

    # ========================================================
    # 8. AUTRES RÔLES
    # ========================================================

    raise ValidationError({
        "permission": "Accès interdit."
    })


# ============================================================
# AUTORISATION SUR UN DOSSIER DE RÉPARATION
# ============================================================

# ============================================================
# AUTORISATION SUR UN DOSSIER DE RÉPARATION
# ============================================================

def verifier_permission_dossier_reparation(
    *,
    user,
    reparation,
    roles_autorises,
):
    """
    Vérifie les permissions sur un dossier précis.

    - Admin : toutes les réparations, si son rôle est autorisé.
    - Manager : réparations de ses bijouteries.
    - Caissier : réparations de sa bijouterie.
    - Vendeur : uniquement ses propres réparations
                dans sa bijouterie.

    Les rôles autorisés dépendent de l'opération.
    """

    # ========================================================
    # 1. VÉRIFICATION DU DOSSIER
    # ========================================================

    if reparation is None or reparation.pk is None:

        raise ValidationError({
            "reparation": "Réparation invalide."
        })

    # ========================================================
    # 2. VÉRIFICATION DES PERMISSIONS GÉNÉRALES
    # ========================================================

    verifier_permission_reparation(
        user=user,
        bijouterie=reparation.bijouterie,
        roles_autorises=roles_autorises,
    )

    # ========================================================
    # 3. RÔLE DE L'UTILISATEUR
    # ========================================================

    role = (
        get_role_name(user) or ""
    ).strip().lower()

    # ========================================================
    # 4. CONTRÔLE DU PROPRIÉTAIRE DE LA RÉPARATION
    # ========================================================

    if role == ROLE_VENDOR:

        vendor = getattr(
            user,
            "staff_vendor_profile",
            None,
        )

        if (
            vendor is None
            or reparation.vendeur_id != vendor.pk
        ):

            raise ValidationError({
                "permission": (
                    "Cette réparation ne vous appartient pas."
                )
            })


# ============================================================
# RÉCUPÉRATION OU CRÉATION DU CLIENT
# ============================================================

def _recuperer_ou_creer_client(
    *,
    client_id=None,
    client_data=None,
):
    """
    Récupère un client existant ou crée un nouveau client.

    Règles :
    - client_id ou client_data, mais pas les deux.
    - Téléphone obligatoire pour toute prestation.
    - Recherche par téléphone normalisé.
    - Aucun doublon de client.
    - Ne modifie pas les informations d'un client existant.

    Cette fonction doit être appelée dans une transaction
    atomique.
    """

    # ========================================================
    # 1. VALIDATION DES PARAMÈTRES
    # ========================================================

    if client_id is None and client_data is None:

        raise ValidationError({
            "client": (
                "Veuillez sélectionner un client existant "
                "ou renseigner un nouveau client."
            )
        })

    if client_id is not None and client_data is not None:

        raise ValidationError({
            "client": (
                "Veuillez fournir client_id ou client_data, "
                "mais pas les deux."
            )
        })

    # ========================================================
    # 2. CLIENT EXISTANT PAR IDENTIFIANT
    # ========================================================

    if client_id is not None:

        try:
            client = Client.objects.get(
                pk=client_id,
            )

        except Client.DoesNotExist:

            raise ValidationError({
                "client_id": "Client introuvable."
            })

        if not client.telephone:

            raise ValidationError({
                "telephone": (
                    "Le numéro de téléphone du client "
                    "est obligatoire pour cette prestation."
                )
            })

        return client

    # ========================================================
    # 3. VALIDATION DES INFORMATIONS DU CLIENT
    # ========================================================

    if not isinstance(client_data, dict):

        raise ValidationError({
            "client": "Informations du client invalides."
        })

    telephone = client_data.get("telephone")

    if not isinstance(telephone, str) or not telephone.strip():

        raise ValidationError({
            "telephone": (
                "Le numéro de téléphone est obligatoire."
            )
        })

    # ========================================================
    # 4. NORMALISATION DU TÉLÉPHONE
    # ========================================================

    client_temporaire = Client(
        telephone=telephone,
    )

    client_temporaire.clean()

    telephone = client_temporaire.telephone

    if not telephone:

        raise ValidationError({
            "telephone": "Numéro de téléphone invalide."
        })

    # ========================================================
    # 5. RECHERCHE DU CLIENT PAR TÉLÉPHONE
    # ========================================================

    client = Client.objects.filter(
        telephone=telephone,
    ).first()

    if client is not None:

        return client

    # ========================================================
    # 6. VALIDATION DU NOUVEAU CLIENT
    # ========================================================

    prenom = client_data.get("prenom", "")
    nom = client_data.get("nom", "")

    erreurs = {}

    if not isinstance(prenom, str) or not prenom.strip():

        erreurs["prenom"] = "Le prénom est obligatoire."

    elif len(prenom.strip()) > 100:

        erreurs["prenom"] = (
            "Le prénom ne doit pas dépasser 100 caractères."
        )

    if not isinstance(nom, str) or not nom.strip():

        erreurs["nom"] = "Le nom est obligatoire."

    elif len(nom.strip()) > 100:

        erreurs["nom"] = (
            "Le nom ne doit pas dépasser 100 caractères."
        )

    if erreurs:

        raise ValidationError({
            "client": erreurs,
        })

    # ========================================================
    # 7. CRÉATION SÉCURISÉE DU CLIENT
    # ========================================================

    client, _ = Client.objects.get_or_create(
        telephone=telephone,
        defaults={
            "prenom": prenom.strip(),
            "nom": nom.strip(),
        },
    )

    return client


# ============================================================
# ASSOCIATION CLIENT / BIJOUTERIE
# ============================================================

# ============================================================
# ASSOCIATION AUTOMATIQUE CLIENT / BIJOUTERIE
# ============================================================

def _associer_client_bijouterie(
    *,
    client,
    bijouterie,
):
    """
    Associe un client à une bijouterie si nécessaire.

    À appeler après vérification des permissions
    et confirmation de l'identité du client.
    """

    if (
        client is None
        or client.pk is None
        or bijouterie is None
        or bijouterie.pk is None
    ):

        raise ValidationError({
            "client": "Client ou bijouterie invalide."
        })

    association, _ = ClientBijouterie.objects.get_or_create(
        client=client,
        bijouterie=bijouterie,
    )

    return association


def _verifier_association_client(
    *,
    client,
    bijouterie,
):
    """
    Le client doit être associé à la bijouterie
    après vérification de son identité.
    """

    if (
        client is None
        or client.pk is None
        or bijouterie is None
        or bijouterie.pk is None
    ):
        raise ValidationError({
            "client": "Client ou bijouterie invalide."
        })

    existe = ClientBijouterie.objects.filter(
        client_id=client.pk,
        bijouterie_id=bijouterie.pk,
    ).exists()

    if not existe:
        raise ValidationError({
            "client": (
                "Client non associé à cette bijouterie. "
                "Vérifiez son identité avant l'association."
            )
        })


# ============================================================
# VALIDATION DES LIGNES DE PRESTATION
# ============================================================

def _preparer_bijoux(
    bijoux_data,
    type_prestation=Reparation.TypePrestation.REPARATION,
):
    """
    Valide les lignes d'un dossier.

    Nettoyage :
        Une seule ligne descriptive avec un prix global.

    Réparation :
        Une ou plusieurs lignes descriptives.

    Chaque ligne contient uniquement :
        - Une description.
        - Un prix.

    La photo globale appartient au dossier principal.
    """

    # ========================================================
    # 1. VALIDATION DU TYPE DE PRESTATION
    # ========================================================

    if type_prestation not in Reparation.TypePrestation.values:

        raise ValidationError({
            "type_prestation": (
                "Type de prestation invalide."
            )
        })

    # ========================================================
    # 2. VALIDATION DE LA LISTE
    # ========================================================

    if not isinstance(bijoux_data, (list, tuple)):

        raise ValidationError({
            "bijoux": (
                "Une liste de bijoux est obligatoire."
            )
        })

    if not bijoux_data:

        raise ValidationError({
            "bijoux": (
                "Ajoutez au moins une ligne descriptive."
            )
        })

    # Nettoyage : une seule ligne.

    if (
        type_prestation
        == Reparation.TypePrestation.NETTOYAGE

        and len(bijoux_data) != 1
    ):

        raise ValidationError({
            "bijoux": (
                "Un nettoyage doit contenir exactement "
                "une seule ligne descriptive."
            )
        })

    bijoux_prepares = []

    montant_total = Decimal("0.00")

    # ========================================================
    # 3. TRAITEMENT DES LIGNES
    # ========================================================

    for numero_ligne, donnees in enumerate(
        bijoux_data,
        start=1,
    ):

        if not isinstance(donnees, dict):

            raise ValidationError({
                "bijoux": (
                    f"Ligne {numero_ligne} : "
                    "données invalides."
                )
            })

        # ----------------------------------------------------
        # INTERDICTION DES PHOTOS INDIVIDUELLES
        # ----------------------------------------------------

        if "photo" in donnees:

            raise ValidationError({
                "bijoux": (
                    "La photo doit être renseignée "
                    "au niveau du dossier."
                )
            })

        # ----------------------------------------------------
        # DESCRIPTION DU BIJOU
        # ----------------------------------------------------

        description = donnees.get(
            "description_bijou"
        )

        if (
            not isinstance(description, str)
            or not description.strip()
        ):

            raise ValidationError({
                "bijoux": (
                    f"Ligne {numero_ligne} : "
                    "la description est obligatoire."
                )
            })

        description = description.strip()

        # ----------------------------------------------------
        # VALIDATION DU PRIX
        # ----------------------------------------------------

        prix = money_strict(
            donnees.get("prix_reparation"),

            field=(
                f"bijoux[{numero_ligne}].prix_reparation"
            ),
        )

        if not (
            Decimal("0.00")
            < prix
            < Decimal("1000000000000")
        ):

            raise ValidationError({
                "bijoux": (
                    f"Ligne {numero_ligne} : "
                    "prix invalide."
                )
            })

        # ----------------------------------------------------
        # CALCUL DU MONTANT TOTAL
        # ----------------------------------------------------

        montant_total += prix

        # ----------------------------------------------------
        # PRÉPARATION DE LA LIGNE
        # ----------------------------------------------------

        bijoux_prepares.append({

            "numero_ligne": numero_ligne,

            "description_bijou": description,

            "prix_reparation": prix,
        })

    # ========================================================
    # 4. VALIDATION DU MONTANT TOTAL
    # ========================================================

    if not (
        Decimal("0.00")
        < montant_total
        < Decimal("1000000000000")
    ):

        raise ValidationError({
            "bijoux": (
                "Le montant total est invalide."
            )
        })

    return bijoux_prepares, montant_total


# ============================================================
# CRÉATION D'UN NETTOYAGE OU D'UNE RÉPARATION
# ============================================================

@transaction.atomic
def creer_reparation(
    *,
    bijoux_data,
    bijouterie_id=None,
    vendeur_id=None,
    client_id=None,
    client_data=None,
    type_prestation=Reparation.TypePrestation.REPARATION,
    date_prevue=None,
    photo=None,
    user=None,
):
    """
    Crée un dossier de nettoyage ou de réparation.

    Fonctionnement :
    - Vérification de la bijouterie.
    - Vérification des permissions.
    - Vérification du vendeur.
    - Récupération ou création du client.
    - Association client / bijouterie.
    - Validation des lignes.
    - Calcul du montant total.
    - Numérotation atomique.
    - Enregistrement d'une seule photo globale.
    - Statut initial EN_COURS.

    Aucun paiement, aucune vente et aucune facture
    ne sont créés lors du dépôt.
    """

        # ========================================================
    # 1. AUTHENTIFICATION ET RÔLE
    # ========================================================

    if (
        user is None
        or not user.is_authenticated
        or not user.is_active
    ):

        raise ValidationError({
            "permission": "Authentification obligatoire."
        })

    role = (
        get_role_name(user) or ""
    ).strip().lower()

    # ========================================================
    # 2. VENDEUR CONNECTÉ
    # ========================================================

    if role == ROLE_VENDOR:

        vendeur = getattr(
            user,
            "staff_vendor_profile",
            None,
        )

        if (
            vendeur is None
            or vendeur.user_id != user.pk
            or not vendeur.verifie
        ):

            raise ValidationError({
                "vendeur": (
                    "Profil vendeur introuvable "
                    "ou non vérifié."
                )
            })

        if not vendeur.bijouterie_id:

            raise ValidationError({
                "bijouterie": (
                    "Aucune bijouterie associée "
                    "à votre profil vendeur."
                )
            })

        # Protection contre l'usurpation d'un vendeur.

        if (
            vendeur_id is not None
            and vendeur_id != vendeur.pk
        ):

            raise ValidationError({
                "vendeur_id": (
                    "Vous ne pouvez pas créer une prestation "
                    "au nom d'un autre vendeur."
                )
            })

        # Protection contre l'accès à une autre bijouterie.

        if (
            bijouterie_id is not None
            and bijouterie_id != vendeur.bijouterie_id
        ):

            raise ValidationError({
                "bijouterie_id": (
                    "Vous ne pouvez pas créer une prestation "
                    "dans une autre bijouterie."
                )
            })

        # Récupération automatique.

        vendeur_id = vendeur.pk

        bijouterie_id = vendeur.bijouterie_id

        bijouterie = vendeur.bijouterie

        verifier_permission_reparation(
            user=user,
            bijouterie=bijouterie,
            roles_autorises=ROLES_CREATION,
        )

        # ========================================================
    # 3. ADMINISTRATEUR OU MANAGER
    # ========================================================

    elif role in (
        ROLE_ADMIN,
        ROLE_MANAGER,
    ):

        # Bijouterie obligatoire.

        if bijouterie_id is None:

            raise ValidationError({
                "bijouterie_id": (
                    "Veuillez sélectionner une bijouterie."
                )
            })

        # ----------------------------------------------------
        # RÉCUPÉRATION DE LA BIJOUTERIE
        # ----------------------------------------------------

        try:

            bijouterie = Bijouterie.objects.get(
                pk=bijouterie_id,
            )

        except Bijouterie.DoesNotExist:

            raise ValidationError({
                "bijouterie_id": (
                    "Bijouterie introuvable."
                )
            })

        # ----------------------------------------------------
        # VÉRIFICATION DES PERMISSIONS
        # ----------------------------------------------------

        verifier_permission_reparation(
            user=user,
            bijouterie=bijouterie,
            roles_autorises=ROLES_CREATION,
        )

        # ----------------------------------------------------
        # VENDEUR FACULTATIF
        # ----------------------------------------------------

        vendeur = None

        if vendeur_id is not None:

            try:

                vendeur = (
                    Vendor.objects
                    .select_related("user")
                    .get(pk=vendeur_id)
                )

            except Vendor.DoesNotExist:

                raise ValidationError({
                    "vendeur_id": (
                        "Vendeur introuvable."
                    )
                })

            # Vérification de la bijouterie du vendeur.

            if vendeur.bijouterie_id != bijouterie.pk:

                raise ValidationError({
                    "vendeur_id": (
                        "Le vendeur n'appartient pas "
                        "à cette bijouterie."
                    )
                })

            # Vérification de son activation.

            if (
                not vendeur.verifie
                or not vendeur.user.is_active
            ):

                raise ValidationError({
                    "vendeur_id": (
                        "Vendeur désactivé ou non vérifié."
                    )
                })

    # ========================================================
    # AUTRES RÔLES
    # ========================================================

    else:

        raise ValidationError({
            "permission": (
                "Votre rôle ne permet pas "
                "de créer une prestation."
            )
        })

    # ========================================================
    # 4. RÉCUPÉRATION OU CRÉATION DU CLIENT
    # ========================================================

    client = _recuperer_ou_creer_client(
        client_id=client_id,
        client_data=client_data,
    )

    # Vérification d'un client sélectionné par identifiant.

    if client_id is not None:

        _verifier_association_client(
            client=client,
            bijouterie=bijouterie,
        )

    # ========================================================
    # 5. ASSOCIATION CLIENT / BIJOUTERIE
    # ========================================================

    _associer_client_bijouterie(
        client=client,
        bijouterie=bijouterie,
    )

    # ========================================================
    # 6. PRÉPARATION DES BIJOUX
    # ========================================================

    bijoux_prepares, montant_total = _preparer_bijoux(

        bijoux_data=bijoux_data,

        type_prestation=type_prestation,
    )

    # ========================================================
    # 7. NUMÉROTATION ATOMIQUE
    # ========================================================

    Bijouterie.objects.select_for_update().get(
        pk=bijouterie.pk,
    )

    jour = timezone.localdate()

    compteur, _ = ReparationCounter.objects.get_or_create(

        bijouterie=bijouterie,

        jour=jour,

        defaults={
            "derniere_valeur": 0,
        },
    )

    # Verrouillage du compteur.

    compteur = (
        ReparationCounter.objects
        .select_for_update()
        .get(pk=compteur.pk)
    )

    compteur.derniere_valeur += 1

    compteur.save(
        update_fields=["derniere_valeur"],
    )

    # Numéro unique du dossier.

    numero = (
        f"REP-{jour:%Y%m%d}-"
        f"{compteur.derniere_valeur:04d}-"
        f"{bijouterie.pk}"
    )

        # ========================================================
    # 8. CRÉATION DU DOSSIER
    # ========================================================

    reparation = Reparation(

        numero_reparation=numero,

        type_prestation=type_prestation,

        bijouterie=bijouterie,

        client=client,

        # Vendeur automatique ou facultatif selon le rôle.

        vendeur=vendeur,

        # Utilisateur ayant réellement créé la prestation.

        created_by=user,

        # Photo globale.

        photo=photo,

        prix_convenu=montant_total,

        date_prevue=date_prevue,

        statut=Reparation.Statut.EN_COURS,
    )

    reparation.save()

    # ========================================================
    # 9. ENREGISTREMENT DES LIGNES
    # ========================================================

    for donnees in bijoux_prepares:

        bijou = ReparationBijou(

            reparation=reparation,

            **donnees,
        )

        bijou.save()

    # ========================================================
    # 10. VÉRIFICATION DU MONTANT TOTAL
    # ========================================================

    reparation.verifier_total_bijoux()

    # ========================================================
    # 11. RETOURNER LE DOSSIER
    # ========================================================

    return reparation