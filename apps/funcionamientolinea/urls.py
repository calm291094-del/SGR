from django.urls import path
from . import views

app_name = 'funcionamientolinea'

urlpatterns = [
    # Dashboard principal
    path('', views.funcionamiento_linea_home, name='home'),
    
    # Reportes por Causas (220KV, 110KV, 33KV, Subestaciones)
    path('causas/', views.interrupciones_por_causas, name='causas'),
    
    # Reportes Mensuales y Acumulados
    path('mensual/', views.interrupciones_mensuales, name='mensual'),
    path('acumulado/', views.interrupciones_acumuladas, name='acumulado'),
    
    # Reporte Diario
    path('diario/', views.interrupciones_diarias, name='diario'),
    
    # Listado de Averías (con filtros avanzados)
    path('listado-averias/', views.listado_averias, name='listado_averias'),
    
    # Información del Funcionamiento de Línea
    path('informacion/', views.informacion_funcionamiento, name='informacion'),
    
    # Reportes por Unidades / Municipios
    path('por-municipio/', views.interrupciones_por_municipio, name='por_municipio'),
    
    # Reportes por Circuitos
    path('por-circuito/', views.interrupciones_por_circuito, name='por_circuito'),
    
    # Entrada de Datos (CRUD) - Requiere autorización
    path('entrada-datos/', views.entrada_datos, name='entrada_datos'),
    path('arreglar-datos/', views.arreglar_datos, name='arreglar_datos'),
    path('arreglar-datos/update/', views.arreglar_datos_update, name='arreglar_datos_update'),
    
    # Vista HO Transmisión
    path('ho-transmision/', views.ho_transmision, name='ho_transmision'),
]