from django.apps import AppConfig


class AdministracionwebConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.administracionweb'
    verbose_name = 'Administración Web'

    def ready(self):
        # [FIX C2] Conecta las señales de auditoría al arrancar Django.
        from . import signals  # noqa: F401