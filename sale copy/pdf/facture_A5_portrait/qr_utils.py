# sale/pdf/facture_A5_portrait/qr_utils.py

from __future__ import annotations

from io import BytesIO

from PIL import Image
from reportlab.lib.utils import ImageReader

# ============================================================
# 1. CONSTANTES DE SÉCURITÉ
# ============================================================

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

QR_MAX_BYTES = 2 * 1024 * 1024

QR_MAX_DIMENSION = 2048


# ============================================================
# 2. LECTURE DU QR CODE OFFICIEL
# ============================================================

def make_invoice_qr_reader(
    qr_code_bytes: bytes,
) -> ImageReader:
    """
    Convertit le QR officiel de la facture
    en ImageReader compatible avec ReportLab.

    Ce composant ne génère aucun QR code.

    Il utilise exclusivement les octets PNG
    transmis par facture_pdf_data_service.py.

    Aucun accès à la base de données.
    Aucun accès au système de stockage.
    Aucune modification du QR officiel.
    """

    # ========================================================
    # 1. VALIDATION DU TYPE
    # ========================================================

    if not isinstance(qr_code_bytes, bytes):
        raise ValueError(
            "Le QR code officiel doit être "
            "fourni sous forme d'octets."
        )

    # ========================================================
    # 2. VALIDATION DE LA TAILLE
    # ========================================================

    if not qr_code_bytes:
        raise ValueError(
            "Le QR code officiel est vide."
        )

    if len(qr_code_bytes) > QR_MAX_BYTES:
        raise ValueError(
            "Le QR code officiel dépasse "
            "la taille maximale autorisée."
        )

    # ========================================================
    # 3. VALIDATION DU FORMAT PNG
    # ========================================================

    if not qr_code_bytes.startswith(PNG_SIGNATURE):
        raise ValueError(
            "Le QR code officiel doit être "
            "une image PNG valide."
        )

    # ========================================================
    # 4. VALIDATION DE L'IMAGE
    # ========================================================

    try:

        with Image.open(
            BytesIO(qr_code_bytes)
        ) as image:

            if image.format != "PNG":
                raise ValueError(
                    "Format du QR code invalide."
                )

            largeur, hauteur = image.size

            if (
                largeur <= 0
                or hauteur <= 0
                or largeur != hauteur
                or largeur > QR_MAX_DIMENSION
                or hauteur > QR_MAX_DIMENSION
            ):
                raise ValueError(
                    "Dimensions du QR code invalides."
                )

            image.verify()

        # ====================================================
        # 5. CONVERSION REPORTLAB
        # ====================================================

        reader = ImageReader(
            BytesIO(qr_code_bytes)
        )

        # Force la lecture des pixels pour détecter
        # immédiatement une éventuelle corruption.
        reader.getRGBData()

        return reader

    except Exception as exc:

        raise ValueError(
            "Impossible de lire l'image "
            "du QR code officiel."
        ) from exc