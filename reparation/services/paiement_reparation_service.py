# reparation/services/paiement_reparation_service.py

"""
Encaissement des nettoyages et réparations Rio-Gold.

Règles métier :
- Prise en charge du nettoyage et de la réparation.
- Aucun lien avec Vente, VenteAutre ou Facture.
- Paiement intégral uniquement.
- Exactement un mode de paiement.
- Prestation obligatoirement au statut EN_COURS.
- Total des lignes vérifié avant encaissement.
- Client enregistré à la réception conservé.
- Aucun double paiement.
- Compte dépôt débité atomiquement.
- Rejeu idempotent par le même utilisateur.
- Passage automatique au statut PRET_PAYE.
- Paiement et changement de statut atomiques.
- Reçu de paiement disponible après encaissement intégral.

Aucun changement manuel de statut.
Aucune opération indépendante de restitution.
"""

from __future__ import annotations

import hashlib
import json
import uuid

from django.core.exceptions import ValidationError
from django.db import transaction

from compte_depot.models import CompteDepot, CompteDepotTransaction
from compte_depot.services.depot_retrait_services import effectuer_retrait
from reparation.models import PaiementReparation, Reparation
from reparation.services.reparation_service import (
    ROLES_PAIEMENT, verifier_permission_dossier_reparation)
from sale.models import ModePaiement
from sale.services.montant_service import money_strict

# ============================================================
# OUTILS DE VALIDATION
# ============================================================

def _texte(value, field):
    """Normalise une valeur textuelle."""

    if value is None:
        return ""

    if not isinstance(value, str):
        raise ValidationError({
            field: "Une chaîne de caractères est attendue."
        })

    return value.strip()


def _cle_uuid(value):
    """Valide et normalise la clé d'idempotence."""

    try:
        return uuid.UUID(str(value))

    except (TypeError, ValueError, AttributeError) as exc:
        raise ValidationError({
            "idempotency_key": (
                "Une clé UUID valide est obligatoire."
            )
        }) from exc


# ============================================================
# PRÉPARATION DE LA LIGNE DE PAIEMENT
# ============================================================

def _preparer_ligne(lignes_data):
    """
    Accepte exactement une ligne de paiement.

    Vérifie :
    - le mode de paiement ;
    - l'activation du mode ;
    - le montant ;
    - la référence ;
    - le numéro de compte dépôt.
    """

    # ========================================================
    # 1. VÉRIFIER LE NOMBRE DE LIGNES
    # ========================================================

    if (
        not isinstance(lignes_data, list)
        or len(lignes_data) != 1
        or not isinstance(lignes_data[0], dict)
    ):

        raise ValidationError({
            "lignes": (
                "Le paiement doit contenir exactement "
                "une seule ligne."
            )
        })

    ligne = lignes_data[0]

    # ========================================================
    # 2. MODE DE PAIEMENT
    # ========================================================

    code = _texte(
        ligne.get(
            "mode_paiement",
            ligne.get("mode"),
        ),
        "mode_paiement",
    ).lower()

    if not code:

        raise ValidationError({
            "mode_paiement": (
                "Mode de paiement obligatoire."
            )
        })

    try:

        mode = ModePaiement.objects.get(
            code=code,
            active=True,
        )

    except ModePaiement.DoesNotExist as exc:

        raise ValidationError({
            "mode_paiement": (
                "Mode de paiement introuvable ou inactif."
            )
        }) from exc

    # ========================================================
    # 3. MONTANT DU PAIEMENT
    # ========================================================

    montant = money_strict(
        ligne.get(
            "montant_paye",
            ligne.get("montant"),
        ),
        field="montant_paye",
    )

    if montant <= 0:

        raise ValidationError({
            "montant_paye": (
                "Le montant doit être supérieur à zéro."
            )
        })

    # ========================================================
    # 4. RÉFÉRENCES
    # ========================================================

    reference = _texte(
        ligne.get("reference"),
        "reference",
    )

    provider_reference = _texte(
        ligne.get("provider_reference"),
        "provider_reference",
    )

    # ========================================================
    # 5. NUMÉRO DE COMPTE DÉPÔT
    # ========================================================

    numero_compte = _texte(
        ligne.get(
            "numero_compte_depot",
            ligne.get("numero_compte"),
        ),
        "numero_compte_depot",
    )

    # ========================================================
    # 6. VÉRIFIER LA CONFIGURATION DU MODE DÉPÔT
    # ========================================================

    est_depot = mode.code == "depot"

    if bool(mode.est_mode_depot) != est_depot:

        raise ValidationError({
            "mode_paiement": (
                "Configuration incohérente du mode dépôt."
            )
        })

    # ========================================================
    # 7. VÉRIFIER LA RÉFÉRENCE
    # ========================================================

    reference_finale = (
        reference or provider_reference
    )

    if (
        mode.necessite_reference
        and not reference_finale
    ):

        raise ValidationError({
            "reference": (
                "Une référence de paiement est obligatoire."
            )
        })

    if len(reference_finale) > 150:

        raise ValidationError({
            "reference": (
                "La référence ne doit pas dépasser "
                "150 caractères."
            )
        })

    # ========================================================
    # 8. VÉRIFIER LE COMPTE DÉPÔT
    # ========================================================

    if est_depot and not numero_compte:

        raise ValidationError({
            "numero_compte_depot": (
                "Le numéro de compte dépôt est obligatoire."
            )
        })

    if not est_depot and numero_compte:

        raise ValidationError({
            "numero_compte_depot": (
                "Le compte dépôt est réservé "
                "au mode de paiement dépôt."
            )
        })

    # ========================================================
    # 9. RETOURNER LES DONNÉES NORMALISÉES
    # ========================================================

    return {
        "mode": mode,
        "montant": montant,
        "reference": reference_finale,
        "numero_compte": numero_compte,
    }

