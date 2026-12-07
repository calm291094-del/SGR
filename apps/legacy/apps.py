"""Configuración de la aplicación legacy para integración ASP."""
from django.apps import AppConfig


class LegacyConfig(AppConfig):
    """Configuración para la app de módulos heredados ASP."""
    
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.legacy'
    verbose_name = 'Módulos Heredados (ASP)'
    
    def ready(self):
        """Inicialización de la app legacy."""
        super().ready()
        
        # Logging opcional para desarrollo
        import logging
        logger = logging.getLogger(__name__)
        logger.info("✅ App 'legacy' cargada - Integración ASP activa")