# sale/services/payment_service.py

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from collections import defaultdict
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db import IntegrityError, transaction
from django.db.models import F, Q, Sum
from django.utils import timezone

from backend.roles import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER, get_role_name
from backend.utils.helpers import user_can_access_bijouterie
from compte_depot.models import ClientDepot, CompteDepot
from compte_depot.notifications import send_compte_depot_facture_notification
from compte_depot.services.depot_retrait_services import effectuer_retrait
from sale.counters import InvoiceCounter
from sale.models import (Facture, ModePaiement, Paiement, PaiementLigne, Vente,
                         VenteAutre, VenteProduit)
from sale.services.client_bijouterie_service import verifier_client_associe
from sale.services.confirm_service import confirm_sale_out_from_vendor
from sale.services.facture_hash_service import (generate_facture_hash,
                                                verify_facture_hash)
from sale.services.facture_pdf_service import generate_facture_pdf
from sale.services.facture_qr_service import generate_facture_qr
from sale.services.montant_service import ZERO, money
from sale.services.sale_service import (upsert_client_for_payment,
                                        validate_facture_payable)
from staff.models import Cashier
from store.models import Bijouterie

logger = logging.getLogger(__name__)

ROLES_ENCAISSEMENT = frozenset({
    ROLE_ADMIN,
    ROLE_MANAGER,
    ROLE_CASHIER,
})


# ============================================================
# 1. HELPERS MONÉTAIRES
# ============================================================

def _money(value, field="montant") -> Decimal:
    """
    Convertit et arrondit un montant.

    Refuse les valeurs absentes, vides,
    non numériques ou non finies.
    """

    if value is None or value == "":
        raise ValidationError({
            field: "Montant obligatoire."
        })

    return money(value, field=field)


def _calculer_solde(
    *,
    montant_total,
    montant_deja_paye=ZERO,
    nouveau_paiement=ZERO,
):
    total = _money(
        montant_total,
        "montant_total",
    )
    deja_paye = _money(
        montant_deja_paye,
        "montant_deja_paye",
    )
    nouveau = _money(
        nouveau_paiement,
        "nouveau_paiement",
    )

    if (
        total < ZERO
        or deja_paye < ZERO
        or nouveau < ZERO
    ):
        raise ValidationError({
            "paiement": "Montants négatifs interdits."
        })

    total_paye = _money(
        deja_paye + nouveau,
        "total_paye",
    )

    if total_paye > total:
        raise ValidationError({
            "paiement": (
                "Le paiement dépasse le montant dû."
            )
        })

    return {
        "montant_total": total,
        "total_paye": total_paye,
        "reste_a_payer": _money(
            total - total_paye,
            "reste_a_payer",
        ),
    }


# ============================================================
# 2. AUTORISATIONS
# ============================================================

def _validate_user_and_cashier(
    user,
    bijouterie,
):
    """
    Vérifie les droits d'encaissement.

    Admin :
        toutes les bijouteries autorisées.

    Manager :
        ses bijouteries, profil vérifié.

    Cashier :
        sa bijouterie, profil vérifié.

    Retourne le profil caissier ou None.
    """

    if (
        user is None
        or not getattr(
            user,
            "is_authenticated",
            False,
        )
        or not getattr(
            user,
            "is_active",
            False,
        )
    ):
        raise ValidationError({
            "user": (
                "Utilisateur non authentifié ou inactif."
            )
        })

    role = get_role_name(user)

    if role not in ROLES_ENCAISSEMENT:
        raise ValidationError({
            "permission": (
                "Vous n'êtes pas autorisé à encaisser."
            )
        })

    if not user_can_access_bijouterie(
        user,
        bijouterie,
    ):
        raise ValidationError({
            "permission": (
                "Vous n'avez pas accès à cette bijouterie."
            )
        })

    if role == ROLE_ADMIN:
        return None

    if role == ROLE_MANAGER:
        manager = getattr(
            user,
            "staff_manager_profile",
            None,
        )

        if (
            manager is None
            or not manager.verifie
        ):
            raise ValidationError({
                "manager": (
                    "Profil manager introuvable "
                    "ou désactivé."
                )
            })

        if not manager.bijouteries.filter(
            pk=bijouterie.pk
        ).exists():
            raise ValidationError({
                "manager": (
                    "Bijouterie non autorisée."
                )
            })

        return None

    cashier = (
        Cashier.objects
        .select_for_update()
        .filter(user=user)
        .first()
    )

    if cashier is None:
        raise ValidationError({
            "cashier": "Profil caissier introuvable."
        })

    if not cashier.verifie:
        raise ValidationError({
            "cashier": (
                "Profil caissier non vérifié "
                "ou désactivé."
            )
        })

    if cashier.bijouterie_id != bijouterie.pk:
        raise ValidationError({
            "cashier": (
                "Le caissier n'appartient pas "
                "à cette bijouterie."
            )
        })

    return cashier


# ============================================================
# 3. IDENTIFICATION DE LA VENTE
# ============================================================

