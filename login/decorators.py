"""
DECORADORES PERSONALIZADOS DE PERMISOS Y AUTORIZACIÓN — v4.0
================================================================================
BITÁCORA v4.0 (mejora sobre v3.x):

- Docstring de ajax_required CORREGIDO: PermissionDenied responde 403, no
  400 como decía el comentario (si un día se desea 400, devolver
  JsonResponse(status=400) en lugar de lanzar).
- NUEVO @role_required(*roles): decorador genérico para combinaciones a
  medida sin repetir lógica (p. ej. @role_required('admin', 'auditor')).
  Trata a los superusuarios como paso universal; usa getattr(user, 'role')
  para no explotar si la vista sirve a un modelo sin el campo.
- admin_required / editor_required MANTIENEN su comportamiento exacto
  (propiedades is_admin / can_edit del modelo + messages + PermissionDenied
  bajo @login_required), de modo que ninguna vista existente cambia de
  respuesta.

Decoradores disponibles:
- @admin_required        → Solo administradores (role='admin' o superuser)
- @editor_required       → Editores y administradores (o is_staff)
- @role_required(*roles) → Genérico por roles + superuser
- @ajax_required         → Solo peticiones AJAX (para APIs)

USO EJEMPLO:
    from login.decorators import admin_required, editor_required

    @admin_required
    def vista_solo_admin(request):
        ...  # Solo admins pueden acceder

    @editor_required
    def vista_edicion(request):
        ...  # Admins y editores pueden acceder
================================================================================
"""


from functools import wraps
from django.shortcuts import redirect  # noqa: F401 (mantenido por compatibilidad de imports)
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import PermissionDenied


def role_required(*roles):
    """
    DECORADOR GENÉRICO: exige que el usuario tenga uno de los roles dados.

    Verificaciones:
    ✅ Usuario autenticado (via @login_required)
    ✅ request.user.role ∈ roles  Ó  is_superuser=True (paso universal)

    Si NO cumple:
    - Muestra mensaje de error
    - Lanza PermissionDenied (error 403)

    Uso:
        @role_required('admin', 'auditor')
        def vista_auditoria(request):
            ...
    """

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapper(request, *args, **kwargs):
            user = request.user
            rol = getattr(user, 'role', None)
            if not (user.is_superuser or rol in roles):
                messages.error(
                    request,
                    '❌ Acceso denegado. No tiene el rol necesario para esta acción.'
                )
                raise PermissionDenied
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator


def admin_required(view_func):
    """
    DECORADOR: Requiere que el usuario sea ADMINISTRADOR

    Verificaciones:
    ✅ Usuario autenticado (via @login_required)
    ✅ role='admin' O is_superuser=True (propiedad is_admin del modelo)

    Si NO cumple:
    - Muestra mensaje de error
    - Lanza excepción PermissionDenied (error 403)

    Uso:
        @admin_required
        def vista_configuracion_sistema(request):
            pass
    """

    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_admin:
            messages.error(
                request,
                '❌ Acceso denegado. Esta función requiere permisos de administrador.'
            )
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return wrapper


def editor_required(view_func):
    """
    DECORADOR: Requiere permisos de EDICIÓN (admin O editor O staff)

    Usuarios con acceso permitido (propiedad can_edit del modelo):
    ✅ role='admin' (administradores)
    ✅ role='editor' (editores)
    ✅ is_staff=True (staff de Django)

    Usuarios SIN acceso:
    ❌ role='viewer' (solo lectura)

    Uso:
        @editor_required
        def vista_crear_registro(request):
            pass
    """

    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.can_edit:
            messages.warning(
                request,
                '⚠️ Acceso denegado. No tienes permisos de edición para esta acción.'
            )
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return wrapper


def ajax_required(view_func):
    """
    DECORADOR: La vista solo acepta peticiones AJAX

    Útil para:
    - APIs que no deben ser accedidas directamente desde navegador
    - Endpoints que retornan JSON
    - Acciones que se ejecutan via JavaScript

    Si la petición NO es AJAX:
    - Lanza PermissionDenied → RESPUESTA 403 (no 400: PermissionDenied
      siempre deriva en el handler 403 de Django).

    Uso:
        @ajax_required
        def api_obtener_datos(request):
            return JsonResponse({'datos': [...]})
    """

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.headers.get('x-requested-with') == 'XMLHttpRequest':
            raise PermissionDenied('Esta vista solo acepta peticiones AJAX.')
        return view_func(request, *args, **kwargs)
    return wrapper
