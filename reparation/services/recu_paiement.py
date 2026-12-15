# reparation/services/recu_paiement.py

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from io import BytesIO
from xml.sax.saxutils import escape

from django.core.exceptions import ValidationError
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (HRFlowable, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

from reparation.models import PaiementReparation, Reparation

# ============================================================
# CONFIGURATION DU TICKET THERMIQUE
# ============================================================

LARGEUR_PAPIER = 80 * mm

MARGE_GAUCHE = 4 * mm
MARGE_DROITE = 4 * mm
MARGE_HAUT = 4 * mm
MARGE_BAS = 5 * mm

LARGEUR_CONTENU = (
    LARGEUR_PAPIER
    - MARGE_GAUCHE
    - MARGE_DROITE
    - 12
)

NOIR = colors.black
GRIS = colors.HexColor("#555555")
BORDURE = colors.HexColor("#999999")

ZERO = Decimal("0.00")


# ============================================================
# HELPERS
# ============================================================

def _texte(valeur, defaut="-"):
    if valeur is None:
        return defaut

    valeur = str(valeur).strip()

    return valeur if valeur else defaut


def _html(valeur, defaut="-"):
    return escape(_texte(valeur, defaut))


def _decimal(valeur):
    try:
        montant = Decimal(str(valeur))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError(
            "Un montant du reçu est invalide."
        )

    if not montant.is_finite():
        raise ValidationError(
            "Un montant du reçu est invalide."
        )

    return montant


def _montant(valeur):
    montant = _decimal(valeur)

    return (
        f"{montant:,.2f}"
        .replace(",", " ")
        + " FCFA"
    )


def _date(valeur):
    if not valeur:
        return "-"

    if timezone.is_aware(valeur):
        valeur = timezone.localtime(valeur)

    return valeur.strftime("%d/%m/%Y %H:%M")


def _nom_client(client):
    if client is None:
        return "-"

    prenom = _texte(
        getattr(client, "prenom", None),
        "",
    )

    nom = _texte(
        getattr(client, "nom", None),
        "",
    )

    resultat = f"{prenom} {nom}".strip()

    return resultat or "-"


def _nom_utilisateur(user):
    if user is None:
        return "-"

    if hasattr(user, "get_full_name"):
        nom = user.get_full_name()

        if nom:
            return nom

    return _texte(
        getattr(user, "username", None)
        or getattr(user, "email", None)
    )


def _telephone_bijouterie(bijouterie):
    champs = (
        "telephone_portable_1",
        "telephone_portable_2",
        "telephone_fix",
    )

    for champ in champs:
        valeur = getattr(
            bijouterie,
            champ,
            None,
        )

        if valeur:
            return str(valeur)

    return "-"


def _libelle_mode_paiement(mode):
    if mode is None:
        return "-"

    for champ in ("nom", "libelle", "name"):
        valeur = getattr(mode, champ, None)

        if valeur:
            return str(valeur)

    return _texte(
        getattr(mode, "code", None)
    ).replace("_", " ").title()


# ============================================================
# STYLES DU TICKET
# ============================================================

def _creer_styles():

    return {
        "enseigne": ParagraphStyle(
            name="RG80_Enseigne",
            fontName="Helvetica-Bold",
            fontSize=13,
            leading=15,
            alignment=TA_CENTER,
            textColor=NOIR,
        ),

        "titre": ParagraphStyle(
            name="RG80_Titre",
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=12,
            alignment=TA_CENTER,
            spaceAfter=4,
        ),

        "centre": ParagraphStyle(
            name="RG80_Centre",
            fontName="Helvetica",
            fontSize=7,
            leading=10,
            alignment=TA_CENTER,
        ),

        "normal": ParagraphStyle(
            name="RG80_Normal",
            fontName="Helvetica",
            fontSize=7.5,
            leading=10,
            alignment=TA_LEFT,
        ),

        "petit": ParagraphStyle(
            name="RG80_Petit",
            fontName="Helvetica",
            fontSize=6.5,
            leading=9,
            alignment=TA_LEFT,
        ),

        "section": ParagraphStyle(
            name="RG80_Section",
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=11,
            spaceBefore=4,
            spaceAfter=3,
        ),

        "total": ParagraphStyle(
            name="RG80_Total",
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=12,
            alignment=TA_RIGHT,
        ),

        "statut": ParagraphStyle(
            name="RG80_Statut",
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=11,
            alignment=TA_CENTER,
        ),
    }


# ============================================================
# LIGNE D'INFORMATION
# ============================================================

def _ligne_info(libelle, valeur, styles):

    return Table(
        [[
            Paragraph(
                f"<b>{_html(libelle)}</b>",
                styles["normal"],
            ),
            Paragraph(
                _html(valeur),
                styles["normal"],
            ),
        ]],
        colWidths=[
            LARGEUR_CONTENU * 0.38,
            LARGEUR_CONTENU * 0.62,
        ],
        style=TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 2),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]),
    )

