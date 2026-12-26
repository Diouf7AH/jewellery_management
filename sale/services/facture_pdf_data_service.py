# sale/services/facture_pdf_data_service.py

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from io import BytesIO

from django.core.exceptions import ValidationError
from django.utils import timezone
from PIL import Image

from sale.models import Facture, PaiementLigne, VenteAutre, VenteProduit
from sale.services.facture_hash_service import verify_facture_hash
from sale.services.montant_service import (calculer_montant_bijou,
                                           calculer_montant_prestation,
                                           calculer_total_vente,
                                           calculer_tva_facture, dec, money,
                                           positive_int)
from sale.services.pdf_amount_validation import validate_pdf_amount

# ============================================================
# 1. CONSTANTES
# ============================================================

ZERO = Decimal("0.00")
TWOPLACES = Decimal("0.01")
HUNDRED = Decimal("100")

QR_MAX_BYTES = 2 * 1024 * 1024
QR_MAX_DIMENSION = 2048

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


# ============================================================
# 2. VALIDATIONS FINANCIÈRES
# ============================================================

def validate_pdf_quantity(
    value,
    field_name: str,
) -> Decimal:
    """
    Valide une valeur strictement positive.
    Utilisé notamment pour le poids.
    """

    valeur = validate_pdf_amount(
        value,
        field_name,
    )

    if valeur <= ZERO:
        raise ValueError(
            f"{field_name} doit être strictement positif."
        )

    return valeur


def validate_pdf_percentage(
    value,
    field_name: str,
) -> Decimal:
    """
    Valide un pourcentage compris entre 0 et 100.
    """

    valeur = validate_pdf_amount(
        value,
        field_name,
    )

    if valeur > HUNDRED:
        raise ValueError(
            f"{field_name} ne peut pas dépasser 100 %."
        )

    return valeur


def round_pdf_money(value: Decimal) -> Decimal:
    """
    Arrondi financier à deux décimales.
    """

    try:
        return value.quantize(
            TWOPLACES,
            rounding=ROUND_HALF_UP,
        )

    except InvalidOperation as exc:
        raise ValueError(
            "Montant financier hors limites."
        ) from exc


def _verifier_montant(
    valeur,
    attendu,
    field_name: str,
) -> Decimal:
    """
    Compare un montant historique à un montant attendu.

    Ne modifie jamais la valeur enregistrée.
    """

    valeur = validate_pdf_amount(
        valeur,
        field_name,
    )

    attendu = validate_pdf_amount(
        attendu,
        f"{field_name}.attendu",
    )

    if valeur != attendu:
        raise ValueError(
            f"Incohérence financière pour {field_name} : "
            f"montant enregistré={valeur}, "
            f"montant attendu={attendu}."
        )

    return valeur

def validate_pdf_weight(
    value,
    field_name: str = "poids",
) -> Decimal:
    """
    Valide le poids historique d'un bijou.

    - Strictement positif.
    - Maximum trois décimales significatives.
    - Aucun arrondi implicite.
    """

    try:
        poids = dec(
            value,
            field=field_name,
        )

        if poids <= ZERO:
            raise ValueError(
                f"{field_name} doit être "
                "strictement positif."
            )

        poids_normalise = poids.quantize(
            Decimal("0.001")
        )

        if poids != poids_normalise:
            raise ValueError(
                f"{field_name} ne peut pas dépasser "
                "trois décimales."
            )

        return poids_normalise

    except ValidationError as exc:
        raise ValueError(
            "; ".join(exc.messages)
        ) from exc

    except InvalidOperation as exc:
        raise ValueError(
            f"{field_name} : poids hors limites."
        ) from exc

# ============================================================
# 3. HELPERS D'AFFICHAGE
# ============================================================

def _texte(value) -> str:

    if value is None:
        return ""

    return str(value).strip()


def _date_locale(value):

    if value is None:
        return None

    if timezone.is_aware(value):
        return timezone.localtime(value)

    return value


def _nom_client(client) -> str:

    if client is None:
        return ""

    prenom = _texte(
        getattr(client, "prenom", "")
    )

    nom = _texte(
        getattr(client, "nom", "")
    )

    return f"{prenom} {nom}".strip()

def _nom_vendeur(vendor) -> str:
    """
    Retourne exclusivement le prénom et le nom du vendeur.
    """

    if vendor is None:
        return "Non renseigné"

    user = getattr(vendor, "user", None)

    if user is None:
        return "Non renseigné"

    return _texte(user.full_name) or "Non renseigné"

