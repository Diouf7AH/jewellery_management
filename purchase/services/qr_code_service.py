# purchase/services/qr_code_service.py

from __future__ import annotations

import re

from purchase.models import ProduitLine

# ============================================================
# CONSTANTES
# ============================================================

QR_PREFIX = "PL:"

MAX_PRODUIT_LINE_ID = 9_223_372_036_854_775_807

QR_PATTERN = re.compile(
    r"PL:([1-9][0-9]{0,18})"
)


# ============================================================
# 1. EXCEPTIONS
# ============================================================

class QRCodeError(ValueError):
    """
    Erreur générale liée aux QR Codes Rio-Gold.
    """
    pass


class InvalidQRCodeError(QRCodeError):
    """
    Format QR Code invalide.
    """
    pass


class ProduitLineNotFoundError(QRCodeError):
    """
    ProduitLine associée au QR Code introuvable.
    """
    pass


# ============================================================
# 2. VALIDATION DE L'IDENTIFIANT PRODUITLINE
# ============================================================

def validate_produit_line_id(produit_line_id: int) -> int:
    """
    Vérifie que l'identifiant ProduitLine est valide.

    L'identifiant doit être :
    - un entier ;
    - strictement positif ;
    - compatible avec BigAutoField.
    """

    if (
        isinstance(produit_line_id, bool)
        or not isinstance(produit_line_id, int)
    ):
        raise InvalidQRCodeError(
            "L'identifiant ProduitLine doit être un entier."
        )

    if not 1 <= produit_line_id <= MAX_PRODUIT_LINE_ID:
        raise InvalidQRCodeError(
            "L'identifiant ProduitLine est hors limites."
        )

    return produit_line_id


# ============================================================
# 3. GÉNÉRATION DU CONTENU QR CODE
# ============================================================

def build_qr_content(produit_line: ProduitLine) -> str:
    """
    Génère le contenu QR Code d'une ProduitLine.

    Format officiel Rio-Gold :
        PL:<produit_line_id>

    Exemples :
        PL:1
        PL:1254
        PL:1000000

    Toutes les unités d'une même ProduitLine
    possèdent le même QR Code.
    """

    if not isinstance(produit_line, ProduitLine):
        raise InvalidQRCodeError(
            "Une instance ProduitLine est obligatoire."
        )

    if (
        produit_line.pk is None
        or produit_line._state.adding
    ):
        raise InvalidQRCodeError(
            "La ProduitLine doit être enregistrée."
        )

    produit_line_id = validate_produit_line_id(
        produit_line.pk
    )

    return f"{QR_PREFIX}{produit_line_id}"


# ============================================================
# 4. DÉCODAGE DU CONTENU QR CODE
# ============================================================

def decode_qr_content(qr_content: str) -> int:
    """
    Décode un QR Code Rio-Gold.

    Retourne uniquement l'identifiant ProduitLine.

    Exemples :
        PL:1254 -> 1254
        PL:5000 -> 5000

    Aucun accès à la base de données.
    Aucun mouvement de stock.
    """

    if not isinstance(qr_content, str):
        raise InvalidQRCodeError(
            "Le QR Code doit être une chaîne de caractères."
        )

    qr_content = qr_content.strip()

    if not qr_content:
        raise InvalidQRCodeError(
            "Le QR Code est vide."
        )

    match = QR_PATTERN.fullmatch(qr_content)

    if match is None:
        raise InvalidQRCodeError(
            "Format QR Code invalide. "
            "Format attendu : PL:<identifiant>."
        )

    produit_line_id = int(match.group(1))

    return validate_produit_line_id(
        produit_line_id
    )


# ============================================================
# 5. VÉRIFICATION DU FORMAT QR CODE
# ============================================================

def is_valid_qr_content(qr_content: str) -> bool:
    """
    Vérifie uniquement la validité du format QR Code.

    Ne vérifie pas l'existence de ProduitLine
    dans la base de données.
    """

    try:
        decode_qr_content(qr_content)

    except InvalidQRCodeError:
        return False

    return True


# ============================================================
# 6. RÉCUPÉRATION DE PRODUITLINE
# ============================================================

def get_produit_line_from_qr(
    qr_content: str,
) -> ProduitLine:
    """
    Retrouve une ProduitLine à partir de son QR Code.

    Charge également les principales informations
    du produit et du lot.

    Attention :
        Cette fonction identifie uniquement ProduitLine.

        Les permissions, la bijouterie et la disponibilité
        du stock doivent être vérifiées par le module appelant.
    """

    produit_line_id = decode_qr_content(
        qr_content
    )

    try:

        return (
            ProduitLine.objects
            .select_related(
                "lot",
                "produit",
                "produit__categorie",
                "produit__modele",
                "produit__marque",
                "produit__purete",
            )
            .get(pk=produit_line_id)
        )

    except ProduitLine.DoesNotExist as exc:

        raise ProduitLineNotFoundError(
            "Aucune ProduitLine ne correspond "
            "à ce QR Code."
        ) from exc
        
        

