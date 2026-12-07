from django.urls import path
from . import views

app_name = 'switching'

urlpatterns = [
    # Páginas principales
    path('bancos/', views.bancos_abiertos, name='bancos'),
    path('desconectivos/', views.desconectivos_anormales, name='desconectivos'),
    path('listado/', views.listado_switching, name='listado'),
    path('malla/', views.malla_switching, name='malla'),
    
    # API para auto-refresh
    path('api/refresh/', views.api_refresh, name='api-refresh'),
    
    # Ruta por defecto → listado
    path('', views.listado_switching, name='home'),
]