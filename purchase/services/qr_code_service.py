# purchase/services/qr_code_service.py

from __future__ import annotations

import re

from purchase.models import ProduitLine

# ============================================================
# 1. CONFIGURATION DU QR CODE
# ============================================================

QR_PREFIX = "PL:"

BASE36_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

BASE36_BASE = 36

# Valeur maximale d'un BigAutoField signé.
MAX_PRODUIT_LINE_ID = 9_223_372_036_854_775_807

# Un BigAutoField nécessite au maximum 13 caractères Base36.
MAX_BASE36_LENGTH = 13

# Préfixe PL: + identifiant Base36 en majuscules.
# Aucun zéro initial n'est autorisé.
QR_PATTERN = re.compile(
    r"PL:([1-9A-Z][0-9A-Z]{0,12})"
)

BASE36_PATTERN = re.compile(
    r"[1-9A-Z][0-9A-Z]{0,12}"
)

# ============================================================
# 2. EXCEPTIONS MÉTIER
# ============================================================

class QRCodeError(ValueError):
    """
    Exception générale liée aux QR codes ProduitLine.
    """

    pass

class InvalidQRCodeError(QRCodeError):
    """
    QR code ou identifiant invalide.
    """

    pass

class ProduitLineNotFoundError(QRCodeError):
    """
    Aucune ProduitLine ne correspond au QR code.
    """

    pass

# ============================================================
# 3. VALIDATION DE L'IDENTIFIANT NUMÉRIQUE
# ============================================================

def validate_produit_line_id(
    produit_line_id: int,
) -> int:
    """
    Vérifie que l'identifiant correspond à un entier
    strictement positif compatible avec BigAutoField.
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
# 4. ENCODAGE BASE36
# ============================================================

def encode_base36(value: int) -> str:
    """
    Convertit un identifiant numérique en Base36.

    Exemples :
        1          -> 1
        35         -> Z
        36         -> 10
        100        -> 2S
        1000       -> RS
        1000000    -> LFLS
        1000000000 -> GJDGXS

    La conversion est entièrement réversible.

    Aucune modification de la base de données.
    """

    value = validate_produit_line_id(value)

    caracteres = []

    while value > 0:

        value, reste = divmod(
            value,
            BASE36_BASE,
        )

        caracteres.append(
            BASE36_ALPHABET[reste]
        )

    return "".join(reversed(caracteres))

# ============================================================
# 5. DÉCODAGE BASE36
# ============================================================

def decode_base36(value: str) -> int:
    """
    Convertit une chaîne Base36 en identifiant numérique.

    Exemples :
        1      -> 1
        Z      -> 35
        10     -> 36
        2S     -> 100
        RS     -> 1000
        LFLS   -> 1000000
        GJDGXS -> 1000000000

    Seules les lettres majuscules et les chiffres
    sont autorisés.
    """

    if not isinstance(value, str):
        raise InvalidQRCodeError(
            "La valeur Base36 doit être une chaîne."
        )

    if not BASE36_PATTERN.fullmatch(value):
        raise InvalidQRCodeError(
            "Identifiant Base36 invalide."
        )

    try:

        produit_line_id = int(
            value,
            BASE36_BASE,
        )

    except ValueError as exc:

        raise InvalidQRCodeError(
            "Impossible de décoder l'identifiant Base36."
        ) from exc

    return validate_produit_line_id(
        produit_line_id
    )

# ============================================================
# 6. CONSTRUCTION DU QR DEPUIS UN IDENTIFIANT
# ============================================================

def build_qr_content_from_id(
    produit_line_id: int,
) -> str:
    """
    Construit le contenu du QR code à partir
    d'un identifiant numérique ProduitLine.

    Exemple :
        1000000 -> PL:LFLS

    Cette fonction ne réalise aucune recherche
    dans la base de données.
    """

    identifiant_base36 = encode_base36(
        produit_line_id
    )

    return f"{QR_PREFIX}{identifiant_base36}"

# ============================================================
# 7. CONSTRUCTION DU QR DEPUIS UNE PRODUITLINE
# ============================================================

def build_qr_content(
    produit_line: ProduitLine,
) -> str:
    """
    Génère le contenu officiel du QR code ProduitLine.

    FORMAT OFFICIEL
    ---------------

        PL:<ID_BASE36>

    Exemple :
        ProduitLine.pk = 1000000
        QR = PL:LFLS

    RÈGLES MÉTIER
    -------------

    - Un QR code par ProduitLine.
    - Toutes les unités d'une même ProduitLine
      possèdent le même QR code.
    - L'identifiant numérique reste inchangé.
    - L'UUID reste conservé.
    - Aucun changement de stock.
    - Aucune modification de la base de données.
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
            "La ProduitLine doit être enregistrée "
            "avant la génération du QR code."
        )

    return build_qr_content_from_id(
        produit_line.pk
    )

# ============================================================
# 8. DÉCODAGE DU QR CODE
# ============================================================

def decode_qr_content(
    qr_content: str,
) -> int:
    """
    Décode un QR code ProduitLine.

    FORMAT ATTENDU
    --------------

        PL:<ID_BASE36>

    Exemples :
        PL:1      -> 1
        PL:2S     -> 100
        PL:RS     -> 1000
        PL:LFLS   -> 1000000
        PL:GJDGXS -> 1000000000

    RETOUR
    ------

    Identifiant numérique ProduitLine de type int.

    Cette fonction ne réalise aucune recherche
    dans la base de données.
    """

    if not isinstance(qr_content, str):
        raise InvalidQRCodeError(
            "Le QR code doit être une chaîne."
        )

    qr_content = qr_content.strip()

    if not qr_content:
        raise InvalidQRCodeError(
            "Le QR code est vide."
        )

    match = QR_PATTERN.fullmatch(
        qr_content
    )

    if match is None:
        raise InvalidQRCodeError(
            "Format QR code invalide. "
            "Format attendu : PL:<ID_BASE36>."
        )

    identifiant_base36 = match.group(1)

    return decode_base36(
        identifiant_base36
    )

# ============================================================
# 9. VALIDATION DU FORMAT QR
# ============================================================

def is_valid_qr_content(
    qr_content: str,
) -> bool:
    """
    Vérifie si le contenu d'un QR code est valide.

    Ne vérifie pas l'existence de ProduitLine
    dans la base de données.

    Retourne :
        True  : format valide.
        False : format invalide.
    """

    try:

        decode_qr_content(qr_content)

    except InvalidQRCodeError:

        return False

    return True

# ============================================================
# 10. RÉCUPÉRATION DE LA PRODUITLINE
# ============================================================

def get_produit_line_from_qr(
    qr_content: str,
) -> ProduitLine:
    """
    Récupère une ProduitLine à partir de son QR code.

    PROCESSUS
    ---------

    1. Validation du QR code.
    2. Décodage Base36.
    3. Récupération de l'identifiant numérique.
    4. Recherche de ProduitLine par clé primaire.

    IMPORTANT
    ---------

    Cette fonction ne contrôle pas les autorisations
    de l'utilisateur connecté.

    Les services métier appelants doivent appliquer
    les contrôles suivants :

    - Administrateur.
    - Manager et bijouteries affectées.
    - Vendeur et bijouterie.
    - Affectation VendorStock.
    - Disponibilité du stock.

    Aucun stock n'est modifié.
    """

    produit_line_id = decode_qr_content(
        qr_content
    )

    try:

        return (
            ProduitLine.objects
            .select_related(
                "lot",
                "lot__achat",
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
            "à ce QR code."
        ) from exc