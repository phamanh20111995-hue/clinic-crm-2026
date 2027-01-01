from django.apps import AppConfig
from django.db.models.signals import post_migrate


class CauHinhConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.cauhinh'
    verbose_name = 'Cài đặt'

    def ready(self):
        from .catalog import seed_catalogs
        post_migrate.connect(seed_catalogs, sender=self)
        from apps.customers.complaints import take_old
        post_migrate.connect(take_old, sender=self)
        from apps.inventory.stock import split_old
        post_migrate.connect(split_old, sender=self)
