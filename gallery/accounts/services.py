from django.core.exceptions import PermissionDenied
from django.db import transaction

from bookings.services import detach_account

from .models import Role, User


def create_visitor(form):
    user = form.save(commit=False)
    user.is_staff = False
    user.is_superuser = False
    user.save()
    return user


def create_staff(actor, form):
    role = form.cleaned_data["role"]
    if not actor.is_active or not actor.is_staff:
        raise PermissionDenied
    if role == Role.HEAD_ADMIN and actor.role != Role.HEAD_ADMIN:
        raise PermissionDenied
    user = form.save(commit=False)
    user.is_staff = True
    user.is_superuser = role == Role.HEAD_ADMIN
    user.save()
    return user


def update_profile(form):
    user = form.save(commit=False)
    user.save(update_fields=["first_name", "last_name"])
    return user


@transaction.atomic
def delete_own_account(user, password):
    if not user.check_password(password):
        raise PermissionDenied
    detach_account(user)
    user.delete()


def managed_account(actor, user_id):
    if not actor.is_active or not actor.is_staff:
        raise PermissionDenied
    target = User.objects.get(pk=user_id)
    if target.role == Role.HEAD_ADMIN:
        raise PermissionDenied
    if target.role == Role.ADMIN and actor.role != Role.HEAD_ADMIN:
        raise PermissionDenied
    return target


@transaction.atomic
def delete_managed_account(actor, user_id):
    target = managed_account(actor, user_id)
    detach_account(target)
    target.delete()
