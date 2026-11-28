# from django.utils import timezone


# def build_compte_created_message(compte, montant_initial):
#     client = compte.client

#     return (
#         f"Bonjour {client.prenom} {client.nom},\n\n"
#         f"Nous vous informons que votre compte dépôt a été créé avec succès.\n\n"
#         f"Numéro de compte : {compte.numero_compte}\n"
#         f"Dépôt initial : {montant_initial} FCFA\n"
#         f"Solde actuel : {compte.solde} FCFA\n"
#         f"Date : {timezone.localtime(timezone.now()).strftime('%d/%m/%Y %H:%M')}\n\n"
#         f"Merci de votre confiance.\n"
#         f"BIJOUTERIE RIO GOLD"
#     )
    

# def build_compte_depot_message(tx):
#     client = tx.compte.client

#     return (
#         f"Bonjour {client.prenom} {client.nom},\n\n"
#         f"Votre opération de {tx.get_type_transaction_display().lower()} "
#         f"a été effectuée avec succès.\n\n"
#         f"Montant : {tx.montant} FCFA\n"
#         f"Solde actuel : {tx.solde_apres} FCFA\n"
#         f"Référence : {tx.reference or '-'}\n"
#         f"Date : {timezone.localtime(tx.date_transaction).strftime('%d/%m/%Y %H:%M')}\n\n"
#         f"Merci de votre confiance.\n"
#         f"BIJOUTERIE RIO GOLD"
#     )
    

# def send_compte_created_notification(compte, montant_initial):
#     client = compte.client
#     telephone = client.telephone

#     if not telephone:
#         return False

#     message = build_compte_created_message(
#         compte,
#         montant_initial
#     )

#     print("MESSAGE À ENVOYER :", telephone)
#     print(message)

#     return True

# def send_compte_depot_notification(tx):
#     client = tx.compte.client
#     telephone = client.telephone

#     if not telephone:
#         return False

#     message = build_compte_depot_message(tx)

#     # Ici tu branches WhatsApp / SMS / Orange SMS / Twilio / Meta WhatsApp API
#     print("MESSAGE À ENVOYER :", telephone, message)

#     return True


# # Paiement facture
# def build_compte_depot_facture_message(tx):
#     client = tx.compte.client
#     reference_facture = (tx.reference or "").replace("FACTURE-", "")

#     return (
#         f"Bonjour {client.prenom} {client.nom},\n\n"
#         f"Nous vous informons qu'un montant de {tx.montant} FCFA "
#         f"a été prélevé sur votre compte dépôt pour le règlement "
#         f"de votre facture N° {reference_facture or '-'}.\n\n"
#         f"Solde disponible sur votre compte dépôt : "
#         f"{tx.solde_apres} FCFA.\n\n"
#         f"Date de l'opération : "
#         f"{timezone.localtime(tx.date_transaction).strftime('%d/%m/%Y %H:%M')}\n\n"
#         f"Merci de votre confiance.\n\n"
#         f"BIJOUTERIE RIO GOLD"
#     )
    
    

# def send_compte_depot_facture_notification(tx):
#     client = tx.compte.client
#     telephone = client.telephone

#     if not telephone:
#         return False

#     message = build_compte_depot_facture_message(tx)

#     print("MESSAGE À ENVOYER :", telephone)
#     print(message)

#     return True



# compte_depot/services/notifications.py

import logging
from decimal import Decimal

from django.utils import timezone

from compte_depot.models import CompteDepotTransaction

logger = logging.getLogger(__name__)


# ============================================================
# 1. FORMATAGE DES MONTANTS
# ============================================================

def _format_montant(montant):

    montant = Decimal(str(montant))

    if montant == montant.to_integral_value():

        return f"{montant:,.0f}".replace(",", " ")

    return (
        f"{montant:,.2f}"
        .replace(",", " ")
        .replace(".", ",")
    )


# ============================================================
# 2. FORMATAGE DES DATES
# ============================================================

def _format_date(date):

    if date is None:
        return "-"

    if timezone.is_aware(date):
        date = timezone.localtime(date)

    return date.strftime("%d/%m/%Y %H:%M")


# ============================================================
# 3. NOM COMPLET DU CLIENT
# ============================================================

def _get_client_name(client):

    prenom = (client.prenom or "").strip()

    nom = (client.nom or "").strip()

    return f"{prenom} {nom}".strip() or "Cher client"


# ============================================================
# 4. EXTRACTION DU NUMÉRO DE FACTURE
# ============================================================

def _get_numero_facture(reference):

    reference = (reference or "").strip()

    if not reference:
        return "-"

    if reference.startswith("FACTURE-"):

        reference = reference.removeprefix(
            "FACTURE-"
        )

        reference = reference.rsplit(
            "-PAIEMENT-",
            1,
        )[0]

    return reference or "-"


# ============================================================
# 5. SERVICE COMMUN D'ENVOI DES NOTIFICATIONS
# ============================================================