# ============================================================
# 4. VALIDATION DE LA FACTURE DÉFINITIVE
# ============================================================

def _valider_facture_definitive(facture) -> None:
    """
    Vérifie les conditions de préparation du PDF A5.

    Le verrouillage documentaire n'est pas exigé ici,
    car il intervient après la génération du PDF.
    """

    if not isinstance(facture, Facture):
        raise ValueError(
            "Une facture valide est obligatoire."
        )

    if facture.pk is None:
        raise ValueError(
            "La facture doit être enregistrée."
        )

    if facture.type_facture != Facture.TYPE_FACTURE:
        raise ValueError(
            "Seule une facture définitive "
            "peut être générée au format A5."
        )

    if not facture.vente_id:
        raise ValueError(
            "La facture doit être associée à une vente."
        )

    if not facture.bijouterie_id:
        raise ValueError(
            "La bijouterie est obligatoire."
        )

    if (
        facture.bijouterie_id
        != facture.vente.bijouterie_id
    ):
        raise ValueError(
            "La facture et la vente appartiennent "
            "à des bijouteries différentes."
        )

    if not VenteProduit.objects.filter(
        vente_id=facture.vente_id,
    ).exists():
        raise ValueError(
            "Une facture A5 doit contenir "
            "au moins un bijou."
        )

    # ========================================================
    # VALIDATION DE LA NUMÉROTATION ET DES DATES
    # ========================================================

    if not _texte(facture.numero_facture):
        raise ValueError(
            "Le numéro de facture définitive est obligatoire."
        )

    if facture.date_creation is None:
        raise ValueError(
            "La date de création est obligatoire."
        )

    # Compatibilité avec les anciennes factures.

    if facture.numero_proforma or facture.date_emission:

        if not _texte(facture.numero_proforma):
            raise ValueError(
                "Le numéro proforma est obligatoire."
            )

        if facture.date_emission is None:
            raise ValueError(
                "La date d'émission est obligatoire."
            )

        if facture.date_emission < facture.date_creation:
            raise ValueError(
                "La date d'émission ne peut pas être "
                "antérieure à la date de création."
            )

    if (
        facture.status != Facture.STAT_PAYE
        or not facture.est_reglee()
    ):
        raise ValueError(
            "La facture doit être intégralement payée."
        )

    if not facture.stock_consumed:
        raise ValueError(
            "Le stock doit être consommé."
        )

    if not facture.integrity_hash:
        raise ValueError(
            "La signature HMAC est obligatoire."
        )

    if not facture.signed_at:
        raise ValueError(
            "La date de signature est obligatoire."
        )

    if not verify_facture_hash(facture):
        raise ValueError(
            "La signature HMAC de la facture est invalide."
        )

    if not facture.qr_code_image:
        raise ValueError(
            "Le QR code officiel est obligatoire."
        )


# ============================================================
# 5. LECTURE DU QR OFFICIEL
# ============================================================

def _lire_qr_officiel(facture) -> bytes:
    """
    Lit le QR officiel depuis le stockage Django.

    Compatible avec un stockage local ou distant.

    Aucune génération.
    Aucun remplacement.
    Aucune écriture.
    """

    qr_field = facture.qr_code_image

    if not qr_field or not qr_field.name:
        raise ValueError(
            "Le QR code officiel est obligatoire."
        )

    try:

        with qr_field.storage.open(
            qr_field.name,
            "rb",
        ) as fichier:

            contenu = fichier.read(
                QR_MAX_BYTES + 1
            )

    except Exception as exc:
        raise ValueError(
            "Impossible de lire le QR code officiel."
        ) from exc

    if not contenu:
        raise ValueError(
            "Le fichier QR code est vide."
        )

    if len(contenu) > QR_MAX_BYTES:
        raise ValueError(
            "Le fichier QR code dépasse "
            "la taille maximale autorisée."
        )

    if not contenu.startswith(PNG_SIGNATURE):
        raise ValueError(
            "Le QR code doit être une image PNG."
        )

    try:

        with Image.open(
            BytesIO(contenu)
        ) as image:

            if image.format != "PNG":
                raise ValueError(
                    "Format d'image QR invalide."
                )

            largeur, hauteur = image.size

            if (
                largeur <= 0
                or hauteur <= 0
                or largeur != hauteur
                or largeur > QR_MAX_DIMENSION
                or hauteur > QR_MAX_DIMENSION
            ):
                raise ValueError(
                    "Dimensions du QR code invalides."
                )

            image.verify()

        with Image.open(
            BytesIO(contenu)
        ) as image:

            image.load()

    except Exception as exc:
        raise ValueError(
            "L'image du QR code officiel "
            "est invalide ou corrompue."
        ) from exc

    return contenu


