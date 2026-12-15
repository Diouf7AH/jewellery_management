# sale/pdf/facture_A5_portrait/builder.py

from __future__ import annotations

from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

from .bottom import draw_invoice_bottom
from .header import draw_client_vendor, draw_header, draw_invoice_info
from .table import draw_lines_paginated
from .theme import (BOTTOM_RESERVED_HEIGHT, CONTENT_LEFT, CONTENT_RIGHT, DARK,
                    PAGE_HEIGHT, PAGE_SIZE, PAGE_WIDTH, RECAP_TITLE_OFFSET,
                    SECTION_GAP, safe)

# ============================================================
# 1. FORMAT DE LA FACTURE
# ============================================================

# Alias conservé pour la compatibilité.
PAGE = PAGE_SIZE


# ============================================================
# 2. EN-TÊTE DE LA PREMIÈRE PAGE
# ============================================================

def _draw_first_page_header(
    c,
    w,
    h,
    data: dict,
) -> None:
    """
    Dessine les informations principales
    de la première page.
    """

    draw_header(
        c,
        w,
        h,
        data,
    )

    draw_invoice_info(
        c,
        w,
        h,
        data,
    )

    draw_client_vendor(
        c,
        w,
        h,
        data,
    )


# ============================================================
# 3. EN-TÊTE DE LA PAGE RÉCAPITULATIVE
# ============================================================

def _draw_recap_header(
    c,
    w,
    h,
    data: dict,
    page_number: int,
) -> None:
    """
    Dessine l'en-tête d'une page
    récapitulative.

    Compatible avec :
        - facture proforma ;
        - facture définitive.
    """

    draw_header(
        c,
        w,
        h,
        data,
    )

    title = (
        safe(data.get("title")).strip()
        or "FACTURE"
    )

    invoice_no = safe(
        data.get("invoice_no")
    ).strip()

    recap_title = (
        f"{title} {invoice_no}"
        f" - RÉCAPITULATIF"
    ).strip()

    page_label = f"Page {page_number}"

    y = h - RECAP_TITLE_OFFSET

    c.saveState()

    try:

        c.setFillColor(DARK)

        # ====================================================
        # LARGEUR DISPONIBLE POUR LE TITRE
        # ====================================================

        page_label_width = stringWidth(
            page_label,
            "Helvetica",
            7.5,
        )

        available_width = (
            CONTENT_RIGHT
            - CONTENT_LEFT
            - page_label_width
            - SECTION_GAP
        )

        font_size = 10

        # Réduire la taille du titre si nécessaire.
        while (
            font_size > 7
            and stringWidth(
                recap_title,
                "Helvetica-Bold",
                font_size,
            ) > available_width
        ):
            font_size -= 0.5

        c.setFont(
            "Helvetica-Bold",
            font_size,
        )

        # Si le titre reste trop long, placer
        # le numéro de page sur une ligne séparée.
        if stringWidth(
            recap_title,
            "Helvetica-Bold",
            font_size,
        ) > available_width:

            full_width = (
                CONTENT_RIGHT
                - CONTENT_LEFT
            )

            # Découpage selon la largeur réelle.
            current_line = ""
            title_lines = []

            for character in recap_title:

                candidate = (
                    current_line + character
                )

                if stringWidth(
                    candidate,
                    "Helvetica-Bold",
                    font_size,
                ) <= full_width:

                    current_line = candidate

                else:

                    if current_line:
                        title_lines.append(
                            current_line
                        )

                    current_line = character

            if current_line:
                title_lines.append(
                    current_line
                )

            for line in title_lines:

                c.drawString(
                    CONTENT_LEFT,
                    y,
                    line,
                )

                y -= font_size + 3

        else:

            c.drawString(
                CONTENT_LEFT,
                y,
                recap_title,
            )

        # ====================================================
        # NUMÉRO DE PAGE
        # ====================================================

        c.setFont(
            "Helvetica",
            7.5,
        )

        c.drawRightString(
            CONTENT_RIGHT,
            y,
            page_label,
        )

    finally:

        c.restoreState()


# ============================================================
# 4. GÉNÉRATEUR PRINCIPAL
# ============================================================

def build_facture_a5_portrait_pdf(
    path,
    data: dict,
):
    """
    Génère une facture Rio-Gold.

    Format :
        A5 portrait : 148 x 210 mm.

    Compatible avec :
        - facture proforma ;
        - facture définitive ;
        - anciennes factures mixtes ;
        - plusieurs lignes de bijoux ;
        - pagination automatique ;
        - page récapitulative.

    Aucune modification :
        - des paiements ;
        - des montants financiers ;
        - du stock ;
        - de la base de données.
    """

    # ========================================================
    # 1. VALIDATION DES DONNÉES
    # ========================================================

    if not isinstance(data, dict):

        raise ValueError(
            "Les données de la facture "
            "doivent être un dictionnaire."
        )

    # ========================================================
    # 2. DIMENSIONS CENTRALISÉES
    # ========================================================

    w = PAGE_WIDTH
    h = PAGE_HEIGHT

    # ========================================================
    # 3. CRÉATION DU DOCUMENT
    # ========================================================

    c = canvas.Canvas(
        path,
        pagesize=PAGE_SIZE,
    )

    # ========================================================
    # 4. PREMIÈRE PAGE
    # ========================================================

    _draw_first_page_header(
        c,
        w,
        h,
        data,
    )

    # ========================================================
    # 5. TABLEAU DES LIGNES
    # ========================================================

    yrow, page_number = draw_lines_paginated(
        c,
        w,
        h,
        data,
    )

    # ========================================================
    # 6. VÉRIFICATION DE L'ESPACE DISPONIBLE
    # ========================================================

    minimum_y = (
        BOTTOM_RESERVED_HEIGHT
        + SECTION_GAP
    )

    if yrow < minimum_y:

        c.showPage()

        page_number += 1

        _draw_recap_header(
            c,
            w,
            h,
            data,
            page_number,
        )

    # ========================================================
    # 7. BAS DE FACTURE
    # ========================================================

    draw_invoice_bottom(
        c,
        w,
        data,
    )

    # ========================================================
    # 8. FINALISATION DU PDF
    # ========================================================

    c.showPage()

    c.save()

    return path