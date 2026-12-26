# sale/pdf/facture_A5_portrait/theme.py

from __future__ import annotations

from pathlib import Path
from typing import Optional

from django.conf import settings
from reportlab.lib import colors
from reportlab.lib.pagesizes import A5
from reportlab.lib.units import mm

from sale.services.pdf_amount_validation import validate_pdf_amount

# ============================================================
# 1. DIMENSIONS DE LA FACTURE A5 PORTRAIT
# ============================================================

PAGE_SIZE = A5

PAGE_WIDTH, PAGE_HEIGHT = PAGE_SIZE


# ============================================================
# 2. MARGES DE SÉCURITÉ
# ============================================================

MARGIN_LEFT = 10 * mm
MARGIN_RIGHT = 10 * mm
MARGIN_TOP = 10 * mm
MARGIN_BOTTOM = 10 * mm


# ============================================================
# 3. ZONE UTILE D'IMPRESSION
# ============================================================

CONTENT_WIDTH = (
    PAGE_WIDTH
    - MARGIN_LEFT
    - MARGIN_RIGHT
)

CONTENT_HEIGHT = (
    PAGE_HEIGHT
    - MARGIN_TOP
    - MARGIN_BOTTOM
)

CONTENT_LEFT = MARGIN_LEFT

CONTENT_RIGHT = (
    PAGE_WIDTH - MARGIN_RIGHT
)

CONTENT_TOP = (
    PAGE_HEIGHT - MARGIN_TOP
)

CONTENT_BOTTOM = MARGIN_BOTTOM

# ============================================================
# 4. DIMENSIONS GRAPHIQUES
# ============================================================

SECTION_GAP = 3 * mm

# Hauteur réservée au pied de chaque page.
PAGE_FOOTER_HEIGHT = 11 * mm

COLUMN_PADDING = 2 * mm

# Tableau des produits
TABLE_HEADER_HEIGHT = 8 * mm

TABLE_ROW_HEIGHT = 7 * mm

TABLE_ROW_DETAIL_HEIGHT = 9 * mm

# Logo RIO-GOLD
LOGO_WIDTH = 45 * mm

LOGO_HEIGHT = 40 * mm

# QR code
QR_SIZE = 28 * mm

# Position du titre de la facture
RECAP_TITLE_OFFSET = 50 * mm

# Récapitulatif financier
TOTALS_ROW_HEIGHT = 6 * mm

TOTALS_BOTTOM = 48 * mm

# Hauteur minimale du bas de facture
BOTTOM_RESERVED_HEIGHT = 80 * mm

# ============================================================
# 5. COULEURS RIO-GOLD
# ============================================================

BLACK = colors.black
WHITE = colors.white

DARK = colors.HexColor("#2B2B2B")
MID = colors.HexColor("#EAEAEA")
LINE = colors.HexColor("#D0D0D0")
MUTED = colors.HexColor("#6B6B6B")

GOLD = colors.HexColor("#D4AF37")

# Couleurs complémentaires pour les prochains
# composants de la facture.

BRAND_BLACK = colors.HexColor("#141414")

GOLD_DARK = colors.HexColor("#806020")

IVORY = colors.HexColor("#F8F5EE")


# ============================================================
# 6. UTILITAIRES TEXTE
# ============================================================

def safe(value) -> str:
    """
    Convertit une valeur en chaîne de caractères.
    """

    if value is None:
        return ""

    return str(value)


# ============================================================
# 7. FORMATAGE DES MONTANTS FCFA
# ============================================================

def money_fcfa(value) -> str:
    """
    Formate un montant en FCFA sans perdre
    sa précision financière.

    Exemples :
        150000    -> 150 000 FCFA
        150000.50 -> 150 000,50 FCFA
    """

    montant = validate_pdf_amount(
        value,
        "montant_affichage",
    )

    if montant == montant.to_integral_value():

        texte = f"{montant:,.0f}".replace(",", " ")

    else:

        texte = (
            f"{montant:,.2f}"
            .replace(",", " ")
            .replace(".", ",")
        )

    return f"{texte} FCFA"


# ============================================================
# 8. OUTILS GRAPHIQUES REPORTLAB
# ============================================================

