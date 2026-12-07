from django.apps import AppConfig

class DashboardConfig(AppConfig):
    """Configuración de la app Dashboard."""
    
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.dashboard'
    verbose_name = 'Dashboard Principal'