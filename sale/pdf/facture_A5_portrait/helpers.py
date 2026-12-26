# sale/pdf/facture_A5_portrait/helpers.py

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from sale.services.pdf_amount_validation import validate_pdf_amount

from .theme import safe

# ============================================================
# 1. CONSTANTES
# ============================================================

ZERO = Decimal("0")


# ============================================================
# 2. CONVERSION DECIMAL
# ============================================================

def dec(value, default=ZERO):
    """
    Convertit une valeur en Decimal.

    Conserve la précision originale.
    Ne réalise aucun arrondi.

    À utiliser uniquement pour les utilitaires
    d'affichage non financiers.
    """

    try:

        if value in (None, ""):
            return default

        if isinstance(value, bool):
            return default

        result = Decimal(str(value))

        if not result.is_finite():
            return default

        return result

    except (
        InvalidOperation,
        ValueError,
        TypeError,
    ):
        return default


# ============================================================
# 3. CONVERSION ENTIER
# ============================================================

def to_int(value, default=0):
    """
    Convertit une valeur entière sans
    tronquer les valeurs décimales.
    """

    try:

        if value in (None, ""):
            return default

        if isinstance(value, bool):
            return default

        result = Decimal(str(value))

        if not result.is_finite():
            return default

        if result != result.to_integral_value():
            return default

        return int(result)

    except (
        InvalidOperation,
        ValueError,
        TypeError,
        OverflowError,
    ):
        return default


# ============================================================
# 4. TRONCATURE DE TEXTE
# ============================================================

def truncate(text, max_len):
    """
    Limite la longueur d'un texte.

    Ne pas utiliser pour les informations légales,
    les numéros de facture ou les montants.
    """

    text = safe(text)

    if max_len <= 0:
        return ""

    if len(text) <= max_len:
        return text

    if max_len == 1:
        return "…"

    return (
        text[:max_len - 1]
        + "…"
    )


# ============================================================
# 5. AFFICHAGE DE L'ÉTAT DU BIJOU
# ============================================================

def etat_label(value):
    """
    Normalise l'état du bijou pour
    l'affichage sur la facture.
    """

    original = safe(value).strip()

    normalized = original.upper()

    if normalized in {
        "N",
        "NEUF",
    }:
        return "Neuf"

    if normalized in {
        "O",
        "OCCASION",
    }:
        return "Occasion"

    return original


# ============================================================
# 6. AFFICHAGE DE LA PURETÉ
# ============================================================

def format_purete(value):
    """
    Conserve la pureté historique du bijou.

    Compatible avec l'or, l'argent
    et les autres matières.
    """

    return safe(value).strip()


# ============================================================
# 7. TOTAL DES REMISES ET RÉDUCTIONS
# ============================================================

def discount_total(data):
    """
    Retourne le total officiel des remises
    et réductions de la facture.

    La valeur est préparée et validée par
    facture_pdf_data_service.py.

    Aucun recalcul financier.
    """

    return validate_pdf_amount(
        data.get("discount_total"),
        "discount_total",
    )