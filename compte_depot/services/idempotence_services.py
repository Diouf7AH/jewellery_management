# compte_depot/services/idempotence.py

import hashlib
import json
import uuid

from django.core.exceptions import ValidationError
from django.db import transaction

from compte_depot.models import DepotIdempotence

# ============================================================
# GÉNÉRATION DE L'EMPREINTE DE LA REQUÊTE
# ============================================================

def _generer_empreinte(donnees):

    try:

        contenu = json.dumps(
            donnees,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            default=str,
            allow_nan=False,
        )

    except (TypeError, ValueError) as exc:

        raise ValidationError({
            "donnees": (
                "Impossible de générer "
                "l'empreinte de l'opération."
            )
        }) from exc

    return hashlib.sha256(
        contenu.encode("utf-8")
    ).hexdigest()


# ============================================================
# EXÉCUTION UNIQUE D'UNE OPÉRATION
# ============================================================

def executer_une_seule_fois(
    *,
    cle,
    donnees,
    user,
    traitement,
):

    """
    Exécute une opération financière une seule fois.

    Une même clé d'idempotence :

    - appartient à un seul utilisateur ;
    - correspond à une seule opération ;
    - ne peut pas modifier les données initiales ;
    - retourne la réponse enregistrée en cas de répétition.

    En cas d'exception, l'ensemble de la transaction
    est automatiquement annulé.
    """

    # ========================================================
    # 1. VÉRIFICATION DE L'UTILISATEUR
    # ========================================================

    if not (
        user
        and getattr(user, "is_authenticated", False)
        and getattr(user, "is_active", False)
        and user.pk
    ):

        raise ValidationError({
            "utilisateur": (
                "Un utilisateur authentifié "
                "et actif est obligatoire."
            )
        })

    # ========================================================
    # 2. VALIDATION DE LA CLÉ D'IDEMPOTENCE
    # ========================================================

    try:

        cle_uuid = uuid.UUID(str(cle))

    except (
        ValueError,
        TypeError,
        AttributeError,
    ) as exc:

        raise ValidationError({
            "idempotency_key": "Clé UUID invalide."
        }) from exc

    # ========================================================
    # 3. VALIDATION DU TRAITEMENT
    # ========================================================

    if not callable(traitement):

        raise TypeError(
            "Le traitement doit être une fonction appelable."
        )

    # ========================================================
    # 4. GÉNÉRATION DE L'EMPREINTE
    # ========================================================

    empreinte = _generer_empreinte(
        donnees
    )

    # ========================================================
    # 5. TRANSACTION ATOMIQUE
    # ========================================================

    with transaction.atomic():

        # ====================================================
        # 6. CRÉATION OU RÉCUPÉRATION DE L'OPÉRATION
        # ====================================================

        operation, created = (
            DepotIdempotence.objects
            .get_or_create(
                cle=cle_uuid,
                defaults={
                    "empreinte": empreinte,
                    "created_by": user,
                },
            )
        )

        # ====================================================
        # 7. VERROUILLAGE DE L'OPÉRATION
        # ====================================================

        operation = (
            DepotIdempotence.objects
            .select_for_update()
            .get(pk=operation.pk)
        )

        # ====================================================
        # 8. VÉRIFICATION DU PROPRIÉTAIRE
        # ====================================================

        if operation.created_by_id != user.pk:

            raise ValidationError({
                "idempotency_key": (
                    "Cette clé appartient "
                    "à un autre utilisateur."
                )
            })

        # ====================================================
        # 9. VÉRIFICATION DE L'EMPREINTE
        # ====================================================

        if operation.empreinte != empreinte:

            raise ValidationError({
                "idempotency_key": (
                    "Cette clé a déjà été utilisée "
                    "pour une opération différente."
                )
            })

        # ====================================================
        # 10. OPÉRATION DÉJÀ EXÉCUTÉE
        # ====================================================

        if not created:

            if (
                operation.reponse is None
                or operation.code_http is None
            ):

                raise ValidationError({
                    "idempotency_key": (
                        "Opération en cours "
                        "ou incomplète."
                    )
                })

            return (
                operation.reponse,
                operation.code_http,
            )

        # ====================================================
        # 11. EXÉCUTION DU TRAITEMENT
        # ====================================================

        reponse, code_http = traitement()

        # ====================================================
        # 12. VALIDATION DE LA RÉPONSE
        # ====================================================

        if reponse is None:

            raise ValueError(
                "Le traitement doit retourner une réponse."
            )

        if (
            isinstance(code_http, bool)
            or not isinstance(code_http, int)
            or not 200 <= code_http < 300
        ):

            raise ValidationError({
                "operation": (
                    "Le traitement financier "
                    "n'a pas abouti."
                )
            })

        # Vérifier que la réponse peut être enregistrée
        # dans le JSONField.

        try:

            json.dumps(
                reponse,
                allow_nan=False,
            )

        except (TypeError, ValueError) as exc:

            raise ValueError(
                "La réponse du traitement "
                "doit être sérialisable en JSON."
            ) from exc

        # ====================================================
        # 13. ENREGISTREMENT DE LA RÉPONSE
        # ====================================================

        operation.reponse = reponse

        operation.code_http = code_http

        operation.save(
            update_fields=[
                "reponse",
                "code_http",
            ]
        )

        # ====================================================
        # 14. RETOUR DU RÉSULTAT
        # ====================================================

        return reponse, code_http
    
    

