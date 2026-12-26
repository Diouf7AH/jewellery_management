# sale/pdf/facture_A5_portrait/bottom.py

from __future__ import annotations

from decimal import Decimal

from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth

from sale.services.pdf_amount_validation import validate_pdf_amount

from .header import _wrap_header_text
from .qr_utils import make_invoice_qr_reader
from .theme import (BRAND_BLACK, CONTENT_BOTTOM, CONTENT_LEFT, CONTENT_RIGHT,
                    CONTENT_WIDTH, DARK, GOLD, GOLD_DARK, LINE, MUTED,
                    PAGE_FOOTER_HEIGHT, QR_SIZE, SECTION_GAP,
                    TOTALS_ROW_HEIGHT, WHITE, safe)

# ============================================================
# 1. CONSTANTES DE POSITIONNEMENT
# ============================================================

ZERO = Decimal("0.00")

BOTTOM_COLUMN_GAP = 4 * mm

TOTALS_WIDTH = CONTENT_WIDTH * 0.58

TOTALS_X = CONTENT_RIGHT - TOTALS_WIDTH

QR_AREA_WIDTH = (
    TOTALS_X
    - CONTENT_LEFT
    - BOTTOM_COLUMN_GAP
)

QR_CENTER_X = (
    CONTENT_LEFT + QR_AREA_WIDTH / 2
)

QR_LABEL_GAP = 4 * mm

QR_BLOCK_HEIGHT = (
    QR_SIZE + QR_LABEL_GAP + 4 * mm
)

TOTALS_PADDING = 2 * mm

SIGNATURE_WIDTH = 43 * mm

SIGNATURE_HEIGHT = 18 * mm

CONDITIONS_WIDTH = (
    CONTENT_WIDTH
    - SIGNATURE_WIDTH
    - BOTTOM_COLUMN_GAP
)

CONDITIONS_LINE_HEIGHT = 3.2 * mm

CONDITIONS_FONT_SIZE = 6.8

FOOTER_HEIGHT = PAGE_FOOTER_HEIGHT

BOTTOM_BLOCK_GAP = 4 * mm


# ============================================================
# 2. CONDITIONS DE VENTE
# ============================================================

CONDITIONS = (
    "Articles ni repris ni échangés, "
    "sauf défaut constaté.",

    "Garantie commerciale : 72 h "
    "contre les défauts de fabrication.",

    "Hors usure normale, choc, casse "
    "et mauvaise utilisation.",

    "Vérifiez vos articles avant de partir.",
)


# ============================================================
# 3. FORMATAGE DES MONTANTS
# ============================================================

def _format_amount(amount):
    """
    Formate les montants sans perdre
    les décimales financières.

    La devise FCFA est affichée dans
    le tableau des produits.
    """

    if amount == amount.to_integral_value():

        return (
            f"{amount:,.0f}"
            .replace(",", " ")
        )

    return (
        f"{amount:,.2f}"
        .replace(",", " ")
        .replace(".", ",")
    )


def _format_percentage(value):

    return (
        format(value.normalize(), "f")
        .replace(".", ",")
    )


# ============================================================
# 4. PRÉPARATION DU RÉCAPITULATIF FINANCIER
# ============================================================

