from django.urls import path
from . import views

app_name = 'apagon'

urlpatterns = [
    # ========================================================================
    # Principales
    # ========================================================================
    path('', views.apagon_dashboard, name='home'),
    path('tabla/', views.ver_tabla_apagon, name='tabla'),

    # ========================================================================
    # RUTAS
    # ========================================================================
    path('bloques/', views.ver_bloques, name='bloques'),
    path('manipulaciones/', views.ver_manipulaciones, name='manipulaciones'),

    # ========================================================================
    # VISTA VINCULADA
    # ========================================================================
    path('vinculados/', views.ver_bloques_vinculados, name='vinculados'),

    # ========================================================================
    # Ruta para la API de municipios (soluciona el 404)
    # ========================================================================
    path('api/municipios-oficiales/', views.api_municipios_oficiales, name='api_municipios'),

    # ========================================================================
    # Circuitos Abiertos y Cerrados 
    # ========================================================================
    path('circuitos-abiertos/', views.circuitos_abiertos, name='circuitos_abiertos'),
    path('circuitos-cerrados/', views.circuitos_cerrados, name='circuitos_cerrados'),

    # ========================================================================
    # Reporte Comparativo (Circuitos Abiertos Vs Cerrados)
    # ========================================================================
    path('reporte-comparativo/', views.reporte_comparativo_circuitos, name='reporte_comparativo'),

    # ========================================================================
    # Circuitos por Bloques
    # ========================================================================
    path('ctos-por-bloques/', views.ctos_por_bloques, name='ctos_por_bloques'),

    # =========================================================================
    # REPORTE COMPARATIVO POR UBICACIÓN (CIUDAD VS FUERA)
    # =========================================================================
    path('reporte-comparativo-ubicacion/', views.reporte_comparativo_ubicacion, name='reporte_ubicacion'),

    # =========================================================================
    # Exportaciones a excell y envio porcorreo
    # =========================================================================
    path(
        'reporte-comparativo/exportar-excel/',
        views.exportar_reporte_comparativo_excel,
        name='exportar_reporte_comparativo_excel'
    ),
    path(
        'reporte-comparativo/enviar-correo/',
        views.enviar_reporte_comparativo_email,
        name='enviar_reporte_comparativo_email'
    ),

    # Reporte Comparativo Ubicación
    path(
        'reporte-comparativo-ubicacion/exportar-excel/',
        views.exportar_reporte_comparativo_ubicacion_excel,
        name='exportar_reporte_comparativo_ubicacion_excel'
    ),
    path(
        'reporte-comparativo-ubicacion/enviar-correo/',
        views.enviar_reporte_comparativo_ubicacion_email,
        name='enviar_reporte_comparativo_ubicacion_email'
    ),

    path('enviar-mensaje-pcs/', views.enviar_mensaje_a_pcs, name='enviar_mensaje_pcs'),
]