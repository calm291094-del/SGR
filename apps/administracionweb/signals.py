"""
Señales de auditoría [FIX C2] — versión fusionada.

BUG CORREGIDO respecto a la versión anterior del proyecto:
- Los handlers hacían `from threading import local; _thread_locals = local()`
  DENTRO de cada señal: eso crea un namespace NUEVO y VACÍO en cada llamada,
  así que `getattr(_thread_locals, 'request', None)` devolvía SIEMPRE None y
  toda la auditoría quedaba como usuario 'Sistema' sin IP. Aquí el request se
  obtiene del thread-local COMPARTIDO de middleware.py
  (get_current_user / get_current_request). POR TANTO AuditoriaMiddleware
  DEBE estar en settings.MIDDLEWARE; sin él todo quedará como 'Sistema'.

Otros cambios frente a la versión por-modelo:
- MunicipioAlias YA QUEDA CUBIERTO (antes se importaba pero no tenía señales).
- Un solo juego de receivers genéricos (snapshot/diff por attname).
- registrar_auditoria() para registros MANUALES (Usuario/Grupo, DENIED, etc.).
"""
import json

from django.core.exceptions import ValidationError
from django.core.validators import validate_ipv46_address
from django.db.models.signals import post_save, post_delete, pre_save
from django.dispatch import receiver

from .middleware import get_current_request, get_current_user
from .models import AuditoriaAdministracion
from apps.legacy.models import (
    Municipio, MunicipioAlias, Circuito, HerenciaCircuito, BloqueAsignacion,
)

MODELOS_AUDITABLES = (
    Municipio, MunicipioAlias, Circuito, HerenciaCircuito, BloqueAsignacion,
)

CAMPOS_EXCLUIDOS = {'password'}

_antes_cache = {}


# =========================================================================
# HELPERS DE CONTEXTO (también reutilizables desde vistas)
# =========================================================================

def get_client_ip(request):
    """IP del cliente VALIDADA (None si llega basura)."""
    if not request:
        return None
    candidatos = []
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    if xff:
        candidatos.append(xff.split(',')[0].strip())
    candidatos.append(request.META.get('REMOTE_ADDR'))
    for ip in candidatos:
        if ip:
            try:
                validate_ipv46_address(ip)
                return ip
            except ValidationError:
                continue
    return None


def get_user_agent(request):
    """User Agent del request, acotado."""
    if not request:
        return ''
    return (request.META.get('HTTP_USER_AGENT', '') or '')[:500]


def _snapshot(instancia):
    """Serializa los campos del modelo a dict plano JSON-safe (por attname)."""
    datos = {}
    for campo in instancia._meta.fields:
        if campo.attname in CAMPOS_EXCLUIDOS:
            continue
        datos[campo.attname] = str(getattr(instancia, campo.attname))
    return datos


def _campos_cambiados(antes, despues):
    """Claves cuyo valor cambió entre el snapshot anterior y el nuevo."""
    if not antes or not despues:
        return []
    return sorted(k for k in despues if antes.get(k) != despues.get(k))


def _username_de(user):
    """Username consistente; 'Sistema' si no hay sesión (p. ej. cron)."""
    if user and getattr(user, 'is_authenticated', False):
        return user.get_username()
    return 'Sistema'


def registrar_auditoria(accion, modelo, objeto_id, objeto_nombre='',
                        cambios_antes=None, cambios_despues=None,
                        campos_modificados=None, usuario=None, request=None):
    """
    Registro MANUAL de auditoría (Usuario/Grupo, intentos DENIED, etc.).
    Si no se pasan usuario/request, se resuelven desde el hilo actual.
    """
    request = request or get_current_request()
    usuario = usuario or get_current_user()

    AuditoriaAdministracion.objects.create(
        usuario=usuario if getattr(usuario, 'is_authenticated', False) else None,
        username=_username_de(usuario),
        accion=accion,
        modelo=modelo,
        objeto_id=str(objeto_id),
        objeto_nombre=(objeto_nombre or '')[:255],
        cambios_antes=json.dumps(cambios_antes, default=str) if cambios_antes else None,
        cambios_despues=json.dumps(cambios_despues, default=str) if cambios_despues else None,
        campos_modificados=json.dumps(campos_modificados) if campos_modificados else None,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


def _registrar(instancia, accion, antes=None, despues=None, campos=None):
    """Crea el registro de auditoría con el contexto del request actual."""
    request = get_current_request()
    user = get_current_user()

    AuditoriaAdministracion.objects.create(
        usuario=user if (user and user.is_authenticated) else None,
        username=_username_de(user),
        accion=accion,
        modelo=instancia.__class__.__name__,
        objeto_id=str(instancia.pk),
        objeto_nombre=str(instancia)[:255],
        cambios_antes=json.dumps(antes, default=str) if antes else None,
        cambios_despues=json.dumps(despues, default=str) if despues else None,
        campos_modificados=json.dumps(campos or []),
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


# =========================================================================
# RECEIVERS GENÉRICOS (cubren los 5 modelos, incluido MunicipioAlias)
# =========================================================================

@receiver(pre_save, dispatch_uid='auditoria_pre_save')
def audit_pre_save(sender, instance, **kwargs):
    """Captura el estado ANTES del UPDATE para poder hacer el diff."""
    if sender not in MODELOS_AUDITABLES or instance.pk is None:
        return
    try:
        viejo = sender.objects.filter(pk=instance.pk).values().first()
    except Exception:
        viejo = None
    _antes_cache[(sender.__name__, instance.pk)] = viejo or {}


@receiver(post_save, dispatch_uid='auditoria_post_save')
def audit_post_save(sender, instance, created, **kwargs):
    if sender not in MODELOS_AUDITABLES:
        return
    antes = _antes_cache.pop((sender.__name__, instance.pk), None)
    despues = _snapshot(instance)
    if created:
        _registrar(instance, 'CREATE', antes=None, despues=despues, campos=[])
    else:
        _registrar(instance, 'UPDATE', antes=antes or None, despues=despues,
                   campos=_campos_cambiados(antes or {}, despues))


@receiver(post_delete, dispatch_uid='auditoria_post_delete')
def audit_post_delete(sender, instance, **kwargs):
    if sender not in MODELOS_AUDITABLES:
        return
    snapshot = _snapshot(instance)
    _registrar(instance, 'DELETE', antes=snapshot, despues=None,
               campos=sorted(snapshot.keys()))