def _build_totals_rows(data):
    """
    Prépare les lignes financières à afficher.

    Les montants proviennent exclusivement de
    facture_pdf_data_service.py.

    Aucun recalcul des montants de la facture.
    """

    # ========================================================
    # TOTAL BRUT HT
    # ========================================================

    total_brut_ht = validate_pdf_amount(
        data.get("total_brut_ht"),
        "total_brut_ht",
    )

    # ========================================================
    # REMISE SUR BIJOUX NEUFS
    # ========================================================

    total_remise_neuf = validate_pdf_amount(
        data.get("total_remise_neuf", ZERO),
        "total_remise_neuf",
    )

    # ========================================================
    # RÉDUCTION SUR BIJOUX D'OCCASION
    # ========================================================

    total_reduction_occasion = (
        validate_pdf_amount(
            data.get(
                "total_reduction_occasion",
                ZERO,
            ),
            "total_reduction_occasion",
        )
    )

    # ========================================================
    # TOTAL DES RÉDUCTIONS
    # ========================================================

    discount_total = validate_pdf_amount(
        data.get("discount_total"),
        "discount_total",
    )

    if discount_total != (
        total_remise_neuf
        + total_reduction_occasion
    ):

        raise ValueError(
            "Incohérence entre le total des "
            "réductions et les remises détaillées."
        )

    # ========================================================
    # TOTAL NET HT
    # ========================================================

    total_ht = validate_pdf_amount(
        data.get("total_ht"),
        "total_ht",
    )

    # ========================================================
    # TVA
    # ========================================================

    appliquer_tva = data.get(
        "appliquer_tva"
    )

    if not isinstance(appliquer_tva, bool):

        raise ValueError(
            "Application de la TVA invalide."
        )

    taux_tva = ZERO

    if appliquer_tva:

        taux_tva = validate_pdf_amount(
            data.get("taux_tva"),
            "taux_tva",
        )

        if taux_tva > Decimal("100"):

            raise ValueError(
                "Le taux de TVA dépasse 100 %."
            )

    montant_tva = validate_pdf_amount(
        data.get("montant_tva"),
        "montant_tva",
    )

    if not appliquer_tva and montant_tva != ZERO:

        raise ValueError(
            "Un montant de TVA est présent "
            "alors que la TVA est désactivée."
        )

    # ========================================================
    # FRAIS DE TRANSACTION
    # ========================================================

    frais_transaction = validate_pdf_amount(
        data.get("frais_transaction"),
        "frais_transaction",
    )

    # ========================================================
    # TOTAL TTC
    # ========================================================

    total_ttc = validate_pdf_amount(
        data.get("total_ttc"),
        "total_ttc",
    )

    # ========================================================
    # PAIEMENT
    # ========================================================

    amount_paid = validate_pdf_amount(
        data.get("amount_paid"),
        "amount_paid",
    )

    remaining = validate_pdf_amount(
        data.get("remaining_amount"),
        "remaining_amount",
    )

    # ========================================================
    # CONSTRUCTION DES LIGNES
    # ========================================================

    rows = []

    def add_row(
        label,
        amount,
        *,
        highlight=False,
        deduction=False,
    ):

        rows.append({
            "label": label,
            "amount": amount,
            "highlight": highlight,
            "deduction": deduction,
        })

    # ========================================================
    # TOTAL BRUT
    # ========================================================

    add_row(
        "Total brut HT",
        total_brut_ht,
    )

    # ========================================================
    # REMISE NEUF : UNIQUEMENT SI NON NULLE
    # ========================================================

    if total_remise_neuf > ZERO:

        add_row(
            "Remise neuf",
            total_remise_neuf,
            deduction=True,
        )

    # ========================================================
    # RÉDUCTION OCCASION : UNIQUEMENT SI NON NULLE
    # ========================================================

    if total_reduction_occasion > ZERO:

        add_row(
            "Réduction occasion",
            total_reduction_occasion,
            deduction=True,
        )

    # ========================================================
    # TOTAL NET HT
    # ========================================================

    if (
        discount_total > ZERO
        or appliquer_tva
        or frais_transaction > ZERO
    ):

        add_row(
            "Total net HT",
            total_ht,
        )

    # ========================================================
    # TVA
    # ========================================================

    if appliquer_tva:

        taux_txt = _format_percentage(
            taux_tva
        )

        add_row(
            f"TVA ({taux_txt} %)",
            montant_tva,
        )

    # ========================================================
    # FRAIS DE TRANSACTION
    # ========================================================

    if frais_transaction > ZERO:

        add_row(
            "Frais transaction",
            frais_transaction,
        )

    # ========================================================
    # TOTAL TTC
    # ========================================================

    add_row(
        "Total TTC",
        total_ttc,
        highlight=True,
    )

    # ========================================================
    # MONTANT PAYÉ
    # ========================================================

    if amount_paid > ZERO:

        add_row(
            "Montant payé",
            amount_paid,
        )

    # ========================================================
    # RESTE À PAYER
    # ========================================================

    if remaining > ZERO:

        add_row(
            "Reste à payer",
            remaining,
            highlight=True,
        )

    return rows