def _chemin_qr(facture):
    """
    Compatibilité temporaire avec les anciens
    composants du générateur PDF.

    Le nouveau générateur utilisera qr_code_bytes.
    """

    qr_field = facture.qr_code_image

    if not qr_field:
        return None

    try:
        return qr_field.path

    except (
        AttributeError,
        ValueError,
        NotImplementedError,
        OSError,
    ):
        return None


# ============================================================
# 6. DONNÉES HISTORIQUES DES BIJOUX
# ============================================================

def _build_bijoux_lines(vente) -> list[dict]:
    """
    Prépare les lignes de bijoux.

    Les calculs métier sont utilisés uniquement
    pour vérifier les montants historiques.

    Aucun montant enregistré n'est remplacé.
    """

    lines = []

    lignes_bijoux = (
        VenteProduit.objects
        .filter(vente_id=vente.pk)
        .select_related(
            "produit_line__produit",
            "produit_line__produit__purete",
        )
        .order_by("pk")
    )

    for vp in lignes_bijoux:

        prefixe = f"bijou {vp.pk}"

        # ====================================================
        # 1. PRODUIT
        # ====================================================

        produit_line = vp.produit_line

        if produit_line is None:
            raise ValueError(
                f"{prefixe} : ProduitLine manquante."
            )

        produit = produit_line.produit

        if produit is None:
            raise ValueError(
                f"{prefixe} : produit manquant."
            )

        produit_nom = (
            _texte(getattr(produit, "nom", ""))
            or "Produit non renseigné"
        )

        # ====================================================
        # 2. POIDS HISTORIQUE
        # ====================================================

        poids = validate_pdf_weight(
            vp.poids_unitaire_vente,
            f"{prefixe}.poids_unitaire_vente",
        )

        # ====================================================
        # 3. PURETÉ
        # ====================================================

        purete_obj = getattr(
            produit,
            "purete",
            None,
        )

        purete = ""

        if purete_obj is not None:

            purete = _texte(
                getattr(purete_obj, "purete", None)
                or getattr(purete_obj, "nom", None)
                or purete_obj
            )

        # ====================================================
        # 4. ÉTAT HISTORIQUE
        # ====================================================

        etat_code = vp.etat_vente

        if etat_code not in ("N", "O"):
            raise ValueError(
                f"{prefixe} : état historique invalide."
            )

        etat = vp.get_etat_vente_display()

        # ====================================================
        # 5. QUANTITÉ
        # ====================================================

        quantite = positive_int(
            vp.quantite,
            field=f"{prefixe}.quantite",
        )

        # ====================================================
        # 6. PRIX HISTORIQUE
        # ====================================================

        prix_gramme = validate_pdf_quantity(
            vp.prix_vente_grammes,
            f"{prefixe}.prix_vente_grammes",
        )

        # ====================================================
        # 7. REMISE FIXE
        # ====================================================

        remise = validate_pdf_amount(
            vp.remise,
            f"{prefixe}.remise",
        )

        # ====================================================
        # 8. POURCENTAGE OCCASION
        # ====================================================

        pourcentage_occasion = (
            validate_pdf_percentage(
                vp.pourcentage_occasion,
                f"{prefixe}.pourcentage_occasion",
            )
            if vp.pourcentage_occasion is not None
            else ZERO
        )

        # ====================================================
        # 9. VÉRIFICATION MÉTIER
        # ====================================================

        montants_attendus = calculer_montant_bijou(
            prix_vente_grammes=prix_gramme,
            poids_unitaire=poids,
            quantite=quantite,
            etat=etat_code,
            pourcentage_occasion=pourcentage_occasion,
            remise=remise,
        )

        # ====================================================
        # 10. RAPPROCHEMENT DES MONTANTS HISTORIQUES
        # ====================================================

        montant_brut = _verifier_montant(
            vp.montant_brut_ht,
            montants_attendus["montant_brut_ht"],
            f"{prefixe}.montant_brut_ht",
        )

        montant_reduction = _verifier_montant(
            vp.montant_reduction,
            montants_attendus["montant_reduction"],
            f"{prefixe}.montant_reduction",
        )

        montant_ht = _verifier_montant(
            vp.montant_ht,
            montants_attendus["montant_ht"],
            f"{prefixe}.montant_ht",
        )

        montant_total = _verifier_montant(
            vp.montant_total,
            montants_attendus["montant_total"],
            f"{prefixe}.montant_total",
        )

        # ====================================================
        # 11. DISTINCTION DES RÉDUCTIONS
        # ====================================================

        remise_neuf = (
            montant_reduction
            if etat_code == "N"
            else ZERO
        )

        reduction_occasion = (
            montant_reduction
            if etat_code == "O"
            else ZERO
        )

        # ====================================================
        # 12. DONNÉES PDF
        # ====================================================

        lines.append({
            "type_ligne": "bijou",
            "label": produit_nom,

            "poids": format(poids, "f").rstrip("0").rstrip("."),
            "qty": quantite,

            "prix_gramme": prix_gramme,
            "prix_unitaire": ZERO,

            "montant_brut_ht": montant_brut,
            "montant_reduction": montant_reduction,
            "montant_ht": montant_ht,

            "total": montant_total,

            "purete": purete,
            "etat": etat,
            "etat_code": etat_code,

            "remise_neuf": remise_neuf,

            "pourcentage_occasion": (
                pourcentage_occasion
            ),

            "reduction_occasion": (
                reduction_occasion
            ),
        })

    if not lines:
        raise ValueError(
            "La facture ne contient aucun bijou."
        )

    return lines


