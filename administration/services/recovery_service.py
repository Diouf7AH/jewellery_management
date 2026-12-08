# administration/services/recovery_service.py

from __future__ import annotations

import logging

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.utils import timezone

from administration.models import AdminAuditLog, Administrator
from administration.services.audit_service import log_security_event
from administration.services.security_service import (activate_emergency_mode,
                                                      get_security_state)
from administration.services.session_service import (
    revoke_administrator_sessions, revoke_all_administrator_sessions)
from backend.roles import ROLE_ADMIN
from userauths.models import Role

User = get_user_model()

logger = logging.getLogger(__name__)


# ============================================================
# 1. MOTIFS DE RÉCUPÉRATION
# ============================================================

class RecoveryReason:

    PASSWORD_FORGOTTEN = "PASSWORD_FORGOTTEN"

    EMAIL_INACCESSIBLE = "EMAIL_INACCESSIBLE"

    ACCOUNT_LOCKED = "ACCOUNT_LOCKED"

    ACCOUNT_COMPROMISED = "ACCOUNT_COMPROMISED"

    CHOICES = {
        PASSWORD_FORGOTTEN: "Mot de passe oublié",
        EMAIL_INACCESSIBLE: "Adresse email inaccessible",
        ACCOUNT_LOCKED: "Compte bloqué",
        ACCOUNT_COMPROMISED: "Compte piraté ou suspect",
    }


# ============================================================
# 2. EXCEPTION DE RÉCUPÉRATION
# ============================================================

class AdminRecoveryError(Exception):
    """
    Exception métier liée à la récupération
    de l'administrateur principal.
    """

    pass


# ============================================================
# 3. IDENTIFICATION DE L'ADMINISTRATEUR PRINCIPAL
# ============================================================

def get_principal_administrator(
    *,
    for_update: bool = False,
) -> Administrator:
    """
    Identifie l'administrateur principal indépendamment
    de son adresse email, de son username et de son rôle.

    La récupération reste possible même lorsque
    les informations du compte ont été modifiées.
    """

    queryset = Administrator.objects.all()

    if for_update:

        if not transaction.get_connection().in_atomic_block:
            raise RuntimeError(
                "Une transaction atomique est obligatoire."
            )

        queryset = queryset.select_for_update()

    try:

        return queryset.get(
            is_principal=True,
            principal_key=1,
        )

    except Administrator.DoesNotExist as exc:

        raise AdminRecoveryError(
            "Aucun administrateur principal trouvé."
        ) from exc

    except Administrator.MultipleObjectsReturned as exc:

        raise AdminRecoveryError(
            "Plusieurs administrateurs principaux détectés. "
            "Une intervention technique est nécessaire."
        ) from exc


# ============================================================
# 4. VALIDATION DU MOTIF
# ============================================================

def _validate_recovery_reason(reason_code: str) -> None:

    if reason_code not in RecoveryReason.CHOICES:

        raise AdminRecoveryError(
            "Motif de récupération invalide."
        )


# ============================================================
# 5. VALIDATION DE LA NOUVELLE ADRESSE EMAIL
# ============================================================

def _validate_new_email(
    *,
    user,
    new_email: str | None,
) -> str:
    """
    Conserve l'adresse actuelle si aucune nouvelle
    adresse email n'est renseignée.
    """

    if new_email is None:
        return user.email

    if not isinstance(new_email, str):

        raise AdminRecoveryError(
            "Adresse email invalide."
        )

    new_email = new_email.strip().lower()

    if not new_email:

        raise AdminRecoveryError(
            "La nouvelle adresse email est obligatoire."
        )

    try:

        validate_email(new_email)

    except ValidationError as exc:

        raise AdminRecoveryError(
            "La nouvelle adresse email est invalide."
        ) from exc

    email_exists = (
        User.objects
        .filter(email__iexact=new_email)
        .exclude(pk=user.pk)
        .exists()
    )

    if email_exists:

        raise AdminRecoveryError(
            "Cette adresse email est déjà utilisée."
        )

    return new_email


