from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils.translation import gettext_lazy as _


class Role(models.TextChoices):
    VISITOR = "visitor"
    ADMIN = "admin"
    HEAD_ADMIN = "head_admin"


class UserManager(BaseUserManager):
    @classmethod
    def normalize_email(cls, email):
        return super().normalize_email(email).lower()

    def get_by_natural_key(self, email):
        return self.get(email=self.normalize_email(email))

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        user = self.model(email=self.normalize_email(email), **extra_fields)
        user.set_password(password)
        user.save(using=self.db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        if not password:
            raise ValidationError("The initial Head Admin requires a password.")
        with transaction.atomic(using=self.db):
            if self.filter(is_superuser=True).exists():
                raise ValidationError("Only a Head Admin can create another Head Admin.")
            extra_fields.update(is_staff=True, is_superuser=True)
            return self.create_user(email, password, **extra_fields)


class User(AbstractUser):
    username = None
    email = models.EmailField(_("email address"), unique=True)
    first_name = models.CharField(_("first name"), max_length=150)
    last_name = models.CharField(_("last name"), max_length=150)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]
    objects = UserManager()

    class Meta(AbstractUser.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(is_superuser=False) | models.Q(is_staff=True),
                name="head_admin_requires_staff",
            ),
        ]

    def save(self, *args, **kwargs):
        self.email = User.objects.normalize_email(self.email)
        super().save(*args, **kwargs)

    @property
    def role(self):
        if self.is_superuser:
            return Role.HEAD_ADMIN
        return Role.ADMIN if self.is_staff else Role.VISITOR

    @property
    def can_book(self):
        return self.is_active and self.role == Role.VISITOR
