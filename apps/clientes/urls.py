from django.urls import path
from . import views

app_name = 'clientes'

urlpatterns = [
    path('', views.clientes_home, name='home'),
    path('circuito-banco/', views.clientes_circuito_banco, name='circuito_banco'),
    path('buscar/', views.clientes_buscar, name='buscar'),
    path('lugar-habitado/', views.clientes_lugar_habitado, name='lugar_habitado'),
    path('resumen-municipio/', views.clientes_resumen_municipio, name='resumen_municipio'),
    path('resumen-provincial/', views.clientes_resumen_provincial, name='resumen_provincial'),
    path('tiu-sigeco/', views.clientes_tiu_sigeco, name='tiu_sigeco'),
    path('interruptores-clientes/', views.interruptores_clientes, name='interruptores_clientes'),
]