def _resolve_sale(
    *,
    numero_facture=None,
    numero_vente=None,
):
    """
    Bijoux ou mixte :
        numero_facture obligatoire.

    Prestations uniquement :
        numero_vente obligatoire.

    Retourne :
        (vente, facture)
    """

    numero_facture = str(
        numero_facture or ""
    ).strip()

    numero_vente = str(
        numero_vente or ""
    ).strip()

    if bool(numero_facture) == bool(numero_vente):
        raise ValidationError({
            "paiement": (
                "Fournir exclusivement numero_facture "
                "ou numero_vente."
            )
        })

    if numero_facture:
        try:
            facture_initiale = (
                Facture.objects
                .get(
                    Q(numero_proforma__iexact=numero_facture)
                    | Q(numero_facture__iexact=numero_facture)
                )
            )
        except Facture.DoesNotExist as exc:
            raise ValidationError({
                "numero_facture": "Facture introuvable."
            }) from exc

        except Facture.MultipleObjectsReturned as exc:
            raise ValidationError({
                "numero_facture": (
                    "Numéro de facture non unique."
                )
            }) from exc

        if not facture_initiale.vente_id:
            raise ValidationError({
                "facture": (
                    "Cette facture ne possède pas de vente."
                )
            })

        # Ordre de verrouillage : Vente puis Facture.
        vente = (
            Vente.objects
            .select_for_update()
            .select_related("bijouterie")
            .get(pk=facture_initiale.vente_id)
        )

        facture = (
            Facture.objects
            .select_for_update()
            .get(pk=facture_initiale.pk)
        )

        if facture.vente_id != vente.pk:
            raise ValidationError({
                "facture": "Association facture/vente invalide."
            })

        if facture.bijouterie_id != vente.bijouterie_id:
            raise ValidationError({
                "facture": (
                    "Bijouteries de la vente "
                    "et de la facture différentes."
                )
            })

        if not VenteProduit.objects.filter(
            vente_id=vente.pk
        ).exists():
            raise ValidationError({
                "facture": (
                    "Une facture doit correspondre "
                    "à une vente de bijoux ou mixte."
                )
            })

        return vente, facture

    try:
        vente = (
            Vente.objects
            .select_for_update()
            .select_related("bijouterie")
            .get(
                numero_vente__iexact=numero_vente
            )
        )
    except Vente.DoesNotExist as exc:
        raise ValidationError({
            "numero_vente": "Vente introuvable."
        }) from exc

    except Vente.MultipleObjectsReturned as exc:
        raise ValidationError({
            "numero_vente": "Numéro de vente non unique."
        }) from exc

    if VenteProduit.objects.filter(
        vente_id=vente.pk
    ).exists():
        raise ValidationError({
            "numero_vente": (
                "Cette vente contient des bijoux. "
                "Utilisez numero_facture."
            )
        })

    if not VenteAutre.objects.filter(
        vente_id=vente.pk
    ).exists():
        raise ValidationError({
            "numero_vente": (
                "Cette vente ne contient aucune prestation."
            )
        })

    if Facture.objects.filter(
        vente_id=vente.pk
    ).exists():
        raise ValidationError({
            "numero_vente": (
                "Cette vente possède une facture."
            )
        })

    return vente, None


# ============================================================
# 4. RESTE À PAYER
# ============================================================

def _reste_a_payer(
    vente,
    facture,
):
    if facture is not None:
        return _money(
            facture.reste_a_payer,
            "reste_a_payer",
        )

    total_vente = _money(
        vente.montant_total,
        "montant_total",
    )

    total_paye = (
        PaiementLigne.objects
        .filter(
            paiement__vente_id=vente.pk,
            paiement__facture__isnull=True,
        )
        .aggregate(
            total=Sum("montant_paye")
        )["total"]
    ) or ZERO

    return _calculer_solde(
        montant_total=total_vente,
        montant_deja_paye=total_paye,
    )["reste_a_payer"]


# ============================================================
# 5. VALIDATION DES MODES DE PAIEMENT
# ============================================================

def _prepare_lines(
    lignes_data,
    *,
    prestation_uniquement=False,
):
    """
    Prestations :
        exactement un mode par opération.

    Factures :
        plusieurs modes possibles.

    Un mode ne peut pas être répété
    dans une même opération.
    """

    if (
        not isinstance(lignes_data, list)
        or not lignes_data
    ):
        raise ValidationError({
            "lignes": (
                "Au moins une ligne de paiement "
                "est obligatoire."
            )
        })

    if (
        prestation_uniquement
        and len(lignes_data) != 1
    ):
        raise ValidationError({
            "lignes": (
                "Une prestation accepte exactement "
                "un mode de paiement par opération."
            )
        })

    prepared = []
    modes_utilises = set()
    total = ZERO

    for index, item in enumerate(
        lignes_data,
        start=1,
    ):
        if not isinstance(item, dict):
            raise ValidationError({
                "lignes": (
                    f"Ligne {index} invalide."
                )
            })

        code = str(
            item.get("mode_paiement")
            or item.get("mode")
            or ""
        ).strip().lower()

        if not code:
            raise ValidationError({
                "lignes": (
                    f"Ligne {index} : mode obligatoire."
                )
            })

        try:
            mode = ModePaiement.objects.get(
                code=code,
                active=True,
            )
        except ModePaiement.DoesNotExist as exc:
            raise ValidationError({
                "lignes": (
                    f"Ligne {index} : "
                    f"mode '{code}' introuvable ou inactif."
                )
            }) from exc

        if mode.pk in modes_utilises:
            raise ValidationError({
                "lignes": (
                    "Un mode ne peut pas être répété "
                    "dans le même paiement."
                )
            })

        modes_utilises.add(mode.pk)

        montant = _money(
            item.get(
                "montant_paye",
                item.get("montant"),
            ),
            f"lignes[{index}].montant_paye",
        )

        if montant <= ZERO:
            raise ValidationError({
                "lignes": (
                    f"Ligne {index} : "
                    "montant strictement positif obligatoire."
                )
            })

        reference = str(
            item.get("reference") or ""
        ).strip()

        provider_reference = str(
            item.get("provider_reference") or ""
        ).strip()

        numero_compte = str(
            item.get("numero_compte_depot")
            or item.get("numero_compte")
            or ""
        ).strip()

        if (
            mode.necessite_reference
            and not reference
            and not provider_reference
        ):
            raise ValidationError({
                "lignes": (
                    f"Ligne {index} : référence obligatoire."
                )
            })

        if mode.est_mode_depot:

            if not numero_compte:

                raise ValidationError({
                    "lignes": (
                        f"Ligne {index} : "
                        "numero_compte_depot obligatoire."
                    )
                })

            if reference or provider_reference:

                raise ValidationError({
                    "lignes": (
                        f"Ligne {index} : "
                        "La référence du compte dépôt "
                        "est générée automatiquement."
                    )
                })
        elif numero_compte:
            raise ValidationError({
                "lignes": (
                    "Le numéro de compte dépôt est réservé "
                    "au paiement par dépôt."
                )
            })

        prepared.append({
            "mode": mode,
            "montant": montant,
            "reference": reference,
            "provider_reference": provider_reference,
            "numero_compte": numero_compte,
        })

        total += montant

    return prepared, _money(
        total,
        "total_paiement",
    )


