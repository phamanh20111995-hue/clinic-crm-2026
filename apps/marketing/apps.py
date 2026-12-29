from django.apps import AppConfig
from django.db.models.signals import post_migrate


class MarketingConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.marketing'
    verbose_name = 'Marketing'

    def ready(self):
        from .upgrade import upgrade
        post_migrate.connect(upgrade, sender=self)
