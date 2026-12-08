# e_commerce/services/publication_service.py

from __future__ import annotations

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import (BooleanField, Case, CharField, Exists, OuterRef,
                              Subquery, Value, When)
from django.utils import timezone

from backend.permissions import _has_business_role
from backend.roles import ROLE_ADMIN, ROLE_MANAGER
from e_commerce.models import EcommerceProduit
from e_commerce.permissions import _admin_can_manage_ecommerce
from e_commerce.services.disponibilite_service import (
    get_disponibilite_produit, synchroniser_disponibilite_produit)
from store.models import Bijouterie, Produit

# ============================================================
# CHAMPS COMMERCIAUX MODIFIABLES
# ============================================================

CHAMPS_PUBLICATION_MODIFIABLES = {
    "nom_commercial",
    "description_courte",
    "description",
    "nouveaute",
    "vedette",
    "afficher_accueil",
    "ordre_affichage",
    "afficher_historique",
    "meta_title",
    "meta_description",
}


# ============================================================
# AUTORISATIONS
# ============================================================

def verifier_autorisations_publication(*, user) -> None:
    """
    Vérifie les autorisations de gestion du contenu
    global e-commerce.
    """

    if not _has_business_role(
        user,
        ROLE_ADMIN,
        ROLE_MANAGER,
        admin_checker=_admin_can_manage_ecommerce,
        require_manager_bijouterie=False,
    ):
        raise PermissionDenied(
            "Vous n'êtes pas autorisé à gérer "
            "les publications e-commerce."
        )


# ============================================================
# VALIDATION DES CHAMPS
# ============================================================

def _valider_champs_publication(donnees: dict) -> None:

    champs_invalides = (
        set(donnees)
        - CHAMPS_PUBLICATION_MODIFIABLES
    )

    if champs_invalides:
        raise ValidationError({
            champ: "Ce champ ne peut pas être modifié."
            for champ in sorted(champs_invalides)
        })


# ============================================================
# VALIDATION DES BIJOUTERIES
# ============================================================

def _valider_bijouteries(
    bijouterie_ids,
) -> list[int]:

    if not isinstance(
        bijouterie_ids,
        (list, tuple, set),
    ):
        raise ValidationError({
            "bijouteries": (
                "Une liste d'identifiants est attendue."
            )
        })

    ids = set()

    for identifiant in bijouterie_ids:

        if (
            isinstance(identifiant, bool)
            or not isinstance(identifiant, int)
            or identifiant <= 0
        ):
            raise ValidationError({
                "bijouteries": (
                    "Identifiant de bijouterie invalide."
                )
            })

        ids.add(identifiant)

    ids_existants = set(
        Bijouterie.objects.filter(
            pk__in=ids,
        ).values_list(
            "pk",
            flat=True,
        )
    )

    ids_invalides = ids - ids_existants

    if ids_invalides:
        raise ValidationError({
            "bijouteries": (
                "Bijouteries introuvables : "
                f"{sorted(ids_invalides)}."
            )
        })

    return sorted(ids)


# ============================================================
# VERROUILLAGE D'UNE PUBLICATION
# ============================================================

def _get_publication_verrouillee(
    *,
    publication_id: int,
) -> EcommerceProduit:

    publication = (
        EcommerceProduit.objects
        .select_for_update()
        .filter(pk=publication_id)
        .first()
    )

    if publication is None:
        raise ValidationError({
            "publication": (
                "Publication e-commerce introuvable."
            )
        })

    return publication


# ============================================================
# VALIDATION DE L'ACTIVATION
# ============================================================

def _verifier_activation(
    publication: EcommerceProduit,
) -> None:

    if not publication.bijouteries.exists():

        raise ValidationError({
            "bijouteries": (
                "Sélectionnez au moins une bijouterie "
                "avant de publier le produit."
            )
        })

    disponibilite = get_disponibilite_produit(
        publication,
    )

    # Un produit physiquement disponible
    # peut être publié, même sans stock libre.

    if disponibilite["stock_total"] > 0:
        return

    # Un ancien produit peut être publié
    # dans le catalogue historique.

    if (
        publication.afficher_historique
        and publication.date_premiere_disponibilite
        is not None
    ):
        return

    raise ValidationError({
        "stock": (
            "Ce produit ne possède aucun stock "
            "physique disponible et n'est pas "
            "éligible au catalogue historique."
        )
    })


