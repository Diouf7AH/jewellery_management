# reparation/services/restitution_service.py

"""
Restitution des bijoux réparés — Rio-Gold.

Règles :
- Aucun encaissement pendant la restitution.
- Paiement intégral obligatoire.
- Un seul paiement par réparation.
- Vérification du retrait du compte dépôt.
- Réparation obligatoirement PRET.
- Restitution de tous les bijoux du dossier.
- Confirmation explicite de la remise physique.
- Aucune double restitution.
- Conservation du vendeur historique.
- Aucun lien avec Vente, VenteAutre ou Facture.

Le ticket thermique 80 mm est disponible
uniquement après restitution confirmée.
"""
from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from compte_depot.models import CompteDepotTransaction
from reparation.models import PaiementReparation, Reparation
from reparation.services.reparation_service import (
    ROLES_RESTITUTION, verifier_permission_dossier_reparation)
from sale.services.montant_service import money_strict

# ============================================================
# VÉRIFICATION DU PAIEMENT INTÉGRAL
# ============================================================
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
            .select_related(
                "mode_paiement",
                "compte_depot__client",
                "transaction_depot",
            )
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

    # ========================================================
    # 6. RETOURNER LE PAIEMENT VÉRIFIÉ
    # ========================================================

    return paiement

# ============================================================
# RESTITUTION D'UNE RÉPARATION
# ============================================================
# ============================================================
# RESTITUTION D'UNE RÉPARATION
# ============================================================

@transaction.atomic
def restituer_reparation(
    *,
    reparation_id,
    bijouterie_id,
    user,
    remise_confirmee=False,
):
    """
    Confirme la remise physique de tous les bijoux.

    Autorisations :
    - Administrateur : toutes les bijouteries.
    - Manager : ses bijouteries.
    - Caissier : sa bijouterie.

    Règles métier :
    - Réparation au statut PRET.
    - Paiement intégral obligatoire.
    - Tous les bijoux doivent être réparés.
    - Confirmation physique obligatoire.
    - Aucune double restitution.
    - Conservation du vendeur historique.

    Aucun paiement n'est effectué ici.
    """

    # ========================================================
    # 1. VERROUILLER LE DOSSIER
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
    # 2. VÉRIFIER LES PERMISSIONS
    # ========================================================

    verifier_permission_dossier_reparation(
        user=user,
        reparation=reparation,
        roles_autorises=ROLES_RESTITUTION,
    )

    # ========================================================
    # 3. VÉRIFIER LE STATUT
    # ========================================================

    if reparation.statut == Reparation.Statut.RESTITUE:

        raise ValidationError({
            "statut": (
                "Cette réparation a déjà été restituée."
            )
        })

    if reparation.statut != Reparation.Statut.PRET:

        raise ValidationError({
            "statut": (
                "Seule une réparation prête "
                "peut être restituée."
            )
        })

    # ========================================================
    # 4. EMPÊCHER UNE DOUBLE RESTITUTION
    # ========================================================

    if (
        reparation.date_restitution is not None
        or reparation.restitue_par_id is not None
    ):

        raise ValidationError({
            "reparation": (
                "Une restitution a déjà été enregistrée."
            )
        })

    # ========================================================
    # 5. CONFIRMATION PHYSIQUE OBLIGATOIRE
    # ========================================================

    if remise_confirmee is not True:

        raise ValidationError({
            "remise_confirmee": (
                "Confirmez la remise physique "
                "de tous les bijoux au client."
            )
        })

    # ========================================================
    # 6. VÉRIFIER TOUS LES BIJOUX
    # ========================================================

    reparation.verifier_total_bijoux()

    bijoux = list(
        reparation.bijoux
        .select_for_update()
        .order_by("numero_ligne")
    )

    if not bijoux:

        raise ValidationError({
            "bijoux": (
                "Cette réparation ne contient aucun bijou."
            )
        })

    bijoux_incomplets = [
        bijou.numero_ligne
        for bijou in bijoux
        if not (bijou.travail_effectue or "").strip()
    ]

    if bijoux_incomplets:

        raise ValidationError({
            "bijoux": (
                "Le travail effectué est manquant "
                "pour les bijoux suivants : "
                f"{bijoux_incomplets}."
            )
        })

    # ========================================================
    # 7. VÉRIFIER LE PAIEMENT INTÉGRAL
    # ========================================================

    paiement = verifier_paiement_integral_reparation(
        reparation=reparation,
    )

    # ========================================================
    # 8. ENREGISTRER LA RESTITUTION
    # ========================================================

    reparation.statut = Reparation.Statut.RESTITUE

    reparation.date_restitution = timezone.now()

    reparation.restitue_par = user

    reparation.save(
        update_fields=[
            "statut",
            "date_restitution",
            "restitue_par",
        ],
    )

    # ========================================================
    # 9. PRÉPARER LA RÉPONSE ANGULAR
    # ========================================================

    return {
        "success": True,

        "numero_reparation": (
            reparation.numero_reparation
        ),

        "reparation_uuid": str(
            reparation.uuid
        ),

        "statut": reparation.statut,

        "nombre_bijoux": len(bijoux),

        "date_restitution": (
            reparation.date_restitution.isoformat()
        ),

        "restitue_par_id": user.pk,

        "paiement_id": paiement.pk,

        "montant_paye": str(
            paiement.montant_paye
        ),

        "mode_paiement": (
            paiement.mode_paiement.code
        ),

        "paiement_complet": True,

        "remise_confirmee": True,

        "ticket_paiement_disponible": True,
    }
    

