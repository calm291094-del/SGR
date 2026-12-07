from django.apps import AppConfig

class SwitchingConfig(AppConfig):
    """Configuración para el módulo Switching."""
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.switching'
    verbose_name = 'Módulo Switching'
    
    def ready(self):
        """Inicialización del módulo."""
        import logging
        logger = logging.getLogger(__name__)
        logger.info("✅ App 'switching' cargada - Conexión a BD switching activa")