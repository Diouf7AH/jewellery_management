# sale/services/facture_pdf_service.py

from __future__ import annotations

import re
from io import BytesIO

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from sale.models import Facture, VenteProduit
from sale.pdf.facture_A5_portrait import build_facture_a5_portrait_pdf
from sale.pdf.facture_A5_portrait.theme import PAGE_SIZE
from sale.services.facture_hash_service import verify_facture_hash
from sale.services.facture_pdf_data_service import build_facture_pdf_data

# ============================================================
# 1. URL DU PDF
# ============================================================

def _facture_pdf_url(facture) -> str | None:
    """
    Retourne l'URL du PDF enregistré.

    Compatible avec les stockages Django
    locaux et distants.

    Retourne None lorsque le stockage
    ne fournit pas d'URL.
    """

    if not facture.facture_pdf:
        return None

    try:
        return facture.facture_pdf.url

    except (
        ValueError,
        NotImplementedError,
        OSError,
    ):
        return None

# ============================================================
# 2. VALIDATION DE LA FACTURE
# ============================================================

def _valider_facture_pdf(
    facture: Facture,
) -> None:
    """
    Vérifie les conditions de génération
    du PDF définitif Rio-Gold.

    Les proformas sont générées à la demande
    et ne sont pas enregistrées dans facture_pdf.

    Aucune modification de la base de données.
    """

    # ========================================================
    # 1. TYPE DE FACTURE
    # ========================================================

    if facture.type_facture != Facture.TYPE_FACTURE:
        raise ValidationError({
            "type_facture": (
                "Seule une facture définitive peut "
                "être enregistrée en PDF."
            )
        })

    # ========================================================
    # 2. VENTE ASSOCIÉE
    # ========================================================

    if not facture.vente_id:
        raise ValidationError({
            "vente": (
                "La facture doit être associée "
                "à une vente."
            )
        })

    # ========================================================
    # 3. BIJOUTERIE
    # ========================================================

    if not facture.bijouterie_id:
        raise ValidationError({
            "bijouterie": (
                "La bijouterie est obligatoire."
            )
        })

    if (
        facture.bijouterie_id
        != facture.vente.bijouterie_id
    ):
        raise ValidationError({
            "bijouterie": (
                "La facture et la vente appartiennent "
                "à des bijouteries différentes."
            )
        })

    # ========================================================
    # 4. PRÉSENCE DE BIJOUX
    # ========================================================

    if not VenteProduit.objects.filter(
        vente_id=facture.vente_id
    ).exists():
        raise ValidationError({
            "vente": (
                "Impossible de générer une facture "
                "pour une vente contenant uniquement "
                "des prestations."
            )
        })

    # ========================================================
    # 5. PAIEMENT INTÉGRAL
    # ========================================================

    if (
        facture.status != Facture.STAT_PAYE
        or not facture.est_reglee()
    ):
        raise ValidationError({
            "facture": (
                "La facture définitive nécessite "
                "un paiement intégral."
            )
        })

    # ========================================================
    # 6. CONSOMMATION DU STOCK
    # ========================================================

    if not facture.stock_consumed:
        raise ValidationError({
            "stock": (
                "Le stock doit être consommé avant "
                "la génération du PDF définitif."
            )
        })

    # ========================================================
    # 7. SIGNATURE HMAC-SHA256
    # ========================================================

    if not facture.integrity_hash:
        raise ValidationError({
            "integrity_hash": (
                "La signature HMAC-SHA256 "
                "est obligatoire."
            )
        })

    if not facture.signed_at:
        raise ValidationError({
            "signed_at": (
                "La date de signature est obligatoire."
            )
        })

    if not verify_facture_hash(facture):
        raise ValidationError({
            "integrity_hash": (
                "La signature de la facture "
                "est invalide."
            )
        })

    # ========================================================
    # 8. QR CODE OFFICIEL
    # ========================================================

    if not facture.qr_code_image:
        raise ValidationError({
            "qr_code_image": (
                "Le QR code officiel doit être "
                "généré avant le PDF définitif."
            )
        })

    if not facture.qr_code_image.storage.exists(
        facture.qr_code_image.name
    ):
        raise ValidationError({
            "qr_code_image": (
                "Le fichier physique du QR code "
                "est introuvable."
            )
        })

# ============================================================
# 3. NOM DU FICHIER
# ============================================================

def _nom_fichier_pdf(
    facture: Facture,
) -> str:
    """
    Produit un nom de fichier sécurisé
    pour une facture définitive.
    """

    numero = str(
        facture.numero_facture
        or facture.pk
    )

    numero_securise = re.sub(
        r"[^A-Za-z0-9_-]",
        "_",
        numero,
    )

    numero_securise = (
        numero_securise[:100]
        or str(facture.pk)
    )

    return (
        f"facture_{numero_securise}_"
        f"{facture.pk}.pdf"
    )


