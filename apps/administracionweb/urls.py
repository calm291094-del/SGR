"""
URLs del módulo de Administración Web.
"""
from django.urls import path
from . import views

app_name = 'administracionweb'

urlpatterns = [
    # Dashboard principal
    path('', views.dashboard_admin, name='dashboard'),
    
    # ═══════════════════════════════════════════════════════════════
    # MUNICIPIOS
    # ═══════════════════════════════════════════════════════════════
    path('municipios/', views.municipios_lista, name='municipios'),
    path('municipios/nuevo/', views.municipio_crear, name='municipio_crear'),
    path('municipios/<int:pk>/editar/', views.municipio_editar, name='municipio_editar'),
    path('municipios/<int:pk>/eliminar/', views.municipio_eliminar, name='municipio_eliminar'),
    path('municipios/<int:pk>/alias/', views.municipio_alias_gestionar, name='municipio_alias'),
    path('municipios/invalidar-cache/', views.invalidar_cache, name='invalidar_cache'),
    
    # ═══════════════════════════════════════════════════════════════
    # CIRCUITOS
    # ═══════════════════════════════════════════════════════════════
    path('circuitos/', views.circuitos_lista, name='circuitos'),
    path('circuitos/nuevo/', views.circuito_crear, name='circuito_crear'),
    path('circuitos/<int:pk>/editar/', views.circuito_editar, name='circuito_editar'),
    path('circuitos/<int:pk>/eliminar/', views.circuito_eliminar, name='circuito_eliminar'),
    
    # ═══════════════════════════════════════════════════════════════
    # HERENCIAS
    # ═══════════════════════════════════════════════════════════════
    path('herencias/', views.herencias_lista, name='herencias'),
    path('herencias/nueva/', views.herencia_crear, name='herencia_crear'),
    path('herencias/<int:pk>/editar/', views.herencia_editar, name='herencia_editar'),
    path('herencias/<int:pk>/eliminar/', views.herencia_eliminar, name='herencia_eliminar'),
    
    # ═══════════════════════════════════════════════════════════════
    # BLOQUES
    # ═══════════════════════════════════════════════════════════════
    path('bloques/', views.bloques_lista, name='bloques'),
    path('bloques/nuevo/', views.bloque_crear, name='bloque_crear'),
    path('bloques/<int:pk>/editar/', views.bloque_editar, name='bloque_editar'),
    path('bloques/<int:pk>/eliminar/', views.bloque_eliminar, name='bloque_eliminar'),
    
    # ═══════════════════════════════════════════════════════════════
    # API (para AJAX)
    # ═══════════════════════════════════════════════════════════════
    path('api/municipios/', views.api_municipios, name='api_municipios'),
    path('api/circuitos/', views.api_circuitos, name='api_circuitos'),

    # ═══════════════════════════════════════════════════════════════
    # Igualar datos
    # ═══════════════════════════════════════════════════════════════
    path('igualar-datos/', views.igualar_datos, name='igualar_datos'),

    # ═══════════════════════════════════════════════════════════════
    # Auditoria a los cambios de los datos en base datos
    # ═══════════════════════════════════════════════════════════════
    path('historial/', views.historial_auditoria, name='historial_auditoria'),

    # ═══════════════════════════════════════════════════════════════
    # 🚫 GESTIÓN DE BLOQUEOS (django-axes)
    # ═══════════════════════════════════════════════════════════════
    path('bloqueos/', views.bloqueos_lista, name='bloqueos'),
    path('bloqueos/desbloquear-usuario/', views.desbloquear_por_usuario, name='desbloquear_usuario'),
    path('bloqueos/desbloquear-ip/', views.desbloquear_por_ip, name='desbloquear_ip'),
    path('bloqueos/desbloquear-combinacion/', views.desbloquear_por_combinacion, name='desbloquear_combinacion'),
    path('bloqueos/desbloquear-todos/', views.desbloquear_todos, name='desbloquear_todos'),

    # ═══════════════════════════════════════════════════════════════
    # 👥 GESTIÓN DE USUARIOS Y GRUPOS
    # ═══════════════════════════════════════════════════════════════
    path('usuarios/', views.usuarios_lista, name='usuarios_lista'),
    path('usuarios/accion-masiva/', views.usuarios_accion_masiva, name='usuarios_accion_masiva'),
    path('usuarios/<int:pk>/permisos/', views.usuario_grupos_editar, name='usuario_grupos_editar'),
    path('usuarios/<int:pk>/detalle-ajax/', views.usuario_detalle_ajax, name='usuario_detalle_ajax'),

    # [FIX M6] Ingesta de lotes de capa_seguridad.js
    path('seguridad/auditoria/', views.registrar_eventos_seguridad,
         name='registrar_eventos_seguridad'),
    # (a) Consulta de eventos (solo superusuario)
    path('eventos-seguridad/', views.eventos_seguridad,
         name='eventos_seguridad'),

]