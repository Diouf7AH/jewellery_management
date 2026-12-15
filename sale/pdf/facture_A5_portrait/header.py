# sale/pdf/facture_A5_portrait/header.py

from __future__ import annotations

from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth

from .theme import (BRAND_BLACK, CONTENT_LEFT, CONTENT_RIGHT, CONTENT_TOP,
                    CONTENT_WIDTH, DARK, GOLD, GOLD_DARK, LINE, LOGO_HEIGHT,
                    LOGO_WIDTH, RECAP_TITLE_OFFSET, SECTION_GAP, WHITE,
                    get_logo_gold, safe)

# ============================================================
# 1. CONSTANTES DE POSITIONNEMENT
# ============================================================

INVOICE_TITLE_OFFSET = RECAP_TITLE_OFFSET

INVOICE_DATE_OFFSET = 7 * mm

INVOICE_SEPARATOR_OFFSET = 10 * mm

CLIENT_VENDOR_OFFSET = 63 * mm

CLIENT_VENDOR_GAP = 6 * mm

CONTACT_LINE_HEIGHT = 4.3 * mm


# ============================================================
# 2. HELPERS D'AFFICHAGE
# ============================================================

def _fit_text(
    text,
    font_name,
    font_size,
    max_width,
):
    """
    Limite un texte à la largeur disponible.

    La largeur est calculée en points ReportLab
    et non en nombre de caractères.
    """

    text = " ".join(
        safe(text).split()
    )

    if not text or max_width <= 0:
        return ""

    if stringWidth(
        text,
        font_name,
        font_size,
    ) <= max_width:

        return text

    suffix = "..."

    if stringWidth(
        suffix,
        font_name,
        font_size,
    ) > max_width:

        return ""

    while text and stringWidth(
        text + suffix,
        font_name,
        font_size,
    ) > max_width:

        text = text[:-1]

    return (
        text.rstrip() + suffix
        if text
        else ""
    )


def _draw_fitted_text(
    c,
    text,
    x,
    y,
    max_width,
    *,
    font_name="Helvetica",
    font_size=9,
    min_font_size=7,
    color=DARK,
    align="left",
):
    """
    Dessine un texte dans une largeur maximale.

    Ordre :
        1. Taille normale.
        2. Réduction progressive de la police.
        3. Troncature si nécessaire.
    """

    text = " ".join(
        safe(text).split()
    )

    if not text or max_width <= 0:
        return

    size = font_size

    while (
        size > min_font_size
        and stringWidth(
            text,
            font_name,
            size,
        ) > max_width
    ):

        size = max(
            min_font_size,
            size - 0.5,
        )

    display_text = _fit_text(
        text,
        font_name,
        size,
        max_width,
    )

    c.setFillColor(color)

    c.setFont(
        font_name,
        size,
    )

    if align == "right":

        c.drawRightString(
            x,
            y,
            display_text,
        )

    else:

        c.drawString(
            x,
            y,
            display_text,
        )


# ============================================================
# 3. FORMATAGE DU TÉLÉPHONE
# ============================================================

def _phone_display(value):
    """
    Formate un téléphone pour son affichage.

    Ne modifie pas la valeur enregistrée
    dans la base de données.

    Préserve les indicatifs internationaux.
    """

    phone = safe(value).strip()

    if not phone:
        return ""

    normalized = "".join(
        character
        for character in phone
        if character not in " ()-."
    )

    # Numéro international déjà renseigné.
    if normalized.startswith("+"):
        return phone

    # Indicatif international commençant par 00.
    if normalized.startswith("00"):
        return f"+{normalized[2:]}"

    # Numéro sénégalais avec indicatif sans +.
    if (
        normalized.startswith("221")
        and len(normalized) == 12
        and normalized.isascii()
        and normalized.isdigit()
    ):

        return f"+{normalized}"

    # Numéro sénégalais local.
    if (
        len(normalized) == 9
        and normalized.isascii()
        and normalized.isdigit()
    ):

        return f"(+221) {phone}"

    # Préserver les anciennes valeurs
    # sans inventer un indicatif.
    return phone