# ============================================================
# VÉRIFICATION DU PAIEMENT
# ============================================================

def _verifier_paiement(reparation):
    """
    Vérifie que le dossier permet la génération
    du reçu de paiement thermique.

    Conditions :
    - Dossier enregistré.
    - Type de prestation valide.
    - Statut PRET_PAYE.
    - Paiement intégral enregistré.

    Aucun changement de statut.
    Aucune modification en base de données.
    """

    # ========================================================
    # 1. VÉRIFIER LE DOSSIER
    # ========================================================

    if reparation is None or reparation.pk is None:
        raise ValidationError(
            "Le dossier de prestation est introuvable."
        )

    # ========================================================
    # 2. VÉRIFIER LE TYPE DE PRESTATION
    # ========================================================

    if (
        reparation.type_prestation
        not in Reparation.TypePrestation.values
    ):
        raise ValidationError(
            "Le type de prestation est invalide."
        )

    # ========================================================
    # 3. VÉRIFIER LE STATUT
    # ========================================================

    if reparation.statut != Reparation.Statut.PRET_PAYE:

        raise ValidationError({
            "statut": (
                "Le reçu de paiement est disponible "
                "uniquement après le paiement intégral."
            )
        })

    # ========================================================
    # 4. RÉCUPÉRER LE PAIEMENT
    # ========================================================

    try:

        paiement = reparation.paiement

    except PaiementReparation.DoesNotExist as exc:

        raise ValidationError({
            "paiement": (
                "Aucun paiement n'est enregistré "
                "pour cette prestation."
            )
        }) from exc

    # ========================================================
    # 5. VÉRIFIER LE MONTANT
    # ========================================================

    total = _decimal(
        reparation.prix_convenu
    )

    montant_paye = _decimal(
        paiement.montant_paye
    )

    if total <= ZERO:

        raise ValidationError({
            "prix_convenu": (
                "Le montant total de la prestation "
                "doit être supérieur à zéro."
            )
        })

    if montant_paye != total:

        raise ValidationError({
            "paiement": (
                "Le reçu est indisponible : "
                "le paiement n'est pas intégral."
            )
        })

    # ========================================================
    # 6. RETOURNER LE PAIEMENT
    # ========================================================

    return paiement

# ============================================================
# CONSTRUCTION DU CONTENU DU REÇU
# ============================================================

