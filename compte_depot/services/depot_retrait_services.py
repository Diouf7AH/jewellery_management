from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction

from compte_depot.models import CompteDepot, CompteDepotTransaction
from sale.services.montant_service import ZERO, money_strict

_money = money_strict


# ============================================================
# RÉCUPÉRATION ET VERROUILLAGE DU COMPTE
# ============================================================

def _get_compte_for_update(compte_id):

    try:

        return (
            CompteDepot.objects
            .select_for_update()
            .get(pk=compte_id)
        )

    except CompteDepot.DoesNotExist:

        raise ValidationError({
            "compte": "Compte dépôt introuvable."
        })


# ============================================================
# EFFECTUER UN DÉPÔT
# ============================================================

@transaction.atomic
def effectuer_depot(
    compte_id,
    montant,
    user=None,
    reference=None,
    commentaire=None,
):

    # ========================================================
    # 1. VALIDATION DU MONTANT
    # ========================================================

    montant = _money(
        montant,
        field="montant",
    )

    if montant <= ZERO:

        raise ValidationError({
            "montant": (
                "Le montant du dépôt doit "
                "être supérieur à 0."
            )
        })

    # ========================================================
    # 2. MINIMUM DE DÉPÔT
    # ========================================================

    minimum = _money(
        getattr(
            settings,
            "COMPTE_DEPOT_DEPOT_MINIMUM",
            5000,
        ),
        field="minimum_depot",
    )

    if minimum <= ZERO:

        raise ValidationError(
            "Configuration invalide : "
            "minimum de dépôt."
        )

    if montant < minimum:

        raise ValidationError({
            "montant": (
                f"Le dépôt minimum est "
                f"{minimum} FCFA."
            )
        })

    # ========================================================
    # 3. VERROUILLAGE DU COMPTE
    # ========================================================

    compte = _get_compte_for_update(
        compte_id
    )

    # ========================================================
    # 4. CALCUL DU NOUVEAU SOLDE
    # ========================================================

    solde_avant = _money(
        compte.solde,
        field="solde",
    )

    solde_apres = _money(
        solde_avant + montant,
        field="solde_apres",
    )

    # ========================================================
    # 5. MISE À JOUR DU COMPTE
    # ========================================================

    compte.solde = solde_apres

    compte.full_clean()

    compte.save(
        update_fields=["solde"]
    )

    # ========================================================
    # 6. ENREGISTREMENT DE LA TRANSACTION
    # ========================================================

    tx = CompteDepotTransaction.objects.create(
        compte=compte,
        type_transaction=(
            CompteDepotTransaction.TYPE_DEPOT
        ),
        montant=montant,
        user=user,
        statut=(
            CompteDepotTransaction.STAT_TERMINE
        ),
        reference=reference,
        commentaire=commentaire,
        solde_avant=solde_avant,
        solde_apres=solde_apres,
    )

    # ========================================================
    # 7. RETOUR DE LA TRANSACTION
    # ========================================================

    return tx


# ============================================================
# EFFECTUER UN RETRAIT
# ============================================================

@transaction.atomic
def effectuer_retrait(
    compte_id,
    montant,
    user=None,
    reference=None,
    commentaire=None,
):

    # ========================================================
    # 1. VALIDATION DU MONTANT
    # ========================================================

    montant = _money(
        montant,
        field="montant",
    )

    if montant <= ZERO:

        raise ValidationError({
            "montant": (
                "Le montant du retrait doit "
                "être supérieur à 0."
            )
        })

    # ========================================================
    # 2. CONFIGURATION DU RETRAIT
    # ========================================================

    minimum = _money(
        getattr(
            settings,
            "COMPTE_DEPOT_RETRAIT_MINIMUM",
            5,
        ),
        field="minimum_retrait",
    )

    multiple = _money(
        getattr(
            settings,
            "COMPTE_DEPOT_RETRAIT_MULTIPLE",
            5,
        ),
        field="multiple_retrait",
    )

    # ========================================================
    # 3. VALIDATION DE LA CONFIGURATION
    # ========================================================

    if minimum <= ZERO:

        raise ValidationError(
            "Le minimum de retrait doit "
            "être supérieur à 0."
        )

    if multiple <= ZERO:

        raise ValidationError(
            "Le multiple de retrait doit "
            "être supérieur à 0."
        )

    if minimum < multiple:

        raise ValidationError(
            "Le minimum doit être supérieur "
            "ou égal au multiple."
        )

    # ========================================================
    # 4. VALIDATION DES RÈGLES DE RETRAIT
    # ========================================================

    if montant < minimum:

        raise ValidationError({
            "montant": (
                f"Le retrait minimum est "
                f"{minimum} FCFA."
            )
        })

    if montant % multiple != ZERO:

        raise ValidationError({
            "montant": (
                f"Le montant doit être un multiple "
                f"de {multiple} FCFA."
            )
        })

    # ========================================================
    # 5. VERROUILLAGE DU COMPTE
    # ========================================================

    compte = _get_compte_for_update(
        compte_id
    )

    # ========================================================
    # 6. VÉRIFICATION DU SOLDE
    # ========================================================

    solde_avant = _money(
        compte.solde,
        field="solde",
    )

    if solde_avant < montant:

        raise ValidationError({
            "montant": (
                "Solde insuffisant pour "
                "effectuer ce retrait."
            )
        })

    # ========================================================
    # 7. CALCUL DU NOUVEAU SOLDE
    # ========================================================

    solde_apres = _money(
        solde_avant - montant,
        field="solde_apres",
    )

    # ========================================================
    # 8. MISE À JOUR DU COMPTE
    # ========================================================

    compte.solde = solde_apres

    compte.full_clean()

    compte.save(
        update_fields=["solde"]
    )

    # ========================================================
    # 9. ENREGISTREMENT DE LA TRANSACTION
    # ========================================================

    tx = CompteDepotTransaction.objects.create(
        compte=compte,
        type_transaction=(
            CompteDepotTransaction.TYPE_RETRAIT
        ),
        montant=montant,
        user=user,
        statut=(
            CompteDepotTransaction.STAT_TERMINE
        ),
        reference=reference,
        commentaire=commentaire,
        solde_avant=solde_avant,
        solde_apres=solde_apres,
    )

    # ========================================================
    # 10. RETOUR DE LA TRANSACTION
    # ========================================================

    return tx

