# sale/pdf/facture_A5_portrait/bottom.py
from __future__ import annotations

from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth

from sale.services.pdf_amount_validation import validate_pdf_amount

from .helpers import dec, discount_total
from .qr_utils import make_invoice_qr_reader
from .theme import (CONTENT_BOTTOM, CONTENT_LEFT, CONTENT_RIGHT, DARK, GOLD,
                    LINE, MUTED, QR_SIZE, WHITE, safe)


def draw_qr_verification(c, data) -> None:
    """
    Insère le QR officiel en conservant
    la présentation originale de la facture A5.

    Aucun nouveau QR n'est généré.
    """

    # ========================================================
    # 1. RECUPERATION DU QR OFFICIEL
    # ========================================================

    qr = make_invoice_qr_reader(
        data.get("qr_code_bytes")
    )

    numero = safe(
        data.get("invoice_no")
    ).strip()

    if not numero:
        raise ValueError(
            "Le numéro de facture est obligatoire."
        )

    # ========================================================
    # 2. POSITION ET DIMENSIONS ORIGINALES
    # ========================================================

    x = CONTENT_LEFT

    y = 47 * mm

    qr_size = QR_SIZE

    text_x = (
        x
        + qr_size
        + 4 * mm
    )

    # Limite avant le tableau des totaux.
    text_right = 81 * mm - 3 * mm

    available_width = text_right - text_x

    # ========================================================
    # 3. DESSIN DU QR OFFICIEL
    # ========================================================

    c.saveState()

    try:

        c.drawImage(
            qr,
            x,
            y,
            width=qr_size,
            height=qr_size,
            preserveAspectRatio=True,
            mask="auto",
        )

        # ====================================================
        # 4. TEXTE D'ACCOMPAGNEMENT
        # ====================================================

        c.setFillColor(DARK)

        lignes = [
            "Scannez ce QR code",
            "pour consulter les données",
            "de cette facture.",
        ]

        font_size = 6.8

        while (
            font_size > 6
            and any(
                stringWidth(
                    ligne,
                    "Helvetica",
                    font_size,
                ) > available_width
                for ligne in lignes
            )
        ):
            font_size = max(
                6,
                font_size - 0.2,
            )

        if any(
            stringWidth(
                ligne,
                "Helvetica",
                font_size,
            ) > available_width
            for ligne in lignes
        ):
            raise ValueError(
                "Le texte du QR dépasse "
                "la largeur disponible."
            )

        c.setFont(
            "Helvetica",
            font_size,
        )

        for index, ligne in enumerate(lignes):

            c.drawString(
                text_x,
                y + (19 - index * 4) * mm,
                ligne,
            )

        # ====================================================
        # 5. NUMERO DE FACTURE
        # ====================================================

        numero_txt = f"N° {numero}"

        font_size = 6.8

        while (
            font_size > 6
            and stringWidth(
                numero_txt,
                "Helvetica-Bold",
                font_size,
            ) > available_width
        ):
            font_size = max(
                6,
                font_size - 0.2,
            )

        # Le numéro complet reste disponible
        # dans l'en-tête et dans le QR officiel.

        if stringWidth(
            numero_txt,
            "Helvetica-Bold",
            font_size,
        ) > available_width:

            while (
                numero_txt
                and stringWidth(
                    numero_txt + "...",
                    "Helvetica-Bold",
                    font_size,
                ) > available_width
            ):
                numero_txt = numero_txt[:-1]

            numero_txt += "..."

        c.setFont(
            "Helvetica-Bold",
            font_size,
        )

        c.drawString(
            text_x,
            y + 5 * mm,
            numero_txt,
        )

    finally:

        c.restoreState()

