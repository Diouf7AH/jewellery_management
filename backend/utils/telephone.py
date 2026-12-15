# backend/utils/telephone.py

from __future__ import annotations

import re

import phonenumbers
from django.core.exceptions import ValidationError
from phonenumbers import NumberParseException, PhoneNumberFormat

# ============================================================
# 1. CONFIGURATION
# ============================================================

DEFAULT_PHONE_REGION = "SN"


# ============================================================
# 2. NORMALISATION DU NUMÉRO DE TÉLÉPHONE
# ============================================================

def normaliser_telephone(
    telephone: str | None,
    *,
    obligatoire: bool = False,
    region: str = DEFAULT_PHONE_REGION,
) -> str | None:
    """
    Normalise un numéro de téléphone au format E.164.

    Région par défaut :
        Sénégal (SN).

    Exemples :

        778060505
        77 806 05 05
        +221778060505
        221778060505
        00221778060505

    Résultat :

        +221778060505

    Règles :

    - téléphone facultatif : retourne None si absent ;
    - téléphone obligatoire : refuse une valeur vide ;
    - accepte les numéros internationaux valides ;
    - refuse les caractères non autorisés ;
    - refuse les numéros invalides ;
    - ne modifie aucune donnée en base.
    """

    # --------------------------------------------------------
    # 1. VALEUR ABSENTE
    # --------------------------------------------------------

    if telephone is None:

        if obligatoire:
            raise ValidationError({
                "telephone": (
                    "Le numéro de téléphone "
                    "est obligatoire."
                )
            })

        return None

    # --------------------------------------------------------
    # 2. VALIDATION DU TYPE
    # --------------------------------------------------------

    if not isinstance(telephone, str):
        raise ValidationError({
            "telephone": (
                "Le numéro de téléphone doit "
                "être une chaîne de caractères."
            )
        })

    telephone = telephone.strip()

    if not telephone:

        if obligatoire:
            raise ValidationError({
                "telephone": (
                    "Le numéro de téléphone "
                    "est obligatoire."
                )
            })

        return None

    # --------------------------------------------------------
    # 3. VALIDATION DES CARACTÈRES
    # --------------------------------------------------------

    if not re.fullmatch(
        r"\+?[0-9\s().-]+",
        telephone,
    ):
        raise ValidationError({
            "telephone": (
                "Le numéro de téléphone contient "
                "des caractères non autorisés."
            )
        })

    # --------------------------------------------------------
    # 4. SUPPRESSION DES SÉPARATEURS
    # --------------------------------------------------------

    telephone = re.sub(
        r"[\s().-]",
        "",
        telephone,
    )

    # --------------------------------------------------------
    # 5. PRÉFIXE INTERNATIONAL 00
    # --------------------------------------------------------

    if telephone.startswith("00"):
        telephone = "+" + telephone[2:]

    # --------------------------------------------------------
    # 6. INDICATIF SÉNÉGALAIS SANS LE SIGNE +
    # --------------------------------------------------------

    if (
        region == "SN"
        and telephone.startswith("221")
        and len(telephone) == 12
    ):
        telephone = "+" + telephone

    # --------------------------------------------------------
    # 7. ANALYSE DU NUMÉRO
    # --------------------------------------------------------

    try:

        numero = phonenumbers.parse(
            telephone,
            region,
        )

    except NumberParseException as exc:

        raise ValidationError({
            "telephone": (
                "Le format du numéro de "
                "téléphone est invalide."
            )
        }) from exc

    # --------------------------------------------------------
    # 8. VALIDATION DU NUMÉRO
    # --------------------------------------------------------

    if not phonenumbers.is_possible_number(numero):
        raise ValidationError({
            "telephone": (
                "La longueur du numéro de "
                "téléphone est invalide."
            )
        })

    if not phonenumbers.is_valid_number(numero):
        raise ValidationError({
            "telephone": (
                "Le numéro de téléphone "
                "est invalide."
            )
        })

    # --------------------------------------------------------
    # 9. FORMAT INTERNATIONAL E.164
    # --------------------------------------------------------

    return phonenumbers.format_number(
        numero,
        PhoneNumberFormat.E164,
    )