# ============================================================
# EMPREINTE SHA256
# ============================================================

def _empreinte(
    *,
    reparation,
    mode,
    montant,
    reference,
    numero_compte,
):
    """
    Empreinte de la demande normalisée.

    Une même clé ne peut pas être utilisée
    pour une opération différente.
    """

    donnees = {
        "operation": "paiement_reparation",
        "reparation_id": reparation.pk,
        "bijouterie_id": reparation.bijouterie_id,
        "mode_paiement": mode.code,
        "montant": str(montant),
        "reference": reference,
        "numero_compte": numero_compte,
    }

    contenu = json.dumps(
        donnees,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )

    return hashlib.sha256(
        contenu.encode("utf-8")
    ).hexdigest()


# ============================================================
# VÉRIFICATION DU PAIEMENT INTÉGRAL
# ============================================================

def verifier_paiement_integral_reparation(
    *,
    reparation,
):
    """
    Vérifie le paiement complet du dossier.

    À appeler dans transaction.atomic()
    après verrouillage de la réparation.

    Retourne le paiement vérifié.
    """

    # ========================================================
    # 1. RÉCUPÉRER ET VERROUILLER LE PAIEMENT
    # ========================================================

    try:

        paiement = (
            PaiementReparation.objects
            .select_for_update()
            .get(
                reparation_id=reparation.pk,
            )
        )

    except PaiementReparation.DoesNotExist as exc:

        raise ValidationError({
            "paiement": (
                "Cette réparation n'est pas encore payée."
            )
        }) from exc

    # ========================================================
    # 2. VÉRIFIER LE MONTANT DU DOSSIER
    # ========================================================

    prix = money_strict(
        reparation.prix_convenu,
        field="prix_convenu",
    )

    montant = money_strict(
        paiement.montant_paye,
        field="montant_paye",
    )

    if prix <= 0 or montant != prix:

        raise ValidationError({
            "paiement": (
                "Le paiement intégral de la réparation "
                "n'est pas confirmé."
            )
        })

    # ========================================================
    # 3. VÉRIFIER LE MODE DE PAIEMENT
    # ========================================================

    mode = paiement.mode_paiement

    est_depot = mode.code == "depot"

    if bool(mode.est_mode_depot) != est_depot:

        raise ValidationError({
            "paiement": (
                "Configuration incohérente "
                "du mode de paiement dépôt."
            )
        })

    # ========================================================
    # 4. PAIEMENT PAR COMPTE DÉPÔT
    # ========================================================

    if est_depot:

        # ----------------------------------------------------
        # 4.1 Vérifier les relations
        # ----------------------------------------------------

        if (
            not paiement.compte_depot_id
            or not paiement.transaction_depot_id
        ):

            raise ValidationError({
                "paiement": (
                    "Le retrait du compte dépôt "
                    "n'est pas enregistré."
                )
            })

        compte = paiement.compte_depot

        retrait = paiement.transaction_depot

        # ----------------------------------------------------
        # 4.2 Vérifier le propriétaire du compte
        # ----------------------------------------------------

        if compte.client_id != reparation.client_id:

            raise ValidationError({
                "paiement": (
                    "Le compte dépôt ne correspond pas "
                    "au client de la réparation."
                )
            })

        # ----------------------------------------------------
        # 4.3 Vérifier la bijouterie du compte
        # ----------------------------------------------------

        if (
            compte.client.bijouterie_id
            != reparation.bijouterie_id
        ):

            raise ValidationError({
                "paiement": (
                    "Le compte dépôt appartient "
                    "à une autre bijouterie."
                )
            })

        # ----------------------------------------------------
        # 4.4 Vérifier le compte de la transaction
        # ----------------------------------------------------

        if retrait.compte_id != compte.pk:

            raise ValidationError({
                "paiement": (
                    "La transaction ne correspond pas "
                    "au compte dépôt."
                )
            })

        # ----------------------------------------------------
        # 4.5 Vérifier le type de transaction
        # ----------------------------------------------------

        if (
            retrait.type_transaction
            != CompteDepotTransaction.TYPE_RETRAIT
        ):

            raise ValidationError({
                "paiement": (
                    "La transaction doit être un retrait."
                )
            })

        # ----------------------------------------------------
        # 4.6 Vérifier le statut du retrait
        # ----------------------------------------------------

        if (
            retrait.statut
            != CompteDepotTransaction.STAT_TERMINE
        ):

            raise ValidationError({
                "paiement": (
                    "Le retrait du compte dépôt "
                    "n'est pas terminé."
                )
            })

        # ----------------------------------------------------
        # 4.7 Vérifier le montant retiré
        # ----------------------------------------------------

        montant_retrait = money_strict(
            retrait.montant,
            field="montant_retrait",
        )

        if montant_retrait != montant:

            raise ValidationError({
                "paiement": (
                    "Le montant retiré ne correspond pas "
                    "au paiement de la réparation."
                )
            })

        # ----------------------------------------------------
        # 4.8 Vérifier les soldes historiques
        # ----------------------------------------------------

        solde_avant = money_strict(
            retrait.solde_avant,
            field="solde_avant",
        )

        solde_apres = money_strict(
            retrait.solde_apres,
            field="solde_apres",
        )

        if (
            solde_avant - montant_retrait
            != solde_apres
        ):

            raise ValidationError({
                "paiement": (
                    "Les soldes historiques du retrait "
                    "sont incohérents."
                )
            })

    # ========================================================
    # 5. AUTRES MODES DE PAIEMENT
    # ========================================================

    elif (
        paiement.compte_depot_id
        or paiement.transaction_depot_id
    ):

        raise ValidationError({
            "paiement": (
                "Un compte dépôt ne peut pas être lié "
                "à un autre mode de paiement."
            )
        })

    return paiement

