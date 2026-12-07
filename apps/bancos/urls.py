from django.urls import path
from . import views

app_name = 'bancos'

urlpatterns = [
    # Dashboard
    path('', views.bancos_home, name='home'),
    
    # Consultas principales
    path('detalle-banco/', views.detalle_banco, name='detalle_banco'),
    path('resumen-bancos/', views.resumen_bancos, name='resumen_bancos'),
    path('inventario/', views.inventario_bancos, name='inventario'),
    path('desconectivos/', views.desconectivos, name='desconectivos'),
    
    # Afectaciones y Alumbrado
    path('afectaciones-planificadas/', views.afectaciones_planificadas, name='afectaciones_planificadas'),
    path('alumbrado-publico/', views.alumbrado_publico, name='alumbrado_publico'),
    path('inconformidades/', views.inconformidades, name='inconformidades'),
    
    # Mantenimientos y Disparos
    path('ingreso-revision/', views.ingreso_revision, name='ingreso_revision'),
    path('arreglar-bancos-00/', views.arreglar_bancos_00, name='arreglar_bancos_00'),
    path('informe-diario/', views.informe_diario_bancos, name='informe_diario'),
    path('disparos-bancos/', views.disparos_bancos, name='disparos_bancos'),
    
    # Clientes y SIGECO
    path('bancos-clientes/', views.bancos_clientes, name='bancos_clientes'),
    path('bancos-mal-sigeco/', views.bancos_mal_sigeco, name='bancos_mal_sigeco'),
    path('bancos-nuevos/', views.bancos_nuevos, name='bancos_nuevos'),
    path('resumen-sigeco/', views.resumen_sigeco, name='resumen_sigeco'),
    path('bancos-obe/', views.bancos_obe, name='bancos_obe'),
    path('bancos-falta-clientes/', views.bancos_falta_clientes, name='bancos_falta_clientes'),
    path('clientes-cambiados/', views.clientes_cambiados, name='clientes_cambiados'),
    path('clientes-cambiados-personal/', views.clientes_cambiados_personal, name='clientes_cambiados_personal'),
    path('clientes-cambiados-listado/', views.clientes_cambiados_listado, name='clientes_cambiados_listado'),

    # Búsqueda e Inventario
    path('buscar/', views.buscar_bancos, name='buscar'),
    path('inventario-voltaje/', views.inventario_voltaje, name='inventario_voltaje'),
    path('resumen-voltaje/', views.resumen_voltaje, name='resumen_voltaje'),
    path('bajantes/', views.bajantes_primarios, name='bajantes'),
    
    # Mantenimientos
    path('resumen-mtto/', views.resumen_mtto, name='resumen_mtto'),
    path('listado-mtto/', views.listado_mtto, name='listado_mtto'),
    path('mtto-circuitos/', views.mtto_circuitos, name='mtto_circuitos'),
    path('mtto-bancos/', views.mtto_bancos, name='mtto_bancos'),
    path('mtto-averias/', views.mtto_averias, name='mtto_averias'),
    
    # Disparos y Averías
    path('resumen-disparos/', views.resumen_disparos, name='resumen_disparos'),
    path('listado-disparos/', views.listado_disparos, name='listado_disparos'),
    path('listado-remodelados/', views.listado_remodelados, name='listado_remodelados'),
    path('interrupciones-anuales/', views.interrupciones_anuales, name='interrupciones_anuales'),
    path('interrupciones-anuales-listado/', views.interrupciones_anuales_listado, name='interrupciones_anuales_listado'),

    # Problemas
    path('problemas-bancos/', views.problemas_bancos, name='problemas_bancos'),
    path('problemas-transf/', views.problemas_transf, name='problemas_transf'),
    path('problemas-drop/', views.problemas_drop, name='problemas_drop'),
    path('problemas-pararrayo/', views.problemas_pararrayo, name='problemas_pararrayo'),
]