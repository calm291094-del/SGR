from django.urls import path, include
from . import views
import re

app_name = 'informes'

urlpatterns = [

    # =========================================================================
    # Circuitos 13
    # =========================================================================
    path('circuitos-13/', views.circuitos13, name='circuitos13'),
    path('circuitos13/exportar-excel/', views.exportar_circuitos13_excel, name='exportar_circuitos13_excel'),
    path('circuitos13/enviar-email/', views.enviar_circuitos13_email, name='enviar_circuitos13_email'),

    # =========================================================================
    # Cuadro Mando
    # =========================================================================
    path('cuadro-mando/', views.cuadro_mando, name='cuadro_mando'),

    # =========================================================================
    # RUTA PARA DESCARGA EL INFORME DE CUADRO DE MANDO
    # =========================================================================
    path('cuadro-mando/descargar/', views.descargar_cuadro_mando, name='descargar_cuadro_mando'),
    path('cuadro-mando/exportar-excel/', views.exportar_cuadro_mando_excel, name='exportar_cuadro_mando_excel'),

    # =========================================================================
    # RUTAS: TIEMPO CONTINUA CTOS 13
    # =========================================================================
    path('tiempo-continua-13/', views.tiempo_continua_13, name='tiempo_continua_13'),
    path('tiempo-continua-13/descargar/', views.descargar_tiempo_continua, name='descargar_tiempo_continua'),
    path('parte_cd/', views.parte_cd, name='parte_cd'),
    
    # =========================================================================
    # NUEVAS RUTAS PARA EL RESUMEN APAGÓN
    # =========================================================================
    path('resumen-apagon/', views.resumen_apagon, name='resumen_apagon'),
    path('resumen-apagon/exportar-excel/', views.exportar_resumen_apagon_excel, name='exportar_resumen_apagon_excel'),
    path('resumen-apagon/enviar-email/', views.enviar_resumen_apagon_email, name='enviar_resumen_apagon_email'),

    # =========================================================================
    # RUTAS: TIEMPO AFECTACIÓN Y SERVICIO
    # =========================================================================
    path('tiempo-afectacion-servicio/', views.tiempo_afectacion_servicio, name='tiempo_afectacion_servicio'),
    path('tiempo-afectacion-servicio/exportar-word/', views.exportar_tiempo_afectacion_word, name='exportar_tiempo_afectacion_word'),
    path('tiempo-afectacion-servicio/enviar-correo/', views.enviar_tiempo_afectacion_email, name='enviar_tiempo_afectacion_email'),

    # NUEVAS RUTAS: PARTE DIARIO
    path('parte-diario/', views.parte_diario, name='parte_diario'),
    path('parte-diario/exportar-word/', views.exportar_parte_diario_word, name='exportar_parte_diario_word'),
    path('exportar-parte-diario-excel/', views.exportar_parte_diario_excel, name='exportar_parte_diario_excel'),
    path('parte-diario/enviar-correo/', views.enviar_parte_diario_email, name='enviar_parte_diario_email'),

    path('exportar_parte_cd_excel/', views.exportar_parte_cd_excel, name='exportar_parte_cd_excel'),
    path('enviar-parte-cd-modal/', views.enviar_parte_cd_modal, name='enviar_parte_cd_modal'),
    path('cuadro-mando/enviar-correo/', views.enviar_cuadro_mando_email, name='enviar_cuadro_mando_email'),
    path('tiempo-continua-13/enviar-correo/', views.enviar_tiempo_continua_email, name='enviar_tiempo_continua_email'),

    # =========================================================================
    # NOTA RESUMEN AFECTACIÓN DÉFICIT
    # =========================================================================
    path('nota-deficit/', views.nota_resumen_deficit, name='nota_resumen_deficit'),
    path('nota-deficit/exportar-word/', views.exportar_nota_resumen_deficit_word, name='exportar_nota_resumen_deficit_word'),
    path('nota-deficit/exportar-excel/', views.exportar_nota_resumen_deficit_excel, name='exportar_nota_resumen_deficit_excel'),
    path('nota-deficit/enviar-correo/', views.enviar_nota_resumen_deficit_email, name='enviar_nota_resumen_deficit_email'),

    # =========================================================================
    # NOTA RESUMEN AFECTACIÓN DÉFICIT (VARIANTE TIEMPO CONTINUO)
    # =========================================================================
    path('nota-deficit-tc/', views.nota_resumen_deficit_tc, name='nota_resumen_deficit_tc'),
    path('nota-deficit-tc/exportar-word/', views.exportar_nota_resumen_deficit_tc_word, name='exportar_nota_resumen_deficit_tc_word'),
    path('nota-deficit-tc/exportar-excel/', views.exportar_nota_resumen_deficit_tc_excel, name='exportar_nota_resumen_deficit_tc_excel'),
    path('nota-deficit-tc/enviar-correo/', views.enviar_nota_resumen_deficit_tc_email, name='enviar_nota_resumen_deficit_tc_email'),

]