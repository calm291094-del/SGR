"""
Configuración de URLs para la aplicación Dashboard.
Define todas las rutas relacionadas con:
- Página principal después del login (/)
- Estadísticas del sistema
- Panel de control
Este archivo es OBLIGATORIO para que Django pueda enrutar las peticiones
al dashboard correctamente.
"""

from django.urls import path
from . import views
from . import views_detalle

# Nombre de la aplicación (para usar en templates: {% url 'dashboard:home' %})
app_name = 'dashboard'

urlpatterns = [
    # =========================================================================
    # URL PRINCIPAL: Página de inicio (Dashboard)
    # =========================================================================   
    path('', views.home, name='home'),

    # =========================================================================
    # API REFRESH: Auto-actualización AJAX (cada 120 segundos)
    # =========================================================================
    path('api/refresh/', views.api_refresh, name='api-refresh'),

    # =========================================================================
    # DETALLES CON HIPERVÍNCULOS - Tablas completas con datos reales
    # =========================================================================
    path('detalle/quejas/', views_detalle.detalle_quejas, name='detalle-quejas'),
    path('detalle/interrupciones/', views_detalle.detalle_interrupciones, name='detalle-interrupciones'),
    path('detalle/vias-libres/', views_detalle.detalle_vias_libres, name='detalle-vias-libres'),
    path('detalle/permisos/', views_detalle.detalle_permisos, name='detalle-permisos'),
    path('detalle/circuitos-fallados/', views_detalle.detalle_circuitos_fallados, name='detalle-circuitos-fallados'),
    path('detalle/desconectivos-problemas/', views_detalle.detalle_desconectivos_problemas, name='detalle-desconectivos'),
    path('detalle/defectos-nt/', views_detalle.detalle_defectos_nt, name='detalle-defectos-nt'),
    path('detalle/equipos-fs/', views_detalle.detalle_equipos_fs, name='detalle-equipos-fs'),
    path('detalle/perdidas/', views_detalle.detalle_balance_perdidas, name='detalle-perdidas'),

    # =========================================================================
    # N.T. DEFECTOS (IGUAL QUE ASP NTlistado.asp / NTResumenPendientes.asp)
    # =========================================================================
    path('detalle/defectos-nt/emitidos/', views_detalle.detalle_nt_emitidos, name='detalle-defectos-nt-emitidos'),
    path('defectos-nt/pendientes/', views_detalle.detalle_nt_pendientes, name='detalle-defectos-nt-pendientes'),
    path('detalle/defectos-nt/resueltos/', views_detalle.detalle_nt_resueltos, name='detalle-defectos-nt-resueltos'),

    # =========================================================================
    # URLs para TIU
    # =========================================================================
    path('tiu/mensual/', views_detalle.detalle_tiu_mensual, name='detalle-tiu-mensual'),
    path('tiu/unidades/', views_detalle.detalle_tiu_unidades, name='detalle-tiu-unidades'),

    # ═══════════════════════════════════════════════════════
    # BALANCE DE PÉRDIDAS (IGUAL QUE ASP BalancePlan.asp)
    # ═══════════════════════════════════════════════════════
    path('detalle/balance-plan/', views_detalle.detalle_balance_perdidas_plan, name='detalle-balance-plan'),

    # ═══════════════════════════════════════════════════════════════════
    # SUBESTACIONES (IGUAL QUE SubestacionesResumen.ASP) 
    # ═══════════════════════════════════════════════════════════════════
    path('detalle/subestaciones/', views_detalle.detalle_subestaciones, name='detalle-subestaciones'),

    # ═══════════════════════════════════════════════════════════════════
    # BANCOS DE TRANSFORMADORES (IGUAL QUE BcoInstaladosResumen.ASP)
    # ═══════════════════════════════════════════════════════════════════
    path('detalle/bancos-transformadores/', views_detalle.detalle_bancos_transformadores, name='detalle-bancos-transformadores'),

    # ══════════════════════════════════════════════════════════════
    # TRANSFORMADORES DAÑADOS (IGUAL QUE ASP)
    # ════════════════════════════════════════════════════════════
    path('detalle/transf-danados/', views_detalle.detalle_transf_danados_anuales, name='detalle-transf-danados'),
    path('detalle/transf-probables/', views_detalle.detalle_transf_probables, name='detalle-transf-probables'),

    # =========================================================================
    # CIRCUITOS (IGUAL QUE CircuitosResumen.ASP)
    # =========================================================================
    path('detalle/circuitos/', views_detalle.detalle_circuitos, name='detalle-circuitos'),
    path('detalle/circuitos/110kv/', views_detalle.detalle_circuitos_110kv, name='detalle-circuitos-110kv'),
    path('detalle/circuitos/33kv/', views_detalle.detalle_circuitos_33kv, name='detalle-circuitos-33kv'),
    path('detalle/circuitos/primarios/', views_detalle.detalle_circuitos_primarios, name='detalle-circuitos-primarios'),
    path('detalle/circuitos/secundarios/', views_detalle.detalle_circuitos_secundarios, name='detalle-circuitos-secundarios'),

    # =========================================================================
    # CIRCUITOS PRIORIZADOS
    # =========================================================================
    path('detalle/circuitos/priorizados/', views_detalle.detalle_circuitos_priorizados, name='detalle-circuitos-priorizados'),
    path('detalle/circuitos/priorizados/clientes/', views_detalle.detalle_circuitos_priorizados_clientes, name='detalle-circuitos-priorizados-clientes'),
    path('detalle/circuitos/priorizados/afectaciones/', views_detalle.detalle_circuitos_priorizados_afectaciones, name='detalle-circuitos-priorizados-afectaciones'),

    # =========================================================================
    # PÉRDIDAS POR CIRCUITOS
    # =========================================================================
    path('detalle/circuitos/perdidas/', views_detalle.detalle_circuitos_perdidas, name='detalle-circuitos-perdidas'),
    path('detalle/circuitos/perdidas/detalle/', views_detalle.detalle_circuitos_perdidas_detalle, name='detalle-circuitos-perdidas-detalle'),

    # =========================================================================
    # BALANCES (NUEVAS IMPLEMENTACIONES)
    # =========================================================================
    path('detalle/balances/acumulado/', views_detalle.detalle_balance_acumulado, name='detalle-balances-acumulado'),
    path('detalle/balances/barra/', views_detalle.detalle_balances_barra, name='detalle-balances-barra'),
    path('detalle/balances/energia/', views_detalle.detalle_balance_energia, name='detalle-balances-energia'),
    path('detalle/balances/energia_resumen/', views_detalle.detalle_balance_energia_resumen, name='detalle-balances-energia-resumen'),
    path('detalle/balances/fronteras/', views_detalle.detalle_balances_fronteras, name='detalle-balances-fronteras'),
    path('detalle/balances/mensual/', views_detalle.detalle_balances_mensual, name='detalle-balances-mensual'),
    path('detalle/balances/movil/', views_detalle.detalle_balance_movil, name='detalle-balances-movil'),
    path('detalle/balances/perdidas_dist/', views_detalle.detalle_balance_perdidas_dist, name='detalle-balances-perdidas-dist'),
    path('detalle/balances/ajustes/', views_detalle.detalle_balances_ajustes, name='detalle-balances-ajustes'),

    # =========================================================================
    # CAPACITORES (NUEVAS IMPLEMENTACIONES)
    # =========================================================================
    path('detalle/capacitores/buscar/', views_detalle.detalle_capacitores, name='detalle-capacitores-buscar'),
    path('detalle/capacitores/resumen/', views_detalle.detalle_capacitores_resumen, name='detalle-capacitores-resumen'),

    # =========================================================================
    # 🚀 AJAX LAZY LOADING
    # =========================================================================
    path('api/ajax/hero-stats/', views.ajax_hero_stats, name='ajax-hero-stats'),

    path('api/ajax/module-cards/',   views.ajax_module_cards,   name='ajax-module-cards'),
    path('api/ajax/demanda-card/',   views.ajax_demanda_card,   name='ajax-demanda-card'),
    path('api/ajax/col-left/',       views.ajax_col_left,       name='ajax-col-left'),
    path('api/ajax/col-center/',     views.ajax_col_center,     name='ajax-col-center'),
    path('api/ajax/col-right/',      views.ajax_col_right,      name='ajax-col-right'),
    path('api/ajax/top-circuitos/',  views.ajax_top_circuitos,  name='ajax-top-circuitos'),

]