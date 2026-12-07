"""
Configuración de URLs para el módulo de autenticación login/ — v4.0
================================================================================
Rutas:
- GET/POST  /auth/login/            → Página de inicio de sesión
- GET/POST  /auth/verify-2fa/       → Verificación TOTP (2FA)
- GET/POST  /auth/setup-2fa/        → NUEVO v4.0: enrolamiento 2FA obligatorio
- POST      /auth/logout/           → Cerrar sesión (SOLO POST — Django 5;
                                      las peticiones GET responden 405, en
                                      línea con base.html v3.3.0)
- GET/POST  /auth/perfil/           → Ver/editar perfil
- GET/POST  /auth/cambiar-password/ → Cambiar contraseña
- GET       /auth/auditoria/        → Panel de auditoría (solo admin, solo GET)

Namespace: 'login' (usar como {% url 'login:login' %})
"""

from django.urls import path
from . import views

app_name = 'login'

urlpatterns = [
    # =========================================================================
    # PÁGINA DE INICIO DE SESIÓN
    # =========================================================================
    path('login/', views.login_view, name='login'),
    path('auditoria/', views.auditoria_view, name='auditoria'),

    # 🛡️ 2FA: verificación del código TOTP
    path('verify-2fa/', views.verify_2fa_view, name='verify_2fa'),

    # 🛡️ 2FA (NUEVO v4.0): configuración del primer dispositivo TOTP cuando
    # el usuario tiene two_factor_required=True
    path('setup-2fa/', views.setup_2fa_view, name='setup_2fa'),

    # =========================================================================
    # CERRAR SESIÓN — SOLO POST (el view aplica @require_POST; GET → 405)
    # =========================================================================
    path(
        'logout/',
        views.logout_view,
        name='logout'
    ),

    # =========================================================================
    # PERFIL DE USUARIO (requiere @login_required)
    # =========================================================================
    path(
        'perfil/',
        views.profile_view,
        name='profile'
    ),

    # =========================================================================
    # CAMBIAR CONTRASEÑA (requiere @login_required)
    # =========================================================================
    path(
        'cambiar-password/',
        views.change_password_view,
        name='change_password'
    ),
]
