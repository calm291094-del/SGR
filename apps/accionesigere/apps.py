from django.apps import AppConfig

class AccionesigereConfig(AppConfig):
    """
    Clase de configuración para la aplicación 'accionesigere'.
    
    Django utiliza esta clase para configurar los metadatos de la aplicación.
    Es necesaria porque la app está ubicada en 'apps.accionesigere' y no
    directamente en la raíz del proyecto.
    """
    
    # ---------------------------------------------------------------------
    # Ruta de Python completa hacia la aplicación.
    # Debe coincidir exactamente con la estructura de carpetas:
    # Proyecto -> apps -> accionesigere
    # ---------------------------------------------------------------------
    name = 'apps.accionesigere'
    
    # ---------------------------------------------------------------------
    # Nombre legible (humanizado) que aparecerá en el Panel de Administración
    # de Django (/admin/) y en otros listados de aplicaciones.
    # ---------------------------------------------------------------------
    verbose_name = 'Módulo de Acciones Sigere'
    
    # ---------------------------------------------------------------------
    # Tipo de campo por defecto para las claves primarias auto-generadas.
    # BigAutoField permite un rango mayor de IDs (estándar en Django 3.2+).
    # ---------------------------------------------------------------------
    default_auto_field = 'django.db.models.BigAutoField'