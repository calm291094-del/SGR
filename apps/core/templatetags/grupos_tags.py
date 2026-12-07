"""
Template tags para permisos de módulos por grupo.
REGLA DE ORO: NUNCA lanzar excepciones. Cualquier fallo = False.
"""
import logging
from django import template
from django.contrib.auth.models import AnonymousUser
from django.conf import settings

logger = logging.getLogger(__name__)
register = template.Library()


# Módulos visibles SIEMPRE para cualquier usuario autenticado
MODULOS_PUBLICOS = {'dashboard'}


# ⚙️ MODO DEBUG: si es True, imprime en consola qué pasa con cada chequeo.
# Ponlo en False cuando termines de depurar.
DEBUG_PERMISOS = getattr(settings, 'DEBUG', False)


@register.simple_tag
def puede_ver_modulo(user, modulo_nombre):
    """
    Verifica si un usuario puede ver un módulo.
    
    REGLAS ESTRICTAS:
      1. Anónimo          → solo dashboard
      2. Superuser        → TODO
      3. Dashboard        → siempre para autenticados
      4. is_staff         → NO da acceso extra (respeta grupos)
      5. Grupo con perfil activo que incluya el módulo → True
      6. Cualquier error  → False
    """
    def _log(msg):
        if DEBUG_PERMISOS:
            logger.info(f"[puede_ver_modulo] {msg}")

    try:
        # --- 1. Usuario anónimo ---
        if not user or isinstance(user, AnonymousUser) or not user.is_authenticated:
            return modulo_nombre in MODULOS_PUBLICOS

        username = getattr(user, 'username', '?')

        # --- 2. Superuser: ve TODO ---
        if getattr(user, 'is_superuser', False):
            _log(f"{username}: SUPERUSER → True para '{modulo_nombre}'")
            return True

        # --- 3. Dashboard siempre visible ---
        if modulo_nombre in MODULOS_PUBLICOS:
            _log(f"{username}: módulo público '{modulo_nombre}' → True")
            return True

        # ⚠️ AQUÍ ESTABA EL BUG: NO retornamos True para is_staff.
        # Si quieres que staff vea todo, descomenta la siguiente línea:
        # if getattr(user, 'is_staff', False):
        #     return True

        # --- 4. Iterar grupos ---
        try:
            grupos = list(user.groups.all())
        except Exception as exc:
            logger.warning(f"{username}: error leyendo grupos: {exc}")
            return False

        if not grupos:
            _log(f"{username}: sin grupos → False para '{modulo_nombre}'")
            return False

        for grupo in grupos:
            # Acceso defensivo a grupo.perfil
            try:
                perfil = grupo.perfil
            except Exception:
                _log(f"{username}: grupo '{grupo.name}' sin perfil, se ignora")
                continue

            if not getattr(perfil, 'activo', True):
                _log(f"{username}: grupo '{grupo.name}' inactivo")
                continue

            try:
                modulos = perfil.get_modulos_list() if hasattr(perfil, 'get_modulos_list') else []
            except Exception:
                modulos = []

            if modulo_nombre in modulos:
                _log(f"{username}: ✓ grupo '{grupo.name}' da acceso a '{modulo_nombre}'")
                return True

            _log(f"{username}: grupo '{grupo.name}' no tiene '{modulo_nombre}' (tiene: {modulos})")

        _log(f"{username}: NINGÚN grupo da acceso a '{modulo_nombre}' → False")
        return False

    except Exception as exc:
        logger.exception(
            f"[puede_ver_modulo] Error inesperado user="
            f"{getattr(user, 'username', '?')}, modulo='{modulo_nombre}': {exc}"
        )
        return False


@register.simple_tag
def es_solo_visualizador(user):
    try:
        if not user or not user.is_authenticated:
            return True
        if getattr(user, 'is_superuser', False):
            return False

        grupos = list(user.groups.all())
        logger.info(f"[es_solo_visualizador] {user.username} → {len(grupos)} grupos")

        if not grupos:
            # SIN GRUPOS = solo visualizador → True
            logger.info(f"[es_solo_visualizador] {user.username}: sin grupos → True")
            return True

        for grupo in grupos:
            try:
                perfil = grupo.perfil
            except Exception as e:
                logger.warning(f"[es_solo_visualizador] grupo {grupo.name} sin perfil: {e}")
                continue
            if not getattr(perfil, 'activo', True):
                continue
            try:
                modulos = perfil.get_modulos_list() if hasattr(perfil, 'get_modulos_list') else []
            except Exception:
                modulos = []
            if any(m not in MODULOS_PUBLICOS for m in modulos):
                return False
        return True
    except Exception as exc:
        logger.exception(f"[es_solo_visualizador] Error: {exc}")
        return True


@register.filter
def tiene_modulo(user, modulo_nombre):
    return puede_ver_modulo(user, modulo_nombre)