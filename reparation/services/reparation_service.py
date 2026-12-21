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
    Valide les lignes selon le type de prestation.

    Nettoyage :
        Une seule ligne descriptive avec un prix global.

    Réparation :
        Une ligne par bijou avec poids, pureté et prix.

    Le montant total est recalculé côté serveur.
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

    est_nettoyage = (
        type_prestation
        == Reparation.TypePrestation.NETTOYAGE
    )

    # ========================================================
    # 2. VALIDATION DE LA LISTE
    # ========================================================

    if not isinstance(bijoux_data, (list, tuple)):
        raise ValidationError({
            "bijoux": "Une liste est obligatoire."
        })

    if not bijoux_data:
        raise ValidationError({
            "bijoux": "Ajoutez au moins une ligne."
        })

    if est_nettoyage and len(bijoux_data) != 1:
        raise ValidationError({
            "bijoux": (
                "Un nettoyage doit contenir exactement "
                "une ligne descriptive."
            )
        })

    bijoux_prepares = []
    montant_total = Decimal("0.00")

    # ========================================================
    # 3. CHAMPS OBLIGATOIRES
    # ========================================================

    if est_nettoyage:
        champs_obligatoires = (
            "description_bijou",
        )

    else:
        champs_obligatoires = (
            "type_bijou",
            "description_bijou",
            "purete",
            "etat_reception",
            "travail_demande",
        )

    # ========================================================
    # 4. TRAITEMENT DES LIGNES
    # ========================================================

    for numero_ligne, donnees in enumerate(
        bijoux_data,
        start=1,
    ):

        if not isinstance(donnees, dict):
            raise ValidationError({
                "bijoux": (
                    f"Ligne {numero_ligne} : "
                    "les données sont invalides."
                )
            })

        valeurs = {}

        for champ in champs_obligatoires:

            valeur = donnees.get(champ)

            if (
                not isinstance(valeur, str)
                or not valeur.strip()
            ):
                raise ValidationError({
                    "bijoux": (
                        f"Ligne {numero_ligne} : "
                        f"le champ {champ} est obligatoire."
                    )
                })

            valeurs[champ] = valeur.strip()

        # ====================================================
        # 5. NETTOYAGE
        # ====================================================

        if est_nettoyage:

            champs_non_autorises = (
                "type_bijou",
                "poids",
                "purete",
                "etat_reception",
            )

            for champ in champs_non_autorises:

                valeur = donnees.get(champ)

                if valeur is not None and valeur != "":
                    raise ValidationError({
                        "bijoux": (
                            f"Le champ {champ} n'est pas "
                            "autorisé pour un nettoyage."
                        )
                    })

            travail = donnees.get("travail_demande")

            if travail not in (None, "", "Nettoyage"):
                raise ValidationError({
                    "bijoux": (
                        "Le travail demandé doit être "
                        "Nettoyage."
                    )
                })

            type_bijou = ""
            poids = None
            purete = ""
            etat_reception = ""
            travail_demande = "Nettoyage"

        # ====================================================
        # 6. RÉPARATION
        # ====================================================

        else:

            type_bijou = valeurs["type_bijou"]
            purete = valeurs["purete"]
            etat_reception = valeurs["etat_reception"]
            travail_demande = valeurs["travail_demande"]

            if len(type_bijou) > 100:
                raise ValidationError({
                    "bijoux": (
                        f"Bijou {numero_ligne} : "
                        "type_bijou dépasse 100 caractères."
                    )
                })

            if len(purete) > 30:
                raise ValidationError({
                    "bijoux": (
                        f"Bijou {numero_ligne} : "
                        "purete dépasse 30 caractères."
                    )
                })

            # ------------------------------------------------
            # POIDS OBLIGATOIRE
            # ------------------------------------------------

            poids = donnees.get("poids")

            if poids in (None, ""):
                raise ValidationError({
                    "bijoux": (
                        f"Bijou {numero_ligne} : "
                        "le poids est obligatoire."
                    )
                })

            try:
                poids = Decimal(str(poids))

            except (ValueError, TypeError, ArithmeticError):
                raise ValidationError({
                    "bijoux": (
                        f"Bijou {numero_ligne} : "
                        "poids invalide."
                    )
                })

            if not poids.is_finite() or poids <= 0:
                raise ValidationError({
                    "bijoux": (
                        f"Bijou {numero_ligne} : "
                        "le poids doit être positif."
                    )
                })

            if (
                poids.as_tuple().exponent < -3
                or poids >= Decimal("1000000000")
            ):
                raise ValidationError({
                    "bijoux": (
                        f"Bijou {numero_ligne} : "
                        "poids hors format autorisé."
                    )
                })

        # ====================================================
        # 7. VALIDATION DU PRIX
        # ====================================================

        prix = money_strict(
            donnees.get("prix_reparation"),
            field=(
                f"bijoux[{numero_ligne}].prix_reparation"
            ),
        )

        if prix <= 0:
            raise ValidationError({
                "bijoux": (
                    f"Ligne {numero_ligne} : "
                    "le prix doit être positif."
                )
            })

        if prix >= Decimal("1000000000000"):
            raise ValidationError({
                "bijoux": (
                    f"Ligne {numero_ligne} : "
                    "prix hors format autorisé."
                )
            })

        montant_total += prix

        # ====================================================
        # 8. PRÉPARATION DE LA LIGNE
        # ====================================================

        bijoux_prepares.append({
            "numero_ligne": numero_ligne,
            "type_bijou": type_bijou,
            "description_bijou": valeurs[
                "description_bijou"
            ],
            "poids": poids,
            "purete": purete,
            "etat_reception": etat_reception,
            "travail_demande": travail_demande,
            "prix_reparation": prix,
        })

    # ========================================================
    # 9. VALIDATION DU MONTANT TOTAL
    # ========================================================

    if montant_total <= 0:
        raise ValidationError({
            "bijoux": (
                "Le montant total doit être positif."
            )
        })

    if montant_total >= Decimal("1000000000000"):
        raise ValidationError({
            "bijoux": (
                "Le montant total dépasse "
                "la capacité du champ prix_convenu."
            )
        })

    return bijoux_prepares, montant_total