# ============================================================
# 6. PRÉPARATION DES COMPTES DÉPÔTS
# ============================================================

def _prepare_deposit_accounts(
    *,
    prepared,
    vente,
    facture=None,
    client_data=None,
):

    numeros = sorted({
        item["numero_compte"]
        for item in prepared
        if item["mode"].est_mode_depot
    })

    if not numeros:
        return {}

    comptes = {}

    for numero in numeros:

        # ====================================================
        # 1. RECHERCHER LE COMPTE
        # ====================================================

        try:

            compte_initial = (
                CompteDepot.objects
                .get(
                    numero_compte=numero,
                    client__bijouterie_id=vente.bijouterie_id,
                )
            )

        except CompteDepot.DoesNotExist as exc:

            raise ValidationError({
                "numero_compte": (
                    "Compte dépôt introuvable "
                    "dans cette bijouterie."
                )
            }) from exc

        # ====================================================
        # 2. VERROUILLER LE TITULAIRE
        # ====================================================

        try:

            titulaire = (
                ClientDepot.objects
                .select_for_update()
                .get(
                    pk=compte_initial.client_id,
                )
            )

        except ClientDepot.DoesNotExist as exc:

            raise ValidationError({
                "client": (
                    "Titulaire du compte introuvable."
                )
            }) from exc

        # ====================================================
        # 3. VERROUILLER LE COMPTE
        # ====================================================

        try:

            compte = (
                CompteDepot.objects
                .select_for_update()
                .get(
                    pk=compte_initial.pk,
                    client_id=titulaire.pk,
                    numero_compte=numero,
                )
            )

        except CompteDepot.DoesNotExist as exc:

            raise ValidationError({
                "numero_compte": (
                    "Le compte dépôt a été modifié. "
                    "Veuillez recommencer la recherche."
                )
            }) from exc

        # ====================================================
        # 4. VÉRIFIER LA BIJOUTERIE
        # ====================================================

        if (
            titulaire.bijouterie_id
            != vente.bijouterie_id
        ):

            raise ValidationError({
                "numero_compte": (
                    "Le compte dépôt appartient "
                    "à une autre bijouterie."
                )
            })

        # ====================================================
        # 5. VÉRIFIER LE CLIENT EXISTANT
        # ====================================================

        if (
            vente.client_id is not None
            and vente.client_id != titulaire.pk
        ):

            raise ValidationError({
                "numero_compte": (
                    "Le titulaire du compte dépôt "
                    "ne correspond pas au client "
                    "de la vente."
                )
            })

        # ====================================================
        # 6. VÉRIFIER LES INFORMATIONS TRANSMISES
        # ====================================================

        if facture is not None and client_data:

            client_id = client_data.get("id")

            if (
                client_id not in (None, "")
                and str(client_id) != str(titulaire.pk)
            ):

                raise ValidationError({
                    "client": (
                        "Le client sélectionné ne correspond "
                        "pas au titulaire du compte."
                    )
                })

            for champ in (
                "nom",
                "prenom",
                "telephone",
            ):

                valeur_saisie = str(
                    client_data.get(champ) or ""
                ).strip().casefold()

                valeur_existante = str(
                    getattr(titulaire, champ, "") or ""
                ).strip().casefold()

                if (
                    valeur_saisie
                    and valeur_saisie != valeur_existante
                ):

                    raise ValidationError({
                        "client": (
                            f"Le champ '{champ}' ne correspond "
                            "pas au titulaire du compte dépôt."
                        )
                    })

        # ====================================================
        # 7. ASSOCIER LE TITULAIRE À LA VENTE
        # ====================================================

        if not vente.client_id:

            # Ne pas modifier le circuit des prestations.

            if facture is None:

                raise ValidationError({
                    "client": (
                        "Un client est obligatoire "
                        "pour utiliser un compte dépôt."
                    )
                })

            verifier_client_associe(
                client=titulaire,
                bijouterie=vente.bijouterie,
            )

            upsert_client_for_payment(
                vente=vente,
                client_data={
                    "id": titulaire.pk,
                },
            )

            vente.refresh_from_db()

        # ====================================================
        # 8. CONTRÔLE FINAL DU TITULAIRE
        # ====================================================

        if vente.client_id != compte.client_id:

            raise ValidationError({
                "numero_compte": (
                    "Le compte dépôt n'appartient pas "
                    "au client de la vente."
                )
            })

        comptes[numero] = compte

    # ========================================================
    # 9. CALCUL DES MONTANTS PAR COMPTE
    # ========================================================

    montants_par_compte = defaultdict(
        lambda: ZERO
    )

    for item in prepared:

        if item["mode"].est_mode_depot:

            montants_par_compte[
                item["numero_compte"]
            ] += item["montant"]

    # ========================================================
    # 10. VÉRIFIER LES SOLDES DISPONIBLES
    # ========================================================

    for numero, montant in montants_par_compte.items():

        disponible = _money(
            comptes[numero].solde,
            "solde",
        )

        if disponible < montant:

            raise ValidationError({
                "compte_depot": (
                    f"Solde insuffisant pour {numero}. "
                    f"Disponible : {disponible} FCFA. "
                    f"Demandé : {montant} FCFA."
                )
            })

    return comptes


