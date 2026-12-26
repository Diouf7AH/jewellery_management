# reparation/services/ticket_reparation_A5.py

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
from xml.sax.saxutils import escape

from django.core.exceptions import ValidationError
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A5
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (HRFlowable, KeepTogether, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

from reparation.models import Reparation

# ============================================================
# CONFIGURATION
# ============================================================

PAGE_WIDTH, PAGE_HEIGHT = A5

MARGE_GAUCHE = 12 * mm
MARGE_DROITE = 12 * mm
MARGE_HAUT = 12 * mm
MARGE_BAS = 12 * mm

LARGEUR_CONTENU = (
    PAGE_WIDTH
    - MARGE_GAUCHE
    - MARGE_DROITE
    - 12
)

COULEUR_PRINCIPALE = colors.HexColor("#17212B")
COULEUR_SECONDAIRE = colors.HexColor("#555555")
COULEUR_BORDURE = colors.HexColor("#D7DCE0")
COULEUR_FOND = colors.HexColor("#F3F5F7")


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
    """
    Convertit une valeur en Decimal valide.
    """

    try:
        resultat = Decimal(str(valeur))

    except (
        InvalidOperation,
        TypeError,
        ValueError,
    ) as exc:

        raise ValidationError(
            "Une valeur numérique du ticket est invalide."
        ) from exc

    if not resultat.is_finite():

        raise ValidationError(
            "Une valeur numérique du ticket est invalide."
        )

    return resultat


def _montant(valeur):

    montant = _decimal(valeur)

    if montant < 0:

        raise ValidationError(
            "Le montant ne peut pas être négatif."
        )

    return (
        f"{montant:,.2f}".replace(",", " ")
        + " FCFA"
    )


def _date(valeur):

    if valeur is None:
        return "-"

    if isinstance(valeur, datetime):

        if timezone.is_aware(valeur):
            valeur = timezone.localtime(valeur)

        return valeur.strftime("%d/%m/%Y %H:%M")

    if isinstance(valeur, date):

        return valeur.strftime("%d/%m/%Y")

    raise ValidationError(
        "Une date du ticket est invalide."
    )


def _nom_client(client):
    if client is None:
        return "-"

    nom = _texte(getattr(client, "nom", ""), "")
    prenom = _texte(getattr(client, "prenom", ""), "")

    nom_complet = f"{prenom} {nom}".strip()

    return nom_complet or "-"


def _telephone_bijouterie(bijouterie):
    champs = (
        "telephone_portable_1",
        "telephone_portable_2",
        "telephone_fix",
    )

    for champ in champs:
        valeur = getattr(bijouterie, champ, None)

        if valeur:
            return str(valeur)

    return "-"


# ============================================================
# STYLES
# ============================================================

def _creer_styles():

    return {
        "titre": ParagraphStyle(
            name="RG_Titre_A5",
            fontName="Helvetica-Bold",
            fontSize=15,
            leading=18,
            alignment=TA_CENTER,
            textColor=COULEUR_PRINCIPALE,
            spaceAfter=4,
        ),

        "sous_titre": ParagraphStyle(
            name="RG_SousTitre_A5",
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=13,
            alignment=TA_CENTER,
            textColor=COULEUR_PRINCIPALE,
            spaceAfter=4,
        ),

        "centre": ParagraphStyle(
            name="RG_Centre_A5",
            fontName="Helvetica",
            fontSize=8,
            leading=11,
            alignment=TA_CENTER,
        ),

        "normal": ParagraphStyle(
            name="RG_Normal_A5",
            fontName="Helvetica",
            fontSize=8,
            leading=11,
            alignment=TA_LEFT,
            spaceAfter=3,
        ),

        "petit": ParagraphStyle(
            name="RG_Petit_A5",
            fontName="Helvetica",
            fontSize=7,
            leading=10,
            alignment=TA_LEFT,
            spaceAfter=2,
        ),

        "section": ParagraphStyle(
            name="RG_Section_A5",
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=12,
            textColor=COULEUR_PRINCIPALE,
            spaceBefore=3,
            spaceAfter=3,
        ),

        "total": ParagraphStyle(
            name="RG_Total_A5",
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=13,
            alignment=TA_RIGHT,
        ),
    }


# ============================================================
# TABLEAU INFORMATIONS
# ============================================================

def _tableau_informations(lignes, styles):

    donnees = []

    for libelle, valeur in lignes:

        donnees.append([
            Paragraph(
                f"<b>{_html(libelle)}</b>",
                styles["normal"],
            ),
            Paragraph(
                _html(valeur),
                styles["normal"],
            ),
        ])

    tableau = Table(
        donnees,
        colWidths=[
            LARGEUR_CONTENU * 0.35,
            LARGEUR_CONTENU * 0.65,
        ],
        hAlign="LEFT",
    )

    tableau.setStyle(
        TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ("LINEBELOW", (0, -1), (-1, -1),
            0.4, COULEUR_BORDURE),
        ])
    )

    return tableau