# ============================================================
# 1. CRÉATION D'UNE PUBLICATION
# ============================================================

@transaction.atomic
def creer_publication_produit(
    *,
    produit_id: int,
    user,
    bijouterie_ids=None,
    **donnees,
) -> EcommerceProduit:
    """
    Crée une configuration e-commerce unique.

    La publication est désactivée par défaut.
    Aucun mouvement de stock n'est effectué.
    """

    verifier_autorisations_publication(
        user=user,
    )

    _valider_champs_publication(donnees)

    ids = _valider_bijouteries(
        [] if bijouterie_ids is None
        else bijouterie_ids
    )

    # Verrouiller le produit de référence afin
    # de sérialiser les créations concurrentes.

    produit = (
        Produit.objects
        .select_for_update()
        .filter(pk=produit_id)
        .first()
    )

    if produit is None:
        raise ValidationError({
            "produit": "Produit introuvable."
        })

    if EcommerceProduit.objects.filter(
        produit_id=produit.pk,
    ).exists():

        raise ValidationError({
            "produit": (
                "Ce produit possède déjà une "
                "publication e-commerce."
            )
        })

    publication = EcommerceProduit.objects.create(
        produit=produit,
        active=False,
        **donnees,
    )

    publication.bijouteries.set(ids)

    return publication


# ============================================================
# 2. MODIFICATION D'UNE PUBLICATION
# ============================================================

@transaction.atomic
def modifier_publication_produit(
    *,
    publication_id: int,
    user,
    bijouterie_ids=None,
    **donnees,
) -> EcommerceProduit:
    """
    Modifie les informations commerciales.

    Le produit de référence ne peut pas être changé.
    Les champs non transmis sont conservés.
    """

    verifier_autorisations_publication(
        user=user,
    )

    _valider_champs_publication(donnees)

    publication = _get_publication_verrouillee(
        publication_id=publication_id,
    )

    if bijouterie_ids is not None:

        ids = _valider_bijouteries(
            bijouterie_ids,
        )

        if publication.active and not ids:

            raise ValidationError({
                "bijouteries": (
                    "Une publication active doit "
                    "posséder au moins une bijouterie."
                )
            })

        publication.bijouteries.set(ids)

    for champ, valeur in donnees.items():

        setattr(
            publication,
            champ,
            valeur,
        )

    if donnees:

        publication.save(
            update_fields=[
                *donnees.keys(),
                "updated_at",
            ],
        )

    # Recalculer la disponibilité après modification
    # des bijouteries ou du contenu commercial.

    if publication.active:

        synchroniser_disponibilite_produit(
            produit_id=publication.produit_id,
        )

    publication.refresh_from_db()

    return publication


# ============================================================
# 3. ACTIVER UNE PUBLICATION
# ============================================================

@transaction.atomic
def publier_produit(
    *,
    publication_id: int,
    user,
) -> EcommerceProduit:
    """
    Active une publication e-commerce.

    La publication n'affecte ni le stock magasin,
    ni le stock libre, ni le stock vitrine.
    """

    verifier_autorisations_publication(
        user=user,
    )

    publication = _get_publication_verrouillee(
        publication_id=publication_id,
    )

    # Une publication déjà active ne doit pas
    # être activée une deuxième fois.

    if publication.active:
        return publication

    _verifier_activation(publication)

    publication.active = True

    # Conserver la date de première publication.

    if publication.date_publication is None:

        publication.date_publication = (
            timezone.now()
        )

    publication.save(
        update_fields=[
            "active",
            "date_publication",
            "updated_at",
        ],
    )

    synchroniser_disponibilite_produit(
        produit_id=publication.produit_id,
    )

    publication.refresh_from_db()

    return publication


# ============================================================
# 4. DÉSACTIVER UNE PUBLICATION
# ============================================================

