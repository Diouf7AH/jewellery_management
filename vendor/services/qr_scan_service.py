# vendor/services/qr_scan_service.py

from __future__ import annotations

from backend.roles import get_role_name
from purchase.models import ProduitLine
from purchase.services.qr_code_service import decode_qr_content
from sale.services.sale_context_service import \
    resolve_vendor_and_bijouterie_for_sale
from stock.models import VendorStock

# ============================================================
# 1. DÉCODER LE QR CODE
# ============================================================

def decode_etiquette_qr(
    qr_content: str,
) -> int:
    """
    Décode le QR Code d'une étiquette RIO-GOLD.

    Format attendu :
        PL:<id ProduitLine>

    Exemples :
        PL:1254       -> 1254
        PL:1000000000 -> 1000000000

    La validation est entièrement centralisée dans :

        purchase/services/qr_code_service.py

    Retourne :
        L'identifiant entier de ProduitLine.

    Ne réalise aucune requête en base de données.
    Ne modifie aucun stock.

    L'ancien format PL:<uuid> n'est plus accepté.
    """

    return decode_qr_content(
        qr_content
    )


# ============================================================
# 2. IDENTIFIER LE VENDEUR ET VÉRIFIER LES PERMISSIONS
# ============================================================

def resolve_scan_vendor(
    user,
    vendor_email=None,
):
    """
    Résout le vendeur autorisé pour le scan QR.

    Réutilise les permissions communes de RIO-GOLD
    définies dans sale_context_service.py.

    Les règles d'accès des administrateurs,
    managers et vendeurs restent inchangées.

    Retourne :
        Le vendeur autorisé.
    """

    vendor, _ = (
        resolve_vendor_and_bijouterie_for_sale(
            user=user,
            role=get_role_name(user),
            vendor_email=vendor_email,
        )
    )

    return vendor


# ============================================================
# 3. RECHERCHER UN PRODUIT PAR QR CODE
# ============================================================

def rechercher_produit_par_qr(
    vendor,
    qr_content: str,
):
    """
    Recherche une ProduitLine à partir de son QR Code.

    Format :
        PL:<id ProduitLine>

    Vérifications :
        1. Validité du QR Code.
        2. Existence de ProduitLine.
        3. Appartenance à la bijouterie du vendeur.
        4. Affectation au vendeur.
        5. Disponibilité dans VendorStock.

    Retourne en cas de succès :
        ((produit_line, vendor_stock), None)

    Retourne en cas d'erreur métier :
        (None, code_erreur)

    Un QR Code invalide déclenche une InvalidQRCodeError,
    qui hérite de ValueError.

    Codes d'erreur métier :
        - PRODUIT_LINE_NOT_FOUND
        - STOCK_NOT_ASSIGNED
        - STOCK_INSUFFICIENT

    Ce service est exclusivement en lecture seule.

    Il ne modifie ni ProduitLine.quantite,
    ni VendorStock.quantite_allouee,
    ni VendorStock.quantite_vendue.
    """

    # ========================================================
    # 3.1. DÉCODAGE DU QR CODE
    # ========================================================

    produit_line_id = decode_etiquette_qr(
        qr_content
    )

    # ========================================================
    # 3.2. RECHERCHE DE PRODUITLINE
    # ========================================================

    produit_line = (
        ProduitLine.objects
        .select_related(
            "lot",
            "lot__achat",
            "produit",
            "produit__categorie",
            "produit__marque",
            "produit__purete",
            "produit__modele",
        )
        .filter(
            pk=produit_line_id,
            lot__achat__bijouterie_id=(
                vendor.bijouterie_id
            ),
        )
        .first()
    )

    if produit_line is None:

        return (
            None,
            "PRODUIT_LINE_NOT_FOUND",
        )

    # ========================================================
    # 3.3. VÉRIFICATION DU STOCK AFFECTÉ AU VENDEUR
    # ========================================================

    vendor_stock = (
        VendorStock.objects
        .filter(
            vendor=vendor,
            bijouterie_id=vendor.bijouterie_id,
            produit_line=produit_line,
        )
        .first()
    )

    if vendor_stock is None:

        return (
            None,
            "STOCK_NOT_ASSIGNED",
        )

    # ========================================================
    # 3.4. CALCUL DU STOCK DISPONIBLE
    # ========================================================

    quantite_disponible = (
        vendor_stock.quantite_allouee
        - vendor_stock.quantite_vendue
    )

    if quantite_disponible <= 0:

        return (
            None,
            "STOCK_INSUFFICIENT",
        )

    # ========================================================
    # 3.5. RETOUR DU PRODUIT ET DU STOCK VENDEUR
    # ========================================================

    return (
        (
            produit_line,
            vendor_stock,
        ),
        None,
    )