import logging
import os
import random
import re
import string
import uuid

from django.conf import settings
from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.html import mark_safe
from django_rest_passwordreset.signals import reset_password_token_created

from store.models import Bijouterie

logger = logging.getLogger(__name__)


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("L'email est obligatoire.")
        email = self.normalize_email(email).lower().strip()

        base_username = email.split("@")[0]
        username = base_username
        counter = 1

        while self.model.objects.filter(username=username).exists():
            username = f"{base_username}{counter}"
            counter += 1

        extra_fields.setdefault("username", username)
        extra_fields.setdefault("is_email_verified", False)

        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()

        user.full_clean(exclude=["password"])
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("is_email_verified", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Le superuser doit avoir is_staff=True.")

        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Le superuser doit avoir is_superuser=True.")

        from .models import Role
        admin_role, _ = Role.objects.get_or_create(role="admin")
        extra_fields.setdefault("user_role", admin_role)

        return self.create_user(email=email, password=password, **extra_fields)


class Role(models.Model):
    role = models.CharField(max_length=50, unique=True, db_index=True)

    class Meta:
        ordering = ["role"]
        verbose_name = "Rôle"
        verbose_name_plural = "Rôles"

    def __str__(self):
        return self.role

class User(AbstractUser):
    email = models.EmailField(
        max_length=254,
        unique=True,
    )

    username = models.CharField(
        max_length=150,
        unique=True,
        null=True,
        blank=True,
    )

    telephone = models.CharField(
        max_length=20,
        unique=True,
        null=True,
        blank=True,
    )

    user_role = models.ForeignKey(
        Role,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_index=True,
        related_name="users",
    )

    is_email_verified = models.BooleanField(default=False)

    last_confirmation_email_sent = models.DateTimeField(
        null=True,
        blank=True,
    )

    slug = models.SlugField(
        max_length=20,
        unique=True,
        null=True,
        blank=True,
    )

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    class Meta:
        ordering = ["-date_joined"]
        indexes = [
            models.Index(fields=["date_joined"]),
            models.Index(fields=["user_role"]),
        ]
        verbose_name = "Utilisateur"
        verbose_name_plural = "Utilisateurs"

    def __str__(self):
        role = self.role_name or "aucun rôle"
        return f"{self.email} ({role})"

    # ========================================================
    # Informations générales
    # ========================================================

    @property
    def nom(self):
        return self.last_name

    @property
    def prenom(self):
        return self.first_name

    @property
    def full_name(self):
        return " ".join(
            filter(
                None,
                [
                    self.first_name,
                    self.last_name,
                ],
            )
        ).strip()

    @property
    def display_name(self):
        return self.full_name or self.email

    # ========================================================
    # Rôle effectif
    # ========================================================

    @property
    def role_name(self):
        """
        Retourne le rôle effectif selon le nouveau cycle :

        - superuser -> admin ;
        - profil staff vérifié -> rôle staff ;
        - user_role -> uniquement admin ;
        - utilisateur désactivé -> aucun rôle.
        """

        from backend.roles import get_role_name

        return get_role_name(self)

    @property
    def is_admin(self):
        from backend.roles import ROLE_ADMIN

        return self.role_name == ROLE_ADMIN

    @property
    def is_manager(self):
        from backend.roles import ROLE_MANAGER

        return self.role_name == ROLE_MANAGER

    @property
    def is_vendor(self):
        from backend.roles import ROLE_VENDOR

        return self.role_name == ROLE_VENDOR

    @property
    def is_cashier(self):
        from backend.roles import ROLE_CASHIER

        return self.role_name == ROLE_CASHIER

    @property
    def is_buyer(self):
        from backend.roles import ROLE_BUYER

        return self.role_name == ROLE_BUYER

    # @property
    # def is_customer(self):
    #     """
    #     Utilisateur public sans rôle administratif ou staff.
    #     """

    #     return (
    #         self.is_active
    #         and not self.is_superuser
    #         and self.role_name is None
    #     )
    @property
    def is_customer(self):
        """
        Utilisateur simple sans rôle administratif
        ni profil professionnel.
        """
        from backend.roles import is_simple_user

        return is_simple_user(self)
    # ========================================================
    # Slug
    # ========================================================

    @staticmethod
    def random_slug(length=20):
        chars = string.ascii_lowercase + string.digits
        return "".join(
            random.choices(
                chars,
                k=length,
            )
        )

    @classmethod
    def generate_unique_slug(
        cls,
        length=20,
        field_name="slug",
    ):
        for _ in range(20):
            value = cls.random_slug(length=length)

            if not cls.objects.filter(
                **{field_name: value}
            ).exists():
                return value

        logger.warning(
            "Slug unique difficile à générer."
        )

        return cls.random_slug(length=length)

    # ========================================================
    # Validation
    # ========================================================

    def clean(self):
        super().clean()

        if self.email:
            self.email = self.email.strip().lower()

        if self.telephone:
            telephone = (
                self.telephone
                .strip()
                .replace(" ", "")
            )

            if telephone.startswith("+"):
                telephone = telephone[1:]

            if not re.fullmatch(r"\d{9,15}", telephone):
                raise ValidationError({
                    "telephone": (
                        "Le numéro doit contenir "
                        "entre 9 et 15 chiffres."
                    )
                })

            self.telephone = telephone
        else:
            self.telephone = None

        if self.username:
            self.username = self.username.strip()

        # Nouveau cycle :
        # user_role est réservé à l'administrateur.
        if self.user_role_id:
            role_name = (
                getattr(self.user_role, "role", "")
                or ""
            ).strip().lower()

            if role_name != "admin":
                raise ValidationError({
                    "user_role": (
                        "Les rôles manager, vendor, cashier et buyer "
                        "doivent être attribués via leurs profils staff."
                    )
                })

    # ========================================================
    # Sauvegarde
    # ========================================================

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()

        if self.username:
            self.username = self.username.strip()

        if self.telephone:
            telephone = (
                self.telephone
                .strip()
                .replace(" ", "")
            )

            if telephone.startswith("+"):
                telephone = telephone[1:]

            self.telephone = telephone
        else:
            self.telephone = None

        if not self.password:
            self.set_unusable_password()

        # Un superuser Django reçoit automatiquement
        # le rôle administrateur applicatif.
        if self.is_superuser and self.user_role_id is None:
            admin_role, _ = Role.objects.get_or_create(
                role="admin"
            )
            self.user_role = admin_role

        # Les administrateurs peuvent accéder à Django Admin.
        # Ne jamais forcer is_active=True ici.
        role_name = (
            getattr(self.user_role, "role", "")
            or ""
        ).strip().lower()

        if self.is_superuser or role_name == "admin":
            self.is_staff = True

        if not self.slug:
            self.slug = self.generate_unique_slug()

        super().save(*args, **kwargs)
    # ========================================================
    # Méthodes Django
    # ========================================================

    def get_full_name(self):
        return self.full_name or self.email

    def get_short_name(self):
        if self.first_name:
            return self.first_name

        if self.email:
            return self.email.split("@")[0]

        return self.slug or ""
# Profile

def validate_image_size(img):
    if not img:
        return

    max_bytes = 2 * 1024 * 1024
    if img.size > max_bytes:
        raise ValidationError("L'image ne doit pas dépasser 2 Mo.")


def validate_image_extension(img):
    if not img:
        return

    ext = os.path.splitext(img.name)[1].lower()
    allowed_extensions = [".jpg", ".jpeg", ".png", ".webp"]

    if ext not in allowed_extensions:
        raise ValidationError("Formats autorisés : jpg, jpeg, png, webp.")

def user_profile_image_upload_to(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    return f"users/{instance.user.id}/{uuid.uuid4().hex}{ext}"
    
class Profile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    image = models.ImageField(
        upload_to=user_profile_image_upload_to,
        default="default/default-user.png",
        null=True,
        blank=True,
        validators=[
            validate_image_size,
            validate_image_extension,
        ],
    )
    bio = models.TextField(blank=True)

    country = models.CharField(max_length=255, null=True, blank=True)
    state = models.CharField(max_length=255, null=True, blank=True)
    city = models.CharField(max_length=255, null=True, blank=True)
    address = models.CharField(max_length=255, null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user"]),
            models.Index(fields=["created_at"]),
        ]
        verbose_name = "Profil"
        verbose_name_plural = "Profils"

    def __str__(self):
        return f"Profil de {self.user.get_full_name() or self.user.email}"

    @property
    def first_name(self):
        return self.user.first_name

    @property
    def last_name(self):
        return self.user.last_name

    @property
    def full_name(self):
        return self.user.get_full_name()

    def thumbnail(self):
        if self.image and hasattr(self.image, "url"):
            return mark_safe(
                f'<img src="{self.image.url}" width="50" height="50" '
                'style="border-radius:30px; object-fit:cover;" />'
            )
        return "—"

    thumbnail.short_description = "Photo"



# End Profile


# Mini file d’attente + retry
# class OutboxEmail(models.Model):
#     to = models.EmailField()
#     template = models.CharField(max_length=100)      # ex: "confirm_email"
#     context = models.JSONField(default=dict)         # {user_id, confirm_url, home_url}
#     reason = models.TextField(blank=True)
#     attempts = models.IntegerField(default=0)
#     next_try_at = models.DateTimeField(default=timezone.now)
#     last_error = models.TextField(blank=True)
#     created_at = models.DateTimeField(auto_now_add=True)
#     status = models.CharField(max_length=20,choices=[
#                                                     ("pending", "Pending"),
#                                                     ("sent", "Sent"),
#                                                     ("failed", "Failed"),],default="pending",db_index=True)

#     class Meta:
#         indexes = [models.Index(fields=["next_try_at", "to"])]


class OutboxEmail(models.Model):

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    to = models.EmailField(db_index=True)

    template = models.CharField(
        max_length=100,
        help_text="Nom du template email (ex: confirm_email)"
    )

    context = models.JSONField(
        default=dict,
        help_text="Données injectées dans le template"
    )

    reason = models.TextField(
        blank=True,
        help_text="Pourquoi cet email a été créé"
    )

    attempts = models.PositiveIntegerField(default=0)

    next_try_at = models.DateTimeField(default=timezone.now, db_index=True)

    last_error = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "next_try_at"]),
            models.Index(fields=["to"]),
        ]
        verbose_name = "Email en attente"
        verbose_name_plural = "Emails en attente"

    def __str__(self):
        return f"{self.to} ({self.status})"
    
