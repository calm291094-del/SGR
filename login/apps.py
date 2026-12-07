"""
Configuración de la aplicación Django 'login' — v4.2
================================================================================
BITÁCORA v4.2 (corrección sobre v4.1):

- 🔴 CONSISTENCIA CON email_backend.py: el monkeypatch de
  `EmailBackend.__init__` SOBRESCRIBÍA siempre `self.ssl_context`, incluso
  cuando el llamador pasaba uno explícito (`get_connection(ssl_context=...)`).
  `email_backend.py` v4.0 ya había corregido esto (respeta al llamador),
  pero el parche de `apps.py` había quedado desalineado → dos rutas con
  comportamiento distinto. Ahora ambas respetan el `ssl_context` del
  llamador.

BITÁCORA v4.1 (sobre v3.x):
- 🔴 BUG CRÍTICO CORREGIDO: `ready()` y `_parchear_email_backend()` quedaron
  FUERA DE LA CLASE por indentación rota. Django nunca invocaba `ready()` →
  el parche SSL era código muerto.
- Logger a nivel de módulo.
- Parche IDEMPOTENTE y blindado (try/except: un fallo de parcheo NO rompe
  el arranque).

¿Por qué existe el parche?
━━━━━━━━━━━━━━━━━━━━━━━━━
La vía RECOMENDADA es settings.EMAIL_BACKEND = CustomSSLEmailBackend (ya
configurado en producción). El parche queda como SALVAGUARDA por si alguien
revierte al backend SMTP estándar de Django o crea conexiones con
`get_connection()` sin especificar backend.
================================================================================
"""

import logging

from django.apps import AppConfig

logger = logging.getLogger(__name__)


class LoginConfig(AppConfig):
    """
    Configuración de la app 'login' (autenticación SigeDe).
    """

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'login'
    verbose_name = 'Sistema de Autenticación'

    def ready(self):
        """Registrar parches e imports con efectos secundarios al arrancar."""
        super().ready()

        self._parchear_email_backend()

        logger.info(
            "✅ Aplicación 'login' (Sistema de Autenticación) cargada correctamente"
        )

    @staticmethod
    def _parchear_email_backend():
        """
        Parchea django.core.mail.backends.smtp.EmailBackend para que use
        settings.EMAIL_SSL_CONTEXT en lugar del contexto SSL por defecto.

        Idempotente. Respeta ssl_context del llamador (alineado con
        email_backend.py v4.0). Nunca lanza: ante cualquier error deja el
        backend de Django intacto.
        """
        try:
            from django.conf import settings
            from django.core.mail.backends import smtp as django_smtp_backend

            if getattr(django_smtp_backend.EmailBackend, '_sigede_patched', False):
                return

            _original_init = django_smtp_backend.EmailBackend.__init__

            def _patched_init(self, *args, **kwargs):
                # ✅ v4.2: respetar ssl_context explícito del llamador
                ssl_context_del_llamador = kwargs.get('ssl_context') is not None

                _original_init(self, *args, **kwargs)

                if ssl_context_del_llamador:
                    return

                custom_context = getattr(settings, 'EMAIL_SSL_CONTEXT', None)
                if custom_context is not None:
                    self.ssl_context = custom_context

            django_smtp_backend.EmailBackend.__init__ = _patched_init
            django_smtp_backend.EmailBackend._sigede_patched = True

            logger.info(
                "🔐 Parche aplicado a Django EmailBackend: "
                "usará EMAIL_SSL_CONTEXT personalizado"
            )

        except Exception as e:
            logger.error("❌ Error aplicando parche a EmailBackend: %s", e)