# ============================================================
# 7. CRÉATION DES LIGNES DE PAIEMENT
# ============================================================

def _create_payment_lines(
    *,
    paiement,
    prepared,
    comptes,
    vente,
    facture,
    user,
):
    lignes_creees = []
    depot_transactions = []

    for item in prepared:
        mode = item["mode"]

        if mode.est_mode_depot:
            compte = comptes[item["numero_compte"]]

            reference_operation = (
                facture.numero_document
                if facture is not None
                else f"VENTE-{vente.numero_vente}"
            )

            if not reference_operation:
                raise ValidationError({
                    "reference": (
                        "La référence du document est obligatoire."
                    )
                })

            tx = effectuer_retrait(
                compte_id=compte.pk,
                montant=item["montant"],
                user=user,
                reference=reference_operation,
                commentaire=(
                    f"Paiement vente {vente.numero_vente}"
                ),
            )

            ligne = PaiementLigne.objects.create(
                paiement=paiement,
                mode_paiement=mode,
                montant_paye=item["montant"],
                reference=(
                    f"COMPTE_DEPOT-{compte.numero_compte}"
                ),
                compte_depot=compte,
                transaction_depot=tx,
            )

            depot_transactions.append(tx.pk)
            # Notification uniquement après validation
            # définitive de la transaction financière.

            if facture is not None:

                transaction.on_commit(
                    lambda tx=tx: (
                        send_compte_depot_facture_notification(tx)
                    ),
                    robust=True,
                )

        else:
            ligne = PaiementLigne.objects.create(
                paiement=paiement,
                mode_paiement=mode,
                montant_paye=item["montant"],
                reference=item["reference"],
                provider_reference=(
                    item["provider_reference"]
                ),
            )

        lignes_creees.append(ligne)

    return lignes_creees, depot_transactions

# ============================================================
# 8. DOCUMENTS DE FACTURE
# ============================================================

# ============================================================
# ATTRIBUTION DU NUMÉRO DE FACTURE DÉFINITIVE
# ============================================================

@transaction.atomic
def _attribuer_numero_facture_definitive(
    facture,
):
    """
    Transforme une proforma intégralement payée
    en facture définitive.

    - Compteur indépendant par bijouterie.
    - Numérotation chronologique et continue.
    - Conservation du numéro proforma.
    - Aucun nouveau paiement.
    - Aucune consommation supplémentaire du stock.
    """

    facture = (
        Facture.objects
        .select_for_update()
        .get(pk=facture.pk)
    )

    # ========================================================
    # 1. VALIDATION DU PAIEMENT
    # ========================================================

    if (
        facture.status != Facture.STAT_PAYE
        or not facture.est_reglee()
    ):
        raise ValidationError({
            "facture": (
                "Le paiement intégral est obligatoire."
            )
        })

    # ========================================================
    # 2. VALIDATION DU STOCK
    # ========================================================

    if not facture.stock_consumed:
        raise ValidationError({
            "stock": (
                "La consommation du stock "
                "doit être confirmée."
            )
        })

    # ========================================================
    # 3. FACTURE DÉJÀ DÉFINITIVE
    # ========================================================

    if facture.type_facture == Facture.TYPE_FACTURE:

        if not facture.numero_facture:
            raise ValidationError({
                "numero_facture": (
                    "Facture définitive sans numéro."
                )
            })

        return facture

    # ========================================================
    # 4. VALIDATION DE LA PROFORMA
    # ========================================================

    if facture.type_facture != Facture.TYPE_PROFORMA:
        raise ValidationError({
            "type_facture": (
                "Seule une proforma peut être convertie."
            )
        })

    if not facture.numero_proforma:
        raise ValidationError({
            "numero_proforma": (
                "Le numéro proforma est obligatoire."
            )
        })

    if (
        facture.numero_facture
        or facture.date_emission
        or facture.is_locked
        or facture.integrity_hash
        or facture.signed_at
        or facture.qr_code_image
        or facture.facture_pdf
    ):
        raise ValidationError({
            "facture": (
                "La proforma possède déjà des "
                "données de finalisation."
            )
        })

    # ========================================================
    # 5. VERROUILLAGE ET DATE D'ÉMISSION
    # ========================================================

    bijouterie = (
        Bijouterie.objects
        .select_for_update()
        .get(pk=facture.bijouterie_id)
    )

    date_emission = timezone.now()

    # ========================================================
    # 6. NUMÉRO DÉFINITIF
    # ========================================================

    numero_facture = Facture.generer_numero_unique(
        bijouterie=bijouterie,
        document_type=InvoiceCounter.TYPE_FACTURE,
        date_document=timezone.localdate(
            date_emission
        ),
    )
    
    # ========================================================
    # 7. CONVERSION DE LA PROFORMA EN FACTURE
    # ========================================================

    facture.numero_facture = numero_facture
    facture.date_emission = date_emission
    facture.type_facture = Facture.TYPE_FACTURE

    facture.save(
        update_fields=[
            "numero_facture",
            "date_emission",
            "type_facture",
        ]
    )

    return facture


