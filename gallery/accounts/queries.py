from .models import User


def list_users():
    return User.objects.only(
        "first_name", "last_name", "email", "is_staff", "is_superuser", "is_active"
    ).order_by("last_name", "first_name", "pk")