# ============================================================
# 6. VALIDATION DU NOUVEAU USERNAME
# ============================================================

def _validate_new_username(
    *,
    user,
    new_username: str | None,
) -> str:
    """
    Permet de restaurer le username s'il a été
    modifié par une personne malveillante.
    """

    if new_username is None:
        return user.username

    if not isinstance(new_username, str):

        raise AdminRecoveryError(
            "Nom utilisateur invalide."
        )

    new_username = new_username.strip()

    if not new_username:

        raise AdminRecoveryError(
            "Le nom utilisateur est obligatoire."
        )

    username_exists = (
        User.objects
        .filter(username__iexact=new_username)
        .exclude(pk=user.pk)
        .exists()
    )

    if username_exists:

        raise AdminRecoveryError(
            "Ce nom utilisateur est déjà utilisé."
        )

    return new_username


# ============================================================
# 7. VALIDATION DU NOUVEAU MOT DE PASSE
# ============================================================

def _validate_new_password(
    *,
    user,
    new_password: str,
) -> None:

    if (
        not isinstance(new_password, str)
        or not new_password
    ):

        raise AdminRecoveryError(
            "Le nouveau mot de passe est obligatoire."
        )

    try:

        validate_password(
            password=new_password,
            user=user,
        )

    except ValidationError as exc:

        raise AdminRecoveryError(
            " ".join(exc.messages)
        ) from exc

    if user.check_password(new_password):

        raise AdminRecoveryError(
            "Le nouveau mot de passe doit être différent "
            "du mot de passe actuel."
        )


# ============================================================
# 8. PROTECTION PRÉALABLE EN CAS DE PIRATAGE
# ============================================================

@transaction.atomic
def _prepare_compromised_recovery() -> None:
    """
    Active la protection d'urgence avant la restauration.

    Cette opération est exécutée dans une transaction
    distincte de la récupération des identifiants.

    Si la récupération échoue ensuite, la protection
    d'urgence reste active.
    """

    security_state = get_security_state(
        for_update=True,
    )

    if security_state.emergency_mode:

        # De nouvelles sessions peuvent avoir été créées
        # depuis la précédente activation.

        revoke_all_administrator_sessions(
            source=AdminAuditLog.Source.VPS,
            reason_code=(
                RecoveryReason.ACCOUNT_COMPROMISED
            ),
        )

        return

    activate_emergency_mode(
        reason=(
            "Récupération du compte administrateur "
            "principal après suspicion de piratage."
        ),
        reason_code=RecoveryReason.ACCOUNT_COMPROMISED,
    )

# ============================================================
# 9. RESTAURATION TRANSACTIONNELLE DU COMPTE
# ============================================================

