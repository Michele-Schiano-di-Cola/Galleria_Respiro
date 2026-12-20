from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import ExhibitionImage


@receiver(post_delete, sender=ExhibitionImage)
def remove_image_file(sender, instance, **kwargs):
    file = instance.image
    transaction.on_commit(lambda: file.storage.delete(file.name), robust=True)
