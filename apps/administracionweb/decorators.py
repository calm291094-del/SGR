"""
Decoradores de seguridad para el módulo de administración web.

CAMBIOS (revisión de seguridad):
- [FIX B4] `accion_confirmada(request)` centraliza la lista de valores de
  confirmación que antes estaba copiada/pegada en 6 vistas distintas.
- [FIX M3] Nuevo `superuser_required` para vistas sensibles (auditoría,
  bloqueos axes): el detalle de auditoría no debe verlo cualquier is_staff.
"""
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect

# [FIX B4] Única fuente de verdad para el marcador de confirmación.
VALORES_CONFIRMADOS = ('true', '1', 'yes', 'si', 'sí')


def accion_confirmada(request):
    """True si el POST incluye el marcador de confirmación explícita."""
    return request.POST.get('confirmado', '').strip().lower() in VALORES_CONFIRMADOS


def admin_required(view_func):
    """
    Decorador que asegura que solo los administradores puedan acceder a la vista.
    Combina login_required + verificación de is_staff/is_superuser.
    """
    @wraps(view_func)
    @login_required(login_url='login:login')
    def _wrapped_view(request, *args, **kwargs):
        # Verificar si el usuario es administrador
        if not (request.user.is_staff or request.user.is_superuser):
            messages.error(
                request,
                '⛔ Acceso denegado. Solo los administradores pueden acceder a esta sección.'
            )
            return redirect('dashboard:home')
        return view_func(request, *args, **kwargs)
    return _wrapped_view


def superuser_required(view_func):
    """
    [FIX M3] Para secciones sensibles (historial de auditoría, bloqueos axes):
    cualquier usuario is_staff NO debería poder revisar la auditoría completa
    (usuarios, IPs, cambios) ni desbloquear cuentas del sistema.
    """
    @wraps(view_func)
    @login_required(login_url='login:login')
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_superuser:
            messages.error(
                request,
                '⛔ Acceso denegado. Esta sección requiere permisos de superusuario.'
            )
            return redirect('dashboard:home')
        return view_func(request, *args, **kwargs)
    return _wrapped_view


def confirmacion_required(mensaje="¿Está seguro de realizar esta acción?"):
    """
    Decorador para acciones críticas: si llega un POST SIN confirmación
    explícita, cancela con aviso y vuelve atrás.
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if request.method == 'POST' and not accion_confirmada(request):
                messages.warning(request, '⚠️ Acción cancelada por el usuario.')
                return redirect(
                    request.META.get('HTTP_REFERER') or 'administracionweb:municipios'
                )
            return view_func(request, *args, **kwargs)
        return _wrapped_view
    return decorator
