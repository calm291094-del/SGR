"""
ASGI config para el proyecto SigeDe.

Este archivo es OBLIGATORIO para soporte ASGI (Async Server Gateway Interface).
Se usa para:
- WebSockets
- Servidores asíncronicos (Daphne, Uvicorn)
- Canales de Django (Channels)
- HTTP/2 y Server Push

Aunque no uses funcionalidades asíncronicas ahora, este archivo debe existir.

Ubicación: SigeDe/kalm/asgi.py

Más información:
https://docs.djangoproject.com/en/4.2/howto/deployment/asgi/
"""

import os

from django.core.asgi import get_asgi_application

# Configurar DJANGO_SETTINGS_MODULE si no está definido en el entorno
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kalm.settings')

"""
Esta función devuelve la aplicación ASGI configurada.
Django la usa para manejar conexiones asíncronas.
"""
application = get_asgi_application()