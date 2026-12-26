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

HEADER_GAP = 5 * mm

CLIENT_LINE_HEIGHT = 4 * mm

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

def _wrap_header_text(
    text,
    font_name,
    font_size,
    max_width,
):
    """
    Retour automatique à la ligne sans troncature.
    """

    text = " ".join(safe(text).split())

    if not text:
        return []

    if max_width <= 0:
        raise ValueError(
            "Largeur de texte invalide."
        )

    lines = []
    current = ""

    for word in text.split():

        candidate = (
            f"{current} {word}"
            if current
            else word
        )

        if stringWidth(
            candidate,
            font_name,
            font_size,
        ) <= max_width:

            current = candidate
            continue

        if current:
            lines.append(current)
            current = ""

        for character in word:

            candidate = current + character

            if stringWidth(
                candidate,
                font_name,
                font_size,
            ) > max_width:

                if not current:
                    raise ValueError(
                        "Largeur insuffisante."
                    )

                lines.append(current)
                current = character

            else:
                current = candidate

    if current:
        lines.append(current)

    return lines


def _shop_contacts(data):
    """
    Informations légales et coordonnées.
    """

    return [
        (
            "Tél. :",
            _phone_display(data.get("shop_phone")),
        ),
        (
            "Adresse :",
            data.get("shop_address"),
        ),
        (
            "NINEA :",
            data.get("shop_ninea"),
        ),
        (
            "RCCM :",
            data.get("shop_rccm"),
        ),
        (
            "Lieu d'immatriculation :",
            data.get("shop_rccm_location"),
        ),
    ]


def _contact_lines(label, value, max_width):

    value = safe(value).strip()

    if not value:
        return []

    return _wrap_header_text(
        f"{label} {value}",
        "Helvetica",
        8,
        max_width,
    )


def header_bottom(data):
    """
    Calcule la limite inférieure de l'en-tête.
    """

    info_width = (
        CONTENT_WIDTH
        - LOGO_WIDTH
        - SECTION_GAP
    )

    y = CONTENT_TOP - 13 * mm

    for label, value in _shop_contacts(data):

        lines = _contact_lines(
            label,
            value,
            info_width,
        )

        y -= len(lines) * CONTACT_LINE_HEIGHT

    return min(
        CONTENT_TOP - LOGO_HEIGHT,
        y,
    )


def invoice_title_y(data):

    return header_bottom(data) - HEADER_GAP


def _invoice_number_lines(data):

    invoice_no = safe(
        data.get("invoice_no")
    ).strip()

    if not invoice_no:
        return []

    return _wrap_header_text(
        f"N° {invoice_no}",
        "Helvetica-Bold",
        9,
        (CONTENT_WIDTH - SECTION_GAP) * 0.60,
    )


def invoice_date_y(data):

    number_lines = _invoice_number_lines(data)

    extra_height = (
        max(0, len(number_lines) - 1)
        * CONTACT_LINE_HEIGHT
    )

    return (
        invoice_title_y(data)
        - INVOICE_DATE_OFFSET
        - extra_height
    )


def client_vendor_title_y(data):

    return invoice_date_y(data) - 8 * mm


def _client_vendor_lines(data):

    available_width = (
        CONTENT_WIDTH - CLIENT_VENDOR_GAP
    )

    left_width = available_width * 0.55

    right_width = available_width - left_width

    client_name = safe(
        data.get("client_name")
        or "Client non renseigné"
    )

    client_phone = _phone_display(
        data.get("client_phone")
    )

    client_address = safe(
        data.get("client_address")
    ).strip()

    vendor_name = safe(
        data.get("vendor")
        or "Non renseigné"
    )

    client_lines = _wrap_header_text(
        client_name,
        "Helvetica-Bold",
        9,
        left_width,
    )

    if client_phone:

        client_lines.extend(
            _wrap_header_text(
                f"Tél. : {client_phone}",
                "Helvetica",
                8,
                left_width,
            )
        )

    if client_address:

        client_lines.extend(
            _wrap_header_text(
                f"Adresse : {client_address}",
                "Helvetica",
                8,
                left_width,
            )
        )

    vendor_lines = _wrap_header_text(
        vendor_name,
        "Helvetica-Bold",
        9,
        right_width,
    )

    return client_lines, vendor_lines