# ============================================================
# 5. PRÉPARATION DES CONDITIONS DE VENTE
# ============================================================

def _build_conditions_lines():
    """
    Retour automatique à la ligne pour éviter
    le chevauchement avec la signature.
    """

    lines = []

    available_width = (
        CONDITIONS_WIDTH - 2 * mm
    )

    for condition in CONDITIONS:

        wrapped_lines = _wrap_header_text(
            f"• {condition}",
            "Helvetica",
            CONDITIONS_FONT_SIZE,
            available_width,
        )

        lines.extend(wrapped_lines)

    return lines


# ============================================================
# 6. CALCUL DYNAMIQUE DES HAUTEURS
# ============================================================

def _build_bottom_layout(data):
    """
    Calcule toutes les positions du bas de facture.

    Les coordonnées ReportLab partent
    du bas de la page.

    Le calcul est identique pour :
        - la mesure de l'espace nécessaire ;
        - le dessin réel du document.
    """

    rows = _build_totals_rows(data)

    conditions_lines = (
        _build_conditions_lines()
    )

    # ========================================================
    # PIED DE PAGE
    # ========================================================

    footer_top = (
        CONTENT_BOTTOM
        + FOOTER_HEIGHT
    )

    # ========================================================
    # CONDITIONS ET SIGNATURE
    # ========================================================

    legal_bottom = (
        footer_top
        + BOTTOM_BLOCK_GAP
    )

    conditions_height = (
        6 * mm
        + len(conditions_lines)
        * CONDITIONS_LINE_HEIGHT
        + 2 * mm
    )

    signature_block_height = (
        SIGNATURE_HEIGHT + 6 * mm
    )

    legal_height = max(
        conditions_height,
        signature_block_height,
    )

    legal_top = (
        legal_bottom + legal_height
    )

    # ========================================================
    # RÉCAPITULATIF FINANCIER ET QR
    # ========================================================

    summary_bottom = (
        legal_top + BOTTOM_BLOCK_GAP
    )

    totals_height = (
        len(rows) * TOTALS_ROW_HEIGHT
    )

    summary_height = max(
        totals_height,
        QR_BLOCK_HEIGHT,
    )

    summary_top = (
        summary_bottom
        + summary_height
    )

    # ========================================================
    # RÉSULTAT
    # ========================================================

    return {
        "rows": rows,

        "conditions_lines": conditions_lines,

        "footer_top": footer_top,

        "legal_bottom": legal_bottom,
        "legal_top": legal_top,
        "legal_height": legal_height,

        "summary_bottom": summary_bottom,
        "summary_top": summary_top,
        "summary_height": summary_height,

        "totals_height": totals_height,

        "required_top": summary_top,
    }


def get_bottom_required_top(data):
    """
    Retourne la coordonnée Y supérieure
    nécessaire pour dessiner le bas de facture.

    Utilisée par builder.py pour décider
    si une nouvelle page est nécessaire.
    """

    layout = _build_bottom_layout(data)

    return layout["required_top"]


def get_bottom_required_height(data):
    """
    Hauteur réelle du bas de facture,
    hors marge inférieure.
    """

    return (
        get_bottom_required_top(data)
        - CONTENT_BOTTOM
    )


# ============================================================
# 7. QR CODE OFFICIEL
# ============================================================

