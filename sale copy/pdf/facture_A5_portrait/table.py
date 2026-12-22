# sale/pdf/facture_A5_portrait/table.py

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth

from sale.services.pdf_amount_validation import validate_pdf_amount

from .header import _invoice_title, draw_header
from .helpers import etat_label, format_purete
from .theme import (BRAND_BLACK, CONTENT_BOTTOM, CONTENT_LEFT, CONTENT_RIGHT,
                    CONTENT_WIDTH, DARK, GOLD_DARK, IVORY, LINE,
                    RECAP_TITLE_OFFSET, SECTION_GAP, TABLE_HEADER_HEIGHT,
                    TABLE_ROW_DETAIL_HEIGHT, TABLE_ROW_HEIGHT, WHITE,
                    money_fcfa, safe)

# ============================================================
# 1. DIMENSIONS DU TABLEAU
# ============================================================

FIRST_TABLE_OFFSET = 88 * mm

CONTINUATION_TABLE_OFFSET = 55 * mm

CELL_PADDING = 1 * mm

ROW_PADDING = 1.5 * mm

TEXT_LINE_HEIGHT = 3.5 * mm

MIN_FONT_SIZE = 6.5

COLUMN_WIDTHS = {
    "num": 6 * mm,
    "label": 42 * mm,
    "poids": 14 * mm,
    "qty": 8 * mm,
    "prix_gramme": 28 * mm,
    "total": 30 * mm,
}

ZERO = Decimal("0")


# ============================================================
# 2. VALIDATION DES VALEURS NUMÉRIQUES
# ============================================================

def _decimal_value(
    value,
    field,
    *,
    strictly_positive=False,
):
    """
    Valide une quantité, un poids ou un pourcentage.

    Ne limite pas arbitrairement leur précision
    à deux décimales.
    """

    if value is None or isinstance(value, bool):

        raise ValueError(
            f"{field} : valeur obligatoire."
        )

    try:

        result = Decimal(str(value))

    except (
        InvalidOperation,
        ValueError,
        TypeError,
    ) as exc:

        raise ValueError(
            f"{field} : valeur numérique invalide."
        ) from exc

    if not result.is_finite():

        raise ValueError(
            f"{field} : valeur non finie."
        )

    if result < ZERO:

        raise ValueError(
            f"{field} : valeur négative interdite."
        )

    if strictly_positive and result <= ZERO:

        raise ValueError(
            f"{field} : valeur strictement positive attendue."
        )

    return result


# ============================================================
# 3. FORMATAGE DES NOMBRES
# ============================================================

def _format_decimal(value):
    """
    Affiche un nombre sans supprimer
    sa précision significative.

    Exemples :
        2.500  -> 2,5
        1.000  -> 1
        3.125  -> 3,125
    """

    text = format(value, "f")

    if "." in text:

        text = text.rstrip("0").rstrip(".")

    return text.replace(".", ",")


def _money_cell(value):
    """
    Formate un montant sans répéter FCFA.

    La devise est indiquée dans l'en-tête
    du tableau.
    """

    return money_fcfa(value).removesuffix(" FCFA")


# ============================================================
# 4. CALCUL DES COLONNES
# ============================================================

def _build_columns(left, right):
    """
    Calcule les limites de chaque colonne.

    Les colonnes sont proportionnelles
    à la largeur réellement disponible.
    """

    available_width = right - left

    if available_width <= 0:

        raise ValueError(
            "Largeur du tableau invalide."
        )

    reference_width = sum(
        COLUMN_WIDTHS.values()
    )

    ratio = (
        available_width / reference_width
    )

    columns = {}

    x = left

    for name, width in COLUMN_WIDTHS.items():

        actual_width = width * ratio

        columns[name] = {
            "left": x,
            "right": x + actual_width,
            "width": actual_width,
            "center": x + actual_width / 2,
        }

        x += actual_width

    columns["total"]["right"] = right

    return columns