def first_table_top(data):
    """
    Position dynamique du tableau des produits.
    """

    client_lines, vendor_lines = (
        _client_vendor_lines(data)
    )

    line_count = max(
        len(client_lines),
        len(vendor_lines),
        1,
    )

    return (
        client_vendor_title_y(data)
        - 6 * mm
        - (line_count - 1) * CLIENT_LINE_HEIGHT
        - SECTION_GAP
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
    Affiche les coordonnées sans supprimer
    les informations légales.
    """

    lines = _contact_lines(
        label,
        value,
        max_width,
    )

    c.setFillColor(DARK)
    c.setFont("Helvetica", 8)

    for text in lines:

        c.drawString(
            x,
            y,
            text,
        )

        y -= CONTACT_LINE_HEIGHT

    return y
# ============================================================
# 6. EN-TÊTE DE LA BIJOUTERIE
# ============================================================

def draw_header(c, w, h, data):
    """
    En-tête officiel RIO-GOLD.

    - Logo
    - Nom de la bijouterie
    - Téléphone
    - Adresse
    - NINEA
    - RCCM
    - Lieu d'immatriculation
    """

    c.saveState()

    try:

        # ====================================================
        # FOND BLANC
        # ====================================================

        c.setFillColor(WHITE)

        c.rect(
            0,
            0,
            w,
            h,
            stroke=0,
            fill=1,
        )

        # ====================================================
        # LOGO
        # ====================================================

        logo_x = CONTENT_LEFT

        logo_y = (
            CONTENT_TOP - LOGO_HEIGHT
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

        # ====================================================
        # ZONE DES INFORMATIONS
        # ====================================================

        info_x = (
            CONTENT_LEFT
            + LOGO_WIDTH
            + SECTION_GAP
        )

        info_width = (
            CONTENT_RIGHT - info_x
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

        # ====================================================
        # NOM DE LA BIJOUTERIE
        # ====================================================

        name_y = CONTENT_TOP - 5 * mm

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

        # ====================================================
        # LIGNE DORÉE
        # ====================================================

        separator_y = name_y - 3 * mm

        c.setStrokeColor(GOLD)
        c.setLineWidth(0.9)

        c.line(
            info_x,
            separator_y,
            CONTENT_RIGHT,
            separator_y,
        )

        # ====================================================
        # COORDONNÉES ET INFORMATIONS LÉGALES
        # ====================================================

        y = separator_y - 5 * mm

        for label, value in _shop_contacts(data):

            y = _draw_contact_line(
                c,
                label,
                value,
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
    Affiche le type de document,
    le numéro complet et la date.
    """

    c.saveState()

    try:

        top = invoice_title_y(data)

        invoice_title = _invoice_title(data)

        date_value = safe(
            data.get("date")
        ).strip()

        # ====================================================
        # LARGEURS DISPONIBLES
        # ====================================================

        available_width = (
            CONTENT_WIDTH - SECTION_GAP
        )

        title_width = available_width * 0.40

        number_width = available_width * 0.60

        # ====================================================
        # TITRE
        # ====================================================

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
            min_font_size=8,
            color=BRAND_BLACK,
        )

        # ====================================================
        # NUMÉRO COMPLET DE FACTURE
        # ====================================================

        c.setFillColor(DARK)
        c.setFont("Helvetica-Bold", 9)

        number_y = top

        for text in _invoice_number_lines(data):

            c.drawRightString(
                CONTENT_RIGHT,
                number_y,
                text,
            )

            number_y -= CONTACT_LINE_HEIGHT

        # ====================================================
        # DATE D'ÉMISSION
        # ====================================================

        date_y = invoice_date_y(data)

        _draw_fitted_text(
            c,
            "Date d'émission",
            CONTENT_LEFT,
            date_y,
            title_width,
            font_name="Helvetica-Bold",
            font_size=8,
            min_font_size=7,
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

        # ====================================================
        # SÉPARATEUR
        # ====================================================

        separator_y = date_y - 3 * mm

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
    Affiche les informations du client
    et uniquement le nom du vendeur.

    Le numéro interne de vente
    n'est pas affiché sur la facture.
    """

    c.saveState()

    try:

        y_title = client_vendor_title_y(data)

        # ====================================================
        # DIMENSIONS DES COLONNES
        # ====================================================

        available_width = (
            CONTENT_WIDTH - CLIENT_VENDOR_GAP
        )

        left_width = available_width * 0.55

        right_width = available_width - left_width

        left_x = CONTENT_LEFT

        right_x = (
            left_x
            + left_width
            + CLIENT_VENDOR_GAP
        )

        # ====================================================
        # TITRE CLIENT
        # ====================================================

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

        # ====================================================
        # TITRE VENDEUR
        # ====================================================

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

        # ====================================================
        # DONNÉES CLIENT ET VENDEUR
        # ====================================================

        client_lines, vendor_lines = (
            _client_vendor_lines(data)
        )

        client_name = safe(
            data.get("client_name")
            or "Client non renseigné"
        )

        client_name_lines = _wrap_header_text(
            client_name,
            "Helvetica-Bold",
            9,
            left_width,
        )

        # ====================================================
        # INFORMATIONS CLIENT
        # ====================================================

        y = y_title - 6 * mm

        c.setFillColor(DARK)

        for index, text in enumerate(client_lines):

            if index < len(client_name_lines):

                c.setFont(
                    "Helvetica-Bold",
                    9,
                )

            else:

                c.setFont(
                    "Helvetica",
                    8,
                )

            c.drawString(
                left_x,
                y,
                text,
            )

            y -= CLIENT_LINE_HEIGHT

        # ====================================================
        # INFORMATIONS VENDEUR
        # ====================================================

        y = y_title - 6 * mm

        c.setFont(
            "Helvetica-Bold",
            9,
        )

        for text in vendor_lines:

            c.drawString(
                right_x,
                y,
                text,
            )

            y -= CLIENT_LINE_HEIGHT

    finally:

        c.restoreState()