def _valider_format_pdf_a5(
    pdf_content: bytes,
) -> None:
    """
    Vérifie que toutes les pages du PDF
    respectent le format A5 portrait.

    Dimensions :
        148 x 210 mm.

    Aucune modification du document PDF.
    """

    expected_width, expected_height = PAGE_SIZE

    # Tolérance exprimée en points PDF.
    tolerance = 0.5

    try:
        reader = PdfReader(
            BytesIO(pdf_content)
        )

        if not reader.pages:
            raise ValidationError({
                "facture_pdf": (
                    "Le PDF ne contient aucune page."
                )
            })

        for index, page in enumerate(
            reader.pages,
            start=1,
        ):

            width = float(page.mediabox.width)
            height = float(page.mediabox.height)

            rotation = int(page.rotation or 0) % 360

            if (
                abs(width - expected_width) > tolerance
                or abs(height - expected_height) > tolerance
                or rotation != 0
            ):
                raise ValidationError({
                    "facture_pdf": (
                        f"La page {index} ne respecte pas "
                        "le format A5 portrait."
                    )
                })

    except PdfReadError as exc:
        raise ValidationError({
            "facture_pdf": (
                "Le document PDF généré est illisible."
            )
        }) from exc


# ============================================================
# 4. GÉNÉRATION DU PDF
# ============================================================
def _generer_pdf_a5(data: dict) -> bytes:
    """
    Génère et contrôle le PDF A5 portrait
    en mémoire.

    Ne modifie aucune donnée Django.
    """

    with BytesIO() as buffer:

        build_facture_a5_portrait_pdf(
            buffer,
            data,
        )

        pdf_content = buffer.getvalue()

    if not pdf_content:
        raise ValidationError({
            "facture_pdf": (
                "La génération du PDF a produit "
                "un document vide."
            )
        })

    if not pdf_content.startswith(b"%PDF-"):
        raise ValidationError({
            "facture_pdf": (
                "Le document généré n'est pas "
                "un fichier PDF valide."
            )
        })

    # Contrôle physique de toutes les pages.
    _valider_format_pdf_a5(
        pdf_content
    )

    return pdf_content

# ============================================================
# 5. SERVICE PRINCIPAL
# ============================================================

@transaction.atomic
def generate_facture_pdf(
    facture: Facture,
) -> str | None:
    """
    Génère et enregistre le PDF A5 portrait
    d'une facture définitive Rio-Gold.

    Conditions :
        - facture enregistrée ;
        - vente contenant au moins un bijou ;
        - paiement intégral ;
        - stock consommé ;
        - signature HMAC-SHA256 valide ;
        - QR code officiel disponible.

    Règles :
        - aucune proforma enregistrée ;
        - aucun remplacement automatique ;
        - aucune modification du stock ;
        - aucune modification des paiements ;
        - aucune nouvelle génération sur une
          facture verrouillée.

    Retour :
        URL du PDF ou None.
    """

    # ========================================================
    # 1. IDENTIFIANT
    # ========================================================

    if (
        facture is None
        or getattr(facture, "pk", None) is None
    ):
        raise ValidationError({
            "facture": (
                "Une facture enregistrée "
                "est obligatoire."
            )
        })

    # ========================================================
    # 2. VERROUILLAGE SQL
    # ========================================================

    try:
        facture = (
            Facture.objects
            .select_for_update()
            .get(pk=facture.pk)
        )

    except Facture.DoesNotExist as exc:
        raise ValidationError({
            "facture": "Facture introuvable."
        }) from exc

    # ========================================================
    # 3. VALIDATION
    # ========================================================

    _valider_facture_pdf(facture)

    # ========================================================
    # 4. PDF DÉJÀ EXISTANT
    # ========================================================

    if facture.facture_pdf:

        nom_pdf = facture.facture_pdf.name

        # Détection des anciennes proformas enregistrées.
        nom_fichier = nom_pdf.rsplit("/", 1)[-1]

        if nom_fichier.lower().startswith("proforma_"):
            raise ValidationError({
                "facture_pdf": (
                    "Une ancienne proforma est enregistrée "
                    "dans le champ facture_pdf. "
                    "Une régularisation est nécessaire."
                )
            })

        # Vérification du fichier physique.
        if not facture.facture_pdf.storage.exists(
            nom_pdf
        ):
            raise ValidationError({
                "facture_pdf": (
                    "Le PDF original est introuvable "
                    "dans le stockage."
                )
            })

        # Ne jamais remplacer le document existant.
        return _facture_pdf_url(facture)

    # ========================================================
    # 5. PROTECTION DU VERROUILLAGE
    # ========================================================

    if facture.is_locked:
        raise ValidationError({
            "facture": (
                "Une facture verrouillée ne peut pas "
                "recevoir un nouveau PDF."
            )
        })

    # ========================================================
    # 6. DONNÉES CENTRALISÉES
    # ========================================================

    try:
        data = build_facture_pdf_data(
            facture
        )

    except ValueError as exc:
        raise ValidationError({
            "facture_pdf": str(exc)
        }) from exc

    # ========================================================
    # 7. GÉNÉRATION A5 PORTRAIT
    # ========================================================

    pdf_content = _generer_pdf_a5(
        data
    )

    # ========================================================
    # 8. NOM DU FICHIER
    # ========================================================

    filename = _nom_fichier_pdf(
        facture
    )

    # ========================================================
    # 9. ENREGISTREMENT DU PDF
    # ========================================================

    facture.facture_pdf.save(
        filename,
        ContentFile(pdf_content),
        save=False,
    )

    facture.save(
        update_fields=[
            "facture_pdf",
        ]
    )

    # ========================================================
    # 10. RETOUR
    # ========================================================

    return _facture_pdf_url(
        facture
    )
    