# ============================================================
# 7. PRESTATIONS HISTORIQUES
# ============================================================

def _build_prestations_lines(
    vente,
) -> list[dict]:
    """
    Préserve la compatibilité avec les anciennes
    ventes mixtes.

    Ne permet pas la création d'une nouvelle
    vente mixte.
    """

    lines = []

    prestations = (
        VenteAutre.objects
        .filter(vente_id=vente.pk)
        .order_by("pk")
    )

    for autre in prestations:

        prefixe = f"prestation {autre.pk}"

        designation = _texte(
            autre.get_type_autre_display()
        )

        if not designation:
            raise ValueError(
                f"{prefixe} : désignation manquante."
            )

        quantite = positive_int(
            autre.quantite,
            field=f"{prefixe}.quantite",
        )

        prix_unitaire = validate_pdf_amount(
            autre.prix_unitaire,
            f"{prefixe}.prix_unitaire",
        )

        montant_attendu = calculer_montant_prestation(
            prix_unitaire=prix_unitaire,
            quantite=quantite,
        )

        montant_total = _verifier_montant(
            autre.montant_total,
            montant_attendu,
            f"{prefixe}.montant_total",
        )

        lines.append({
            "type_ligne": "prestation",
            "label": designation,

            "poids": "",
            "qty": quantite,

            "prix_gramme": ZERO,
            "prix_unitaire": prix_unitaire,

            "montant_brut_ht": montant_total,
            "montant_reduction": ZERO,
            "montant_ht": montant_total,

            "total": montant_total,

            "purete": "",
            "etat": "",
            "etat_code": "",

            "remise_neuf": ZERO,
            "pourcentage_occasion": ZERO,
            "reduction_occasion": ZERO,
        })

    return lines


# ============================================================
# 8. RAPPROCHEMENT FINANCIER GLOBAL
# ============================================================

