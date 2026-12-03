# sale/tests/factories.py

from decimal import Decimal
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import transaction

from compte_depot.models import ClientDepot, CompteDepot
from purchase.models import Achat, Fournisseur, Lot, ProduitLine
from sale.models import Client, ClientBijouterie, ModePaiement
from staff.models import Cashier, Manager
from stock.models import Stock, VendorStock
from store.models import (Bijouterie, Categorie, Marque, MarquePurete, Modele,
                          Produit, Purete)
from vendor.models import Vendor

User = get_user_model()

ZERO = Decimal("0.00")


# ============================================================
# 1. IDENTIFIANTS DE TEST
# ============================================================

def unique_token():
    return uuid4().hex[:12]


# ============================================================
# 2. UTILISATEUR
# ============================================================

def create_user(**overrides):

    defaults = {
        "email": f"test-{unique_token()}@example.test",
        "first_name": "Utilisateur",
        "last_name": "Test",
        "is_active": True,
        "is_email_verified": True,
        "is_staff": False,
        "password": None,
    }

    defaults.update(overrides)

    return User.objects.create_user(**defaults)


# ============================================================
# 3. BIJOUTERIE
# ============================================================

def create_bijouterie(**overrides):

    defaults = {
        "nom": f"Rio-Gold Test {unique_token()}",
        "adresse": "Dakar - Sénégal",
        "appliquer_tva": False,
        "taux_tva": ZERO,
    }

    defaults.update(overrides)

    return Bijouterie.objects.create(**defaults)


# ============================================================
# 4. VENDEUR
# ============================================================

def create_vendor(
    *,
    bijouterie,
    user=None,
    **overrides,
):

    if user is None:
        user = create_user(
            is_staff=True,
            first_name="Vendeur",
        )

    defaults = {
        "user": user,
        "bijouterie": bijouterie,
        "verifie": True,
    }

    defaults.update(overrides)

    return Vendor.objects.create(**defaults)


# ============================================================
# 5. CAISSIER
# ============================================================

def create_cashier(
    *,
    bijouterie,
    user=None,
    **overrides,
):

    if user is None:
        user = create_user(
            is_staff=True,
            first_name="Caissier",
        )

    defaults = {
        "user": user,
        "bijouterie": bijouterie,
        "verifie": True,
    }

    defaults.update(overrides)

    return Cashier.objects.create(**defaults)


# ============================================================
# 6. MANAGER
# ============================================================

@transaction.atomic
def create_manager(
    *,
    bijouteries,
    user=None,
    **overrides,
):

    if user is None:
        user = create_user(
            is_staff=True,
            first_name="Manager",
        )

    defaults = {
        "user": user,
        "verifie": True,
    }

    defaults.update(overrides)

    manager = Manager.objects.create(**defaults)

    manager.bijouteries.set(bijouteries)

    return manager


# ============================================================
# 7. CATEGORIE
# ============================================================

def create_categorie(**overrides):

    defaults = {
        "nom": f"Bague {unique_token()}",
    }

    defaults.update(overrides)

    return Categorie.objects.create(**defaults)


# ============================================================
# 8. MODELE
# ============================================================

def create_modele(
    *,
    categorie,
    **overrides,
):

    defaults = {
        "modele": f"Alliance {unique_token()}",
        "categorie": categorie,
    }

    defaults.update(overrides)

    return Modele.objects.create(**defaults)


# ============================================================
# 9. MARQUE
# ============================================================

def create_marque(**overrides):

    defaults = {
        "marque": f"Marque {unique_token()}",
    }

    defaults.update(overrides)

    return Marque.objects.create(**defaults)


# ============================================================
# 10. PURETE
# ============================================================

def create_purete(purete="18"):

    instance, _ = Purete.objects.get_or_create(
        purete=str(purete)
    )

    return instance


# ============================================================
# 11. TARIF MARQUE / PURETE
# ============================================================