def pill(
    c,
    x,
    y,
    w,
    h,
    fill,
    radius=3,
):
    """
    Dessine un rectangle arrondi rempli.

    L'état graphique du canvas est restauré
    après le dessin.
    """

    if w <= 0 or h <= 0:
        return

    radius = max(
        0,
        min(
            radius,
            w / 2,
            h / 2,
        ),
    )

    c.saveState()

    try:
        c.setFillColor(fill)

        c.roundRect(
            x,
            y,
            w,
            h,
            radius,
            stroke=0,
            fill=1,
        )

    finally:
        c.restoreState()


# ============================================================
# 9. GESTION SÉCURISÉE DES LOGOS
# ============================================================

def _logo_path(
    filename: str,
) -> Optional[str]:
    """
    Recherche un logo dans :

        MEDIA_ROOT/logo/

    Sécurité :
        - nom de fichier simple uniquement ;
        - aucun chemin absolu ;
        - aucun chemin parent ;
        - fichier existant et régulier.
    """

    media_root = getattr(
        settings,
        "MEDIA_ROOT",
        None,
    )

    if not media_root:
        return None

    if not filename:
        return None

    filename = str(filename)

    if (
        filename in {".", ".."}
        or "/" in filename
        or "\\" in filename
    ):
        return None

    try:
        logo_dir = (
            Path(media_root)
            / "logo"
        ).resolve()

        logo_path = (
            logo_dir
            / filename
        ).resolve()

        # Empêcher la sortie du dossier logo.
        if logo_path.parent != logo_dir:
            return None

        if not logo_path.is_file():
            return None

        return str(logo_path)

    except (
        OSError,
        RuntimeError,
        ValueError,
        TypeError,
    ):
        return None


# ============================================================
# 10. LOGO DORÉ
# ============================================================

def get_logo_gold() -> Optional[str]:
    """
    MEDIA_ROOT/logo/gold_logo.png
    """

    return _logo_path(
        "gold_logo.png"
    )


# ============================================================
# 11. LOGO NOIR
# ============================================================

def get_logo_noir() -> Optional[str]:
    """
    MEDIA_ROOT/logo/logo_noir.png
    """

    return _logo_path(
        "logo_noir.png"
    )


# ============================================================
# 12. LOGO BLANC
# ============================================================

def get_logo_blanc() -> Optional[str]:
    """
    MEDIA_ROOT/logo/logo_blanc.png
    """

    return _logo_path(
        "logo_blanc.png"
    )


# ============================================================
# 13. EXPORTS PUBLICS
# ============================================================

__all__ = [

    # Dimensions de la page
    "PAGE_SIZE",
    "PAGE_WIDTH",
    "PAGE_HEIGHT",

    # Marges
    "MARGIN_LEFT",
    "MARGIN_RIGHT",
    "MARGIN_TOP",
    "MARGIN_BOTTOM",

    # Zone utile
    "CONTENT_WIDTH",
    "CONTENT_HEIGHT",
    "CONTENT_LEFT",
    "CONTENT_RIGHT",
    "CONTENT_TOP",
    "CONTENT_BOTTOM",

    # Dimensions graphiques
    "SECTION_GAP",
    "COLUMN_PADDING",
    "TABLE_HEADER_HEIGHT",
    "TABLE_ROW_HEIGHT",
    "TABLE_ROW_DETAIL_HEIGHT",
    "QR_SIZE",
    "LOGO_WIDTH",
    "LOGO_HEIGHT",

    # Couleurs
    "BLACK",
    "WHITE",
    "DARK",
    "MID",
    "LINE",
    "MUTED",
    "GOLD",
    "BRAND_BLACK",
    "GOLD_DARK",
    "IVORY",

    # Utilitaires
    "safe",
    "money_fcfa",
    "pill",

    # Logos
    "get_logo_gold",
    "get_logo_noir",
    "get_logo_blanc",

    "RECAP_TITLE_OFFSET",
    "BOTTOM_RESERVED_HEIGHT",
    "TOTALS_ROW_HEIGHT",
    "TOTALS_BOTTOM",
    "PAGE_FOOTER_HEIGHT",
]