# apps/generacion/urls.py
from django.urls import path
from . import views

app_name = 'generacion'

urlpatterns = [
    path('', views.generacion_home, name='home'),
    path('estado/', views.generacion_estado, name='estado'),
    path('estado-gee/', views.generacion_estado_gee, name='estado_gee'),
    path('eventos/', views.generacion_eventos, name='eventos'),
    path('eventos-gee/', views.generacion_eventos_gee, name='eventos_gee'),
    path('maquinas/', views.generacion_maquinas, name='maquinas'),
    path('maquinas-gee/', views.generacion_maquinas_gee, name='maquinas_gee'),
    path('historica/', views.generacion_historica, name='historica'),
    path('historica-eventos/', views.generacion_historica_eventos, name='historica_eventos'),
    path('consumo-desc/', views.generacion_consumo_desc, name='consumo_desc'),
]