def _build_totaux_facture(
    facture,
    bijoux_lines: list[dict],
    prestations_lines: list[dict],
) -> dict:
    """
    Vérifie la cohérence entre les lignes,
    les réductions, la TVA et les paiements.
    """

    lines = bijoux_lines + prestations_lines

    # ========================================================
    # 1. TOTAL BRUT
    # ========================================================

    total_brut_ht = money(
        sum(
            (
                ligne["montant_brut_ht"]
                for ligne in lines
            ),
            ZERO,
        )
    )

    # ========================================================
    # 2. RÉDUCTIONS
    # ========================================================

    total_remise_neuf = money(
        sum(
            (
                ligne["remise_neuf"]
                for ligne in bijoux_lines
            ),
            ZERO,
        )
    )

    total_reduction_occasion = money(
        sum(
            (
                ligne["reduction_occasion"]
                for ligne in bijoux_lines
            ),
            ZERO,
        )
    )

    discount_total = money(
        total_remise_neuf
        + total_reduction_occasion
    )

    # ========================================================
    # 3. TOTAL DES LIGNES
    # ========================================================

    total_lignes = calculer_total_vente(
        montants_bijoux=[
            ligne["total"]
            for ligne in bijoux_lines
        ],
        montants_prestations=[
            ligne["total"]
            for ligne in prestations_lines
        ],
    )

    # ========================================================
    # 4. TOTAL NET HT
    # ========================================================

    total_ht = _verifier_montant(
        facture.montant_ht,
        total_lignes,
        "facture.montant_ht",
    )

    _verifier_montant(
        total_ht,
        money(
            total_brut_ht - discount_total
        ),
        "facture.total_net_ht",
    )

    # ========================================================
    # 5. TVA
    # ========================================================

    appliquer_tva = facture.appliquer_tva

    if not isinstance(appliquer_tva, bool):
        raise ValueError(
            "La configuration TVA est invalide."
        )

    taux_tva = validate_pdf_percentage(
        (
            facture.taux_tva
            if facture.taux_tva is not None
            else ZERO
        ),
        "facture.taux_tva",
    )

    montant_tva = validate_pdf_amount(
        (
            facture.montant_tva
            if facture.montant_tva is not None
            else ZERO
        ),
        "facture.montant_tva",
    )

    if appliquer_tva:

        if (
            facture.taux_tva is None
            or facture.montant_tva is None
        ):
            raise ValueError(
                "Les informations TVA sont manquantes."
            )

    elif taux_tva != ZERO or montant_tva != ZERO:

        raise ValueError(
            "La TVA est désactivée mais "
            "des montants TVA sont enregistrés."
        )

    resultat_tva = calculer_tva_facture(
        montant_ht=total_ht,
        appliquer_tva=appliquer_tva,
        taux_tva=taux_tva,
    )

    _verifier_montant(
        montant_tva,
        resultat_tva["montant_tva"],
        "facture.montant_tva",
    )

    # ========================================================
    # 6. FRAIS DE TRANSACTION
    # ========================================================

    frais_transaction = validate_pdf_amount(
        facture.frais_transaction,
        "facture.frais_transaction",
    )

    # ========================================================
    # 7. TOTAL TTC
    # ========================================================

    total_ttc_attendu = money(
        resultat_tva["montant_total"]
        + frais_transaction
    )

    total_ttc = _verifier_montant(
        facture.montant_total,
        total_ttc_attendu,
        "facture.montant_total",
    )

    if total_ttc <= ZERO:
        raise ValueError(
            "Le TTC doit être strictement positif."
        )

    # ========================================================
    # 8. PAIEMENT INTÉGRAL
    # ========================================================

    amount_paid = _verifier_montant(
        facture.total_paye,
        total_ttc,
        "facture.total_paye",
    )

    remaining_amount = _verifier_montant(
        facture.reste_a_payer,
        ZERO,
        "facture.reste_a_payer",
    )

    # ========================================================
    # 9. RÉSULTAT
    # ========================================================

    return {
        "total_brut_ht": total_brut_ht,

        "discount_total": discount_total,

        "total_remise_neuf": (
            total_remise_neuf
        ),

        "total_reduction_occasion": (
            total_reduction_occasion
        ),

        "total_ht": total_ht,

        "appliquer_tva": appliquer_tva,
        "taux_tva": taux_tva,
        "montant_tva": montant_tva,

        "frais_transaction": frais_transaction,

        "total_ttc": total_ttc,
        "amount_paid": amount_paid,
        "remaining_amount": remaining_amount,

        "deposit_amount": ZERO,
    }


# ============================================================
# 9. MODES DE PAIEMENT
# ============================================================

def _modes_paiement_facture(
    facture,
) -> str:
    """
    Retourne les modes de paiement utilisés,
    sans doublons.
    """

    modes = []
    modes_ids = set()

    lignes_paiement = (
        PaiementLigne.objects
        .filter(
            paiement__facture_id=facture.pk,
        )
        .select_related("mode_paiement")
        .order_by("pk")
    )

    for ligne in lignes_paiement:

        mode = ligne.mode_paiement

        if mode is None:
            continue

        if mode.pk in modes_ids:
            continue

        modes_ids.add(mode.pk)

        nom = (
            getattr(mode, "nom", None)
            or getattr(mode, "code", None)
            or str(mode)
        )

        modes.append(
            _texte(nom)
        )

    return ", ".join(modes)


# ============================================================
# 10. SERVICE PRINCIPAL
# ============================================================

