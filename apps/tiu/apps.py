from django.apps import AppConfig

class TiuConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.tiu'
    verbose_name = 'Módulo TIU (Tiempos de Interrupción)'

    def ready(self):
        import logging
        logger = logging.getLogger(__name__)
        logger.info("⚡ App 'tiu' cargada correctamente")