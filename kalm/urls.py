"""
Configuración de URLs PRINCIPALES para el proyecto SigeDe.

Este archivo es el punto de entrada para todas las rutas URL.
Incluye:
- Panel de administración de Django (/admin/)
- URLs de autenticación (/auth/ o /login/)
- URLs del dashboard (/)
- URLs de aplicaciones adicionales
- Configuración de archivos estáticos y media (desarrollo)
- Páginas de error personalizadas
- Módulo legacy ASP (redirigido a apps.legacy)
"""

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import TemplateView

# Páginas de error personalizadas (importación segura - no causan circular import)
from django.views.defaults import page_not_found, server_error, permission_denied

# 🛡️ v3.1: Importar 2FA con workaround para Django 3.2
# django-two-factor-auth 1.16.0 tiene un bug: su urls.py usa el formato
# antiguo de Django 1.x que fue eliminado en 3.2. Extraemos la lista interna.
try:
    from two_factor.urls import urlpatterns as _tf_urls_raw
    # _tf_urls_raw = [ [patterns...], 'two_factor' ]  ← formato viejo
    TWO_FACTOR_URLPATTERNS = _tf_urls_raw[0]  # Solo la lista de patterns
    TWO_FACTOR_APP_NAME = _tf_urls_raw[1] if len(_tf_urls_raw) > 1 else 'two_factor'
except (ImportError, IndexError, TypeError) as e:
    import logging
    logging.getLogger(__name__).error(f"Error cargando two_factor.urls: {e}")
    TWO_FACTOR_URLPATTERNS = []
    TWO_FACTOR_APP_NAME = 'two_factor'


# =============================================================================
# FUNCIONES DE ERROR PERSONALIZADAS (definidas aquí para evitar imports)
# =============================================================================

def custom_403(request, exception):
    """Error 403 - Acceso denegado"""
    return permission_denied(request, template_name='errors/403.html', status=403)


def custom_404(request, exception):
    """Error 404 - No encontrado"""
    return page_not_found(request, template_name='errors/404.html')


def custom_500(request):
    """Error 500 - Error interno del servidor"""
    return server_error(request, template_name='errors/500.html')


# =============================================================================
# VISTA PARA REDIRIGIR /legacy_asp/ (definida aquí para evitar circular import)
# =============================================================================

def redirect_legacy_asp(request):
    """
    Redirige /legacy_asp/ al módulo legacy de Django.
    
    Esta vista se define AQUÍ (en urls.py) en lugar de importarla
    desde apps.legacy.views para evitar circular imports.
    """
    from django.shortcuts import redirect
    from django.urls import reverse
    
    return redirect(reverse('legacy:home'))


def serve_legacy_asp_fallback(request, path):
    """
    Sirve o redirige peticiones a /legacy_asp/<ruta>.
    
    Captura cualquier ruta dentro de /legacy_asp/ y la pasa
    al módulo legacy para procesamiento.
    """
    # Importar aquí (lazy import) para evitar circular import
    # Solo se importa cuando se ejecuta esta función, no al cargar el módulo
    from apps.legacy.views import serve_asp_file
    
    return serve_asp_file(request, path)


# =============================================================================
# CONFIGURACIÓN DE URLs (urlpatterns)
# =============================================================================
# ⚠️ IMPORTANTE: urlpatterns debe ser una LISTA de objetos path(), 
#                no puede contener módulos ni referencias circulares