# ============================================================
# 5. RETOUR AUTOMATIQUE À LA LIGNE
# ============================================================

def _wrap_text(
    text,
    font_name,
    font_size,
    max_width,
):
    """
    Découpe le texte selon sa largeur réelle.

    Les mots exceptionnellement longs sont
    également découpés sans perte de caractères.
    """

    text = " ".join(
        safe(text).split()
    )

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
                        "Caractère trop large pour la colonne."
                    )

                lines.append(current)

                current = character

            else:

                current = candidate

    if current:

        lines.append(current)

    return lines


# ============================================================
# 6. AFFICHAGE D'UNE CELLULE
# ============================================================

def _draw_cell(
    c,
    column,
    y,
    text,
    *,
    font_name="Helvetica",
    font_size=7.2,
    color=DARK,
    align="right",
):
    """
    Dessine une cellule sans dépasser
    les limites de sa colonne.

    Les montants financiers ne sont jamais
    tronqués.
    """

    text = safe(text)

    if not text:
        return

    max_width = (
        column["width"]
        - 2 * CELL_PADDING
    )

    size = font_size

    while (
        size > MIN_FONT_SIZE
        and stringWidth(
            text,
            font_name,
            size,
        ) > max_width
    ):

        size = max(
            MIN_FONT_SIZE,
            size - 0.2,
        )

    if stringWidth(
        text,
        font_name,
        size,
    ) > max_width:

        raise ValueError(
            f"Valeur trop large pour la colonne : {text}"
        )

    c.setFillColor(color)

    c.setFont(
        font_name,
        size,
    )

    if align == "center":

        c.drawCentredString(
            column["center"],
            y,
            text,
        )

    elif align == "left":

        c.drawString(
            column["left"] + CELL_PADDING,
            y,
            text,
        )

    else:

        c.drawRightString(
            column["right"] - CELL_PADDING,
            y,
            text,
        )


# ============================================================
# 7. PRÉPARATION DES DONNÉES D'UNE LIGNE
# ============================================================

def _prepare_row(line, columns):
    """
    Prépare les valeurs et calcule la hauteur
    nécessaire avant le dessin.

    Compatible avec les bijoux et les anciennes
    prestations des ventes mixtes.
    """

    if not isinstance(line, dict):

        raise ValueError(
            "Une ligne de facture doit être un dictionnaire."
        )

    line_type = safe(
        line.get("type_ligne") or "bijou"
    ).strip().lower()

    if line_type not in {
        "bijou",
        "prestation",
    }:

        raise ValueError(
            f"Type de ligne inconnu : {line_type}"
        )

    label = safe(
        line.get("label")
    ).strip()

    if not label:

        raise ValueError(
            "La désignation est obligatoire."
        )

    qty = _decimal_value(
        line.get("qty"),
        "quantite",
        strictly_positive=True,
    )

    total = validate_pdf_amount(
        line.get("total"),
        "montant_total_ligne",
    )

    details = []

    reduction = ZERO

    # --------------------------------------------------------
    # BIJOU
    # --------------------------------------------------------

    if line_type == "bijou":

        poids = _decimal_value(
            line.get("poids"),
            "poids_unitaire",
            strictly_positive=True,
        )

        poids_txt = (
            f"{_format_decimal(poids)} g"
        )

        prix = validate_pdf_amount(
            line.get("prix_gramme"),
            "prix_gramme",
        )

        purete = format_purete(
            line.get("purete")
        )

        etat = etat_label(
            line.get("etat")
        )

        pourcentage = _decimal_value(
            line.get(
                "pourcentage_occasion",
                ZERO,
            ),
            "pourcentage_occasion",
        )

        if pourcentage > Decimal("100"):

            raise ValueError(
                "Pourcentage de réduction supérieur à 100."
            )

        reduction = validate_pdf_amount(
            line.get(
                "reduction_occasion",
                ZERO,
            ),
            "reduction_occasion",
        )

        if purete:

            details.append(purete)

        if etat:

            details.append(etat)

        if pourcentage > ZERO:

            details.append(
                f"Réduction : "
                f"{_format_decimal(pourcentage)} %"
            )

    # --------------------------------------------------------
    # ANCIENNE PRESTATION
    # --------------------------------------------------------

    else:

        poids_txt = "-"

        prix = validate_pdf_amount(
            line.get("prix_unitaire"),
            "prix_unitaire_prestation",
        )

        details.append("Prestation")

    # --------------------------------------------------------
    # LARGEUR DE LA DÉSIGNATION
    # --------------------------------------------------------

    label_width = (
        columns["label"]["width"]
        - 2 * CELL_PADDING
    )

    label_lines = _wrap_text(
        label,
        "Helvetica-Bold",
        7.4,
        label_width,
    )

    detail_lines = _wrap_text(
        " • ".join(details),
        "Helvetica",
        6.5,
        label_width,
    )

    text_line_count = (
        len(label_lines)
        + len(detail_lines)
    )

    # Une ligne supplémentaire est réservée
    # pour le montant de la réduction.

    if reduction > ZERO:

        text_line_count += 1

    row_height = (
        2 * ROW_PADDING
        + text_line_count * TEXT_LINE_HEIGHT
    )

    minimum_height = (
        TABLE_ROW_DETAIL_HEIGHT
        if detail_lines
        else TABLE_ROW_HEIGHT
    )

    row_height = max(
        row_height,
        minimum_height,
    )

    return {
        "type_ligne": line_type,
        "label_lines": label_lines,
        "detail_lines": detail_lines,
        "poids": poids_txt,
        "qty": _format_decimal(qty),
        "prix": _money_cell(prix),
        "total": _money_cell(total),
        "reduction": reduction,
        "height": row_height,
    }