def draw_qr_verification(
    c,
    data,
    *,
    layout=None,
):
    """
    Insère le QR officiel déjà enregistré.

    Aucun nouveau QR n'est généré.

    Le QR est centré horizontalement et
    verticalement dans sa colonne.
    """

    if layout is None:

        layout = _build_bottom_layout(
            data
        )

    # ========================================================
    # VALIDATION DU NUMÉRO
    # ========================================================

    numero = safe(
        data.get("invoice_no")
    ).strip()

    if not numero:

        raise ValueError(
            "Le numéro de facture est obligatoire."
        )

    # ========================================================
    # RÉCUPÉRATION DU QR OFFICIEL
    # ========================================================

    qr = make_invoice_qr_reader(
        data.get("qr_code_bytes")
    )

    # ========================================================
    # VALIDATION DE LA LARGEUR
    # ========================================================

    if QR_SIZE > QR_AREA_WIDTH:

        raise ValueError(
            "Le QR code dépasse "
            "la largeur disponible."
        )

    # ========================================================
    # CENTRAGE
    # ========================================================

    block_bottom = (
        layout["summary_bottom"]
        + (
            layout["summary_height"]
            - QR_BLOCK_HEIGHT
        ) / 2
    )

    qr_x = (
        QR_CENTER_X - QR_SIZE / 2
    )

    qr_y = (
        block_bottom
        + QR_LABEL_GAP
        + 4 * mm
    )

    c.saveState()

    try:

        # ====================================================
        # IMAGE QR
        # ====================================================

        c.drawImage(
            qr,
            qr_x,
            qr_y,
            width=QR_SIZE,
            height=QR_SIZE,
            preserveAspectRatio=True,
            mask="auto",
        )

        # ====================================================
        # LIBELLÉ UNIQUE
        # ====================================================

        c.setFillColor(DARK)

        c.setFont(
            "Helvetica",
            7.2,
        )

        c.drawCentredString(
            QR_CENTER_X,
            qr_y - QR_LABEL_GAP,
            "Scanner le QR code",
        )

    finally:

        c.restoreState()


# ============================================================
# 8. RÉCAPITULATIF FINANCIER
# ============================================================

def draw_totals(
    c,
    w,
    data,
    *,
    layout=None,
):
    """
    Dessine le récapitulatif financier.

    Sa hauteur dépend du nombre réel
    de lignes à afficher.
    """

    if layout is None:

        layout = _build_bottom_layout(
            data
        )

    rows = layout["rows"]

    box_x = TOTALS_X

    box_w = TOTALS_WIDTH

    box_h = layout["totals_height"]

    row_h = TOTALS_ROW_HEIGHT

    # ========================================================
    # CENTRAGE VERTICAL
    # ========================================================

    box_y = (
        layout["summary_bottom"]
        + (
            layout["summary_height"]
            - box_h
        ) / 2
    )

    label_x = (
        box_x + TOTALS_PADDING
    )

    amount_x = (
        CONTENT_RIGHT
        - TOTALS_PADDING
    )

    c.saveState()

    try:

        # ====================================================
        # DESSIN DES LIGNES
        # ====================================================

        y = box_y + box_h

        for row in rows:

            y -= row_h

            label = row["label"]

            amount = row["amount"]

            highlight = row["highlight"]

            deduction = row["deduction"]

            # ------------------------------------------------
            # COULEUR DE FOND
            # ------------------------------------------------

            c.setFillColor(
                GOLD if highlight else WHITE
            )

            c.rect(
                box_x,
                y,
                box_w,
                row_h,
                stroke=0,
                fill=1,
            )

            # ------------------------------------------------
            # COULEUR DU TEXTE
            # ------------------------------------------------

            text_color = (
                BRAND_BLACK
                if highlight
                else DARK
            )

            c.setFillColor(
                text_color
            )

            # ------------------------------------------------
            # FORMATAGE DU MONTANT
            # ------------------------------------------------

            amount_txt = (
                _format_amount(amount)
                + " FCFA"
            )

            if deduction:

                amount_txt = (
                    f"-{amount_txt}"
                )

            # ------------------------------------------------
            # POLICES
            # ------------------------------------------------

            label_font = (
                "Helvetica-Bold"
                if highlight
                else "Helvetica"
            )

            amount_font = (
                "Helvetica-Bold"
            )

            font_size = (
                8.5 if highlight else 7.8
            )

            min_font_size = 6.5

            available_width = (
                box_w
                - 2 * TOTALS_PADDING
                - 2 * mm
            )

            # ------------------------------------------------
            # PROTECTION CONTRE LE CHEVAUCHEMENT
            # ------------------------------------------------

            while font_size > min_font_size:

                label_width = stringWidth(
                    label,
                    label_font,
                    font_size,
                )

                amount_width = stringWidth(
                    amount_txt,
                    amount_font,
                    font_size,
                )

                if (
                    label_width + amount_width
                    <= available_width
                ):

                    break

                font_size = max(
                    min_font_size,
                    font_size - 0.2,
                )

            label_width = stringWidth(
                label,
                label_font,
                font_size,
            )

            amount_width = stringWidth(
                amount_txt,
                amount_font,
                font_size,
            )

            if (
                label_width + amount_width
                > available_width
            ):

                raise ValueError(
                    f"Montant trop large pour "
                    f"la ligne : {label}"
                )

            # ------------------------------------------------
            # POSITION VERTICALE DU TEXTE
            # ------------------------------------------------

            text_y = (
                y
                + (row_h - font_size) / 2
                + font_size * 0.20
            )

            # ------------------------------------------------
            # LIBELLÉ
            # ------------------------------------------------

            c.setFont(
                label_font,
                font_size,
            )

            c.drawString(
                label_x,
                text_y,
                label,
            )

            # ------------------------------------------------
            # MONTANT
            # ------------------------------------------------

            c.setFont(
                amount_font,
                font_size,
            )

            c.drawRightString(
                amount_x,
                text_y,
                amount_txt,
            )

            # ------------------------------------------------
            # SÉPARATEUR
            # ------------------------------------------------

            c.setStrokeColor(LINE)

            c.setLineWidth(0.3)

            c.line(
                box_x,
                y,
                CONTENT_RIGHT,
                y,
            )

        # ====================================================
        # BORDURE EXTÉRIEURE
        # ====================================================

        c.setStrokeColor(LINE)

        c.setLineWidth(0.5)

        c.rect(
            box_x,
            box_y,
            box_w,
            box_h,
            stroke=1,
            fill=0,
        )

    finally:

        c.restoreState()