# ============================================================
# 4. TITRE DE LA FACTURE
# ============================================================

def _invoice_title(data):
    """
    Détermine le titre affiché dans le PDF.

    Le champ title est prioritaire car il contient
    le libellé destiné à l'affichage.
    """

    title = safe(
        data.get("title")
    ).strip().upper()

    invoice_type = safe(
        data.get("invoice_type")
    ).strip().upper()

    if title in {
        "FACTURE",
        "FACTURE PROFORMA",
    }:

        return title

    if invoice_type in {
        "PROFORMA",
        "FACTURE PROFORMA",
    }:

        return "FACTURE PROFORMA"

    return "FACTURE"


# ============================================================
# 5. AFFICHAGE DES COORDONNÉES
# ============================================================

def _draw_contact_line(
    c,
    label,
    value,
    x,
    y,
    max_width,
):
    """
    Dessine une coordonnée avec son libellé.

    Exemple :
        Tél. : +221 77 806 05 05
    """

    value = safe(value).strip()

    if not value:
        return y

    label_font = "Helvetica-Bold"

    label_size = 8

    label_width = stringWidth(
        label,
        label_font,
        label_size,
    )

    gap = 2 * mm

    value_x = (
        x
        + label_width
        + gap
    )

    value_width = (
        max_width
        - label_width
        - gap
    )

    if value_width <= 0:
        return y

    c.setFillColor(DARK)

    c.setFont(
        label_font,
        label_size,
    )

    c.drawString(
        x,
        y,
        label,
    )

    _draw_fitted_text(
        c,
        value,
        value_x,
        y,
        value_width,
        font_size=8,
        min_font_size=7,
    )

    return y - CONTACT_LINE_HEIGHT


# ============================================================
# 6. EN-TÊTE DE LA BIJOUTERIE
# ============================================================

def draw_header(c, w, h, data):
    """
    Dessine :
        - fond blanc ;
        - logo Rio-Gold ;
        - nom de la bijouterie ;
        - téléphone ;
        - adresse ;
        - NINEA.

    Respecte les marges définies dans theme.py.
    """

    c.saveState()

    try:

        # ----------------------------------------------------
        # FOND BLANC
        # ----------------------------------------------------

        c.setFillColor(WHITE)

        c.rect(
            0,
            0,
            w,
            h,
            stroke=0,
            fill=1,
        )

        # ----------------------------------------------------
        # LOGO
        # ----------------------------------------------------

        logo_x = CONTENT_LEFT

        logo_y = (
            CONTENT_TOP
            - LOGO_HEIGHT
        )

        logo_path = get_logo_gold()

        if logo_path:

            c.drawImage(
                logo_path,
                logo_x,
                logo_y,
                width=LOGO_WIDTH,
                height=LOGO_HEIGHT,
                preserveAspectRatio=True,
                anchor="c",
                mask="auto",
            )

        else:

            # Affichage de secours si le logo
            # est absent du dossier MEDIA_ROOT.

            _draw_fitted_text(
                c,
                "RIO-GOLD",
                logo_x,
                CONTENT_TOP - 12 * mm,
                LOGO_WIDTH,
                font_name="Helvetica-Bold",
                font_size=13,
                min_font_size=9,
                color=GOLD_DARK,
            )

        # ----------------------------------------------------
        # ZONE DES INFORMATIONS
        # ----------------------------------------------------

        info_x = (
            CONTENT_LEFT
            + LOGO_WIDTH
            + SECTION_GAP
        )

        info_width = (
            CONTENT_RIGHT
            - info_x
        )

        shop_name = safe(
            data.get("shop_name")
            or "RIO-GOLD"
        ).strip()

        if shop_name.lower().startswith(
            "bijouterie"
        ):

            display_name = shop_name

        else:

            display_name = (
                f"Bijouterie {shop_name}"
            )

        # ----------------------------------------------------
        # NOM DE LA BIJOUTERIE
        # ----------------------------------------------------

        name_y = (
            CONTENT_TOP
            - 5 * mm
        )

        _draw_fitted_text(
            c,
            display_name,
            info_x,
            name_y,
            info_width,
            font_name="Helvetica-Bold",
            font_size=13,
            min_font_size=9,
            color=GOLD_DARK,
        )

        # ----------------------------------------------------
        # LIGNE DORÉE
        # ----------------------------------------------------

        separator_y = (
            name_y
            - 3 * mm
        )

        c.setStrokeColor(GOLD)

        c.setLineWidth(0.9)

        c.line(
            info_x,
            separator_y,
            CONTENT_RIGHT,
            separator_y,
        )

        # ----------------------------------------------------
        # COORDONNÉES
        # ----------------------------------------------------

        y = (
            separator_y
            - 5 * mm
        )

        y = _draw_contact_line(
            c,
            "Tél. :",
            _phone_display(
                data.get("shop_phone")
            ),
            info_x,
            y,
            info_width,
        )

        y = _draw_contact_line(
            c,
            "Adresse :",
            data.get("shop_address"),
            info_x,
            y,
            info_width,
        )

        _draw_contact_line(
            c,
            "NINEA :",
            data.get("shop_ninea"),
            info_x,
            y,
            info_width,
        )

    finally:

        c.restoreState()