# ============================================================
# CRÉATION D'UNE RÉPARATION
# ============================================================
@transaction.atomic
def creer_reparation(
    *,
    bijouterie_id,
    vendeur_id,
    bijoux_data,
    client_id=None,
    client_data=None,
    type_prestation=Reparation.TypePrestation.REPARATION,
    date_prevue=None,
    user=None,
):
    """
    Crée un dossier de nettoyage ou de réparation.

    Le montant est calculé à partir des lignes.

    Toutes les opérations sont atomiques.
    """

    # --------------------------------------------------------
    # 1. Bijouterie
    # --------------------------------------------------------

    try:
        bijouterie = Bijouterie.objects.get(
            pk=bijouterie_id
        )
    except Bijouterie.DoesNotExist:
        raise ValidationError({
            "bijouterie_id": "Bijouterie introuvable."
        })

    # --------------------------------------------------------
    # 2. Permissions
    # --------------------------------------------------------

    verifier_permission_reparation(
        user=user,
        bijouterie=bijouterie,
        roles_autorises=ROLES_CREATION,
    )

    # --------------------------------------------------------
    # 3. Client
    # --------------------------------------------------------
    try:
        client = Client.objects.get(pk=client_id)

    except Client.DoesNotExist:
        raise ValidationError({
            "client_id": "Client introuvable."
        })

    _verifier_association_client(
        client=client,
        bijouterie=bijouterie,
    )

    # --------------------------------------------------------
    # 4. Vendeur
    # --------------------------------------------------------

    try:
        vendeur = (
            Vendor.objects
            .select_related("user")
            .get(pk=vendeur_id)
        )

    except Vendor.DoesNotExist:
        raise ValidationError({
            "vendeur_id": "Vendeur introuvable."
        })

    # Vérifier l'appartenance à la bijouterie

    if vendeur.bijouterie_id != bijouterie.pk:

        raise ValidationError({
            "vendeur_id": (
                "Le vendeur n'appartient pas "
                "à cette bijouterie."
            )
        })

    # Vérifier l'activation du vendeur

    if not vendeur.verifie or not vendeur.user.is_active:

        raise ValidationError({
            "vendeur_id": (
                "Vendeur désactivé ou non vérifié."
            )
        })

    # ========================================================
    # NOUVEAU — Vérifier l'identité du vendeur connecté
    # ========================================================

    role = (
        get_role_name(user) or ""
    ).strip().lower()

    if role == ROLE_VENDOR:

        if vendeur.user_id != user.pk:

            raise ValidationError({
                "vendeur_id": (
                    "Vous ne pouvez pas créer une réparation "
                    "au nom d'un autre vendeur."
                )
            })


    # ============================================================
    # RÉCUPÉRATION OU CRÉATION DU CLIENT
    # ============================================================

    client = _recuperer_ou_creer_client(
        client_id=client_id,
        client_data=client_data,
    )

    # ============================================================
    # ASSOCIATION CLIENT / BIJOUTERIE
    # ============================================================

    _associer_client_bijouterie(
        client=client,
        bijouterie=bijouterie,
    )


    # --------------------------------------------------------
    # 5. Préparer les bijoux
    # --------------------------------------------------------

    bijoux_prepares, montant_total = _preparer_bijoux(
        bijoux_data=bijoux_data,
        type_prestation=type_prestation,
    )

    # --------------------------------------------------------
    # 6. Numérotation atomique
    # --------------------------------------------------------

    Bijouterie.objects.select_for_update().get(
        pk=bijouterie.pk
    )

    jour = timezone.localdate()

    compteur, _ = ReparationCounter.objects.get_or_create(
        bijouterie=bijouterie,
        jour=jour,
        defaults={"derniere_valeur": 0},
    )

    compteur = (
        ReparationCounter.objects
        .select_for_update()
        .get(pk=compteur.pk)
    )

    compteur.derniere_valeur += 1

    compteur.save(
        update_fields=["derniere_valeur"]
    )

    numero = (
        f"REP-{jour:%Y%m%d}-"
        f"{compteur.derniere_valeur:04d}-"
        f"{bijouterie.pk}"
    )

    # --------------------------------------------------------
    # 7. Créer le dossier
    # --------------------------------------------------------

    reparation = Reparation(
        numero_reparation=numero,
        type_prestation=type_prestation,
        bijouterie=bijouterie,
        client=client,
        vendeur=vendeur,
        prix_convenu=montant_total,
        date_prevue=date_prevue,
        statut=Reparation.Statut.EN_COURS,
    )

    reparation.save()

    # --------------------------------------------------------
    # 8. Créer chaque bijou
    # --------------------------------------------------------

    for donnees in bijoux_prepares:
        bijou = ReparationBijou(
            reparation=reparation,
            **donnees,
        )

        # save() appelle full_clean() dans le modèle.
        bijou.save()

    # --------------------------------------------------------
    # 9. Vérifier le montant total
    # --------------------------------------------------------

    reparation.verifier_total_bijoux()

    return reparation