@transaction.atomic
def _restore_principal_account(
    *,
    reason_code: str,
    new_password: str,
    new_email: str | None = None,
    new_username: str | None = None,
) -> Administrator:
    """
    Restaure le compte administrateur principal.

    Le principal est également le superutilisateur
    Django.

    Ordre de verrouillage :
    1. AdminSecurityState
    2. Administrator
    3. User
    """

    # ========================================================
    # VERROUILLAGE DE L'ÉTAT DE SÉCURITÉ
    # ========================================================

    security_state = get_security_state(
        for_update=True,
    )

    if (
        reason_code == RecoveryReason.ACCOUNT_COMPROMISED
        and not security_state.emergency_mode
    ):
        raise AdminRecoveryError(
            "La protection d'urgence doit être active "
            "avant cette récupération."
        )

    # ========================================================
    # IDENTIFICATION DU PRINCIPAL
    # ========================================================

    administrator = get_principal_administrator(
        for_update=True,
    )

    user = User.objects.select_for_update().get(
        pk=administrator.user_id,
    )

    # ========================================================
    # VÉRIFICATION DES AUTRES SUPERUTILISATEURS
    # ========================================================

    if User.objects.filter(
        is_superuser=True,
    ).exclude(
        pk=user.pk,
    ).exists():

        raise AdminRecoveryError(
            "Un autre superutilisateur a été détecté. "
            "Une intervention de sécurité est nécessaire."
        )

    # ========================================================
    # RÉCUPÉRATION DU RÔLE ADMIN
    # ========================================================

    try:

        admin_role = Role.objects.get(
            role=ROLE_ADMIN,
        )

    except Role.DoesNotExist as exc:

        raise AdminRecoveryError(
            "Le rôle admin n'est pas initialisé."
        ) from exc

    # ========================================================
    # VALIDATION DES IDENTIFIANTS
    # ========================================================

    validated_email = _validate_new_email(
        user=user,
        new_email=new_email,
    )

    validated_username = _validate_new_username(
        user=user,
        new_username=new_username,
    )

    email_changed = (
        user.email != validated_email
    )

    username_changed = (
        user.username != validated_username
    )

    # ========================================================
    # IDENTIFICATION DES CHAMPS RESTAURÉS
    # ========================================================

    changed_fields = ["password"]

    if email_changed:
        changed_fields.append("email")

    if username_changed:
        changed_fields.append("username")

    if not user.is_active:
        changed_fields.append("is_active")

    if not user.is_staff:
        changed_fields.append("is_staff")

    if not user.is_superuser:
        changed_fields.append("is_superuser")

    if user.user_role_id != admin_role.pk:
        changed_fields.append("user_role")

    if not administrator.verifie:
        changed_fields.append("verifie")

    # ========================================================
    # RESTAURATION DU COMPTE UTILISATEUR
    # ========================================================

    user.email = validated_email

    user.username = validated_username

    user.user_role = admin_role

    user.is_active = True

    user.is_staff = True

    user.is_superuser = True

    if email_changed:

        user.is_email_verified = False

        changed_fields.append(
            "is_email_verified"
        )

    # ========================================================
    # NOUVEAU MOT DE PASSE
    # ========================================================

    _validate_new_password(
        user=user,
        new_password=new_password,
    )

    user.set_password(new_password)

    # ========================================================
    # VALIDATION ET ENREGISTREMENT
    # ========================================================

    try:

        user.full_clean()

    except ValidationError as exc:

        raise AdminRecoveryError(
            "Les informations du compte ne respectent "
            "pas les contraintes du modèle utilisateur."
        ) from exc

    user.save()

    # ========================================================
    # RESTAURATION DU PROFIL ADMINISTRATIF
    # ========================================================

    administrator.verifie = True

    administrator.raison_desactivation = None

    administrator.date_desactivation = None

    administrator.desactive_par = None

    administrator.last_recovery_at = timezone.now()

    administrator.save(
        update_fields=[
            "verifie",
            "raison_desactivation",
            "date_desactivation",
            "desactive_par",
            "last_recovery_at",
            "updated_at",
        ]
    )

    # ========================================================
    # RÉVOCATION DES JWT DU PRINCIPAL
    # ========================================================

    administrator = revoke_administrator_sessions(
        administrator_id=administrator.pk,
        source=AdminAuditLog.Source.VPS,
        reason_code=reason_code,
    )

    # ========================================================
    # JOURNAL : MOT DE PASSE MODIFIÉ
    # ========================================================

    log_security_event(
        action=AdminAuditLog.Action.PASSWORD_CHANGED,
        source=AdminAuditLog.Source.VPS,
        severity=AdminAuditLog.Severity.WARNING,
        target=administrator,
        details={
            "password_changed": True,
            "reason_code": reason_code,
        },
    )

    # ========================================================
    # JOURNAL : EMAIL MODIFIÉ
    # ========================================================

    if email_changed:

        log_security_event(
            action=AdminAuditLog.Action.EMAIL_CHANGED,
            source=AdminAuditLog.Source.VPS,
            severity=AdminAuditLog.Severity.WARNING,
            target=administrator,
            details={
                "email_changed": True,
                "reason_code": reason_code,
            },
        )

    # ========================================================
    # JOURNAL : COMPTE RESTAURÉ
    # ========================================================

    log_security_event(
        action=AdminAuditLog.Action.ADMIN_UPDATED,
        source=AdminAuditLog.Source.VPS,
        severity=AdminAuditLog.Severity.WARNING,
        target=administrator,
        details={
            "changed_fields": changed_fields,
            "reason_code": reason_code,
        },
    )

    # ========================================================
    # JOURNAL : RÉCUPÉRATION TERMINÉE
    # ========================================================

    log_security_event(
        action=AdminAuditLog.Action.PRINCIPAL_RECOVERED,
        source=AdminAuditLog.Source.VPS,
        severity=(
            AdminAuditLog.Severity.CRITICAL
            if reason_code == RecoveryReason.ACCOUNT_COMPROMISED
            else AdminAuditLog.Severity.WARNING
        ),
        target=administrator,
        details={
            "reason_code": reason_code,
            "recovery_method": "VPS",
            "email_changed": email_changed,
            "password_changed": True,
            "changed_fields": changed_fields,
            "emergency_mode": (
                security_state.emergency_mode
            ),
        },
    )

    return administrator