# ============================================================
# 7. INFORMATIONS DE LA FACTURE
# ============================================================

def draw_invoice_info(c, w, h, data):
    """
    Affiche :
        - type de facture ;
        - numéro ;
        - date ;
        - séparateur.
    """

    c.saveState()

    try:

        top = (
            h
            - INVOICE_TITLE_OFFSET
        )

        invoice_title = _invoice_title(
            data
        )

        invoice_no = safe(
            data.get("invoice_no")
        ).strip()

        date_value = safe(
            data.get("date")
        ).strip()

        # ----------------------------------------------------
        # RÉPARTITION DE LA LARGEUR
        # ----------------------------------------------------

        available_width = (
            CONTENT_WIDTH
            - SECTION_GAP
        )

        title_width = (
            available_width * 0.52
        )

        number_width = (
            available_width - title_width
        )

        # ----------------------------------------------------
        # TITRE
        # ----------------------------------------------------

        title_size = (
            13
            if invoice_title == "FACTURE PROFORMA"
            else 17
        )

        _draw_fitted_text(
            c,
            invoice_title,
            CONTENT_LEFT,
            top,
            title_width,
            font_name="Helvetica-Bold",
            font_size=title_size,
            min_font_size=10,
            color=BRAND_BLACK,
        )

        # ----------------------------------------------------
        # NUMÉRO DE FACTURE
        # ----------------------------------------------------

        if invoice_no:

            _draw_fitted_text(
                c,
                f"N° {invoice_no}",
                CONTENT_RIGHT,
                top,
                number_width,
                font_name="Helvetica-Bold",
                font_size=9,
                min_font_size=7,
                color=DARK,
                align="right",
            )

        # ----------------------------------------------------
        # DATE
        # ----------------------------------------------------

        date_y = (
            top
            - INVOICE_DATE_OFFSET
        )

        _draw_fitted_text(
            c,
            "Date",
            CONTENT_LEFT,
            date_y,
            title_width,
            font_name="Helvetica-Bold",
            font_size=8,
            min_font_size=8,
        )

        _draw_fitted_text(
            c,
            date_value,
            CONTENT_RIGHT,
            date_y,
            number_width,
            font_size=8,
            min_font_size=7,
            align="right",
        )

        # ----------------------------------------------------
        # SÉPARATEUR
        # ----------------------------------------------------

        separator_y = (
            top
            - INVOICE_SEPARATOR_OFFSET
        )

        c.setStrokeColor(LINE)

        c.setLineWidth(0.6)

        c.line(
            CONTENT_LEFT,
            separator_y,
            CONTENT_RIGHT,
            separator_y,
        )

    finally:

        c.restoreState()


