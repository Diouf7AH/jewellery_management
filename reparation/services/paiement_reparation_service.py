# reparation/services/paiement_reparation_service.py

"""
Encaissement des réparations Rio-Gold.

Règles :
- Aucun lien avec Vente, VenteAutre ou Facture.
- Paiement intégral uniquement.
- Exactement un mode de paiement.
- Réparation obligatoirement PRET.
- Total des bijoux vérifié avant encaissement.
- Aucun double paiement.
- Compte dépôt débité atomiquement.
- Rejeu idempotent par le même utilisateur.
- Restitution effectuée séparément.
"""

from __future__ import annotations

import hashlib
import json
import uuid

from django.core.exceptions import ValidationError
from django.db import transaction

from compte_depot.models import CompteDepot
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
    Encaisse intégralement une réparation.

    Permissions :
    - Administrateur : toutes les bijouteries.
    - Manager : ses bijouteries.
    - Caissier : sa bijouterie.

    Règles métier :
    - Réparation au statut PRET.
    - Un seul mode de paiement.
    - Paiement intégral obligatoire.
    - Aucun paiement en double.
    - Idempotence de l'encaissement.
    - Retrait atomique en cas de paiement par compte dépôt.
    - Aucun objet Vente, VenteAutre ou Facture créé.

    Retourne un dictionnaire JSON-compatible.

    Une demande identique avec la même clé
    et le même utilisateur retourne la réponse initiale.

    La restitution reste une opération séparée.
    Aucun ticket final n'est généré ici.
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
                "Le montant de la réparation "
                "doit être strictement positif."
            )
        })

    if montant != prix:

        raise ValidationError({
            "montant_paye": (
                "Le paiement doit couvrir exactement "
                "le montant total de la réparation."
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
                "Cette réparation est déjà payée."
            )
        })

    # ========================================================
    # 9. VÉRIFIER LE STATUT DE LA RÉPARATION
    # ========================================================

    if reparation.statut != Reparation.Statut.PRET:

        raise ValidationError({
            "statut": (
                "La réparation doit être prête "
                "avant le paiement."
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
                f"Paiement réparation "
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
    # 14. PRÉPARER LA RÉPONSE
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

        "montant_paiement": str(
            montant
        ),

        "mode_paiement": mode.code,

        "paiement_complet": True,

        "reste_a_payer": "0.00",

        "statut_reparation": (
            reparation.statut
        ),

        "restitution_effectuee": False,

        "transaction_depot_id": (
            retrait.pk
            if retrait is not None
            else None
        ),
    }

    # ========================================================
    # 15. SAUVEGARDER LA RÉPONSE IDEMPOTENTE
    # ========================================================

    paiement.response_snapshot = resultat

    paiement.save(
        update_fields=[
            "response_snapshot",
        ],
    )

    # ========================================================
    # 16. RETOURNER LE RÉSULTAT
    # ========================================================

    return dict(resultat)