urlpatterns = [
    # =========================================================================
    # PANEL DE ADMINISTRACIÓN DE DJANGO
    # =========================================================================
    path('admin/', admin.site.urls),

    # =========================================================================
    # 🛡️ CAPTCHA LOCAL (django-simple-captcha)
    # ⚠️ IMPORTANTE: Debe ir en la RAÍZ (sin namespace) para que funcione
    # reverse('captcha-image'). NO meterlo dentro de login/urls.py
    # =========================================================================
    path('captcha/', include('captcha.urls')),

    # =========================================================================
    # AUTENTICACIÓN (Login, Logout, Perfil, Cambio Password)
    # Namespace: login
    # =========================================================================
    path('auth/', include('login.urls', namespace='login')),

    # 🛡️ v3.1: URLs de setup 2FA (QR, backup codes)
    # Usamos el workaround para Django 3.2 con two-factor-auth 1.16.0
    # Los patterns internos YA incluyen 'account/' como prefijo.
    path('', include((TWO_FACTOR_URLPATTERNS, TWO_FACTOR_APP_NAME), namespace='two_factor')),
    
    # =========================================================================
    # DASHBOARD (Página principal después del login)
    # Namespace: dashboard
    # =========================================================================
    path('', include('apps.dashboard.urls', namespace='dashboard')),

    # =========================================================================
    # MÓDULO APAGON (MONITOR DE APAGONES)
    # Namespace: apagon
    # =========================================================================
    path('apagon/', include('apps.apagon.urls', namespace='apagon')),

    # =========================================================================
    # MÓDULO HEREDADO LEGACY (ASP Classic → Django)
    # Namespace: legacy
    # Incluye todas las rutas de apps/legacy/urls.py
    # =========================================================================
    path('legacy/', include('apps.legacy.urls', namespace='legacy')),
    
    # =========================================================================
    # MANEJO DE ARCHIVOS .ASP DIRECTOS (/legacy_asp/ruta.asp)
    # Estas rutas capturan peticiones a archivos ASP y las redirigen
    # =========================================================================
    
    # Redirigir /legacy_asp/ (sin archivo específico) al home de legacy
    path('legacy_asp/', redirect_legacy_asp, name='legacy_asp_redirect'),
    
    # Capturar cualquier ruta dentro de /legacy_asp/
    # Ejemplo: /legacy_asp/Datos.asp → legacy views
    # Ejemplo: /legacy_asp/carpeta/archivo.asp → legacy views
    path('legacy_asp/<path:path>', serve_legacy_asp_fallback, name='legacy_asp_fallback'),
    
    # =========================================================================
    # PÁGINAS ESTÁTICAS ESPECIALES
    # =========================================================================
    path('robots.txt', TemplateView.as_view(
        template_name='robots.txt', 
        content_type='text/plain'
    )),
    
    # =========================================================================
    # PÁGINAS DE ERROR PERSONALIZADAS
    # =========================================================================
    path('403/', custom_403, name='permission_denied'),
    path('404/', custom_404, name='page_not_found'),
    path('500/', custom_500, name='server_error'),

    # =========================================================================
    # PÁGINAS DE switching
    # =========================================================================
    path('switching/', include('apps.switching.urls', namespace='switching')),

    # =========================================================================
    # PÁGINAS DE Informes
    # =========================================================================
    path('informes/', include('apps.informes.urls')),

    # =========================================================================
    # PÁGINAS DE TIU (EXISTENTE - NECESARIO PARA QUE EL MENÚ FUNCIONE)
    # =========================================================================
    path('tiu/', include('apps.tiu.urls')),

    # =============================================================================
    # PÁGINAS DE ACCIONES SIGERE
    # ===========================================================================
    path('accionesigere/', include('apps.accionesigere.urls')),

    # =========================================================================
    # PÁGINAS DE DEMANDA
    # =========================================================================
    path('demanda/', include('apps.demanda.urls')),

    # =========================================================================
    # ⭐ GIS INTERACTIVO (NUEVO MÓDULO)
    # =========================================================================
    path('mapa/', include('apps.mapa.urls', namespace='mapa')),

    # =========================================================================
    # PÁGINAS DE AFECTACIONES
    # =========================================================================
    path('afectaciones/', include('apps.afectaciones.urls', namespace='afectaciones')),

    # =========================================================================
    # PÁGINAS DE CLIENTES
    # =========================================================================
    path('clientes/', include('apps.clientes.urls', namespace='clientes')),

    # =========================================================================
    # PÁGINAS DE Bancos
    # =========================================================================
    path('bancos/', include('apps.bancos.urls')),

    # =========================================================================
    # PÁGINAS DE funcionamiento-linea
    # =========================================================================
    path('funcionamiento-linea/', include('apps.funcionamientolinea.urls')),

    # =========================================================================
    # PÁGINAS DE desconectivos
    # =========================================================================
    path('desconectivos/', include('apps.desconectivos.urls')),

    # =========================================================================
    # PÁGINAS DE Generacion
    # =========================================================================
    path('generacion/', include('apps.generacion.urls')),

    # =========================================================================
    # PÁGINAS DE Administracion web
    # =========================================================================
    path('admin-web/', include('apps.administracionweb.urls')),
]

# =========================================================================
# SERVIR ARCHIVOS ESTÁTICOS Y MEDIA SOLO EN DESARROLLO
# En producción, NGINX/APACHE debe servir estos archivos directamente
# =========================================================================
if settings.DEBUG:
    # Servir archivos estáticos (CSS, JS, imágenes, fuentes)
    urlpatterns += static(
        settings.STATIC_URL, 
        document_root=settings.STATICFILES_DIRS[0] if hasattr(settings, 'STATICFILES_DIRS') else settings.STATIC_ROOT
    )
    
    # Servir archivos subidos por usuarios (media/uploads)
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)