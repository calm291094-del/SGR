"""
Backend de email personalizado para SIGEDE — v4.0
================================================================================
BITÁCORA v4.0 (mejora sobre v3.x):

- RESPETA EL ssl_context DEL LLAMADOR: antes __init__ sobrescribía SIEMPRE
  self.ssl_context, incluso cuando el llamador pasaba uno explícito
  (get_connection(ssl_context=...)) → imposible de personalizar por conexión.
  Ahora el contexto custom solo se aplica si no vino uno explícito.
- DOCUMENTA LA CONEXIÓN CON apps.py: este backend es la vía RECOMENDADA
  (EMAIL_BACKEND = 'login.email_backend.CustomSSLEmailBackend' en settings);
  el monkeypatch de apps.py v4.1 es solo salvaguarda para el backend SMTP
  estándar de Django. Ambos son idempotentes y no interfieren entre sí.
- get_email_connection() conserva su firma exacta (la usan las vistas para
  enviar con credenciales PER-USUARIO, p. ej. el aviso de cambio de
  contraseña desde la cuenta Zimbra del propio usuario).

Problema que resuelve:
    Django ≥ 4.0 crea su propio ssl_context con ssl.create_default_context()
    e ignora el contexto personalizado que incluye el certificado del
    servidor Zimbra (mail.elechol.une.cu) → SSLCertVerificationError.
    Sobrescribir self.ssl_context TRAS super().__init__() funciona porque
    open() usa self.ssl_context tanto para SMTP_SSL (context=...) como para
    STARTTLS (starttls(context=...)).
================================================================================
"""

import logging

from django.conf import settings
from django.core.mail.backends.smtp import EmailBackend as DjangoSMTPBackend

logger = logging.getLogger(__name__)


class CustomSSLEmailBackend(DjangoSMTPBackend):
    """
    Backend SMTP que SOBRESCRIBE el ssl_context creado por Django con el
    configurado en settings.EMAIL_SSL_CONTEXT (certificado Zimbra).

    Reglas:
    - Si el llamador pasa ssl_context explícito, GANA el llamador (v4.0).
    - Si EMAIL_SSL_CONTEXT no está definido, se registra un aviso y se
      conserva el contexto por defecto de Django (no se rompe el envío).
    """

    def __init__(self, *args, **kwargs):
        # ¿El llamador trajo su propio contexto? (antes se pisaba sin aviso)
        ssl_context_del_llamador = kwargs.get('ssl_context') is not None

        # Llamar al __init__ del padre (crea self.ssl_context por defecto)
        super().__init__(*args, **kwargs)

        if ssl_context_del_llamador:
            logger.debug(
                "🔐 CustomSSLEmailBackend: respetando ssl_context del llamador"
            )
            return

        # Sobrescribir el ssl_context con el nuestro (con cert Zimbra)
        custom_context = getattr(settings, 'EMAIL_SSL_CONTEXT', None)
        if custom_context is not None:
            self.ssl_context = custom_context
            logger.debug(
                "🔐 CustomSSLEmailBackend: usando EMAIL_SSL_CONTEXT personalizado"
            )
        else:
            logger.warning(
                "⚠️ CustomSSLEmailBackend: EMAIL_SSL_CONTEXT no está definido, "
                "usando contexto por defecto de Django"
            )


def get_email_connection(username, password):
    """
    Helper para crear una conexión SMTP con credenciales PER-USUARIO y el
    contexto SSL personalizado (certificado Zimbra).

    Uso en vistas:
        from login.email_backend import get_email_connection
        connection = get_email_connection(email_user, email_password)
        send_mail(asunto, mensaje, email_user, [destinatario],
                  connection=connection)

    Los parámetros de servidor (host/puerto/TLS/SSL/timeout) salen de
    settings. Nota: EMAIL_USE_SSL y EMAIL_USE_TLS son mutuamente excluyentes;
    settings.py ya lo valida al arrancar, y aquí se re-verifica con un error
    claro por si se invoca con un settings alterado en caliente.
    """
    use_ssl = getattr(settings, 'EMAIL_USE_SSL', True)
    use_tls = getattr(settings, 'EMAIL_USE_TLS', False)

    if use_ssl and use_tls:
        raise ValueError(
            "EMAIL_USE_SSL y EMAIL_USE_TLS son mutuamente excluyentes: revise "
            "el .env / settings (SSL envuelve el socket en 465; TLS hace "
            "STARTTLS en 587)."
        )

    return CustomSSLEmailBackend(
        host=settings.EMAIL_HOST,
        port=settings.EMAIL_PORT,
        username=username,
        password=password,
        use_tls=use_tls,
        use_ssl=use_ssl,
        fail_silently=False,
        timeout=getattr(settings, 'EMAIL_TIMEOUT', 15),
    )