# ============================================================
# 8. EN-TÊTE DU TABLEAU
# ============================================================

def draw_table_header(
    c,
    left,
    right,
    y_top,
    *,
    has_services=False,
):
    """
    Dessine l'en-tête du tableau.

    La devise FCFA est indiquée une seule fois.
    """

    columns = _build_columns(
        left,
        right,
    )

    c.saveState()

    try:

        c.setFillColor(BRAND_BLACK)

        c.roundRect(
            left,
            y_top - TABLE_HEADER_HEIGHT,
            right - left,
            TABLE_HEADER_HEIGHT,
            1.2 * mm,
            stroke=0,
            fill=1,
        )

        y = y_top - 3 * mm

        headings = {
            "num": "#",
            "label": "DÉSIGNATION",
            "poids": "POIDS",
            "qty": "QTÉ",
            "prix_gramme": (
                "PRIX/G OU U."
                if has_services
                else "PRIX/G"
            ),
            "total": "TOTAL",
        }

        for key, title in headings.items():

            _draw_cell(
                c,
                columns[key],
                y,
                title,
                font_name="Helvetica-Bold",
                font_size=7,
                color=WHITE,
                align=(
                    "left"
                    if key == "label"
                    else "center"
                ),
            )

        c.setFillColor(WHITE)

        c.setFont(
            "Helvetica",
            6.5,
        )

        c.drawRightString(
            right - CELL_PADDING,
            y_top - 6 * mm,
            "Montants en FCFA",
        )

    finally:

        c.restoreState()

    return columns


# ============================================================
# 9. DESSIN D'UNE LIGNE PRÉPARÉE
# ============================================================