def build_facture_pdf_data(
    facture: Facture,
) -> dict:
    """
    Prépare les données d'une facture définitive
    A5 portrait RIO-GOLD.

    Conditions :
        - facture enregistrée ;
        - type définitif ;
        - au moins un bijou ;
        - paiement intégral ;
        - stock consommé ;
        - signature HMAC valide ;
        - QR officiel lisible ;
        - cohérence financière complète.

    Compatibilité :
        - anciennes ventes mixtes ;
        - stockage local et distant.

    Interdictions :
        - génération de proforma A5 ;
        - génération de facture pour prestations seules ;
        - modification des montants ;
        - modification du stock ;
        - modification des paiements ;
        - régénération du QR officiel.

    Ce service fonctionne exclusivement en lecture.
    """

    try:

        # ====================================================
        # 1. VALIDATION DOCUMENTAIRE
        # ====================================================

        _valider_facture_definitive(
            facture
        )

        vente = facture.vente
        bijouterie = facture.bijouterie

        client = getattr(
            vente,
            "client",
            None,
        )

        # ====================================================
        # 2. LIGNES HISTORIQUES
        # ====================================================

        bijoux_lines = _build_bijoux_lines(
            vente
        )

        prestations_lines = _build_prestations_lines(
            vente
        )

        lines = (
            bijoux_lines
            + prestations_lines
        )

        # ====================================================
        # 3. TOTAUX FINANCIERS
        # ====================================================

        totaux = _build_totaux_facture(
            facture,
            bijoux_lines,
            prestations_lines,
        )

        # ====================================================
        # 4. QR OFFICIEL
        # ====================================================

        qr_code_bytes = _lire_qr_officiel(
            facture
        )

        # ====================================================
        # 5. BIJOUTERIE
        # ====================================================

        shop_name = (
            _texte(
                getattr(bijouterie, "nom", "")
            )
            or "RIO-GOLD"
        )

        shop_phone = _texte(
            getattr(
                bijouterie,
                "telephone_portable_1",
                None,
            )
            or getattr(
                bijouterie,
                "telephone_portable_2",
                None,
            )
            or getattr(
                bijouterie,
                "telephone_fix",
                None,
            )
        )

        shop_ninea = _texte(
            getattr(
                bijouterie,
                "ninea",
                None,
            )
            or getattr(
                bijouterie,
                "ninenea",
                None,
            )
        )
        
        shop_address = _texte(
            getattr(
                bijouterie,
                "adresse",
                "",
            )
        )

        # ====================================================
        # 6. CLIENT
        # ====================================================

        client_name = _nom_client(
            client
        )

        client_phone = (
            _texte(
                getattr(client, "telephone", "")
            )
            if client is not None
            else ""
        )

        client_address = (
            _texte(
                getattr(client, "address", "")
            )
            if client is not None
            else ""
        )

        # ====================================================
        # 7. VENDEUR
        # ====================================================

        vendor_name = _nom_vendeur(
            getattr(
                vente,
                "vendor",
                None,
            )
        )

        # ====================================================
        # 8. MODES DE PAIEMENT
        # ====================================================

        payment_mode = _modes_paiement_facture(
            facture
        )

        # ====================================================
        # 9. DATE D'ÉMISSION DE LA FACTURE
        # ====================================================

        date_document = _date_locale(
            facture.date_emission
            or facture.date_creation
        )

        if date_document is None:
            raise ValueError(
                "La date du document est obligatoire."
            )

        date_txt = date_document.strftime(
            "%d/%m/%Y %H:%M"
        )

        # ====================================================
        # 10. DONNÉES FINALES
        # ====================================================

        return {
            "shop_name": shop_name,
            "shop_phone": shop_phone,
            "shop_ninea": shop_ninea,
            "shop_rccm": (bijouterie.rccm or "").strip(),

            "shop_rccm_location": (
                bijouterie.lieu_immatriculation_rccm or ""
            ).strip(),
            "shop_address": shop_address,

            "title": "FACTURE",

            "invoice_no": facture.numero_facture,
            "invoice_type": facture.type_facture,
            "status": facture.status,
            "date": date_txt,

            "qr_code_bytes": qr_code_bytes,

            # Compatibilité temporaire.
            "qr_code_path": _chemin_qr(facture),

            "client_name": client_name,
            "client_phone": client_phone,
            "client_address": client_address,

            "vendor": vendor_name,
            "cashier": "",
            "sale_no": vente.numero_vente,

            "payment_mode": payment_mode,

            "lines": lines,

            **totaux,

            "thanks": "Merci pour votre confiance.",

            "footer_note": (
                "Bijouterie Rio-Gold - "
                "L'excellence en or."
            ),
        }

    except ValidationError as exc:

        raise ValueError(
            "; ".join(exc.messages)
        ) from exc