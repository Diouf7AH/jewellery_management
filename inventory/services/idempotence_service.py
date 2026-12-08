# inventory/services/idempotence_service.py

from __future__ import annotations

import hashlib
import json
from typing import Callable
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction

from inventory.models import (InventoryAdjustmentIdempotence,
                              InventoryMovement, MovementType)

# ============================================================
# EXCEPTIONS
# ============================================================

class InventoryIdempotencyConflict(Exception):
    """
    Clé d'idempotence déjà utilisée pour une autre requête.
    """
    pass


class InventoryIdempotencyStateError(Exception):
    """
    Enregistrement d'idempotence incomplet ou incohérent.
    """
    pass


# ============================================================
# EMPREINTE SHA-256
# ============================================================

def _calculer_empreinte(donnees: dict) -> str:
    """
    Génère une empreinte déterministe des données.
    """

    contenu = json.dumps(
        donnees,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        cls=DjangoJSONEncoder,
        allow_nan=False,
    )

    return hashlib.sha256(
        contenu.encode("utf-8")
    ).hexdigest()


# ============================================================
# NORMALISATION DE LA CLÉ UUID
# ============================================================

def _normaliser_cle(cle) -> UUID:

    if isinstance(cle, UUID):
        return cle

    try:
        return UUID(str(cle))

    except (ValueError, TypeError, AttributeError):

        raise ValidationError({
            "idempotency_key": (
                "Une clé UUID valide est obligatoire."
            )
        })


# ============================================================
# NORMALISATION DE LA RÉPONSE JSON
# ============================================================

def _normaliser_reponse(reponse: dict) -> dict:
    """
    Convertit notamment les dates et les UUID
    en valeurs compatibles avec JSONField.
    """

    return json.loads(
        json.dumps(
            reponse,
            cls=DjangoJSONEncoder,
            ensure_ascii=False,
            allow_nan=False,
        )
    )


# ============================================================
# EXÉCUTION UNIQUE D'UN AJUSTEMENT
# ============================================================

@transaction.atomic
def executer_ajustement_une_seule_fois(
    *,
    cle,
    donnees: dict,
    user,
    verifier_autorisations: Callable[[], None],
    traitement: Callable[[], dict],
) -> dict:

    """
    Exécute un ajustement de stock une seule fois.

    Garanties :
    - Contrôle des permissions à chaque requête.
    - Clé UUID unique.
    - Contrôle de l'auteur.
    - Comparaison de l'empreinte SHA-256.
    - Protection contre les requêtes concurrentes.
    - Conservation de la réponse originale.
    - Annulation complète en cas d'échec.
    """

    # ========================================================
    # 1. AUTHENTIFICATION ET AUTORISATIONS
    # ========================================================

    if (
        not user
        or not user.is_authenticated
        or not user.is_active
    ):
        raise PermissionDenied(
            "Utilisateur non autorisé."
        )

    verifier_autorisations()

    # ========================================================
    # 2. NORMALISATION ET EMPREINTE
    # ========================================================

    cle = _normaliser_cle(cle)

    empreinte = _calculer_empreinte(donnees)

    # ========================================================
    # 3. RÉCUPÉRATION OU CRÉATION DE LA CLÉ
    # ========================================================

    operation, created = (
        InventoryAdjustmentIdempotence.objects
        .select_for_update()
        .get_or_create(
            idempotency_key=cle,
            defaults={
                "request_fingerprint": empreinte,
                "created_by": user,
            },
        )
    )

    # ========================================================
    # 4. OPÉRATION DÉJÀ EXISTANTE
    # ========================================================

    if not created:

        # ----------------------------------------------------
        # Vérification de l'auteur
        # ----------------------------------------------------

        if operation.created_by_id != user.pk:

            raise InventoryIdempotencyConflict(
                "Cette clé d'idempotence est déjà utilisée."
            )

        # ----------------------------------------------------
        # Vérification de l'empreinte
        # ----------------------------------------------------

        if operation.request_fingerprint != empreinte:

            raise InventoryIdempotencyConflict(
                "Cette clé d'idempotence a déjà été utilisée "
                "avec des données différentes."
            )

        # ----------------------------------------------------
        # Vérification de l'intégrité
        # ----------------------------------------------------

        if (
            operation.movement_id is None
            or operation.response_snapshot is None
            or operation.code_http != 201
        ):
            raise InventoryIdempotencyStateError(
                "L'opération enregistrée est incomplète."
            )

        # ----------------------------------------------------
        # Retour de la réponse originale
        # ----------------------------------------------------

        return {
            "reponse": operation.response_snapshot,
            "code_http": operation.code_http,
            "replayed": True,
        }

    # ========================================================
    # 5. EXÉCUTION DU NOUVEL AJUSTEMENT
    # ========================================================

    reponse = traitement()

    if not isinstance(reponse, dict):

        raise InventoryIdempotencyStateError(
            "La réponse de l'ajustement est invalide."
        )

    movement_id = reponse.get("movement_id")

    if not movement_id:

        raise InventoryIdempotencyStateError(
            "Aucun mouvement associé à l'ajustement."
        )

    # ========================================================
    # 6. VÉRIFICATION DU MOUVEMENT
    # ========================================================

    movement = (
        InventoryMovement.objects
        .filter(
            pk=movement_id,
            movement_type=MovementType.ADJUSTMENT,
            is_locked=True,
            created_by_id=user.pk,
        )
        .first()
    )

    if movement is None:

        raise InventoryIdempotencyStateError(
            "Le mouvement d'ajustement est invalide."
        )

    # ========================================================
    # 7. ENREGISTREMENT DE LA RÉPONSE ORIGINALE
    # ========================================================

    reponse_json = _normaliser_reponse(reponse)

    operation.movement = movement
    operation.response_snapshot = reponse_json
    operation.code_http = 201

    operation.save(
        update_fields=[
            "movement",
            "response_snapshot",
            "code_http",
        ]
    )

    # ========================================================
    # 8. RÉSULTAT
    # ========================================================

    return {
        "reponse": reponse_json,
        "code_http": 201,
        "replayed": False,
    }
    
    