def _generate_final_invoice(
    facture_id,
):
    """
    Finalise les documents d'une facture après
    le commit de la transaction financière.

    Ordre :
        1. Validation de la facture.
        2. Signature HMAC-SHA256.
        3. QR code officiel.
        4. PDF A5 définitif.
        5. Vérification des documents.
        6. Verrouillage définitif.

    Aucun nouveau paiement.
    Aucun retrait sur compte dépôt.
    Aucune consommation supplémentaire du stock.

    Les erreurs documentaires sont journalisées
    sans annuler le paiement déjà enregistré.
    """

    etape = "initialisation"

    try:

        with transaction.atomic():

            # =================================================
            # 1. VERROUILLAGE SQL
            # =================================================

            etape = "verrouillage_sql"

            facture = (
                Facture.objects
                .select_for_update()
                .get(pk=facture_id)
            )

            # =================================================
            # 2. VALIDATION DU TYPE
            # =================================================

            etape = "validation_facture"

            if facture.type_facture != Facture.TYPE_FACTURE:
                raise ValidationError({
                    "type_facture": (
                        "La facture doit être définitive."
                    )
                })
                
            # =================================================
            # VALIDATION DE LA NUMÉROTATION
            # =================================================

            if not facture.numero_facture:
                raise ValidationError({
                    "numero_facture": (
                        "Le numéro définitif est obligatoire."
                    )
                })

            # Nouvelles factures uniquement.
            # Préservation des factures historiques.

            if facture.numero_proforma or facture.date_emission:

                if not facture.numero_proforma:
                    raise ValidationError({
                        "numero_proforma": (
                            "Le numéro proforma est obligatoire."
                        )
                    })

                if not facture.date_emission:
                    raise ValidationError({
                        "date_emission": (
                            "La date d'émission est obligatoire."
                        )
                    })

            # =================================================
            # 3. VALIDATION DU PAIEMENT
            # =================================================

            if (
                facture.status != Facture.STAT_PAYE
                or not facture.est_reglee()
            ):
                raise ValidationError({
                    "facture": (
                        "La facture doit être "
                        "intégralement payée."
                    )
                })

            # =================================================
            # 4. VALIDATION DU STOCK
            # =================================================

            if not facture.stock_consumed:
                raise ValidationError({
                    "stock": (
                        "La consommation du stock "
                        "doit être confirmée."
                    )
                })

            # =================================================
            # 5. VALIDATION DE LA VENTE
            # =================================================

            if not facture.vente_id:
                raise ValidationError({
                    "vente": (
                        "La facture ne possède "
                        "aucune vente associée."
                    )
                })

            if (
                facture.bijouterie_id
                != facture.vente.bijouterie_id
            ):
                raise ValidationError({
                    "bijouterie": (
                        "La facture et la vente "
                        "appartiennent à des "
                        "bijouteries différentes."
                    )
                })

            if not VenteProduit.objects.filter(
                vente_id=facture.vente_id
            ).exists():
                raise ValidationError({
                    "vente": (
                        "La vente doit contenir "
                        "au moins un bijou."
                    )
                })

            # =================================================
            # 6. FACTURE DÉJÀ VERROUILLÉE
            # =================================================

            if facture.is_locked:

                if not (
                    facture.integrity_hash
                    and facture.signed_at
                    and facture.qr_code_image
                    and facture.facture_pdf
                    and facture.locked_at
                ):
                    raise ValidationError({
                        "facture": (
                            "Facture verrouillée avec "
                            "des documents incomplets. "
                            "Une vérification est nécessaire."
                        )
                    })

                if not (
                    facture.qr_code_image.storage.exists(
                        facture.qr_code_image.name
                    )
                    and facture.facture_pdf.storage.exists(
                        facture.facture_pdf.name
                    )
                ):
                    raise ValidationError({
                        "facture": (
                            "Un document original de la "
                            "facture verrouillée est absent."
                        )
                    })

                logger.info(
                    "Facture %s déjà verrouillée.",
                    facture_id,
                )

                return

            # =================================================
            # 7. SIGNATURE HMAC-SHA256
            # =================================================

            etape = "signature"

            if not facture.integrity_hash:

                generate_facture_hash(facture)

                facture.refresh_from_db()

            if (
                not facture.integrity_hash
                or not facture.signed_at
                or not verify_facture_hash(facture)
            ):
                raise ValidationError({
                    "integrity_hash": (
                        "La signature de la facture "
                        "est absente ou invalide."
                    )
                })

            # =================================================
            # 8. QR CODE OFFICIEL
            # =================================================

            etape = "qr_code"

            if not facture.qr_code_image:

                generate_facture_qr(facture)

                facture.refresh_from_db()

            if not facture.qr_code_image:
                raise ValidationError({
                    "qr_code_image": (
                        "Le QR code n'a pas été enregistré."
                    )
                })

            if not facture.qr_code_image.storage.exists(
                facture.qr_code_image.name
            ):
                raise ValidationError({
                    "qr_code_image": (
                        "Le fichier QR code est introuvable."
                    )
                })

            # =================================================
            # 9. PDF A5 DÉFINITIF
            # =================================================

            etape = "facture_pdf"

            # Le service vérifie également les PDF existants.
            # Il ne remplace jamais un document enregistré.

            generate_facture_pdf(facture)

            facture.refresh_from_db()

            if not facture.facture_pdf:
                raise ValidationError({
                    "facture_pdf": (
                        "Le PDF définitif "
                        "n'a pas été enregistré."
                    )
                })

            if not facture.facture_pdf.storage.exists(
                facture.facture_pdf.name
            ):
                raise ValidationError({
                    "facture_pdf": (
                        "Le fichier PDF est introuvable."
                    )
                })

            # =================================================
            # 10. CONTRÔLE FINAL
            # =================================================

            etape = "controle_final"

            if (
                facture.status != Facture.STAT_PAYE
                or not facture.est_reglee()
                or not facture.stock_consumed
                or not facture.integrity_hash
                or not facture.signed_at
                or not facture.qr_code_image
                or not facture.facture_pdf
                or not verify_facture_hash(facture)
            ):
                raise ValidationError({
                    "facture": (
                        "La finalisation documentaire "
                        "est incomplète."
                    )
                })


            
            # =================================================
            # 11. VERROUILLAGE DÉFINITIF
            # =================================================

            etape = "verrouillage_definitif"

            facture.is_locked = True
            facture.locked_at = timezone.now()

            facture.save(
                update_fields=[
                    "is_locked",
                    "locked_at",
                ]
            )
            
        # =====================================================
        # 12. JOURNALISATION APRÈS COMMIT DOCUMENTAIRE
        # =====================================================

        logger.info(
            "Facture %s finalisée et verrouillée.",
            facture_id,
        )

    except Exception:

        logger.exception(
            "Échec finalisation facture %s. Étape : %s",
            facture_id,
            etape,
        )
        

