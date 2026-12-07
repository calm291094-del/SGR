from django.urls import path
from . import views

app_name = 'desconectivos'

urlpatterns = [
    # Dashboard principal
    path('', views.desconectivos_home, name='home'),
    
    # Resumen de Desconectivos
    path('resumen/', views.resumen_desconectivos, name='resumen'),
    
    # Búsqueda y Listado
    path('buscar/', views.buscar_desconectivos, name='buscar'),
    path('ho-buscar/', views.ho_buscar_desconectivos, name='ho_buscar'),
    
    # Mediciones de Tierra
    path('mediciones-tierra/', views.mediciones_tierra, name='mediciones_tierra'),
    path('tierras-detalle/<str:codigo>/', views.tierras_detalle, name='tierras_detalle'),
    path('entrada-medicion-tierra/', views.entrada_medicion_tierra, name='entrada_medicion_tierra'),
    
    # Reporte de Disparos
    path('reporte-disparos/', views.reporte_disparos, name='reporte_disparos'),
    
    # Histórico y Lecturas
    path('historico/<str:codigo>/', views.historico_disparos, name='historico'),
    path('entrada-lectura/', views.entrada_lectura, name='entrada_lectura'),
    path('entrada-lectura/<str:codigo>/', views.entrada_lectura_codigo, name='entrada_lectura_codigo'),
]