# ============================================================
# 10. JOURNALISATION DES ÉCHECS
# ============================================================

def _log_recovery_failure(
    *,
    reason_code: str,
    error_code: str,
) -> None:
    """
    Enregistre un échec après l'annulation
    de la transaction de récupération.

    Aucun mot de passe ni message technique
    susceptible de contenir un secret n'est enregistré.
    """

    try:

        log_security_event(
            action=AdminAuditLog.Action.RECOVERY_FAILED,
            source=AdminAuditLog.Source.VPS,
            severity=AdminAuditLog.Severity.CRITICAL,
            details={
                "reason_code": reason_code,
                "error_code": error_code,
                "recovery_method": "VPS",
            },
        )

    except Exception:

        logger.critical(
            "Impossible d'enregistrer l'échec "
            "de récupération dans le journal MySQL."
        )


# ============================================================
# 11. SERVICE PRINCIPAL DE RÉCUPÉRATION
# ============================================================

def recover_admin_principal(
    *,
    reason_code: str,
    new_password: str,
    new_email: str | None = None,
    new_username: str | None = None,
) -> Administrator:
    """
    Point d'entrée unique de récupération
    de l'administrateur principal.

    Ce service est exclusivement destiné
    à la commande Django exécutée depuis le VPS.

    Aucun endpoint REST ne doit exposer ce service.
    """

    _validate_recovery_reason(reason_code)

    # Les transactions de protection et de restauration
    # doivent rester indépendantes.

    if (
        transaction.get_connection().in_atomic_block
        or not transaction.get_autocommit()
    ):

        raise AdminRecoveryError(
            "La récupération doit être exécutée "
            "en dehors d'une transaction existante."
        )

    try:

        # ====================================================
        # PROTECTION D'URGENCE EN CAS DE PIRATAGE
        # ====================================================

        if reason_code == RecoveryReason.ACCOUNT_COMPROMISED:

            _prepare_compromised_recovery()

        # ====================================================
        # RESTAURATION DU COMPTE
        # ====================================================

        return _restore_principal_account(
            reason_code=reason_code,
            new_password=new_password,
            new_email=new_email,
            new_username=new_username,
        )

    except AdminRecoveryError:

        _log_recovery_failure(
            reason_code=reason_code,
            error_code="RECOVERY_VALIDATION_FAILED",
        )

        raise

    except IntegrityError as exc:

        _log_recovery_failure(
            reason_code=reason_code,
            error_code="DATABASE_INTEGRITY_ERROR",
        )

        raise AdminRecoveryError(
            "La récupération a échoué en raison "
            "d'une contrainte de la base de données."
        ) from exc

    except Exception as exc:

        _log_recovery_failure(
            reason_code=reason_code,
            error_code="UNEXPECTED_RECOVERY_ERROR",
        )

        logger.critical(
            "Erreur inattendue pendant la récupération "
            "de l'administrateur principal."
        )

        raise AdminRecoveryError(
            "La récupération a échoué. "
            "Vérifiez l'état de sécurité et les journaux."
        ) from exc
        
    
    
    