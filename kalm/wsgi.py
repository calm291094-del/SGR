"""
WSGI config para el proyecto SigeDe.

Este archivo es OBLIGATORIO para que Django pueda servir la aplicación
vía un servidor WSGI (como Gunicorn, uWSGI, o el servidor de desarrollo).

Expone la aplicación WSGI como variable llamada 'application'.

Ubicación: SigeDe/kalm/wsgi.py

Más información:
https://docs.djangoproject.com/en/4.2/howto/deployment/wsgi/
"""

import os

from django.core.wsgi import get_wsgi_application

# Configurar DJANGO_SETTINGS_MODULE si no está definido en el entorno
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kalm.settings')

"""
Esta función devuelve la aplicación WSGI configurada.
Django la usa para manejar peticiones HTTP entrantes.
"""
application = get_wsgi_application()