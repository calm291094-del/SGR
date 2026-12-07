from django.urls import path
from . import views

app_name = 'tiu'

urlpatterns = [
    path('causas-unidades/', views.causas_unidades, name='causas_unidades'),
    path('causas-provincial/', views.causas_provincial, name='causas_provincial'),
    path('circuitos/', views.circuitos, name='circuitos'),
    path('comparativo/', views.comparativo, name='comparativo'),
    path('diario/', views.diario, name='diario'),
    path('interrupciones/', views.interrupciones, name='interrupciones'),
    path('listado/', views.listado, name='listado'),
    path('listado-sw/', views.listado_sw, name='listado_sw'),
    path('mantenimiento/', views.mantenimiento, name='mantenimiento'),
    path('mayores/', views.mayores, name='mayores'),
    path('plan/', views.plan, name='plan'),
    path('subsistema/', views.subsistema, name='subsistema'),
    path('combustibles/', views.combustibles, name='combustibles'),
    path('distribucion/', views.distribucion, name='distribucion'),
    path('diario_listado/', views.diario_listado, name='diario_listado'),

    # APIs corregidas
    path('api/detalle-lista/', views.api_detalle_lista, name='api_detalle_lista'),
    path('api/detalle-secciones/', views.api_detalle_secciones, name='api_detalle_secciones'),
]