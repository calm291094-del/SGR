from django.urls import path
from . import views

app_name = 'accionesigere'

urlpatterns = [
    # AccioneSigereMensuales.asp -> Reporte mensual por unidad/módulo
    path('mensuales/', views.acciones_mensuales, name='mensuales'),
    
    # AccioneSigereDiarias.asp -> Reporte diario detallado
    path('diarias/', views.acciones_diarias, name='diarias'),
    
    # AccioneSigereAnuales.asp -> Matriz anual por Unidades
    path('anuales/', views.acciones_anuales, name='anuales'),
    
    # AccioneSigereAnualesxMod.asp -> Matriz anual por Módulos
    path('anuales-modulo/', views.acciones_anuales_modulo, name='anuales_modulo'),
]