# ============================================================
# ENCAISSEMENT INTÉGRAL D'UNE RÉPARATION
# ============================================================
@transaction.atomic
def payer_reparation(
    *,
    reparation_id,
    bijouterie_id,
    user,
    lignes_data,
    idempotency_key,
):
    """
    Encaisse intégralement une prestation
    de nettoyage ou de réparation.

    Permissions :
    - Administrateur : toutes les bijouteries.
    - Manager : ses bijouteries.
    - Caissier : sa bijouterie.

    Règles métier :
    - Prestation obligatoirement au statut EN_COURS.
    - Un seul mode de paiement.
    - Paiement intégral obligatoire.
    - Aucun paiement en double.
    - Idempotence de l'encaissement.
    - Retrait atomique en cas de paiement par compte dépôt.
    - Passage automatique au statut PRET_PAYE.
    - Aucun objet Vente, VenteAutre ou Facture créé.

    Le paiement et le changement de statut sont
    réalisés dans une seule transaction atomique.

    Une demande identique avec la même clé
    et le même utilisateur retourne la réponse initiale.

    Le reçu PDF est disponible après validation
    du paiement, mais n'est pas généré dans ce service.

    Retourne un dictionnaire JSON-compatible.
    """

    # ========================================================
    # 1. VALIDER LA CLÉ D'IDEMPOTENCE
    # ========================================================

    cle = _cle_uuid(idempotency_key)

    # ========================================================
    # 2. VERROUILLER LE DOSSIER
    # ========================================================

    try:

        reparation = (
            Reparation.objects
            .select_for_update()
            .select_related(
                "bijouterie",
                "client",
            )
            .get(
                pk=reparation_id,
                bijouterie_id=bijouterie_id,
            )
        )

    except Reparation.DoesNotExist as exc:

        raise ValidationError({
            "reparation": (
                "Réparation introuvable "
                "dans cette bijouterie."
            )
        }) from exc

        # ========================================================
    # 3. VÉRIFIER LES PERMISSIONS
    # ========================================================

    verifier_permission_dossier_reparation(
        user=user,
        reparation=reparation,
        roles_autorises=ROLES_PAIEMENT,
    )

    # ========================================================
    # VÉRIFIER LE TYPE DE PRESTATION
    # ========================================================

    if (
        reparation.type_prestation
        not in Reparation.TypePrestation.values
    ):
        raise ValidationError({
            "type_prestation": (
                "Type de prestation invalide."
            )
        })

    libelle_prestation = (
        reparation.get_type_prestation_display()
    )

    # ========================================================
    # 4. PRÉPARER LE PAIEMENT
    # ========================================================

    paiement_data = _preparer_ligne(
        lignes_data
    )

    mode = paiement_data["mode"]

    montant = paiement_data["montant"]

    reference = paiement_data["reference"]

    numero_compte = paiement_data["numero_compte"]

    # ========================================================
    # 5. VÉRIFIER LE MONTANT DU DOSSIER
    # ========================================================

    prix = money_strict(
        reparation.prix_convenu,
        field="prix_convenu",
    )

    if prix <= 0:
        raise ValidationError({
            "prix_convenu": (
                "Le montant de la prestation "
                "doit être strictement positif."
            )
        })

    if montant != prix:
        raise ValidationError({
            "montant_paye": (
                "Le paiement doit couvrir exactement "
                "le montant total de la prestation."
            )
        })

    # ========================================================
    # 6. CALCULER L'EMPREINTE DE LA DEMANDE
    # ========================================================

    empreinte = _empreinte(
        reparation=reparation,
        mode=mode,
        montant=montant,
        reference=reference,
        numero_compte=numero_compte,
    )

    # ========================================================
    # 7. VÉRIFIER L'IDEMPOTENCE
    # ========================================================

    precedent = (
        PaiementReparation.objects
        .filter(
            idempotency_key=cle,
        )
        .first()
    )

    if precedent is not None:

        if (
            precedent.reparation_id != reparation.pk
            or precedent.created_by_id != user.pk
            or precedent.request_fingerprint != empreinte
        ):

            raise ValidationError({
                "idempotency_key": (
                    "Cette clé a déjà été utilisée "
                    "pour une autre demande."
                )
            })

        if precedent.response_snapshot is None:

            raise ValidationError({
                "idempotency_key": (
                    "Le résultat initial du paiement "
                    "est indisponible."
                )
            })

        # Retourner la réponse initiale sans effectuer
        # un nouvel encaissement.

        return dict(
            precedent.response_snapshot
        )

    # ========================================================
    # 8. EMPÊCHER UN DEUXIÈME PAIEMENT
    # ========================================================

    if PaiementReparation.objects.filter(
        reparation_id=reparation.pk,
    ).exists():

        raise ValidationError({
            "paiement": (
                "Cette prestation est déjà payée."
            )
        })

        # ========================================================
    # 9. VÉRIFIER LE STATUT DE LA PRESTATION
    # ========================================================

    if reparation.statut != Reparation.Statut.EN_COURS:

        raise ValidationError({
            "statut": (
                "Seule une prestation en cours "
                "peut être payée."
            )
        })

    # ========================================================
    # 10. VÉRIFIER LE MONTANT TOTAL DES BIJOUX
    # ========================================================

    reparation.verifier_total_bijoux()

    # ========================================================
    # 11. PAIEMENT PAR COMPTE DÉPÔT
    # ========================================================

    compte = None

    retrait = None

    if mode.code == "depot":

        # ----------------------------------------------------
        # 11.1 Récupérer et verrouiller le compte dépôt
        # ----------------------------------------------------

        try:

            compte = (
                CompteDepot.objects
                .select_for_update()
                .select_related("client")
                .get(
                    numero_compte=numero_compte,
                    client_id=reparation.client_id,
                    client__bijouterie_id=(
                        reparation.bijouterie_id
                    ),
                )
            )

        except CompteDepot.DoesNotExist as exc:

            raise ValidationError({
                "numero_compte_depot": (
                    "Compte dépôt introuvable "
                    "ou non autorisé pour ce client "
                    "dans cette bijouterie."
                )
            }) from exc

        # ----------------------------------------------------
        # 11.2 Vérifier le solde disponible
        # ----------------------------------------------------

        solde = money_strict(
            compte.solde,
            field="solde",
        )

        if solde < montant:

            raise ValidationError({
                "numero_compte_depot": (
                    "Solde insuffisant."
                )
            })

        # ----------------------------------------------------
        # 11.3 Effectuer le retrait atomique
        # ----------------------------------------------------

        retrait = effectuer_retrait(
            compte_id=compte.pk,
            montant=montant,
            user=user,

            reference=(
                f"REPARATION-"
                f"{reparation.numero_reparation}"
            ),

            commentaire=(
                f"Paiement {libelle_prestation.lower()} "
                f"{reparation.numero_reparation}"
            ),
        )

    # ========================================================
    # 12. PRÉPARER LA RÉFÉRENCE FINALE
    # ========================================================

    reference_finale = reference or ""

    if compte is not None and not reference_finale:

        reference_finale = (
            f"COMPTE_DEPOT-{numero_compte}"
        )

    if len(reference_finale) > 150:

        raise ValidationError({
            "reference": (
                "La référence ne doit pas dépasser "
                "150 caractères."
            )
        })

        # ========================================================
    # 13. ENREGISTRER LE PAIEMENT
    # ========================================================

    paiement = PaiementReparation(
        reparation=reparation,

        mode_paiement=mode,

        montant_paye=montant,

        compte_depot=compte,

        transaction_depot=retrait,

        reference=reference_finale,

        idempotency_key=cle,

        request_fingerprint=empreinte,

        created_by=user,
    )

    paiement.save()

    # ========================================================
    # 14. VÉRIFIER LE PAIEMENT ET FINALISER LE DOSSIER
    # ========================================================

    verifier_paiement_integral_reparation(
        reparation=reparation,
    )

    reparation.statut = Reparation.Statut.PRET_PAYE

    reparation.save(
        update_fields=["statut"]
    )

    # ========================================================
    # 15. PRÉPARER LA RÉPONSE
    # ========================================================

    resultat = {
        "success": True,

        "paiement_id": paiement.pk,

        "numero_reparation": (
            reparation.numero_reparation
        ),

        "reparation_uuid": str(
            reparation.uuid
        ),

        "type_prestation": reparation.type_prestation,

        "montant_paiement": str(
            montant
        ),

        "mode_paiement": mode.code,

        "paiement_complet": True,

        "reste_a_payer": "0.00",

        "statut": reparation.statut,

        "recu_paiement_disponible": True,

        "transaction_depot_id": (
            retrait.pk
            if retrait is not None
            else None
        ),
    }

    # ========================================================
    # 16. SAUVEGARDER LA RÉPONSE IDEMPOTENTE
    # ========================================================

    paiement.response_snapshot = resultat

    paiement.save(
        update_fields=[
            "response_snapshot",
        ],
    )

    # ========================================================
    # 17. RETOURNER LE RÉSULTAT
    # ========================================================

    return dict(resultat)



