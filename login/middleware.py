"""
Middleware de auditoría para el sistema SigeDe — v4.1
================================================================================
Registra la navegación de usuarios autenticados en AuditLog.
No registra al usuario 'root' ni rutas estáticas.

BITÁCORA v4.1 (sobre v4.0):

- 🔴 IGNORE_PATHS corregido: antes usaba '/auditoria/' (URL inexistente). El
  módulo login/ se monta en /auth/, así que la URL real del panel es
  '/auth/auditoria/'. Con el path viejo, el middleware SÍ auditaba la propia
  página de auditoría (lo que el comentario decía evitar).

BITÁCORA v4.0 (sobre v3.1):
- Cola única + hilo trabajador persistente (antes un hilo por petición,
  fuga de conexiones).
- Cola acotada (2000 registros), descarta si se llena.
- Ignora peticiones AJAX internas (X-Requested-With: XMLHttpRequest).
- try/except envolvente: la auditoría nunca rompe la navegación.

REQUISITO DE ORDEN en settings.MIDDLEWARE: después de AuthenticationMiddleware.
================================================================================
"""

import logging
import queue
import threading

from django.db import close_old_connections
from django.utils.deprecation import MiddlewareMixin

from .models import AuditLog

logger = logging.getLogger(__name__)


# ── Infraestructura de escritura diferida ───────────────────────────────────
_COLA_AUDITORIA = queue.Queue(maxsize=2000)
_TRABAJADOR_ACTIVO = False
_TRABAJADOR_LOCK = threading.Lock()
_SENTINELA = None


def _trabajador_auditoria():
    """Consume la cola y escribe en AuditLog con conexión gestionada."""
    while True:
        registro = _COLA_AUDITORIA.get()
        if registro is _SENTINELA:
            _COLA_AUDITORIA.task_done()
            break
        try:
            close_old_connections()
            AuditLog.objects.create(**registro)
        except Exception as e:
            logger.error("Error guardando AuditLog (worker): %s", e)
        finally:
            try:
                close_old_connections()
            except Exception:
                pass
            _COLA_AUDITORIA.task_done()


def _asegurar_trabajador():
    """Arranca el hilo trabajador la primera vez que se necesita (lazy)."""
    global _TRABAJADOR_ACTIVO
    if _TRABAJADOR_ACTIVO:
        return
    with _TRABAJADOR_LOCK:
        if _TRABAJADOR_ACTIVO:
            return
        hilo = threading.Thread(
            target=_trabajador_auditoria,
            name='auditoria-sigere',
            daemon=True,
        )
        hilo.start()
        _TRABAJADOR_ACTIVO = True
        logger.debug("Worker de auditoría iniciado")


class AuditMiddleware(MiddlewareMixin):
    """
    Middleware para registrar la navegación de los usuarios autenticados.
    Se ejecuta en cada petición HTTP; nunca la bloquea ni la rompe.
    """

    # ⚠️ v4.1: URL real de auditoría es /auth/auditoria/ (el módulo login/
    # se monta en /auth/ desde kalm/urls.py). Antes decía '/auditoria/' y
    # el middleware se autoregistraba en su propia página.
    IGNORE_PATHS = (
        '/static/',
        '/media/',
        '/favicon.ico',
        '/admin/jsi18n/',
        '/auth/auditoria/',
        '/health/',
    )

    _EXTENSIONES_ESTATICAS = frozenset({
        'css', 'js', 'map', 'png', 'jpg', 'jpeg', 'gif', 'svg', 'ico',
        'woff', 'woff2', 'ttf', 'eot', 'otf', 'webp', 'avif', 'mp4', 'webm',
    })

    IGNORE_AJAX = True

    def process_request(self, request):
        """Registra la navegación del usuario autenticado (asíncrono, sin fallos)."""
        try:
            if not request.user.is_authenticated:
                return None

            # 👻 FANTOMA CHECK: root no se audita
            if request.user.username == 'root':
                return None

            path = request.path

            if path.startswith(self.IGNORE_PATHS):
                return None

            # Red de seguridad por extensión (ej. /media/x.png sin prefijo)
            ultima = path.rpartition('.')[2].lower()
            if '.' in path and ultima in self._EXTENSIONES_ESTATICAS:
                return None

            # AJAX interno: no es navegación
            if self.IGNORE_AJAX and request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return None

            registro = {
                'user': request.user,
                'action': 'view',
                'path': path[:255],
                'ip_address': self.get_client_ip(request),
                'user_agent': (request.META.get('HTTP_USER_AGENT', '') or '')[:255],
            }

            _asegurar_trabajador()
            try:
                _COLA_AUDITORIA.put_nowait(registro)
            except queue.Full:
                logger.debug("Cola de auditoría llena: registro de navegación descartado")

        except Exception as e:
            logger.error("AuditMiddleware (ignorado para no bloquear): %s", e)

        return None

    @staticmethod
    def get_client_ip(request):
        """
        IP real del cliente, considerando proxies.

        ⚠️ X-Forwarded-For solo es fiable detrás de un proxy de confianza
        (nginx). Con conexiones directas un cliente puede suplantarlo.
        """
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0].strip()
            if ip:
                return ip
        return request.META.get('REMOTE_ADDR', '0.0.0.0')