def _draw_prepared_row(
    c,
    columns,
    left,
    right,
    y_top,
    index,
    prepared,
):
    """
    Dessine une ligne dans un rectangle
    dont la hauteur est déjà calculée.
    """

    row_height = prepared["height"]

    y_bottom = (
        y_top - row_height
    )

    first_y = (
        y_top
        - ROW_PADDING
        - 7.4
    )

    c.saveState()

    try:

        # ----------------------------------------------------
        # FOND ALTERNÉ
        # ----------------------------------------------------

        c.setFillColor(
            IVORY
            if index % 2 == 0
            else WHITE
        )

        c.rect(
            left,
            y_bottom,
            right - left,
            row_height,
            stroke=0,
            fill=1,
        )

        # ----------------------------------------------------
        # NUMÉRO
        # ----------------------------------------------------

        _draw_cell(
            c,
            columns["num"],
            first_y,
            str(index),
            font_size=7,
            align="center",
        )

        # ----------------------------------------------------
        # DÉSIGNATION
        # ----------------------------------------------------

        text_y = first_y

        for text in prepared["label_lines"]:

            _draw_cell(
                c,
                columns["label"],
                text_y,
                text,
                font_name="Helvetica-Bold",
                font_size=7.4,
                align="left",
            )

            text_y -= TEXT_LINE_HEIGHT

        # ----------------------------------------------------
        # PURETÉ / ÉTAT / RÉDUCTION
        # ----------------------------------------------------

        for text in prepared["detail_lines"]:

            _draw_cell(
                c,
                columns["label"],
                text_y,
                text,
                font_size=6.5,
                color=GOLD_DARK,
                align="left",
            )

            text_y -= TEXT_LINE_HEIGHT

        # ----------------------------------------------------
        # POIDS
        # ----------------------------------------------------

        _draw_cell(
            c,
            columns["poids"],
            first_y,
            prepared["poids"],
        )

        # ----------------------------------------------------
        # QUANTITÉ
        # ----------------------------------------------------

        _draw_cell(
            c,
            columns["qty"],
            first_y,
            prepared["qty"],
        )

        # ----------------------------------------------------
        # PRIX
        # ----------------------------------------------------

        _draw_cell(
            c,
            columns["prix_gramme"],
            first_y,
            prepared["prix"],
        )

        # ----------------------------------------------------
        # TOTAL
        # ----------------------------------------------------

        _draw_cell(
            c,
            columns["total"],
            first_y,
            prepared["total"],
            font_name="Helvetica-Bold",
        )

        # ----------------------------------------------------
        # MONTANT DE LA RÉDUCTION
        # ----------------------------------------------------

        if prepared["reduction"] > ZERO:

            c.setFillColor(GOLD_DARK)

            c.setFont(
                "Helvetica",
                6.5,
            )

            reduction_text = (
                "Remise : "
                + _money_cell(
                    prepared["reduction"]
                )
            )

            available_width = (
                right - left
                - 2 * CELL_PADDING
            )

            if stringWidth(
                reduction_text,
                "Helvetica",
                6.5,
            ) > available_width:

                raise ValueError(
                    "Montant de réduction trop large."
                )

            c.drawRightString(
                right - CELL_PADDING,
                text_y,
                reduction_text,
            )

        # ----------------------------------------------------
        # SÉPARATEUR
        # ----------------------------------------------------

        c.setStrokeColor(LINE)

        c.setLineWidth(0.3)

        c.line(
            left,
            y_bottom,
            right,
            y_bottom,
        )

    finally:

        c.restoreState()

    return row_height


# ============================================================
# 10. FONCTION PUBLIQUE DE DESSIN
# ============================================================

def draw_product_row(
    c,
    cols,
    left,
    right,
    yrow,
    index,
    line,
):
    """
    Dessine une ligne de facture.

    yrow représente désormais le bord supérieur
    de la ligne.
    """

    prepared = _prepare_row(
        line,
        cols,
    )

    return _draw_prepared_row(
        c,
        cols,
        left,
        right,
        yrow,
        index,
        prepared,
    )


# ============================================================
# 11. EN-TÊTE DES PAGES DE CONTINUATION
# ============================================================

