# apps/legacy/urls.py
from django.urls import path, re_path
from . import views

app_name = 'legacy'

urlpatterns = [
    # Principal
    path('', views.legacy_home, name='home'),
    path('home/', views.legacy_home, name='home_alias'),

    # RUTA: Wrapper para cargar ASP en Iframe
    path('iframe-wrapper/', views.legacy_iframe_wrapper, name='legacy_iframe_wrapper'),
    
    # Causas (tablas reales: Causas + SubCausas)
    path('causas110/', views.causas_110_view, name='causas_110'),
    path('causas/', views.causas_110_view, name='causas'),
    path('datos/', views.causas_110_view, name='datos'),
    
    # TIU (tabla real: TResumenTIU)
    path('tiu-cmg/', views.tiu_cmg_view, name='tiu_cmg'),
    path('tiucmg/', views.tiu_cmg_view, name='tiu_cmg_short'),
    path('datosindex/', views.tiu_cmg_view, name='datosindex'),
    
    # CMG (tabla real: FuncionamientoLinea_cmg) - NUEVA
    path('cmg-datos/', views.cmg_datos_view, name='cmg_datos'),
    path('cmg/', views.cmg_datos_view, name='cmg'),
    
    # Generación (vista real: HO_MetrosParaGeneracion)
    path('gen-estado/', views.gen_estado_view, name='gen_estado'),
    path('generacion/', views.gen_estado_view, name='generacion'),
    
    # Despacho y SIGERH (no accesibles, muestran mensaje)
    path('despacho/', views.despacho_view, name='despacho'),
    path('sigerh/', views.sigerh_view, name='sigerh'),
    path('rh/', views.sigerh_view, name='rh'),
    path('empleados/', views.sigerh_view, name='empleados'),
    
    # Compatibilidad ASP
    path('index.asp', views.legacy_page, {'page_name': 'index.asp'}, name='legacy_index'),
    path('Datos.asp', views.legacy_page, {'page_name': 'Datos.asp'}, name='legacy_datos'),
    path('Datosindex.asp', views.legacy_page, {'page_name': 'Datosindex.asp'}, name='legacy_datosindex'),
    path('Generacion.asp', views.legacy_page, {'page_name': 'Generacion.asp'}, name='legacy_generacion'),
    
    # Captura general .asp
    path('<path:path>.asp', views.serve_asp_file, name='asp_redirect'),
    
    # API y utilidades
    path('db-status/', views.database_error_view, name='db_status'),
    path('api/db-status/', views.database_status_api, name='api_db_status'),

    # Estado de conexiones BD
    path('db-status/', views.db_status_view, name='db_status'),
    
    # Ruta por defecto
    path('<str:page_name>/', views.legacy_page, name='page'),
]