# ============================================================
# BLOC D'UN BIJOU À RÉPARER
# ============================================================

def _bloc_bijou(bijou, numero, styles):

    elements = []

    elements.append(
        Paragraph(
            f"BIJOU N° {numero}",
            styles["section"],
        )
    )

    informations = [

        (
            "Description",
            bijou.description_bijou,
        ),

        (
            "Prix de réparation",
            _montant(bijou.prix_reparation),
        ),
    ]

    elements.append(
        _tableau_informations(
            informations,
            styles,
        )
    )

    elements.append(
        Spacer(1, 3 * mm),
    )

    return KeepTogether(elements)


# ============================================================
# BLOC GLOBAL DE NETTOYAGE
# ============================================================

def _bloc_nettoyage(ligne, styles):

    elements = []

    elements.append(
        Paragraph(
            "DESCRIPTION DES BIJOUX À NETTOYER",
            styles["section"],
        )
    )

    informations = [

        (
            "Description",
            ligne.description_bijou,
        ),

        (
            "Prix global",
            _montant(ligne.prix_reparation),
        ),
    ]

    elements.append(
        _tableau_informations(
            informations,
            styles,
        )
    )

    elements.append(
        Spacer(1, 3 * mm),
    )

    return KeepTogether(elements)


# ============================================================
# PIED DE PAGE
# ============================================================

def _pied_de_page(canvas, document):

    canvas.saveState()

    canvas.setFont("Helvetica", 7)

    canvas.setFillColor(
        COULEUR_SECONDAIRE
    )

    canvas.drawString(
        MARGE_GAUCHE,
        6 * mm,
        f"RIO-GOLD - {document.title.split(' - ', 1)[0]}",
    )

    canvas.drawRightString(
        PAGE_WIDTH - MARGE_DROITE,
        6 * mm,
        f"Page {document.page}",
    )

    canvas.restoreState()
# ============================================================
# GÉNÉRATION DU BON DE DÉPÔT A5
# ============================================================
# ============================================================
# GÉNÉRATION DU BON DE DÉPÔT A5
# ============================================================