def _send_notification(
    *,
    telephone,
    message,
    notification_type,
):

    telephone = str(
        telephone or ""
    ).strip()

    if not telephone:

        logger.warning(
            "Notification %s non envoyée : "
            "numéro de téléphone absent.",
            notification_type,
        )

        return False

    # ========================================================
    # INTÉGRATION DU FOURNISSEUR DE NOTIFICATIONS
    # ========================================================
    #
    # WhatsApp Business API
    # Orange SMS API
    # Twilio
    # Autre fournisseur SMS
    #
    # Exemple :
    #
    # resultat = sms_service.send(
    #     telephone=telephone,
    #     message=message,
    # )
    #
    # return resultat.success
    #
    # ========================================================

    logger.info(
        "Notification %s préparée, "
        "mais aucun fournisseur SMS/WhatsApp configuré.",
        notification_type,
    )

    return False


# ============================================================
# 6. MESSAGE DE CRÉATION DU COMPTE DÉPÔT
# ============================================================

def build_compte_created_message(
    compte,
    montant_initial,
):

    client = compte.client

    nom_client = _get_client_name(client)

    return (
        f"Bonjour {nom_client},\n\n"

        "Nous vous informons que votre compte dépôt "
        "a été créé avec succès auprès de notre bijouterie.\n\n"

        f"Numéro de compte : {compte.numero_compte}\n"

        f"Dépôt initial : "
        f"{_format_montant(montant_initial)} FCFA\n"

        f"Solde actuel : "
        f"{_format_montant(compte.solde)} FCFA\n"

        f"Date : "
        f"{_format_date(compte.created_at)}\n\n"

        "Merci de votre confiance.\n\n"

        "BIJOUTERIE RIO GOLD\n"
        "L'élégance à l'état pur."
    )


# ============================================================
# 7. MESSAGE DE DÉPÔT OU DE RETRAIT
# ============================================================

def build_compte_depot_message(tx):

    client = tx.compte.client

    nom_client = _get_client_name(client)

    if tx.type_transaction == CompteDepotTransaction.TYPE_DEPOT:

        operation = (
            "Votre dépôt a été effectué avec succès."
        )

    elif tx.type_transaction == CompteDepotTransaction.TYPE_RETRAIT:

        operation = (
            "Votre retrait a été effectué avec succès."
        )

    else:

        raise ValueError(
            "Type de transaction inconnu."
        )

    return (
        f"Bonjour {nom_client},\n\n"

        f"{operation}\n\n"

        f"Numéro de compte : "
        f"{tx.compte.numero_compte}\n"

        f"Montant : "
        f"{_format_montant(tx.montant)} FCFA\n"

        f"Solde actuel : "
        f"{_format_montant(tx.solde_apres)} FCFA\n"

        f"Référence : {tx.reference or '-'}\n"

        f"Date : "
        f"{_format_date(tx.date_transaction)}\n\n"

        "Merci de votre confiance.\n\n"

        "BIJOUTERIE RIO GOLD\n"
        "L'élégance à l'état pur."
    )


# ============================================================
# 8. MESSAGE DE PAIEMENT D'UNE FACTURE
# ============================================================

def build_compte_depot_facture_message(tx):

    client = tx.compte.client

    nom_client = _get_client_name(client)

    numero_facture = _get_numero_facture(
        tx.reference
    )

    return (
        f"Bonjour {nom_client},\n\n"

        "Nous vous informons qu'un paiement "
        "a été effectué depuis votre compte dépôt "
        "pour le règlement de votre facture.\n\n"

        f"Numéro de facture : {numero_facture}\n"

        f"Numéro de compte : "
        f"{tx.compte.numero_compte}\n"

        f"Montant prélevé : "
        f"{_format_montant(tx.montant)} FCFA\n"

        f"Solde disponible : "
        f"{_format_montant(tx.solde_apres)} FCFA\n"

        f"Date de l'opération : "
        f"{_format_date(tx.date_transaction)}\n\n"

        "Merci de votre confiance.\n\n"

        "BIJOUTERIE RIO GOLD\n"
        "L'élégance à l'état pur."
    )


# ============================================================
# 9. NOTIFICATION DE CRÉATION DU COMPTE
# ============================================================

def send_compte_created_notification(
    compte,
    montant_initial,
):

    client = compte.client

    message = build_compte_created_message(
        compte,
        montant_initial,
    )

    return _send_notification(
        telephone=client.telephone,
        message=message,
        notification_type="COMPTE_CREATED",
    )


# ============================================================
# 10. NOTIFICATION DE DÉPÔT OU DE RETRAIT
# ============================================================

def send_compte_depot_notification(tx):

    if tx.statut != CompteDepotTransaction.STAT_TERMINE:

        return False

    client = tx.compte.client

    message = build_compte_depot_message(tx)

    return _send_notification(
        telephone=client.telephone,
        message=message,
        notification_type=tx.type_transaction,
    )


# ============================================================
# 11. NOTIFICATION DE PAIEMENT D'UNE FACTURE
# ============================================================

def send_compte_depot_facture_notification(tx):

    if tx.statut != CompteDepotTransaction.STAT_TERMINE:

        return False

    if tx.type_transaction != CompteDepotTransaction.TYPE_RETRAIT:

        return False

    client = tx.compte.client

    message = build_compte_depot_facture_message(tx)

    return _send_notification(
        telephone=client.telephone,
        message=message,
        notification_type="PAIEMENT_FACTURE",
    )
    
