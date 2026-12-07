"""
Middleware de auditoría: expone el request/usuario actual a señales y helpers
mediante thread-local.

IMPORTANTE:
- Este middleware DEBE estar registrado en settings.MIDDLEWARE para que las
  señales de auditoría (apps.administracionweb.signals) puedan atribuir
  usuario/IP a cada cambio. Sin él, la auditoría queda como 'sistema'.
- El patrón thread-local es válido bajo WSGI (servidores con hilos/procesos).
  Si algún día migras a ASGI con vistas async, sustitúyelo por contextvars.
"""
from threading import local

_thread_locals = local()


def get_current_request():
    """Retorna el request actual del thread"""
    return getattr(_thread_locals, 'request', None)


def get_current_user():
    """Retorna el usuario actual del request"""
    request = get_current_request()
    return request.user if request and hasattr(request, 'user') else None


class AuditoriaMiddleware:
    """
    Middleware para capturar el request actual en cada thread.
    Esto permite que los signals accedan al usuario y request.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # [FIX C3] try/finally: sin él, una excepción dejaba el request del
        # usuario ANTERIOR colgando en el hilo y la auditoría lo atribuía
        # a quien viniera después a usar ese hilo.
        _thread_locals.request = request
        try:
            return self.get_response(request)
        finally:
            _thread_locals.request = None