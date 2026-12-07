from django.urls import path
from . import views

app_name = 'demanda'

urlpatterns = [
    # DemandaReal.asp -> Reporte de Demanda Real
    path('real/', views.demanda_real, name='real'),
    
    # DemandaPronos.asp -> Reporte de Pronóstico
    path('pronos/', views.demanda_pronos, name='pronos'),
    
    # DemandaHoraria.asp -> Reporte Horario (con Punto y Variable)
    path('horaria/', views.demanda_horaria, name='horaria'),
    
    # DemandaRealxMcpios.asp -> Reporte por Municipios
    path('municipios/', views.demanda_municipios, name='municipios'),
]