def draw_totals(c, w, data):
    """
    Dessine le récapitulatif financier de la facture.

    Conservation du design original RIO-GOLD.

    Les montants proviennent exclusivement du
    service facture_pdf_data_service.py.
    """

    # ========================================================
    # 1. POSITION ET DIMENSIONS
    # ========================================================

    box_x = 81 * mm
    box_y = 48 * mm

    box_w = CONTENT_RIGHT - box_x

    row_h = 8 * mm

    padding = 2 * mm

    # ========================================================
    # 2. VALIDATION DES MONTANTS
    # ========================================================

    total_brut_ht = validate_pdf_amount(
        data.get("total_brut_ht"),
        "total_brut_ht",
    )

    remise = validate_pdf_amount(
        data.get("discount_total"),
        "discount_total",
    )

    total_ht = validate_pdf_amount(
        data.get("total_ht"),
        "total_ht",
    )

    taux_tva = validate_pdf_amount(
        data.get("taux_tva"),
        "taux_tva",
    )

    montant_tva = validate_pdf_amount(
        data.get("montant_tva"),
        "montant_tva",
    )

    frais_transaction = validate_pdf_amount(
        data.get("frais_transaction"),
        "frais_transaction",
    )

    total_ttc = validate_pdf_amount(
        data.get("total_ttc"),
        "total_ttc",
    )

    amount_paid = validate_pdf_amount(
        data.get("amount_paid"),
        "amount_paid",
    )

    remaining = validate_pdf_amount(
        data.get("remaining_amount"),
        "remaining_amount",
    )

    appliquer_tva = data.get("appliquer_tva")

    if not isinstance(appliquer_tva, bool):
        raise ValueError(
            "Application de la TVA invalide."
        )

    # ========================================================
    # 3. CONSTRUCTION DU RECAPITULATIF
    # ========================================================

    rows = [
        (
            "Total brut HT",
            total_brut_ht,
            False,
        ),
        (
            "Remise",
            remise,
            False,
        ),
    ]

    if appliquer_tva or frais_transaction > 0:

        rows.append(
            (
                "Total net HT",
                total_ht,
                False,
            )
        )

    if appliquer_tva:

        taux_txt = format(
            taux_tva.normalize(),
            "f",
        ).replace(".", ",")

        rows.append(
            (
                f"TVA ({taux_txt} %)",
                montant_tva,
                False,
            )
        )

    if frais_transaction > 0:

        rows.append(
            (
                "Frais transaction",
                frais_transaction,
                False,
            )
        )

    rows.append(
        (
            "Total TTC",
            total_ttc,
            True,
        )
    )

    if amount_paid > 0:

        rows.append(
            (
                "Montant payé",
                amount_paid,
                False,
            )
        )

    if remaining > 0:

        rows.append(
            (
                "Reste à payer",
                remaining,
                True,
            )
        )

    # ========================================================
    # 4. DIMENSIONS DU TABLEAU
    # ========================================================

    box_h = len(rows) * row_h

    # ========================================================
    # 5. DESSIN DU TABLEAU ORIGINAL
    # ========================================================

    c.saveState()

    try:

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

        y = box_y + box_h - row_h

        for label, amount, highlight in rows:

            if highlight:

                c.setFillColor(GOLD)

                c.rect(
                    box_x,
                    y,
                    box_w,
                    row_h,
                    stroke=0,
                    fill=1,
                )

                c.setFillColor(WHITE)

            else:

                c.setFillColor(DARK)

            # ================================================
            # 6. FORMATAGE DU MONTANT
            # ================================================

            if amount == amount.to_integral_value():

                montant_txt = (
                    f"{amount:,.0f}"
                    .replace(",", " ")
                    + " FCFA"
                )

            else:

                montant_txt = (
                    f"{amount:,.2f}"
                    .replace(",", " ")
                    .replace(".", ",")
                    + " FCFA"
                )

            # ================================================
            # 7. PREVENTION DES CHEVAUCHEMENTS
            # ================================================

            font_name = "Helvetica-Bold"

            font_size = 7.5

            available_width = (
                box_w
                - 2 * padding
                - 2 * mm
            )

            while font_size >= 6.0:

                label_width = stringWidth(
                    label,
                    font_name,
                    font_size,
                )

                amount_width = stringWidth(
                    montant_txt,
                    font_name,
                    font_size,
                )

                if (
                    label_width + amount_width
                    <= available_width
                ):
                    break

                font_size -= 0.25

            if font_size < 6.0:

                raise ValueError(
                    "Le montant ou le libellé dépasse "
                    "la largeur du récapitulatif."
                )

            c.setFont(
                font_name,
                font_size,
            )

            c.drawString(
                box_x + padding,
                y + 2.7 * mm,
                label,
            )

            c.drawRightString(
                box_x + box_w - padding,
                y + 2.7 * mm,
                montant_txt,
            )

            # ================================================
            # 8. SEPARATEUR ORIGINAL
            # ================================================

            c.setStrokeColor(LINE)
            c.setLineWidth(0.3)

            c.line(
                box_x,
                y,
                box_x + box_w,
                y,
            )

            y -= row_h

    finally:

        c.restoreState()