def create_tarif(
    *,
    marque,
    purete,
    prix=Decimal("50000.00"),
):

    tarif, _ = MarquePurete.objects.update_or_create(
        marque=marque,
        purete=purete,
        defaults={
            "prix": prix,
        },
    )

    return tarif


# ============================================================
# 12. PRODUIT
# ============================================================

@transaction.atomic
def create_produit(
    *,
    categorie=None,
    modele=None,
    marque=None,
    purete=None,
    **overrides,
):

    if categorie is None:
        if modele is not None:
            categorie = modele.categorie
        else:
            categorie = create_categorie()

    if modele is None:
        modele = create_modele(
            categorie=categorie,
        )

    if marque is None:
        marque = create_marque()

    if purete is None:
        purete = create_purete("18")

    defaults = {
        "categorie": categorie,
        "modele": modele,
        "marque": marque,
        "purete": purete,
        "matiere": "or",
        "genre": "F",
        "poids": Decimal("3.00"),
        "taille": Decimal("18.00"),
    }

    defaults.update(overrides)

    return Produit.objects.create(**defaults)


# ============================================================
# 13. FOURNISSEUR
# ============================================================

def create_fournisseur(**overrides):

    defaults = {
        "nom": "Fournisseur",
        "prenom": "Test",
        "telephone": str(
            770000000 + uuid4().int % 10000000
        ),
    }

    defaults.update(overrides)

    return Fournisseur.objects.create(**defaults)


# ============================================================
# 14. ACHAT
# ============================================================

def create_achat(
    *,
    bijouterie,
    fournisseur=None,
    **overrides,
):

    if fournisseur is None:
        fournisseur = create_fournisseur()

    defaults = {
        "fournisseur": fournisseur,
        "bijouterie": bijouterie,
        "frais_transport": ZERO,
        "frais_douane": ZERO,
        "status": Achat.STATUS_CONFIRMED,
    }

    defaults.update(overrides)

    achat = Achat(**defaults)

    achat.full_clean()
    achat.save()

    return achat


# ============================================================
# 15. LOT
# ============================================================

def create_lot(
    *,
    achat,
    **overrides,
):

    defaults = {
        "achat": achat,
        "numero_lot": f"LOT-TEST-{unique_token()}",
        "description": "Lot de test",
    }

    defaults.update(overrides)

    return Lot.objects.create(**defaults)


# ============================================================
# 16. PRODUIT LINE
# ============================================================

@transaction.atomic
def create_produit_line(
    *,
    lot,
    produit=None,
    quantite=10,
    **overrides,
):

    if produit is None:
        produit = create_produit()

    defaults = {
        "lot": lot,
        "produit": produit,
        "quantite": quantite,
        "etat": "N",
        "poids_unitaire_achat": produit.poids,
        "prix_achat_gramme": Decimal("40000.00"),
        "pourcentage_occasion": ZERO,
    }

    defaults.update(overrides)

    ligne = ProduitLine.objects.create(**defaults)

    lot.achat.update_total()

    return ligne


# ============================================================
# 17. STOCK MAGASIN
# ============================================================

def create_stock(
    *,
    produit_line,
    bijouterie=None,
    en_stock=None,
):

    if bijouterie is None:
        bijouterie = produit_line.lot.achat.bijouterie

    if en_stock is None:
        en_stock = produit_line.quantite

    return Stock.objects.create(
        produit_line=produit_line,
        bijouterie=bijouterie,
        en_stock=en_stock,
    )


# ============================================================
# 18. STOCK VENDEUR
# ============================================================

def create_vendor_stock(
    *,
    produit_line,
    vendor,
    quantite_allouee=5,
    quantite_vendue=0,
):

    return VendorStock.objects.create(
        produit_line=produit_line,
        vendor=vendor,
        bijouterie=vendor.bijouterie,
        quantite_allouee=quantite_allouee,
        quantite_vendue=quantite_vendue,
    )


# ============================================================
# 19. CLIENT COMMERCIAL
# ============================================================