# ============================================================
# PIED DE PAGE AVEC PAGINATION
# ============================================================

def draw_page_footer(
    c,
    w,
    page_number,
    total_pages,
):
    """
    Dessine le pied de page commun
    à toutes les pages de la facture.
    """

    # Slogan RIO-GOLD.
    draw_footer(
        c,
        w,
    )

    c.saveState()

    try:

        y = (
            CONTENT_BOTTOM
            + 7 * mm
        )

        c.setFillColor(DARK)

        c.setFont(
            "Helvetica",
            7.5,
        )

        # ====================================================
        # MENTION DE CONTINUATION
        # ====================================================

        if page_number < total_pages:

            c.drawString(
                CONTENT_LEFT,
                y,
                "Suite sur la page suivante",
            )

        # ====================================================
        # NUMÉROTATION DES PAGES
        # ====================================================

        c.drawRightString(
            CONTENT_RIGHT,
            y,
            f"Page {page_number}/{total_pages}",
        )

    finally:

        c.restoreState()
        
# ============================================================
# 9. CONDITIONS DE VENTE
# ============================================================

def draw_conditions(
    c,
    *,
    layout,
):
    """
    Dessine les conditions de vente
    dans la colonne gauche.
    """

    x = CONTENT_LEFT

    y = (
        layout["legal_top"]
        - 3 * mm
    )

    c.saveState()

    try:

        # ====================================================
        # TITRE
        # ====================================================

        c.setFillColor(GOLD_DARK)

        c.setFont(
            "Helvetica-Bold",
            8,
        )

        c.drawString(
            x,
            y,
            "CONDITIONS DE VENTE",
        )

        # ====================================================
        # CONDITIONS
        # ====================================================

        y -= 5 * mm

        c.setFillColor(DARK)

        c.setFont(
            "Helvetica",
            CONDITIONS_FONT_SIZE,
        )

        for text in layout["conditions_lines"]:

            c.drawString(
                x + 1 * mm,
                y,
                text,
            )

            y -= CONDITIONS_LINE_HEIGHT

    finally:

        c.restoreState()


# ============================================================
# 10. SIGNATURE ET CACHET
# ============================================================