def _draw_continuation_header(
    c,
    w,
    h,
    data,
    page_number,
):
    """
    Dessine une page de continuation.

    Conserve le véritable type de document :
    facture ou proforma.
    """

    draw_header(
        c,
        w,
        h,
        data,
    )

    title = _invoice_title(data)

    invoice_no = safe(
        data.get("invoice_no")
    ).strip()

    title = (
        f"{title} {invoice_no} - SUITE"
    ).strip()

    page_label = (
        f"Page {page_number}"
    )

    page_width = stringWidth(
        page_label,
        "Helvetica",
        7.5,
    )

    title_width = (
        CONTENT_WIDTH
        - page_width
        - SECTION_GAP
    )

    title_lines = _wrap_text(
        title,
        "Helvetica-Bold",
        8,
        title_width,
    )

    y = (
        h - RECAP_TITLE_OFFSET
    )

    c.saveState()

    try:

        c.setFillColor(DARK)

        c.setFont(
            "Helvetica",
            7.5,
        )

        c.drawRightString(
            CONTENT_RIGHT,
            y,
            page_label,
        )

        c.setFont(
            "Helvetica-Bold",
            8,
        )

        for text in title_lines:

            c.drawString(
                CONTENT_LEFT,
                y,
                text,
            )

            y -= TEXT_LINE_HEIGHT

    finally:

        c.restoreState()

    # Le tableau descend automatiquement
    # si le titre occupe plusieurs lignes.

    return min(
        h - CONTINUATION_TABLE_OFFSET,
        y - SECTION_GAP,
    )


# ============================================================
# 12. PAGINATION AUTOMATIQUE
# ============================================================

def draw_lines_paginated(
    c,
    w,
    h,
    data,
):
    """
    Dessine toutes les lignes de facture.

    Retourne :
        - la limite inférieure du tableau ;
        - le numéro de la dernière page.

    builder.py décide ensuite si les totaux
    peuvent être placés sur la même page.
    """

    lines = data.get("lines") or []

    if not isinstance(
        lines,
        (list, tuple),
    ):

        raise ValueError(
            "Les lignes doivent être une liste."
        )

    left = CONTENT_LEFT

    right = CONTENT_RIGHT

    columns = _build_columns(
        left,
        right,
    )

    # --------------------------------------------------------
    # PRÉPARATION AVANT DESSIN
    # --------------------------------------------------------

    prepared_rows = [
        _prepare_row(line, columns)
        for line in lines
    ]

    has_services = any(
        row["type_ligne"] == "prestation"
        for row in prepared_rows
    )

    # --------------------------------------------------------
    # PREMIÈRE PAGE
    # --------------------------------------------------------

    page_number = 1

    y_table_top = (
        h - FIRST_TABLE_OFFSET
    )

    minimum_y = (
        CONTENT_BOTTOM
        + SECTION_GAP
    )

    columns = draw_table_header(
        c,
        left,
        right,
        y_table_top,
        has_services=has_services,
    )

    yrow = (
        y_table_top
        - TABLE_HEADER_HEIGHT
    )

    # --------------------------------------------------------
    # DESSIN ET PAGINATION
    # --------------------------------------------------------

    for index, prepared in enumerate(
        prepared_rows,
        start=1,
    ):

        row_height = prepared["height"]

        if yrow - row_height < minimum_y:

            c.showPage()

            page_number += 1

            y_table_top = (
                _draw_continuation_header(
                    c,
                    w,
                    h,
                    data,
                    page_number,
                )
            )

            columns = draw_table_header(
                c,
                left,
                right,
                y_table_top,
                has_services=has_services,
            )

            yrow = (
                y_table_top
                - TABLE_HEADER_HEIGHT
            )

        # Une ligne exceptionnellement longue
        # ne doit jamais sortir de la page.

        if yrow - row_height < minimum_y:

            raise ValueError(
                f"La ligne {index} dépasse "
                "la hauteur disponible d'une page A5."
            )

        actual_height = _draw_prepared_row(
            c,
            columns,
            left,
            right,
            yrow,
            index,
            prepared,
        )

        yrow -= actual_height

    return (
        yrow,
        page_number,
    )