def draw_conditions(c):
    """
    Dessine les conditions de vente en respectant
    la marge gauche de la facture.
    """

    x = CONTENT_LEFT
    y = 32 * mm

    c.saveState()

    try:
        # TITRE
        c.setFillColor(GOLD)
        c.setFont("Helvetica-Bold", 8)

        c.drawString(
            x,
            y,
            "CONDITIONS DE VENTE",
        )

        # CONDITIONS
        c.setFillColor(DARK)
        c.setFont("Helvetica", 6.8)

        conditions = [
            "• Articles ni repris ni échangés, sauf défaut constaté.",
            "• Garantie commerciale : 72 h contre les défauts de fabrication.",
            "• Hors usure normale, choc, casse et mauvaise utilisation.",
            "• Vérifiez vos articles avant de partir.",
        ]

        for index, condition in enumerate(conditions):

            c.drawString(
                x + 3 * mm,
                y - (6 + index * 4) * mm,
                condition,
            )

    finally:
        c.restoreState()
    

def draw_signature_box(c, w):
    """
    Dessine le cadre de signature et cachet
    aligné sur la marge droite.
    """

    box_w = 48 * mm
    box_h = 18 * mm

    x = CONTENT_RIGHT - box_w
    y = 19 * mm

    c.saveState()

    try:
        # TITRE
        c.setFillColor(DARK)
        c.setFont("Helvetica-Bold", 7.3)

        c.drawCentredString(
            x + box_w / 2,
            y + box_h + 4 * mm,
            "Signature & Cachet",
        )

        # CADRE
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

        # NOM DE LA BIJOUTERIE
        c.setFillColor(MUTED)
        c.setFont("Helvetica-Bold", 11)

        c.drawCentredString(
            x + box_w / 2,
            y + 9 * mm,
            "RIO-GOLD",
        )

        c.setFont("Helvetica", 5.3)

        c.drawCentredString(
            x + box_w / 2,
            y + 5 * mm,
            "BIJOUTERIE",
        )

    finally:
        c.restoreState()

def draw_footer(c, w):
    """
    Dessine un pied de page centré avec
    des marges gauche et droite identiques.
    """

    slogan = "L'éclat de vos plus beaux moments"

    font_name = "Helvetica-BoldOblique"
    font_size = 7.2

    center_x = (CONTENT_LEFT + CONTENT_RIGHT) / 2

    y = CONTENT_BOTTOM + 1 * mm

    slogan_width = stringWidth(
        slogan,
        font_name,
        font_size,
    )

    gap = 3 * mm

    left_end = center_x - slogan_width / 2 - gap
    right_start = center_x + slogan_width / 2 + gap

    c.saveState()

    try:
        c.setStrokeColor(GOLD)
        c.setLineWidth(0.6)

        # LIGNE GAUCHE
        if left_end > CONTENT_LEFT:
            c.line(
                CONTENT_LEFT,
                y + 1 * mm,
                left_end,
                y + 1 * mm,
            )

        # LIGNE DROITE
        if right_start < CONTENT_RIGHT:
            c.line(
                right_start,
                y + 1 * mm,
                CONTENT_RIGHT,
                y + 1 * mm,
            )

        # SLOGAN
        c.setFillColor(GOLD)
        c.setFont(font_name, font_size)

        c.drawCentredString(
            center_x,
            y,
            slogan,
        )

    finally:
        c.restoreState()

def draw_invoice_bottom(
    c,
    w,
    data,
):
    """
    Dessine tout le bas de la facture.
    """

    draw_qr_verification(
        c,
        data,
    )

    draw_totals(
        c,
        w,
        data,
    )

    draw_conditions(
        c,
    )

    draw_signature_box(
        c,
        w,
    )

    draw_footer(
        c,
        w,
    )
    