# ============================================================
# 9. IDEMPOTENCE
# ============================================================

def _normaliser_cle_idempotence(value):
    if value is None or not str(value).strip():
        raise ValidationError({
            "idempotency_key": (
                "Clé UUID obligatoire."
            )
        })

    try:
        return uuid.UUID(str(value))
    except (
        TypeError,
        ValueError,
        AttributeError,
    ) as exc:
        raise ValidationError({
            "idempotency_key": "UUID invalide."
        }) from exc


def _empreinte_paiement(
    *,
    vente,
    facture,
    prepared,
    client_data,
):
    lignes = sorted(
        (
            {
                "mode": item["mode"].code,
                "montant": str(item["montant"]),
                "reference": item["reference"],
                "provider_reference": (
                    item["provider_reference"]
                ),
                "numero_compte": item["numero_compte"],
            }
            for item in prepared
        ),
        key=lambda x: (
            x["mode"],
            x["numero_compte"],
            x["montant"],
            x["reference"],
            x["provider_reference"],
        ),
    )

    contenu = {
        "vente_id": vente.pk,
        "facture_id": (
            facture.pk if facture else None
        ),
        "lignes": lignes,
        "client_data": client_data,
    }

    payload = json.dumps(
        contenu,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        cls=DjangoJSONEncoder,
    )

    return hashlib.sha256(
        payload.encode("utf-8")
    ).hexdigest()


# ============================================================
# 10. SERVICE PRINCIPAL
# ============================================================

