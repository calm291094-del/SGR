from django.urls import path
from . import views

app_name = 'mapa'

urlpatterns = [
    path('', views.mapa_view, name='home'),
    path('api/gis-data/', views.gis_api_view, name='api_data'),
    path('api/actualizar-coordenadas/', views.actualizar_coordenadas, name='actualizar_coordenadas'),
]