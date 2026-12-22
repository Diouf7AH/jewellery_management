# sale/services/sale_service.py

"""
Services de création des ventes Rio-Gold.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Dict

from django.core.exceptions import ValidationError
from django.db import transaction

from purchase.models import ProduitLine
from purchase.services.qr_code_service import (decode_qr_content,
                                               validate_produit_line_id)
from sale.models import Client, Facture, Vente, VenteAutre, VenteProduit
from sale.services.client_bijouterie_service import verifier_client_associe
from sale.services.client_service import recuperer_ou_creer_client
from sale.services.sale_context_service import \
    resolve_vendor_and_bijouterie_for_sale
from sale.services.vendor_stock_service import ensure_vendor_stock_available
from store.models import MarquePurete

ZERO = Decimal("0.00")
TWOPLACES = Decimal("0.01")

POURCENTAGES_OCCASION = {
    Decimal(str(x))
    for x in (5, 10, 15, 20, 25, 30)
}


# ============================================================
# 1. CONVERSION DÉCIMALE
# ============================================================

def sale_decimal(
    value,
    *,
    field="montant",
    default=ZERO,
) -> Decimal:

    if value is None:
        return default

    if isinstance(value, str) and not value.strip():
        return default

    if isinstance(value, bool):
        raise ValidationError({
            field: "Valeur décimale invalide."
        })

    try:
        result = Decimal(str(value))

    except (
        InvalidOperation,
        TypeError,
        ValueError,
    ) as exc:
        raise ValidationError({
            field: "Valeur décimale invalide."
        }) from exc

    if not result.is_finite():
        raise ValidationError({
            field: "La valeur doit être un nombre fini."
        })

    return result


# ============================================================
# 2. ENTIER STRICTEMENT POSITIF
# ============================================================

def sale_positive_int(
    value,
    *,
    field="quantite",
) -> int:

    if isinstance(value, bool):
        raise ValidationError({
            field: "Un entier positif est attendu."
        })

    if isinstance(value, int):
        result = value

    elif (
        isinstance(value, str)
        and value.strip().isascii()
        and value.strip().isdecimal()
    ):
        result = int(value.strip())

    else:
        raise ValidationError({
            field: "Un entier positif est attendu."
        })

    if result <= 0:
        raise ValidationError({
            field: "La quantité doit être supérieure à zéro."
        })

    return result


# ============================================================
# 3. COMPATIBILITÉ DES IMPORTS EXISTANTS
# ============================================================

def dec(
    value,
    *,
    field="montant",
):
    return sale_decimal(
        value,
        field=field,
    )


def positive_int(
    value,
    *,
    field="quantite",
):
    return sale_positive_int(
        value,
        field=field,
    )


def money(value) -> Decimal:

    result = sale_decimal(value)

    try:
        return result.quantize(
            TWOPLACES,
            rounding=ROUND_HALF_UP,
        )

    except InvalidOperation as exc:
        raise ValidationError({
            "montant": "Montant hors limites."
        }) from exc


# ============================================================
# 4. CALCUL DES MONTANTS
# ============================================================

def calculer_montants(
    *,
    montant_brut_ht,
    montant_reduction=ZERO,
    taux_tva=ZERO,
):

    brut = money(montant_brut_ht)
    reduction = money(montant_reduction)

    taux = sale_decimal(
        taux_tva,
        field="taux_tva",
    )

    if brut < ZERO:
        raise ValidationError({
            "montant_brut_ht": "Montant brut négatif."
        })

    if reduction < ZERO or reduction > brut:
        raise ValidationError({
            "montant_reduction": "Réduction invalide."
        })

    if not ZERO <= taux <= Decimal("100.00"):
        raise ValidationError({
            "taux_tva": "Taux TVA invalide."
        })

    montant_ht = money(brut - reduction)

    montant_tva = money(
        montant_ht * taux / Decimal("100")
    )

    return {
        "montant_brut_ht": brut,
        "montant_reduction": reduction,
        "montant_ht": montant_ht,
        "montant_tva": montant_tva,
        "montant_total": money(
            montant_ht + montant_tva
        ),
    }


# ============================================================
# 5. CLIENT AU MOMENT DU PAIEMENT
# ============================================================

@transaction.atomic
def upsert_client_for_payment(
    *,
    client_data: dict,
    facture=None,
    vente=None,
):
    """
    Récupère ou crée le client au moment du paiement
    d'une facture ou d'une prestation ordinaire.

    La gestion commune des clients est déléguée
    à client_service.py.

    Règles :
        - Téléphone facultatif.
        - Aucun doublon volontaire.
        - Aucune modification automatique de l'identité.
        - Aucun remplacement du client déjà associé.
        - Vérification de l'association client/bijouterie.
        - Verrouillage de la vente.
        - Transaction atomique.
    """

    # ========================================================
    # 1. RÉSOUDRE LA VENTE DEPUIS LA FACTURE
    # ========================================================

    if facture is not None:

        if (
            vente is not None
            and facture.vente_id != vente.pk
        ):
            raise ValidationError({
                "vente": (
                    "La vente ne correspond pas "
                    "à la facture."
                )
            })

        vente = facture.vente

    # ========================================================
    # 2. VÉRIFIER LA VENTE
    # ========================================================

    if vente is None or not vente.pk:

        raise ValidationError({
            "vente": (
                "Une vente ou une facture "
                "est obligatoire."
            )
        })

    # ========================================================
    # 3. VÉRIFIER LES DONNÉES CLIENT
    # ========================================================

    if not isinstance(client_data, dict):

        raise ValidationError({
            "client": "Un objet JSON est attendu."
        })

    # ========================================================
    # 4. VERROUILLER LA VENTE
    # ========================================================

    try:

        vente = (
            Vente.objects
            .select_for_update()
            .get(pk=vente.pk)
        )

    except Vente.DoesNotExist as exc:

        raise ValidationError({
            "vente": "Vente introuvable."
        }) from exc

    bijouterie = vente.bijouterie

    # ========================================================
    # 5. CLIENT DÉJÀ ASSOCIÉ À LA VENTE
    # ========================================================

    if vente.client_id is not None:

        client_id = client_data.get("id")

        if client_id not in (None, ""):

            client_id = sale_positive_int(
                client_id,
                field="client.id",
            )

            if client_id != vente.client_id:

                raise ValidationError({
                    "client": (
                        "La vente est déjà associée "
                        "à un autre client."
                    )
                })

        # Imposer le client déjà associé à la vente.

        donnees_client = {
            **client_data,
            "id": vente.client_id,
        }

        client, _ = recuperer_ou_creer_client(
            client_data=donnees_client,
            bijouterie=bijouterie,
            telephone_obligatoire=False,
        )

        return client

    # ========================================================
    # 6. RÉCUPÉRER OU CRÉER LE CLIENT
    # ========================================================

    client, _ = recuperer_ou_creer_client(
        client_data=client_data,
        bijouterie=bijouterie,
        telephone_obligatoire=False,
    )

    # ========================================================
    # 7. ASSOCIER LE CLIENT À LA VENTE
    # ========================================================

    vente.client = client

    vente.full_clean()

    vente.save(
        update_fields=["client"]
    )

    # ========================================================
    # 8. RETOURNER LE CLIENT
    # ========================================================

    return client

# ============================================================
# 6. RECHERCHE PRODUITLINE PAR ID OU QR
# ============================================================

def resolve_produit_line_for_sale(
    item,
    *,
    index,
):
    """
    Résout une ProduitLine pour la création d'une vente.

    Deux modes d'identification sont autorisés :

    1. Recherche manuelle :
        produit_line_id = 1254

    2. Recherche automatique par QR Code :
        qr = PL:1254

    Un seul mode d'identification doit être fourni.

    Les deux modes utilisent l'identifiant entier
    de ProduitLine.

    L'UUID reste conservé dans la base de données.

    Ce service :
        - Ne réserve aucun stock.
        - Ne consomme aucun stock.
        - Ne crée aucun mouvement d'inventaire.
        - Ne modifie aucune quantité.

    Les permissions, la bijouterie et la disponibilité
    du stock vendeur sont vérifiées dans
    create_sale_one_vendor().
    """

    # ========================================================
    # 6.1. VALIDATION DE L'OBJET
    # ========================================================

    if not isinstance(item, dict):

        raise ValidationError({
            f"produits[{index}]": (
                "Un objet JSON est attendu."
            )
        })

    # ========================================================
    # 6.2. RÉCUPÉRATION DES IDENTIFIANTS
    # ========================================================

    line_id = item.get("produit_line_id")

    qr = item.get("qr")

    has_id = line_id not in (None, "")

    has_qr = qr not in (None, "")

    # ========================================================
    # 6.3. UN SEUL MODE D'IDENTIFICATION
    # ========================================================

    if has_id == has_qr:

        raise ValidationError({
            f"produits[{index}]": (
                "Fournissez exactement "
                "produit_line_id ou qr."
            )
        })

    # ========================================================
    # 6.4. RECHERCHE MANUELLE PAR IDENTIFIANT
    # ========================================================

    if has_id:

        produit_line_id = sale_positive_int(
            line_id,
            field=(
                f"produits[{index}].produit_line_id"
            ),
        )

        try:

            produit_line_id = validate_produit_line_id(
                produit_line_id
            )

        except ValueError as exc:

            raise ValidationError({
                f"produits[{index}].produit_line_id": (
                    str(exc)
                )
            }) from exc

    # ========================================================
    # 6.5. RECHERCHE AUTOMATIQUE PAR QR CODE
    # ========================================================

    else:

        try:

            # Exemple :
            # PL:1254 -> 1254

            produit_line_id = decode_qr_content(
                qr
            )

        except ValueError as exc:

            raise ValidationError({
                f"produits[{index}].qr": (
                    str(exc)
                )
            }) from exc

    # ========================================================
    # 6.6. RECHERCHE UNIQUE DE PRODUITLINE
    # ========================================================

    ligne = (
        ProduitLine.objects
        .filter(
            pk=produit_line_id
        )
        .first()
    )

    # ========================================================
    # 6.7. VÉRIFICATION DE L'EXISTENCE
    # ========================================================

    if ligne is None:

        raise ValidationError({
            f"produits[{index}]": (
                "Ligne de produit introuvable."
            )
        })

    # ========================================================
    # 6.8. RETOUR DE LA PRODUITLINE
    # ========================================================

    return ligne

# ============================================================
# 7. CRÉATION D'UNE VENTE
# ============================================================

@transaction.atomic
def create_sale_one_vendor(
    *,
    user,
    role: str,
    payload: Dict,
) -> tuple[Vente, Facture | None, int]:
    """
    Crée une vente RIO-GOLD pour un seul vendeur.

    TYPES DE VENTES AUTORISÉS
    -------------------------

    1. Bijoux uniquement :
        Vente + VenteProduit + Facture proforma.

    2. Prestations uniquement :
        Vente + VenteAutre.
        Aucune facture.
        Reçu après paiement.

    VENTES MIXTES
    -------------

    La création de nouvelles ventes mixtes
    (bijoux + prestations) est interdite.

    Les anciennes ventes mixtes restent conservées
    dans la base de données.

    IDENTIFICATION DES BIJOUX
    -------------------------

    - Recherche manuelle : produit_line_id.
    - Recherche automatique : qr = PL:<id ProduitLine>.

    RÈGLES DE STOCK
    ---------------

    - Vérification de la disponibilité.
    - Aucune réservation.
    - Aucune consommation à la création.
    - Aucun mouvement SALE_OUT à la création.
    - Consommation uniquement après paiement intégral.

    RETOUR
    ------

    (vente, facture_ou_none, 0)
    """

    # ========================================================
    # 1. VALIDATION DU PAYLOAD
    # ========================================================

    if not isinstance(payload, dict):
        raise ValidationError({
            "payload": "Un objet JSON est attendu."
        })

    produits_in = payload.get("produits") or []
    autres_in = payload.get("autres") or []
    client_in = payload.get("client") or {}

    if not isinstance(produits_in, list):
        raise ValidationError({
            "produits": "Une liste est attendue."
        })

    if not isinstance(autres_in, list):
        raise ValidationError({
            "autres": "Une liste est attendue."
        })

    if not isinstance(client_in, dict):
        raise ValidationError({
            "client": "Un objet JSON est attendu."
        })

    # --------------------------------------------------------
    # INTERDICTION DES VENTES VIDES
    # --------------------------------------------------------

    if not produits_in and not autres_in:
        raise ValidationError({
            "vente": (
                "Au moins un bijou ou une prestation "
                "est obligatoire."
            )
        })

    # --------------------------------------------------------
    # INTERDICTION DES NOUVELLES VENTES MIXTES
    # --------------------------------------------------------

    if produits_in and autres_in:
        raise ValidationError({
            "vente": (
                "Les ventes mixtes ne sont plus autorisées. "
                "Veuillez créer une vente de bijoux et "
                "une vente de prestations séparément."
            )
        })

    # ========================================================
    # 2. VENDEUR ET BIJOUTERIE
    # ========================================================

    vendor, bijouterie = (
        resolve_vendor_and_bijouterie_for_sale(
            role=role,
            user=user,
            vendor_email=payload.get(
                "vendor_email"
            ),
        )
    )

    if (
        vendor is None
        or bijouterie is None
        or not vendor.verifie
    ):
        raise ValidationError({
            "vendor": (
                "Vendeur ou bijouterie introuvable "
                "ou désactivé."
            )
        })

    if vendor.bijouterie_id != bijouterie.pk:
        raise ValidationError({
            "bijouterie": (
                "Le vendeur appartient "
                "à une autre bijouterie."
            )
        })

    # ========================================================
    # 3. REGROUPEMENT DES BIJOUX
    # ========================================================

    grouped = {}

    for index, item in enumerate(produits_in):

        # Identification par :
        # - produit_line_id
        # - QR Code PL:<id ProduitLine>

        produit_line = resolve_produit_line_for_sale(
            item,
            index=index,
        )

        line_id = produit_line.pk

        quantite = sale_positive_int(
            item.get("quantite", 1),
            field=f"produits[{index}].quantite",
        )

        prix_vente = sale_decimal(
            item.get("prix_vente_grammes"),
            field=(
                f"produits[{index}]."
                "prix_vente_grammes"
            ),
        )

        remise = sale_decimal(
            item.get("remise"),
            field=f"produits[{index}].remise",
        )

        if prix_vente < ZERO or remise < ZERO:
            raise ValidationError({
                f"produits[{index}]": (
                    "Le prix et la remise "
                    "ne peuvent pas être négatifs."
                )
            })

        # ----------------------------------------------------
        # REGROUPEMENT PAR PRODUITLINE
        # ----------------------------------------------------

        if line_id in grouped:

            previous = grouped[line_id]

            if (
                previous["prix_vente_grammes"]
                != prix_vente
                or previous["remise"] != remise
            ):
                raise ValidationError({
                    "produits": (
                        f"ProduitLine {line_id} "
                        "avec prix ou remises différents."
                    )
                })

            previous["quantite"] += quantite

        else:

            grouped[line_id] = {
                "quantite": quantite,
                "prix_vente_grammes": prix_vente,
                "remise": remise,
            }

    # ========================================================
    # 4. CHARGEMENT DES PRODUITLINE
    # ========================================================

    line_ids = list(grouped)

    produit_lines = {
        ligne.pk: ligne
        for ligne in (
            ProduitLine.objects
            .select_related(
                "produit",
                "produit__marque",
                "produit__purete",
                "lot",
                "lot__achat",
            )
            .filter(pk__in=line_ids)
        )
    }

    if len(produit_lines) != len(line_ids):
        raise ValidationError({
            "produits": (
                "Certaines lignes d'achat "
                "sont introuvables."
            )
        })

    # ========================================================
    # 5. TARIFS MARQUE / PURETÉ
    # ========================================================

    pairs = {
        (
            ligne.produit.marque_id,
            ligne.produit.purete_id,
        )
        for ligne in produit_lines.values()
        if (
            ligne.produit.marque_id
            and ligne.produit.purete_id
        )
    }

    tarifs = {}

    if pairs:

        for tarif in MarquePurete.objects.filter(
            marque_id__in={
                p[0] for p in pairs
            },
            purete_id__in={
                p[1] for p in pairs
            },
        ):

            key = (
                tarif.marque_id,
                tarif.purete_id,
            )

            if key in pairs:
                tarifs[key] = sale_decimal(
                    tarif.prix,
                    field="tarif",
                )

    # ========================================================
    # 6. PRÉPARATION DES BIJOUX
    # ========================================================

    lignes_preparees = []

    for line_id, data in grouped.items():

        produit_line = produit_lines[line_id]
        produit = produit_line.produit

        # ----------------------------------------------------
        # VÉRIFICATION DU LOT
        # ----------------------------------------------------

        if not produit_line.lot_id:
            raise ValidationError({
                f"produit_line_{line_id}": (
                    "Lot manquant."
                )
            })

        # ----------------------------------------------------
        # VÉRIFICATION DE LA BIJOUTERIE
        # ----------------------------------------------------

        if (
            produit_line.lot.achat.bijouterie_id
            != bijouterie.pk
        ):
            raise ValidationError({
                f"produit_line_{line_id}": (
                    "Ce bijou appartient "
                    "à une autre bijouterie."
                )
            })

        quantite = data["quantite"]
        prix_vente = data["prix_vente_grammes"]
        remise = data["remise"]

        # ----------------------------------------------------
        # PRIX DE VENTE AU GRAMME
        # ----------------------------------------------------

        if prix_vente <= ZERO:

            prix_vente = tarifs.get(
                (
                    produit.marque_id,
                    produit.purete_id,
                ),
                ZERO,
            )

        if prix_vente <= ZERO:
            raise ValidationError({
                f"produit_line_{line_id}": (
                    "Prix de vente au gramme invalide."
                )
            })

        # ----------------------------------------------------
        # POIDS DU BIJOU
        # ----------------------------------------------------

        poids = sale_decimal(
            produit_line.poids_unitaire_achat,
            field=(
                f"produit_line_{line_id}."
                "poids_unitaire_achat"
            ),
        )

        if poids <= ZERO:
            raise ValidationError({
                f"produit_line_{line_id}": (
                    "Le poids doit être "
                    "supérieur à zéro."
                )
            })

        # ----------------------------------------------------
        # POURCENTAGE OCCASION
        # ----------------------------------------------------

        pourcentage = sale_decimal(
            produit_line.pourcentage_occasion,
            field=(
                f"produit_line_{line_id}."
                "pourcentage_occasion"
            ),
        )

        # ----------------------------------------------------
        # BIJOU D'OCCASION
        # ----------------------------------------------------

        if produit_line.etat == "O":

            if (
                pourcentage
                not in POURCENTAGES_OCCASION
            ):
                raise ValidationError({
                    f"produit_line_{line_id}": (
                        "Pourcentage occasion invalide : "
                        "5, 10, 15, 20, 25 ou 30 %."
                    )
                })

            if remise != ZERO:
                raise ValidationError({
                    f"produit_line_{line_id}": (
                        "Remise fixe interdite "
                        "pour un bijou d'occasion."
                    )
                })

            remise = ZERO

        # ----------------------------------------------------
        # BIJOU NEUF
        # ----------------------------------------------------

        elif produit_line.etat == "N":

            if pourcentage != ZERO:
                raise ValidationError({
                    f"produit_line_{line_id}": (
                        "Un bijou neuf doit avoir "
                        "0 % d'occasion."
                    )
                })

        else:
            raise ValidationError({
                f"produit_line_{line_id}": (
                    "État du bijou invalide."
                )
            })

        # ----------------------------------------------------
        # CONTRÔLE DE LA REMISE
        # ----------------------------------------------------

        montant_brut = money(
            prix_vente * poids * quantite
        )

        if remise > montant_brut:
            raise ValidationError({
                f"produit_line_{line_id}": (
                    "La remise dépasse "
                    "le montant brut."
                )
            })

        # ----------------------------------------------------
        # AJOUT DU BIJOU PRÉPARÉ
        # ----------------------------------------------------

        lignes_preparees.append({
            "produit_line": produit_line,
            "quantite": quantite,
            "prix_vente_grammes": prix_vente,
            "remise": remise,
        })

    # ========================================================
    # 7. PRÉPARATION DES PRESTATIONS
    # ========================================================

    # Cette section est utilisée uniquement lorsque
    # la vente ne contient aucun bijou.

    types_autorises = {
        choice[0]
        for choice in VenteAutre.TYPE_CHOICES
    }

    prestations_preparees = []

    for index, item in enumerate(autres_in):

        if not isinstance(item, dict):
            raise ValidationError({
                f"autres[{index}]": (
                    "Un objet JSON est attendu."
                )
            })

        # ----------------------------------------------------
        # TYPE DE PRESTATION
        # ----------------------------------------------------

        type_autre = item.get("type_autre")

        if type_autre not in types_autorises:
            raise ValidationError({
                f"autres[{index}].type_autre": (
                    "Type de prestation invalide."
                )
            })

        # ----------------------------------------------------
        # QUANTITÉ
        # ----------------------------------------------------

        quantite = sale_positive_int(
            item.get("quantite", 1),
            field=f"autres[{index}].quantite",
        )

        # ----------------------------------------------------
        # PRIX UNITAIRE
        # ----------------------------------------------------

        prix_unitaire = sale_decimal(
            item.get("prix_unitaire"),
            field=f"autres[{index}].prix_unitaire",
        )

        if prix_unitaire < ZERO:
            raise ValidationError({
                f"autres[{index}].prix_unitaire": (
                    "Le prix ne peut pas être négatif."
                )
            })

        # ----------------------------------------------------
        # AJOUT DE LA PRESTATION PRÉPARÉE
        # ----------------------------------------------------

        prestations_preparees.append({
            "type_autre": type_autre,
            "quantite": quantite,
            "prix_unitaire": prix_unitaire,
        })

    # ========================================================
    # 8. VÉRIFICATION DU STOCK VENDEUR
    # ========================================================

    # Vérification préalable uniquement.
    #
    # Aucune réservation.
    # Aucune modification de VendorStock.
    # Aucune consommation du stock.
    #
    # Le stock sera vérifié à nouveau sous verrou
    # au moment du paiement intégral.

    for data in sorted(
        lignes_preparees,
        key=lambda x: x["produit_line"].pk,
    ):

        ensure_vendor_stock_available(
            vendor=vendor,
            bijouterie=bijouterie,
            produit_line=data["produit_line"],
            quantite=data["quantite"],
        )

    # ========================================================
    # 9. VÉRIFICATION DU CLIENT
    # ========================================================

    client = None

    client_id = client_in.get("id")

    if client_id not in (None, ""):

        client_id = sale_positive_int(
            client_id,
            field="client.id",
        )

        client = (
            Client.objects
            .filter(pk=client_id)
            .first()
        )

        if client is None:
            raise ValidationError({
                "client": "Client introuvable."
            })

        verifier_client_associe(
            client=client,
            bijouterie=bijouterie,
        )

    # --------------------------------------------------------
    # CLIENT DES PRESTATIONS
    # --------------------------------------------------------

    # Les prestations seules ne demandent pas
    # les informations du client à la création.
    #
    # Elles seront demandées au paiement.

    if not lignes_preparees and client is not None:
        raise ValidationError({
            "client": (
                "Pour une vente contenant uniquement "
                "des prestations, le client est "
                "identifié au moment du paiement."
            )
        })

    # ========================================================
    # 10. CRÉATION DE LA VENTE
    # ========================================================

    vente = Vente(
        client=client,
        created_by=user,
        bijouterie=bijouterie,
        vendor=vendor,
    )

    vente.full_clean()

    vente.save(
        prefixe_operation=(
            "VENTE"
            if lignes_preparees
            else "PREST"
        )
    )

    # ========================================================
    # 11. CRÉATION DES BIJOUX SANS CONSOMMATION DU STOCK
    # ========================================================

    for data in sorted(
        lignes_preparees,
        key=lambda x: x["produit_line"].pk,
    ):

        produit_line = data["produit_line"]
        quantite = data["quantite"]

        VenteProduit.objects.create(
            vente=vente,
            produit_line=produit_line,
            vendor=vendor,
            quantite=quantite,
            prix_vente_grammes=(
                data["prix_vente_grammes"]
            ),
            remise=data["remise"],
        )

        # IMPORTANT :
        #
        # Aucun appel à consume_vendor_stock().
        #
        # Aucun mouvement SALE_OUT.
        #
        # Aucun changement de quantite_vendue.
        #
        # Aucun changement de ProduitLine.quantite.
        #
        # Le stock reste disponible jusqu'au
        # paiement intégral de la facture.

    # ========================================================
    # 12. CRÉATION DES PRESTATIONS
    # ========================================================

    # Les prestations sont créées uniquement
    # dans une vente sans bijoux.

    for data in prestations_preparees:

        VenteAutre.objects.create(
            vente=vente,
            **data,
        )

    # ========================================================
    # 13. RECALCUL DU TOTAL DE LA VENTE
    # ========================================================

    vente.mettre_a_jour_montant_total()

    vente.refresh_from_db()

    # ========================================================
    # 14. PRESTATIONS SEULES : AUCUNE FACTURE
    # ========================================================

    if not lignes_preparees:

        # Vente de prestations uniquement.
        #
        # Aucune facture proforma.
        # Aucune facture finale.
        #
        # Le reçu sera généré après paiement
        # par le circuit d'encaissement des prestations.

        return vente, None, 0

    # ========================================================
    # 15. CONFIGURATION TVA
    # ========================================================

    # Cette section concerne uniquement
    # les ventes de bijoux.

    appliquer_tva = bool(
        bijouterie.appliquer_tva
    )

    if appliquer_tva:

        if bijouterie.taux_tva is None:
            raise ValidationError({
                "taux_tva": (
                    "TVA activée mais aucun "
                    "taux configuré."
                )
            })

        taux_tva = sale_decimal(
            bijouterie.taux_tva,
            field="taux_tva",
        )

        if not ZERO <= taux_tva <= Decimal("100.00"):
            raise ValidationError({
                "taux_tva": (
                    "Le taux de TVA doit être "
                    "compris entre 0 et 100."
                )
            })

    else:
        taux_tva = ZERO

    # ========================================================
    # 16. CRÉATION DE LA FACTURE PROFORMA
    # ========================================================

    facture = Facture.objects.create(
        vente=vente,
        bijouterie=bijouterie,
        montant_ht=vente.montant_total or ZERO,
        appliquer_tva=appliquer_tva,
        taux_tva=taux_tva,
        status=Facture.STAT_NON_PAYE,
        type_facture=Facture.TYPE_PROFORMA,

        # Le stock n'est pas encore consommé.
        stock_consumed=False,
    )

    # ========================================================
    # 17. RÉSULTAT
    # ========================================================

    # Aucun mouvement d'inventaire créé.
    #
    # Le troisième élément reste à zéro pour
    # conserver la compatibilité avec les vues.

    return vente, facture, 0

# ============================================================
# 8. VALIDATION FACTURE PAYABLE
# ============================================================

def validate_facture_payable(facture):
    """
    Vérifie qu'une facture peut recevoir
    un nouveau paiement.
    """

    if facture is None:
        raise ValidationError({
            "facture": "Facture obligatoire."
        })

    if facture.status == facture.STAT_PAYE:
        raise ValidationError(
            "Cette facture est déjà totalement payée."
        )

    types_autorises = {
        facture.TYPE_PROFORMA,
        facture.TYPE_FACTURE,
        facture.TYPE_ACOMPTE,
        facture.TYPE_FINALE,
    }

    if facture.type_facture not in types_autorises:
        raise ValidationError(
            "Type de facture non pris en charge "
            "pour le paiement."
        )

    return