@transaction.atomic
def create_client(
    *,
    bijouterie=None,
    **overrides,
):

    defaults = {
        "prenom": "Client",
        "nom": "Test",
        "telephone": None,
    }

    defaults.update(overrides)

    client = Client.objects.create(**defaults)

    if bijouterie is not None:

        ClientBijouterie.objects.get_or_create(
            client=client,
            bijouterie=bijouterie,
        )

    return client


# ============================================================
# 20. CLIENT DEPOT
# ============================================================

@transaction.atomic
def create_client_depot(
    *,
    bijouterie,
    **overrides,
):

    defaults = {
        "prenom": "Client",
        "nom": "Depot Test",
        "telephone": str(
            780000000 + uuid4().int % 10000000
        ),
        "bijouterie": bijouterie,
    }

    defaults.update(overrides)

    client = ClientDepot.objects.create(**defaults)

    ClientBijouterie.objects.get_or_create(
        client=client,
        bijouterie=bijouterie,
    )

    return client


# ============================================================
# 21. COMPTE DEPOT
# ============================================================

def create_compte_depot(
    *,
    client,
    created_by=None,
    **overrides,
):

    defaults = {
        "client": client,
        "created_by": created_by,
        "numero_compte": f"DEP-TEST-{unique_token()}",
        "solde": ZERO,
    }

    defaults.update(overrides)

    compte = CompteDepot(**defaults)

    compte.full_clean()
    compte.save()

    return compte


# ============================================================
# 22. MODE DE PAIEMENT
# ============================================================

def create_mode_paiement(
    code="cash",
    **overrides,
):

    code = ModePaiement.normalize_code(code)

    noms = {
        "cash": "Espèces",
        "wave": "Wave",
        "orange_money": "Orange Money",
        "tpe": "TPE",
        "depot": "Compte dépôt",
    }

    defaults = {
        "nom": noms.get(code, code),
        "active": True,
        "est_mode_depot": code == "depot",
        "necessite_reference": code in {
            "wave",
            "orange_money",
            "tpe",
        },
    }

    defaults.update(overrides)

    mode, _ = ModePaiement.objects.update_or_create(
        code=code,
        defaults=defaults,
    )

    return mode


# ============================================================
# 23. ENVIRONNEMENT COMPLET DE VENTE
# ============================================================

@transaction.atomic
def create_sale_environment(
    *,
    quantite_achetee=10,
    quantite_allouee=5,
):

    if not 0 <= quantite_allouee <= quantite_achetee:
        raise ValueError(
            "Allocation incompatible avec "
            "la quantité achetée."
        )

    bijouterie = create_bijouterie()

    vendor = create_vendor(
        bijouterie=bijouterie,
    )

    cashier = create_cashier(
        bijouterie=bijouterie,
    )

    produit = create_produit()

    tarif = create_tarif(
        marque=produit.marque,
        purete=produit.purete,
    )

    achat = create_achat(
        bijouterie=bijouterie,
    )

    lot = create_lot(
        achat=achat,
    )

    produit_line = create_produit_line(
        lot=lot,
        produit=produit,
        quantite=quantite_achetee,
    )

    stock = create_stock(
        produit_line=produit_line,
        bijouterie=bijouterie,
        en_stock=(
            quantite_achetee - quantite_allouee
        ),
    )

    vendor_stock = create_vendor_stock(
        produit_line=produit_line,
        vendor=vendor,
        quantite_allouee=quantite_allouee,
    )

    client = create_client(
        bijouterie=bijouterie,
    )

    cash = create_mode_paiement("cash")

    wave = create_mode_paiement("wave")

    depot = create_mode_paiement("depot")

    return {
        "bijouterie": bijouterie,
        "vendor": vendor,
        "vendor_user": vendor.user,
        "cashier": cashier,
        "cashier_user": cashier.user,
        "produit": produit,
        "tarif": tarif,
        "achat": achat,
        "lot": lot,
        "produit_line": produit_line,
        "stock": stock,
        "vendor_stock": vendor_stock,
        "client": client,
        "cash": cash,
        "wave": wave,
        "depot": depot,
    }
    