def draw_signature_box(
    c,
    w,
    *,
    layout,
):
    """
    Dessine le cadre de signature
    dans la colonne droite.
    """

    box_w = SIGNATURE_WIDTH

    box_h = SIGNATURE_HEIGHT

    x = CONTENT_RIGHT - box_w

    title_y = (
        layout["legal_top"]
        - 3 * mm
    )

    y = (
        title_y
        - 3 * mm
        - box_h
    )

    center_x = (
        x + box_w / 2
    )

    c.saveState()

    try:

        # ====================================================
        # TITRE
        # ====================================================

        c.setFillColor(DARK)

        c.setFont(
            "Helvetica-Bold",
            7.3,
        )

        c.drawCentredString(
            center_x,
            title_y,
            "Signature & Cachet",
        )

        # ====================================================
        # CADRE
        # ====================================================

        c.setStrokeColor(LINE)

        c.setLineWidth(0.6)

        c.roundRect(
            x,
            y,
            box_w,
            box_h,
            2 * mm,
            stroke=1,
            fill=0,
        )

        # ====================================================
        # NOM DE LA BIJOUTERIE
        # ====================================================

        c.setFillColor(MUTED)

        c.setFont(
            "Helvetica-Bold",
            11,
        )

        c.drawCentredString(
            center_x,
            y + 9 * mm,
            "RIO-GOLD",
        )

        c.setFont(
            "Helvetica",
            5.3,
        )

        c.drawCentredString(
            center_x,
            y + 5 * mm,
            "BIJOUTERIE",
        )

    finally:

        c.restoreState()


# ============================================================
# 11. PIED DE PAGE
# ============================================================

def draw_footer(c, w):
    """
    Pied de page RIO-GOLD.

    Slogan centré avec deux lignes dorées.
    """

    slogan = (
        "L'éclat de vos plus beaux moments"
    )

    font_name = "Helvetica-BoldOblique"

    font_size = 7.2

    center_x = (
        CONTENT_LEFT
        + CONTENT_RIGHT
    ) / 2

    y = (
        CONTENT_BOTTOM + 2 * mm
    )

    slogan_width = stringWidth(
        slogan,
        font_name,
        font_size,
    )

    gap = 3 * mm

    left_end = (
        center_x
        - slogan_width / 2
        - gap
    )

    right_start = (
        center_x
        + slogan_width / 2
        + gap
    )

    c.saveState()

    try:

        c.setStrokeColor(GOLD)

        c.setLineWidth(0.6)

        # ====================================================
        # LIGNE GAUCHE
        # ====================================================

        if left_end > CONTENT_LEFT:

            c.line(
                CONTENT_LEFT,
                y + 1 * mm,
                left_end,
                y + 1 * mm,
            )

        # ====================================================
        # LIGNE DROITE
        # ====================================================

        if right_start < CONTENT_RIGHT:

            c.line(
                right_start,
                y + 1 * mm,
                CONTENT_RIGHT,
                y + 1 * mm,
            )

        # ====================================================
        # SLOGAN
        # ====================================================

        c.setFillColor(GOLD_DARK)

        c.setFont(
            font_name,
            font_size,
        )

        c.drawCentredString(
            center_x,
            y,
            slogan,
        )

    finally:

        c.restoreState()


# ============================================================
# 12. DESSIN COMPLET DU BAS DE FACTURE
# ============================================================

def draw_invoice_bottom(
    c,
    w,
    data,
    *,
    available_top=None,
):
    """
    Dessine l'ensemble du bas de facture.

    Vérifie l'espace disponible avant
    de commencer le dessin.
    """

    layout = _build_bottom_layout(
        data
    )

    # ========================================================
    # CONTRÔLE DE L'ESPACE DISPONIBLE
    # ========================================================

    if available_top is not None:

        if (
            layout["required_top"]
            + SECTION_GAP
            > available_top
        ):

            raise ValueError(
                "Espace insuffisant pour "
                "le récapitulatif de la facture."
            )

    # ========================================================
    # QR CODE
    # ========================================================

    draw_qr_verification(
        c,
        data,
        layout=layout,
    )

    # ========================================================
    # TOTAUX
    # ========================================================

    draw_totals(
        c,
        w,
        data,
        layout=layout,
    )

    # ========================================================
    # CONDITIONS DE VENTE
    # ========================================================

    draw_conditions(
        c,
        layout=layout,
    )

    # ========================================================
    # SIGNATURE ET CACHET
    # ========================================================

    draw_signature_box(
        c,
        w,
        layout=layout,
    )