def _construire_elements(
    reparation,
    paiement,
    styles,
):

    elements = []

    bijouterie = reparation.bijouterie
    client = reparation.client

    # --------------------------------------------------------
    # 1. EN-TÊTE
    # --------------------------------------------------------

    elements.append(
        Paragraph(
            _html(
                getattr(bijouterie, "nom", "RIO-GOLD")
            ),
            styles["enseigne"],
        )
    )

    elements.append(
        Paragraph(
            "Depuis 1973",
            styles["centre"],
        )
    )

    elements.append(
        Paragraph(
            "Tél : "
            + _html(
                _telephone_bijouterie(bijouterie)
            ),
            styles["centre"],
        )
    )

    elements.append(Spacer(1, 3 * mm))

    elements.append(
        Paragraph(
            "REÇU DE PAIEMENT",
            styles["titre"],
        )
    )

    if (
        reparation.type_prestation
        == Reparation.TypePrestation.NETTOYAGE
    ):
        titre_prestation = "NETTOYAGE DE BIJOUX"

    else:
        titre_prestation = "RÉPARATION DE BIJOUX"

    elements.append(
        Paragraph(
            titre_prestation,
            styles["centre"],
        )
    )

    elements.append(Spacer(1, 2 * mm))

    elements.append(
        HRFlowable(
            width="100%",
            thickness=0.7,
            color=NOIR,
        )
    )

    elements.append(Spacer(1, 2 * mm))

    # --------------------------------------------------------
    # 2. INFORMATIONS DU DOSSIER
    # --------------------------------------------------------

    informations = [
        (
            "N° dossier",
            reparation.numero_reparation,
        ),
        (
            "Date paiement",
            _date(paiement.date_paiement),
        ),
        (
            "Client",
            _nom_client(client),
        ),
        (
            "Téléphone",
            getattr(client, "telephone", None),
        ),
        (
            "Encaissé par",
            _nom_utilisateur(paiement.created_by),
        ),
    ]

    for libelle, valeur in informations:

        elements.append(
            _ligne_info(
                libelle,
                valeur,
                styles,
            )
        )

    elements.append(Spacer(1, 2 * mm))

    elements.append(
        HRFlowable(
            width="100%",
            thickness=0.5,
            color=BORDURE,
        )
    )

    # --------------------------------------------------------
    # 3. INFORMATIONS DU PAIEMENT
    # --------------------------------------------------------

    elements.append(Spacer(1, 2 * mm))

    elements.append(
        _ligne_info(
            "Montant convenu",
            _montant(reparation.prix_convenu),
            styles,
        )
    )

    elements.append(
        Paragraph(
            "TOTAL PAYÉ : "
            + _html(
                _montant(paiement.montant_paye)
            ),
            styles["total"],
        )
    )

    elements.append(Spacer(1, 2 * mm))

    paiement_infos = [
        (
            "Mode de paiement",
            _libelle_mode_paiement(
                paiement.mode_paiement
            ),
        ),
        (
            "Reste à payer",
            _montant(ZERO),
        ),
    ]

    if (
        paiement.reference
        and paiement.mode_paiement.code != "depot"
    ):

        paiement_infos.append(
            (
                "Référence",
                paiement.reference,
            )
        )

    for libelle, valeur in paiement_infos:

        elements.append(
            _ligne_info(
                libelle,
                valeur,
                styles,
            )
        )

    elements.append(Spacer(1, 3 * mm))

    elements.append(
        Paragraph(
            "PAIEMENT INTÉGRAL EFFECTUÉ",
            styles["statut"],
        )
    )

    # --------------------------------------------------------
    # 4. PIED DE PAGE
    # --------------------------------------------------------

    elements.append(Spacer(1, 3 * mm))

    elements.append(
        HRFlowable(
            width="100%",
            thickness=0.7,
            color=NOIR,
        )
    )

    elements.append(Spacer(1, 3 * mm))

    elements.append(
        Paragraph(
            "Merci de votre confiance.",
            styles["centre"],
        )
    )

    elements.append(
        Paragraph(
            "L'élégance à l'état pur",
            styles["centre"],
        )
    )

    return elements


# ============================================================
# GÉNÉRATION DU REÇU DE PAIEMENT THERMIQUE 80 MM
# ============================================================
def generer_recu_paiement_pdf(
    reparation,
) -> bytes:
    """
    Génère le reçu de paiement PDF au format
    thermique 80 mm.

    Prestations prises en charge :
        - Réparation.
        - Nettoyage.

    Conditions :
        - Dossier valide.
        - Paiement intégral enregistré.
        - Statut PRET_PAYE.

    Le reçu est disponible immédiatement après
    l'encaissement intégral.

    Aucune modification en base de données.
    Aucun changement de statut.
    Aucun nouvel encaissement.

    Retour :
        bytes : contenu du PDF.
    """

    # ========================================================
    # 1. VÉRIFIER LE PAIEMENT
    # ========================================================

    paiement = _verifier_paiement(
        reparation
    )

    # ========================================================
    # 2. PRÉPARER LES STYLES
    # ========================================================

    styles = _creer_styles()

    # ========================================================
    # 3. CONSTRUIRE LE CONTENU
    # ========================================================

    elements = _construire_elements(
        reparation,
        paiement,
        styles,
    )

    # ========================================================
    # 4. CALCULER LA HAUTEUR DU REÇU
    # ========================================================

    hauteur_contenu = 0

    for element in elements:

        _, hauteur = element.wrap(
            LARGEUR_CONTENU,
            2000 * mm,
        )

        hauteur_contenu += hauteur

        hauteur_contenu += (
            element.getSpaceBefore()
            + element.getSpaceAfter()
        )

    hauteur_page = (
        hauteur_contenu
        + MARGE_HAUT
        + MARGE_BAS
        + 12
        + 5 * mm
    )

    # ========================================================
    # 5. GÉNÉRER LE PDF
    # ========================================================

    with BytesIO() as buffer:

        document = SimpleDocTemplate(
            buffer,

            pagesize=(
                LARGEUR_PAPIER,
                hauteur_page,
            ),

            rightMargin=MARGE_DROITE,
            leftMargin=MARGE_GAUCHE,
            topMargin=MARGE_HAUT,
            bottomMargin=MARGE_BAS,

            title=(
                "Reçu de paiement - "
                f"{reparation.numero_reparation}"
            ),

            author="Rio-Gold",
        )

        document.build(elements)

        return buffer.getvalue()