# ============================================================
# 8. INFORMATIONS CLIENT ET VENDEUR
# ============================================================

def draw_client_vendor(c, w, h, data):
    """
    Affiche le client et le vendeur dans
    deux colonnes proportionnelles.

    Aucun changement des informations
    enregistrées dans Django.
    """

    c.saveState()

    try:

        y_title = (
            h
            - CLIENT_VENDOR_OFFSET
        )

        # ----------------------------------------------------
        # DIMENSIONS DES COLONNES
        # ----------------------------------------------------

        available_width = (
            CONTENT_WIDTH
            - CLIENT_VENDOR_GAP
        )

        left_width = (
            available_width * 0.55
        )

        right_width = (
            available_width - left_width
        )

        left_x = CONTENT_LEFT

        right_x = (
            left_x
            + left_width
            + CLIENT_VENDOR_GAP
        )

        # ----------------------------------------------------
        # TITRE CLIENT
        # ----------------------------------------------------

        _draw_fitted_text(
            c,
            "CLIENT",
            left_x,
            y_title,
            left_width,
            font_name="Helvetica-Bold",
            font_size=9.5,
            min_font_size=9.5,
            color=GOLD_DARK,
        )

        # ----------------------------------------------------
        # NOM DU CLIENT
        # ----------------------------------------------------

        client_name = safe(
            data.get("client_name")
            or "Client non renseigné"
        )

        _draw_fitted_text(
            c,
            client_name,
            left_x,
            y_title - 6 * mm,
            left_width,
            font_name="Helvetica-Bold",
            font_size=9,
            min_font_size=7.5,
        )

        # ----------------------------------------------------
        # TÉLÉPHONE DU CLIENT
        # ----------------------------------------------------

        client_phone = _phone_display(
            data.get("client_phone")
        )

        if client_phone:

            _draw_fitted_text(
                c,
                f"Tél. : {client_phone}",
                left_x,
                y_title - 11 * mm,
                left_width,
                font_size=8,
                min_font_size=7,
            )

        # ----------------------------------------------------
        # ADRESSE DU CLIENT
        # ----------------------------------------------------

        client_address = safe(
            data.get("client_address")
        ).strip()

        if client_address:

            address_offset = (
                16 * mm
                if client_phone
                else 11 * mm
            )

            _draw_fitted_text(
                c,
                f"Adresse : {client_address}",
                left_x,
                y_title - address_offset,
                left_width,
                font_size=8,
                min_font_size=7,
            )

        # ----------------------------------------------------
        # TITRE VENDEUR
        # ----------------------------------------------------

        _draw_fitted_text(
            c,
            "VENDEUR",
            right_x,
            y_title,
            right_width,
            font_name="Helvetica-Bold",
            font_size=9.5,
            min_font_size=9.5,
            color=GOLD_DARK,
        )

        # ----------------------------------------------------
        # NOM DU VENDEUR
        # ----------------------------------------------------

        vendor_name = safe(
            data.get("vendor")
            or "-"
        )

        _draw_fitted_text(
            c,
            vendor_name,
            right_x,
            y_title - 6 * mm,
            right_width,
            font_name="Helvetica-Bold",
            font_size=9,
            min_font_size=7.5,
        )

        # ----------------------------------------------------
        # NUMÉRO DE VENTE
        # ----------------------------------------------------

        sale_no = safe(
            data.get("sale_no")
        ).strip()

        if sale_no:

            _draw_fitted_text(
                c,
                f"Vente : {sale_no}",
                right_x,
                y_title - 11 * mm,
                right_width,
                font_size=8,
                min_font_size=7,
            )

    finally:

        c.restoreState()