@transaction.atomic
def depublier_produit(
    *,
    publication_id: int,
    user,
) -> EcommerceProduit:
    """
    Désactive une publication sans la supprimer.

    Les commandes, les réservations et
    l'historique sont conservés.
    """

    verifier_autorisations_publication(
        user=user,
    )

    publication = _get_publication_verrouillee(
        publication_id=publication_id,
    )

    if not publication.active:
        return publication

    publication.active = False

    publication.save(
        update_fields=[
            "active",
            "updated_at",
        ],
    )

    return publication


# ============================================================
# 5. CONSULTER LE STATUT DE PUBLICATION
# ============================================================

def get_statut_publication_produit(
    *,
    produit_id: int,
    bijouterie_id: int | None = None,
) -> dict:
    """
    Retourne le statut de publication global
    ou pour une bijouterie déterminée.

    Cette fonction ne modifie aucune donnée.
    """

    publication = (
        EcommerceProduit.objects
        .filter(produit_id=produit_id)
        .first()
    )

    if publication is None:

        return {
            "publication_id": None,
            "publication_uuid": None,
            "publication_existante": False,
            "publication_active": False,
            "bijouterie_autorisee": (
                False if bijouterie_id is not None
                else None
            ),
            "est_publie_ecommerce": False,
            "statut_publication": "non_configure",
        }

    bijouterie_autorisee = None

    if bijouterie_id is not None:

        bijouterie_autorisee = (
            publication.bijouteries.filter(
                pk=bijouterie_id,
            ).exists()
        )

    est_publie = (
        publication.active
        and bijouterie_autorisee is not False
    )

    if not publication.active:

        statut = "desactive"

    elif bijouterie_autorisee is False:

        statut = "bijouterie_non_autorisee"

    else:

        statut = "publie"

    return {
        "publication_id": publication.pk,
        "publication_uuid": str(publication.uuid),
        "publication_existante": True,
        "publication_active": publication.active,
        "bijouterie_autorisee": bijouterie_autorisee,
        "est_publie_ecommerce": est_publie,
        "statut_publication": statut,
    }
    

# ============================================================
# 6. ANNOTATIONS DE PUBLICATION POUR LES STOCKS
# ============================================================

def annoter_publication_ecommerce(queryset):
    """
    Ajoute les informations de publication e-commerce
    à un queryset Stock ou VendorStock.

    Le statut de publication tient compte :
    - du produit de référence ;
    - de l'activation de la publication ;
    - de la bijouterie concernée.

    Aucun mouvement de stock n'est effectué.
    """

    publications = (
        EcommerceProduit.objects
        .filter(
            produit_id=OuterRef(
                "produit_line__produit_id"
            ),
        )
        .order_by()
    )

    publications_autorisees = publications.filter(
        bijouteries__id=OuterRef(
            "bijouterie_id"
        ),
    )

    publications_actives = publications.filter(
        active=True,
    )

    publications_actives_autorisees = (
        publications_autorisees.filter(
            active=True,
        )
    )

    queryset = queryset.annotate(

        # Identifiant de la publication.
        publication_id=Subquery(
            publications.values("pk")[:1],
        ),

        # UUID de la publication.
        publication_uuid=Subquery(
            publications.values("uuid")[:1],
        ),

        # Une configuration existe.
        publication_existante=Exists(
            publications,
        ),

        # Publication active globalement.
        publication_active=Exists(
            publications_actives,
        ),

        # Bijouterie autorisée.
        bijouterie_autorisee=Exists(
            publications_autorisees,
        ),

        # Publication active dans cette bijouterie.
        est_publie_ecommerce=Exists(
            publications_actives_autorisees,
        ),
    )

    return queryset.annotate(

        statut_publication=Case(

            When(
                publication_existante=False,
                then=Value("non_configure"),
            ),

            When(
                publication_active=False,
                then=Value("desactive"),
            ),

            When(
                bijouterie_autorisee=False,
                then=Value(
                    "bijouterie_non_autorisee"
                ),
            ),

            default=Value("publie"),

            output_field=CharField(),
        ),
    )
    

