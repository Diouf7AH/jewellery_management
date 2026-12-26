# sale/pdf/facture_A5_portrait/builder.py

from __future__ import annotations

from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from .bottom import (draw_invoice_bottom, draw_page_footer,
                     get_bottom_required_top)
from .header import (_invoice_title, _wrap_header_text, draw_client_vendor,
                     draw_header, draw_invoice_info, first_table_top,
                     header_bottom)
from .table import draw_product_page, prepare_product_rows
from .theme import (CONTENT_BOTTOM, CONTENT_LEFT, CONTENT_RIGHT, CONTENT_WIDTH,
                    DARK, GOLD, PAGE_FOOTER_HEIGHT, PAGE_HEIGHT, PAGE_SIZE,
                    PAGE_WIDTH, RECAP_TITLE_OFFSET, SECTION_GAP,
                    TABLE_HEADER_HEIGHT, safe)

# ============================================================
# 1. DIMENSIONS ET CONSTANTES
# ============================================================

PAGE = PAGE_SIZE

FOLLOWUP_LINE_HEIGHT = 4 * mm

FOLLOWUP_GAP = 5 * mm


# ============================================================
# 2. VALIDATION DES DONNÉES
# ============================================================

def _validate_document_data(data):

    if not isinstance(data, dict):

        raise ValueError(
            "Les données de la facture "
            "doivent être un dictionnaire."
        )

    if not safe(
        data.get("invoice_no")
    ).strip():

        raise ValueError(
            "Le numéro de facture est obligatoire."
        )

    if not safe(
        data.get("date")
    ).strip():

        raise ValueError(
            "La date de la facture est obligatoire."
        )

    if (
        not isinstance(
            data.get("lines"),
            (list, tuple),
        )
        or not data["lines"]
    ):

        raise ValueError(
            "La facture doit contenir "
            "une liste de lignes non vide."
        )

    if not data.get("qr_code_bytes"):

        raise ValueError(
            "Le QR code officiel est obligatoire."
        )


# ============================================================
# 3. CALCUL DES EN-TÊTES DES PAGES SUIVANTES
# ============================================================

def _followup_layout(
    data,
    *,
    recap=False,
):
    """
    Calcule les dimensions de l'en-tête
    d'une page de continuation ou de récapitulatif.

    Le numéro de facture est conservé intégralement.
    """

    suffix = (
        "RÉCAPITULATIF"
        if recap
        else "SUITE"
    )

    numero = safe(
        data["invoice_no"]
    ).strip()

    title = (
        f"{_invoice_title(data)} "
        f"{numero} - {suffix}"
    )

    lines = _wrap_header_text(
        title,
        "Helvetica-Bold",
        8.5,
        CONTENT_WIDTH,
    )

    title_y = min(
        PAGE_HEIGHT - RECAP_TITLE_OFFSET,
        header_bottom(data) - FOLLOWUP_GAP,
    )

    top = (
        title_y
        - len(lines) * FOLLOWUP_LINE_HEIGHT
        - SECTION_GAP
    )

    return (
        lines,
        title_y,
        top,
    )


# ============================================================
# 4. DESSIN DES EN-TÊTES DES PAGES SUIVANTES
# ============================================================

def _draw_followup_header(
    c,
    w,
    h,
    data,
    layout,
    *,
    recap=False,
):

    draw_header(
        c,
        w,
        h,
        data,
    )

    lines, y, top = layout

    c.saveState()

    try:

        c.setFillColor(DARK)

        c.setFont(
            "Helvetica-Bold",
            8.5,
        )

        for line in lines:

            c.drawString(
                CONTENT_LEFT,
                y,
                line,
            )

            y -= FOLLOWUP_LINE_HEIGHT

        if recap:

            c.setStrokeColor(GOLD)

            c.setLineWidth(0.7)

            c.line(
                CONTENT_LEFT,
                top,
                CONTENT_RIGHT,
                top,
            )

    finally:

        c.restoreState()


# ============================================================
# 5. PLANIFICATION AUTOMATIQUE DES PAGES
# ============================================================

