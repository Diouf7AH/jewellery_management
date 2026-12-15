# sale/services/pdf_amount_validation.py

from __future__ import annotations

from decimal import Decimal

from django.core.exceptions import ValidationError

from sale.services.montant_service import dec, money_strict

CENTIME = Decimal("0.01")
ZERO = Decimal("0.00")


def validate_pdf_amount(
    value,
    field_name: str = "montant",
    *,
    allow_negative: bool = False,
    field: str | None = None,
) -> Decimal:
    """
    Validation stricte des montants destinés aux PDF.

    Réutilise le service financier central.

    Conserve la compatibilité avec :
        - field_name ;
        - field ;
        - allow_negative.

    Retourne un Decimal à deux décimales.

    Exception : ValueError.
    """

    if field is not None:
        field_name = field

    if (
        not isinstance(field_name, str)
        or not field_name.strip()
    ):
        raise ValueError(
            "Le nom du champ est obligatoire."
        )

    field_name = field_name.strip()

    try:

        if not allow_negative:
            return money_strict(
                value,
                field=field_name,
            )

        if value is None or (
            isinstance(value, str)
            and not value.strip()
        ):
            raise ValueError(
                f"{field_name} : montant obligatoire."
            )

        montant = dec(
            value,
            field=field_name,
        )

        montant_normalise = money_strict(
            montant.copy_abs(),
            field=field_name,
        )

        if montant < ZERO:
            return montant_normalise.copy_negate()

        return montant_normalise

    except ValidationError as exc:
        raise ValueError(
            f"{field_name} : "
            f"{'; '.join(exc.messages)}"
        ) from exc