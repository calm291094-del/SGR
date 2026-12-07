from django.urls import path
from . import views

app_name = 'afectaciones'

urlpatterns = [

    # Página principal
    path('', views.afectaciones_home, name='home'),
    
    # Afectaciones Planificadas
    path('planificadas/', views.afectaciones_planificadas, name='planificadas'),
    
    # Alumbrado Público
    path('alumbrado-publico/', views.alumbrado_publico, name='alumbrado_publico'),
    path('alumbrado-publico/detalle/', views.detalle_alumbrado_publico, name='detalle_alumbrado'),
    
    # Arreglar Bancos 00
    path('arreglar-bancos/', views.arreglar_bancos_00, name='arreglar_bancos'),
    
    # Bancos de Transformadores
    path('bancos/', views.bancos_transformadores, name='bancos'),
    
    # Transformadores Dañados
    path('transformadores-danados/', views.transformadores_danados, name='transformadores_danados'),
    
    # API
    path('api/resumen/', views.api_afectaciones_resumen, name='api_resumen'),
]