def generer_ticket_depot_pdf(reparation) -> bytes:
    """
    Génère un bon de nettoyage ou de réparation A5.

    Nettoyage :
        Une description et un prix global.

    Réparation :
        Une description et un prix par ligne.

    La photo globale reste dans le dossier numérique.
    """

    # ========================================================
    # 1. VALIDATION DU DOSSIER
    # ========================================================

    if reparation is None:

        raise ValidationError(
            "Le dossier de prestation est introuvable."
        )

    if (
        reparation.type_prestation
        == Reparation.TypePrestation.NETTOYAGE
    ):

        titre_document = "BON DE NETTOYAGE"

        est_nettoyage = True

    elif (
        reparation.type_prestation
        == Reparation.TypePrestation.REPARATION
    ):

        titre_document = "BON DE RÉPARATION"

        est_nettoyage = False

    else:

        raise ValidationError({
            "type_prestation": (
                "Type de prestation invalide."
            )
        })

    bijoux = list(
        reparation.bijoux.all().order_by(
            "numero_ligne",
            "pk",
        )
    )

    if not bijoux:

        raise ValidationError(
            "Aucun bijou n'est enregistré dans ce dossier."
        )

    # Vérification du montant total.

    reparation.verifier_total_bijoux()

    # ========================================================
    # 2. PRÉPARATION DU DOCUMENT PDF
    # ========================================================

    buffer = BytesIO()

    document = SimpleDocTemplate(

        buffer,

        pagesize=A5,

        rightMargin=MARGE_DROITE,

        leftMargin=MARGE_GAUCHE,

        topMargin=MARGE_HAUT,

        bottomMargin=MARGE_BAS,

        title=(
            f"{titre_document} - "
            f"{reparation.numero_reparation}"
        ),

        author="RIO-GOLD",
    )

    styles = _creer_styles()

    elements = []

    bijouterie = reparation.bijouterie

    client = reparation.client

    # ========================================================
    # 3. EN-TÊTE DE LA BIJOUTERIE
    # ========================================================

    elements.append(
        Paragraph(
            _html(
                getattr(
                    bijouterie,
                    "nom",
                    "RIO-GOLD",
                )
            ),
            styles["titre"],
        )
    )

    elements.append(
        Paragraph(
            titre_document,
            styles["sous_titre"],
        )
    )

    elements.append(
        Paragraph(
            "Téléphone : "
            + _html(
                _telephone_bijouterie(bijouterie)
            ),
            styles["centre"],
        )
    )

    elements.append(
        Spacer(1, 4 * mm)
    )

    elements.append(
        HRFlowable(
            width="100%",
            thickness=0.8,
            color=COULEUR_PRINCIPALE,
        )
    )

    elements.append(
        Spacer(1, 3 * mm)
    )

    # ========================================================
    # 4. INFORMATIONS DU DOSSIER
    # ========================================================

    elements.append(
        Paragraph(
            "INFORMATIONS DU DOSSIER",
            styles["section"],
        )
    )

    informations_dossier = [

        (
            "N° dossier",
            reparation.numero_reparation,
        ),

        (
            "Date de dépôt",
            _date(reparation.date_depot),
        ),

        (
            "Date prévue",
            _date(reparation.date_prevue),
        ),
    ]

    if not est_nettoyage:

        informations_dossier.append(
            (
                "Nombre de bijoux",
                len(bijoux),
            )
        )

    elements.append(
        _tableau_informations(
            informations_dossier,
            styles,
        )
    )

    # ========================================================
    # 5. INFORMATIONS DU CLIENT
    # ========================================================

    elements.append(
        Paragraph(
            "INFORMATIONS DU CLIENT",
            styles["section"],
        )
    )

    informations_client = [

        (
            "Nom complet",
            _nom_client(client),
        ),

        (
            "Téléphone",
            getattr(client, "telephone", None),
        ),
    ]

    elements.append(
        _tableau_informations(
            informations_client,
            styles,
        )
    )

    # ========================================================
    # 6. BIJOUX DÉPOSÉS
    # ========================================================

    elements.append(
        Paragraph(
            "BIJOUX DÉPOSÉS",
            styles["section"],
        )
    )

    if est_nettoyage:

        if len(bijoux) != 1:

            raise ValidationError({
                "bijoux": (
                    "Un nettoyage doit contenir "
                    "une seule ligne descriptive."
                )
            })

        elements.append(
            _bloc_nettoyage(
                bijoux[0],
                styles,
            )
        )

    else:

        for index, bijou in enumerate(
            bijoux,
            start=1,
        ):

            numero = (
                bijou.numero_ligne or index
            )

            elements.append(
                _bloc_bijou(
                    bijou,
                    numero,
                    styles,
                )
            )

    # ========================================================
    # 7. MONTANT TOTAL CONVENU
    # ========================================================

    elements.append(
        HRFlowable(
            width="100%",
            thickness=0.8,
            color=COULEUR_PRINCIPALE,
        )
    )

    elements.append(
        Spacer(1, 3 * mm)
    )

    elements.append(
        Paragraph(
            "MONTANT TOTAL CONVENU : "
            + _html(
                _montant(
                    reparation.prix_convenu
                )
            ),
            styles["total"],
        )
    )

    elements.append(
        Spacer(1, 5 * mm)
    )

    # ========================================================
    # 8. CONDITIONS DE DÉPÔT
    # ========================================================

    elements.append(
        Paragraph(
            "CONDITIONS DE DÉPÔT",
            styles["section"],
        )
    )

    conditions = [

        "Ce document confirme la réception des bijoux "
        "décrits ci-dessus.",

        "La date prévue de récupération est indicative.",

        "Veuillez présenter ce bon lors de la "
        "récupération de vos bijoux.",

        "Le paiement intégral de la prestation est "
        "obligatoire avant la remise des bijoux.",

        "Un reçu de paiement est délivré après "
        "l'encaissement intégral.",

        "Ce bon de dépôt ne constitue pas "
        "un reçu de paiement.",
    ]

    for condition in conditions:

        elements.append(
            Paragraph(
                "• " + _html(condition),
                styles["petit"],
            )
        )

    elements.append(
        Spacer(1, 6 * mm)
    )

    # ========================================================
    # 9. SIGNATURES
    # ========================================================

    signatures = Table(

        [
            [
                Paragraph(
                    "<b>Signature du client</b>",
                    styles["centre"],
                ),

                Paragraph(
                    "<b>Signature de la bijouterie</b>",
                    styles["centre"],
                ),
            ],

            ["", ""],
        ],

        colWidths=[
            LARGEUR_CONTENU / 2,
            LARGEUR_CONTENU / 2,
        ],

        rowHeights=[
            8 * mm,
            15 * mm,
        ],
    )

    signatures.setStyle(
        TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),

            (
                "LINEBELOW",
                (0, 1),
                (0, 1),
                0.6,
                COULEUR_SECONDAIRE,
            ),

            (
                "LINEBELOW",
                (1, 1),
                (1, 1),
                0.6,
                COULEUR_SECONDAIRE,
            ),

            ("LEFTPADDING", (0, 0), (-1, -1), 5),

            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ])
    )

    elements.append(signatures)

    elements.append(
        Spacer(1, 5 * mm)
    )

    elements.append(
        Paragraph(
            "Merci de votre confiance.",
            styles["centre"],
        )
    )

    # ========================================================
    # 10. GÉNÉRATION DU DOCUMENT
    # ========================================================

    try:

        document.build(
            elements,

            onFirstPage=_pied_de_page,

            onLaterPages=_pied_de_page,
        )

        return buffer.getvalue()

    finally:

        buffer.close()