def _plan_pages(
    data,
    rows,
    continuation_top,
    recap_top,
):
    """
    Détermine le contenu de chaque page
    avant de commencer le dessin.

    Garanties :
        - numérotation continue ;
        - aucune ligne coupée ;
        - espace réservé au pied de page ;
        - récapitulatif sur la dernière page.
    """

    first_top = first_table_top(data)

    minimum_y = (
        CONTENT_BOTTOM
        + PAGE_FOOTER_HEIGHT
        + SECTION_GAP
    )

    required_top = (
        get_bottom_required_top(data)
        + SECTION_GAP
    )

    if first_top < minimum_y:

        raise ValueError(
            "L'en-tête de la première page "
            "dépasse l'espace A5."
        )

    pages = []

    start = 0

    # ========================================================
    # RÉPARTITION DES PRODUITS
    # ========================================================

    while start < len(rows):

        first = not pages

        kind = (
            "first"
            if first
            else "continuation"
        )

        top = (
            first_top
            if first
            else continuation_top
        )

        y = (
            top
            - TABLE_HEADER_HEIGHT
        )

        end = start

        # ====================================================
        # CALCUL DE LA PLACE DISPONIBLE
        # ====================================================

        while end < len(rows):

            height = rows[end][1]["height"]

            if y - height < minimum_y:
                break

            y -= height

            end += 1

        # ====================================================
        # PROTECTION CONTRE LES LIGNES TROP GRANDES
        # ====================================================

        if end == start:

            if first:

                # Une ligne volumineuse peut tenir
                # sur une page suivante, dont
                # l'en-tête est plus compact.

                pages.append(
                    ("first", top, [])
                )

                continue

            raise ValueError(
                f"La ligne {rows[start][0]} "
                "dépasse la hauteur disponible "
                "d'une page A5."
            )

        # ====================================================
        # DERNIÈRES LIGNES DE LA FACTURE
        # ====================================================

        if end == len(rows):

            # Les produits et le récapitulatif
            # peuvent partager la même page.

            if y >= required_top:

                pages.append(
                    (
                        kind,
                        top,
                        rows[start:end],
                    )
                )

                return pages

            # Éviter une page avec uniquement
            # les totaux lorsque le dernier
            # produit peut les accompagner.

            last_height = (
                rows[end - 1][1]["height"]
            )

            if (
                end - start > 1

                and (
                    continuation_top
                    - TABLE_HEADER_HEIGHT
                    - last_height
                ) >= required_top
            ):

                end -= 1

        # ====================================================
        # ENREGISTREMENT DE LA PAGE
        # ====================================================

        pages.append(
            (
                kind,
                top,
                rows[start:end],
            )
        )

        start = end

    # ========================================================
    # PAGE RÉCAPITULATIVE SI NÉCESSAIRE
    # ========================================================

    if recap_top < required_top:

        raise ValueError(
            "Le récapitulatif financier "
            "dépasse l'espace disponible "
            "sur une page A5."
        )

    pages.append(
        (
            "recap",
            recap_top,
            [],
        )
    )

    return pages


# ============================================================
# 6. MÉTADONNÉES DU DOCUMENT
# ============================================================

def _set_document_metadata(
    c,
    data,
):

    numero = safe(
        data["invoice_no"]
    ).strip()

    title = _invoice_title(data)

    shop_name = safe(
        data.get("shop_name")
        or "RIO-GOLD"
    ).strip()

    c.setTitle(
        f"{title} {numero}"
    )

    c.setAuthor(shop_name)

    c.setSubject(
        f"Document commercial {numero}"
    )

    c.setCreator(
        "RIO-GOLD Jewellery Management"
    )


# ============================================================
# 7. GÉNÉRATEUR PRINCIPAL DE LA FACTURE
# ============================================================

def build_facture_a5_portrait_pdf(
    path,
    data: dict,
):
    """
    Génère une facture Rio-Gold A5 portrait.

    Étape 1 :
        Préparation et calcul des pages.

    Étape 2 :
        Génération du document PDF.

    Compatible :
        - proforma ;
        - facture définitive ;
        - anciennes factures mixtes ;
        - plusieurs lignes de produits ;
        - remises et réductions ;
        - TVA ;
        - pagination automatique.

    Aucune modification de la base de données.
    """

    # ========================================================
    # VALIDATION
    # ========================================================

    _validate_document_data(data)

    # ========================================================
    # PRÉPARATION DES PRODUITS
    # ========================================================

    rows = prepare_product_rows(data)

    has_services = any(
        prepared["type_ligne"] == "prestation"
        for _, prepared in rows
    )

    # ========================================================
    # CALCUL DES EN-TÊTES
    # ========================================================

    continuation_layout = (
        _followup_layout(data)
    )

    recap_layout = (
        _followup_layout(
            data,
            recap=True,
        )
    )

    # ========================================================
    # CALCUL DU NOMBRE TOTAL DE PAGES
    # ========================================================

    pages = _plan_pages(
        data,
        rows,
        continuation_layout[2],
        recap_layout[2],
    )

    total_pages = len(pages)

    # ========================================================
    # CRÉATION DU PDF
    # ========================================================

    w = PAGE_WIDTH

    h = PAGE_HEIGHT

    c = canvas.Canvas(
        path,
        pagesize=PAGE_SIZE,
        pageCompression=1,
    )

    _set_document_metadata(
        c,
        data,
    )

    # ========================================================
    # GÉNÉRATION PAGE PAR PAGE
    # ========================================================

    for page_number, (
        kind,
        top,
        page_rows,
    ) in enumerate(
        pages,
        start=1,
    ):

        # ====================================================
        # PREMIÈRE PAGE
        # ====================================================

        if kind == "first":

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

        # ====================================================
        # PAGE RÉCAPITULATIVE
        # ====================================================

        elif kind == "recap":

            _draw_followup_header(
                c,
                w,
                h,
                data,
                recap_layout,
                recap=True,
            )

        # ====================================================
        # PAGE DE CONTINUATION
        # ====================================================

        else:

            _draw_followup_header(
                c,
                w,
                h,
                data,
                continuation_layout,
            )

        # ====================================================
        # TABLEAU DES PRODUITS
        # ====================================================

        y = draw_product_page(
            c,
            top,
            page_rows,
            has_services=has_services,
        )

        # ====================================================
        # DERNIÈRE PAGE UNIQUEMENT
        # ====================================================

        if page_number == total_pages:

            draw_invoice_bottom(
                c,
                w,
                data,
                available_top=y,
            )

        # ====================================================
        # PIED DE CHAQUE PAGE
        # ====================================================

        draw_page_footer(
            c,
            w,
            page_number,
            total_pages,
        )

        # ====================================================
        # FINALISATION DE LA PAGE
        # ====================================================

        c.showPage()

    # ========================================================
    # ENREGISTREMENT DU PDF
    # ========================================================

    c.save()

    return path