@transaction.atomic
def effectuer_paiement_vente(
    *,
    user,
    lignes_data,
    numero_facture=None,
    numero_vente=None,
    client_data=None,
    idempotency_key=None,
):
    """
    Encaisse une vente Rio-Gold.

    BIJOUX / MIXTE EN MAGASIN :
        - Facture obligatoire.
        - Paiement intégral obligatoire.
        - Paiement multimode autorisé.
        - Aucun nouvel acompte.
        - Aucun nouveau paiement partiel.
        - Aucune réservation de bijoux.

    PRESTATIONS UNIQUEMENT :
        - Paiement direct.
        - Exactement un mode par opération.
        - Aucune facture créée.
        - Paiement partiel conservé.

    STOCK VENDEUR :
        - Aucune consommation à la création de vente.
        - Consommation après paiement intégral.
        - Création obligatoire des mouvements SALE_OUT.
        - Protection contre la double consommation.

    IDEMPOTENCE :
        - Une clé unique par opération.
        - Une même demande ne produit qu'un paiement.
        - Compatible avec MySQL.

    TRANSACTION :
        - Paiement.
        - Retrait du compte dépôt.
        - Consommation du stock.
        - Mouvements SALE_OUT.
        - Finalisation de la facture.

    Toutes les opérations en base sont atomiques.
    """

    # ========================================================
    # 1. CLÉ D'IDEMPOTENCE
    # ========================================================

    cle = _normaliser_cle_idempotence(
        idempotency_key
    )

    # ========================================================
    # 2. VENTE / FACTURE
    # ========================================================

    # Le service verrouille d'abord la vente,
    # puis la facture.

    vente, facture = _resolve_sale(
        numero_facture=numero_facture,
        numero_vente=numero_vente,
    )

    # Identifier le circuit de vente.

    vente_bijoux_vendeur = (
        facture is not None
        and vente.source_vente == Vente.SOURCE_MAGASIN
    )

    # ========================================================
    # 3. PERMISSIONS
    # ========================================================

    cashier = _validate_user_and_cashier(
        user,
        vente.bijouterie,
    )

    # ========================================================
    # 4. VALIDATION DES LIGNES DE PAIEMENT
    # ========================================================

    prepared, total_paiement = _prepare_lines(
        lignes_data,
        prestation_uniquement=(facture is None),
    )

    # ========================================================
    # 5. EMPREINTE ET REJEU IDEMPOTENT
    # ========================================================

    empreinte = _empreinte_paiement(
        vente=vente,
        facture=facture,
        prepared=prepared,
        client_data=client_data,
    )

    existant = (
        Paiement.objects
        .filter(
            idempotency_key=cle,
        )
        .first()
    )

    if existant is not None:

        # Vérifier que la clé correspond exactement
        # à la même opération.

        if (
            existant.created_by_id != user.pk
            or existant.vente_id != vente.pk
            or existant.facture_id != (
                facture.pk if facture else None
            )
            or existant.request_fingerprint != empreinte
        ):
            raise ValidationError({
                "idempotency_key": (
                    "Clé déjà utilisée pour "
                    "une autre demande."
                )
            })

        # Vérifier que le résultat a été enregistré.

        if existant.response_snapshot is None:

            raise ValidationError({
                "idempotency_key": (
                    "Paiement existant sans "
                    "résultat enregistré."
                )
            })

        # Retourner le résultat précédent sans
        # nouveau paiement ni consommation du stock.

        return dict(
            existant.response_snapshot
        )

    # ========================================================
    # 6. VALIDATION DE LA VENTE ET DE LA FACTURE
    # ========================================================

    # --------------------------------------------------------
    # 6.1. VENTE ANNULÉE
    # --------------------------------------------------------

    if vente.is_cancelled:

        raise ValidationError({
            "vente": (
                "Vente annulée : "
                "encaissement interdit."
            )
        })

    # --------------------------------------------------------
    # 6.2. VALIDATION DE LA FACTURE
    # --------------------------------------------------------

    if facture is not None:

        validate_facture_payable(
            facture
        )

        # Pour les ventes de bijoux en magasin,
        # le stock ne doit plus obligatoirement
        # être consommé avant le paiement.

        # Préserver provisoirement les autres
        # circuits de vente.

        if (
            not vente_bijoux_vendeur
            and not facture.stock_consumed
        ):

            raise ValidationError({
                "stock": (
                    "La consommation du stock "
                    "de cette vente n'est pas confirmée."
                )
            })

    # ========================================================
    # 7. SOLDE AVANT PAIEMENT
    # ========================================================

    reste_avant = _reste_a_payer(
        vente,
        facture,
    )

    # --------------------------------------------------------
    # 7.1. VENTE DÉJÀ PAYÉE
    # --------------------------------------------------------

    if reste_avant <= ZERO:

        raise ValidationError({
            "paiement": (
                "Cette vente est déjà "
                "entièrement payée."
            )
        })

    # --------------------------------------------------------
    # 7.2. INTERDICTION DU SURPAIEMENT
    # --------------------------------------------------------

    if total_paiement > reste_avant:

        raise ValidationError({
            "paiement": (
                "Le montant demandé dépasse "
                "le reste à payer."
            ),
            "reste_a_payer": str(
                reste_avant
            ),
            "montant_demande": str(
                total_paiement
            ),
            "depassement": str(
                total_paiement - reste_avant
            ),
        })

    # --------------------------------------------------------
    # 7.3. PAIEMENT INTÉGRAL OBLIGATOIRE
    # --------------------------------------------------------

    if (
        vente_bijoux_vendeur
        and total_paiement < reste_avant
    ):

        raise ValidationError({
            "paiement": (
                "Le paiement partiel des factures "
                "de bijoux n'est pas autorisé. "
                "Le règlement intégral est obligatoire."
            ),
            "reste_a_payer": str(
                reste_avant
            ),
            "montant_demande": str(
                total_paiement
            ),
            "montant_manquant": str(
                reste_avant - total_paiement
            ),
        })

    # --------------------------------------------------------
    # 7.4. CALCUL DU NOUVEAU SOLDE
    # --------------------------------------------------------

    solde = _calculer_solde(
        montant_total=reste_avant,
        nouveau_paiement=total_paiement,
    )

    reste_apres = solde[
        "reste_a_payer"
    ]

    # ========================================================
    # 8. IDENTIFICATION DU CLIENT
    # ========================================================

    paiement_avec_depot = any(
        item["mode"].est_mode_depot
        for item in prepared
    )

    if facture is None or not paiement_avec_depot:

        if client_data is not None:

            upsert_client_for_payment(
                vente=vente,
                facture=facture,
                client_data=client_data,
            )

            vente.refresh_from_db()

        if facture is not None and not vente.client_id:

            raise ValidationError({
                "client": (
                    "Le client est obligatoire "
                    "pour payer cette facture."
                )
            })

    # ========================================================
    # 9. PRÉPARATION DES COMPTES DÉPÔTS
    # ========================================================

    comptes = _prepare_deposit_accounts(
        prepared=prepared,
        vente=vente,
        facture=facture,
        client_data=client_data,
    )

    # ========================================================
    # 10. CRÉATION DU PAIEMENT
    # ========================================================

    try:

        # Savepoint interne pour gérer les conflits
        # sur la clé unique d'idempotence.

        with transaction.atomic():

            paiement = Paiement.objects.create(
                vente=vente,
                facture=facture,
                created_by=user,
                cashier=cashier,
                idempotency_key=cle,
                request_fingerprint=empreinte,
            )

    except (IntegrityError, ValidationError) as exc:

        # Vérifier si une autre transaction
        # a utilisé la même clé entre-temps.

        existant = (
            Paiement.objects
            .filter(
                idempotency_key=cle,
            )
            .first()
        )

        if existant is None:

            # L'erreur ne concerne pas nécessairement
            # la clé d'idempotence.

            raise

        # Refuser une clé appartenant à une
        # autre opération.

        if (
            existant.created_by_id != user.pk
            or existant.vente_id != vente.pk
            or existant.facture_id != (
                facture.pk if facture else None
            )
            or existant.request_fingerprint != empreinte
        ):

            raise ValidationError({
                "idempotency_key": (
                    "Clé déjà utilisée pour "
                    "une autre demande."
                )
            }) from exc

        # Ne pas retourner directement le résultat :
        # des modifications du client ont pu être
        # effectuées dans cette transaction.
        #
        # L'exception garantit leur annulation.

        raise ValidationError({
            "idempotency_key": (
                "Cette opération a déjà été enregistrée. "
                "Veuillez renouveler la même demande "
                "avec la même clé d'idempotence."
            )
        }) from exc

    # ========================================================
    # 11. LIGNES DE PAIEMENT ET DÉBITS
    # ========================================================

    lignes, depot_transactions = (
        _create_payment_lines(
            paiement=paiement,
            prepared=prepared,
            comptes=comptes,
            vente=vente,
            facture=facture,
            user=user,
        )
    )

    # ========================================================
    # 12. RECONTRÔLE DU SOLDE
    # ========================================================

    facture_payee = False

    stock_result = None

    # --------------------------------------------------------
    # 12.1. PRESTATIONS UNIQUEMENT
    # --------------------------------------------------------

    if facture is None:

        reste_recalcule = _reste_a_payer(
            vente,
            None,
        )

        if reste_recalcule != reste_apres:

            raise ValidationError({
                "paiement": (
                    "Incohérence du solde "
                    "après encaissement."
                )
            })

    # --------------------------------------------------------
    # 12.2. FACTURE DE BIJOUX OU MIXTE
    # --------------------------------------------------------

    else:

        # Recalculer le statut à partir des
        # paiements réellement enregistrés.

        Facture.recompute_facture_status(
            facture
        )

        facture.refresh_from_db()

        reste_recalcule = _reste_a_payer(
            vente,
            facture,
        )

        if reste_recalcule != reste_apres:

            raise ValidationError({
                "paiement": (
                    "Incohérence du solde "
                    "de facture."
                )
            })

        # ====================================================
        # 12.3. FACTURE INTÉGRALEMENT PAYÉE
        # ====================================================

        if facture.status == Facture.STAT_PAYE:

            # Vérification du solde.

            if reste_apres != ZERO:

                raise ValidationError({
                    "facture": (
                        "Facture marquée payée "
                        "avec un solde non nul."
                    )
                })

            # Vérification des paiements réels.

            if not facture.est_reglee():

                raise ValidationError({
                    "facture": (
                        "Le paiement intégral de la "
                        "facture n'est pas confirmé."
                    )
                })

            # ================================================
            # 12.4. CONSOMMATION DU STOCK VENDEUR
            # ================================================

            if vente_bijoux_vendeur:

                # Le service de confirmation :
                #
                # - verrouille la vente et la facture ;
                # - vérifie le paiement intégral ;
                # - vérifie la disponibilité du stock ;
                # - consomme les ProduitLine exactes ;
                # - crée les mouvements SALE_OUT ;
                # - protège contre la double consommation ;
                # - positionne stock_consumed=True.

                stock_result = (
                    confirm_sale_out_from_vendor(
                        facture=facture,
                        by_user=user,
                    )
                )

                facture.refresh_from_db()

                # Contrôle final obligatoire.

                if not facture.stock_consumed:

                    raise ValidationError({
                        "stock": (
                            "La consommation du stock "
                            "n'a pas été confirmée."
                        )
                    })

            # ================================================
            # 12.5. CONVERSION DE LA PROFORMA
            # ================================================

            facture = _attribuer_numero_facture_definitive(
                facture
            )

            facture_payee = True

            # ================================================
            # 12.6. GÉNÉRATION DE LA FACTURE APRÈS COMMIT
            # ================================================

            facture_pk = facture.pk

            transaction.on_commit(
                lambda pk=facture_pk: (
                    _generate_final_invoice(pk)
                ),
                robust=True,
            )

        # ====================================================
        # 12.7. SOLDE NUL MAIS FACTURE NON PAYÉE
        # ====================================================

        elif reste_apres == ZERO:

            raise ValidationError({
                "facture": (
                    "Solde nul mais facture "
                    "non marquée payée."
                )
            })

        # ====================================================
        # 12.8. PROTECTION SUPPLÉMENTAIRE
        # ====================================================

        elif vente_bijoux_vendeur:

            raise ValidationError({
                "facture": (
                    "Une facture de bijoux en magasin "
                    "doit être intégralement réglée."
                )
            })

    # ========================================================
    # 13. TYPE DE VENTE
    # ========================================================

    if facture is None:

        type_vente = "prestation"

    elif VenteAutre.objects.filter(
        vente_id=vente.pk
    ).exists():

        type_vente = "mixte"

    else:

        type_vente = "bijoux"

    # ========================================================
    # 14. RÉSULTAT
    # ========================================================

    resultat = {

        "success": True,

        "paiement_id": paiement.pk,

        "numero_vente": (
            vente.numero_vente
        ),

        "type_vente": type_vente,

        "montant_paiement": str(
            total_paiement
        ),

        "reste_avant": str(
            reste_avant
        ),

        "reste_apres": str(
            reste_apres
        ),

        "paiement_complet": (
            reste_apres == ZERO
        ),

        "facture_payee": (
            facture_payee
        ),

        "stock_result": (
            stock_result
        ),

        "depot_transaction_ids": (
            depot_transactions
        ),

        "lignes": [

            {
                "id": ligne.pk,

                "mode": (
                    ligne.mode_paiement.code
                ),

                "montant": str(
                    ligne.montant_paye
                ),
            }

            for ligne in lignes
        ],

        "recu_paiement_id": None,

        "facture_pdf_url": None,
        
        "numero_proforma": (
            facture.numero_proforma
            if facture is not None
            else None
        ),

        "numero_facture": (
            facture.numero_facture
            if facture is not None
            else None
        ),

        "numero_document": (
            facture.numero_document
            if facture is not None
            else None
        ),

        "date_emission": (
            facture.date_emission.isoformat()
            if facture is not None
            and facture.date_emission
            else None
        ),
    }

    # ========================================================
    # 15. SNAPSHOT IDEMPOTENT
    # ========================================================

    # Enregistrer le résultat de l'opération
    # dans la même transaction.

    paiement.response_snapshot = json.loads(
        json.dumps(
            resultat,
            cls=DjangoJSONEncoder,
            ensure_ascii=False,
        )
    )

    paiement.save(
        update_fields=[
            "response_snapshot",
        ]
    )

    # ========================================================
    # 16. RETOUR DU RÉSULTAT
    # ========================================================

    return paiement.response_snapshot


