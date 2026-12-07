import json
import logging
from datetime import datetime
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse

from apps.legacy.db_connections import execute_query
from apps.core.sql_utils import ejecutar_sp_seguro

logger = logging.getLogger(__name__)

# =============================================================================
# CONSTANTES Y HELPERS
# =============================================================================

MESES = [
    {'num': 1, 'nombre': 'Enero'}, {'num': 2, 'nombre': 'Febrero'},
    {'num': 3, 'nombre': 'Marzo'}, {'num': 4, 'nombre': 'Abril'},
    {'num': 5, 'nombre': 'Mayo'}, {'num': 6, 'nombre': 'Junio'},
    {'num': 7, 'nombre': 'Julio'}, {'num': 8, 'nombre': 'Agosto'},
    {'num': 9, 'nombre': 'Septiembre'}, {'num': 10, 'nombre': 'Octubre'},
    {'num': 11, 'nombre': 'Noviembre'}, {'num': 12, 'nombre': 'Diciembre'}
]

def get_filtros_tiempo(request):
    """Obtiene mes y año de los GET params."""
    now = datetime.now()
    mes = request.GET.get('mes', now.month)
    ano = request.GET.get('ano', now.year)
    return str(mes), str(ano)

def get_contexto_base(request, title):
    """Helper que inyecta meses, años y título."""
    mes, ano = get_filtros_tiempo(request)
    return {
        'title': title,
        'mes': mes,
        'ano': ano,
        'meses': MESES,
        'anos': [int(ano) - 1, int(ano), int(ano) + 1],
    }

# =============================================================================
# VISTAS PRINCIPALES DEL MÓDULO TIU
# =============================================================================

@login_required
def causas_unidades(request):
    """
    Migrado de: TiuCausasUnidades.asp
    Lógica: Solo muestra datos si Unidad y Mes son distintos de '0'.
    """
    ctx = get_contexto_base(request, 'TIU Causas Mensuales por Unidades')
    # Default '0' según ASP
    unidad = request.GET.get('unidad', '0') 
    mes = request.GET.get('mes', '0')
    
    ctx['unidad'] = unidad
    ctx['mostrar_datos'] = False

    # Solo ejecutamos SPs si se han seleccionado valores válidos (distintos de 0)
    if unidad != '0' and mes != '0':
        ctx['mostrar_datos'] = True
        u, m = unidad, mes
        
        ctx['data_total'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuCausaTotal', [u, m])
        ctx['data_110'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuCausa110', [u, m])
        ctx['data_33'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuCausa33', [u, m])
        ctx['data_13'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuCausaPrim', [u, m])
        ctx['data_sub'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuCausaSub', [u, m])
    
    # Dropdown de Unidades (siempre se carga)
    ctx['unidades'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_GetEstObes')
    
    return render(request, 'tiu/causas_unidades.html', ctx)

@login_required
def causas_provincial(request):
    ctx = get_contexto_base(request, 'TIU por Causas (Provincial)')
    m = ctx['mes']
    ctx['data_total'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuProvCausaTotal', [m])
    ctx['data_110'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuProvCausa110', [m])
    ctx['data_33'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuProvCausa33', [m])
    ctx['data_13'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuProvCausaPrim', [m])
    ctx['data_sub'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuProvCausaSub', [m])
    return render(request, 'tiu/causas_provincial.html', ctx)

@login_required
def circuitos(request):
    """
    Migrado de: TiuCircuitos.asp
    SPs: Webcmg_TiuCto_33_Mayores, Webcmg_TiuCto_Prim_Mayores
    """
    ctx = get_contexto_base(request, 'TIU por Circuitos')
    m = ctx['mes']
    
    # Usamos los SPs específicos del ASP
    ctx['data_33'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuCto_33_Mayores', [m])
    ctx['data_13'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuCto_Prim_Mayores', [m])
    
    return render(request, 'tiu/circuitos.html', ctx)

@login_required
def comparativo(request):
    ctx = get_contexto_base(request, 'TIU Comparativo Año Anterior')
    ctx['data'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuComparativo', [ctx['mes']])
    return render(request, 'tiu/comparativo.html', ctx)

@login_required
def diario(request):
    ctx = get_contexto_base(request, 'TIU Diario por Unidades')
    unidad = request.GET.get('unidad', '0') # Default '0' en ASP
    u, m = unidad, ctx['mes']
    
    ctx['unidad'] = unidad
    ctx['data_110'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuDiario110', [u, m])
    ctx['data_33'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuDiario33', [u, m])
    ctx['data_13'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuDiarioPrim', [u, m])
    ctx['data_sub'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuDiarioSub', [u, m])
    
    ctx['unidad_nombre'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_GetTiu_Obe', [u])
    return render(request, 'tiu/diario.html', ctx)

@login_required
def interrupciones(request):
    ctx = get_contexto_base(request, 'TIU de Interrupciones Mensual')
    ctx['data_tabla'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuInterrupciones', [ctx['mes']])
    return render(request, 'tiu/interrupciones.html', ctx)

@login_required
def listado(request):
    ctx = get_contexto_base(request, 'Listado General TIU')
    ctx['filtros'] = {
        'unidad': request.GET.get('unidad', '%'),
        'fecha1': request.GET.get('fecha1', ''),
        'fecha2': request.GET.get('fecha2', ''),
        'voltaje': request.GET.get('voltaje', '%'),
        'inst': request.GET.get('inst', '%'),
        'desc': request.GET.get('desc', '%'),
        'causa': request.GET.get('causa', '%'),
        'subcausa': request.GET.get('subcausa', '%'),
        'sub': request.GET.get('sub', '0'), 
    }
    f = ctx['filtros']
    
    ctx['unidades'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_GetEstObes')
    ctx['instalaciones'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_GetTiu_Inst')
    ctx['desconectivos'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_GetTiu_Desc')
    ctx['causas'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_GetFunLinea_Causas', ['1'])
    ctx['subcausas'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_GetListado_SubCausas')
    
    params_listado = [
        f['unidad'], f['fecha1'], f['fecha2'], f['voltaje'], 
        f['inst'], f['desc'], f['causa'], f['subcausa'], f['sub']
    ]
    ctx['data'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuListado', params_listado)
    
    return render(request, 'tiu/listado.html', ctx)

@login_required
def listado_sw(request):
    # Reutilizamos la lógica de listado
    return listado(request)

@login_required
def mantenimiento(request):
    ctx = get_contexto_base(request, 'TIU de Mantenimiento Mensual')
    ctx['data_tabla'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuMtto', [ctx['mes']])
    return render(request, 'tiu/mantenimiento.html', ctx)

@login_required
def mayores(request):
    ctx = get_contexto_base(request, 'Listado Mayores TIU')
    ctx['filtros'] = {
        'unidad': request.GET.get('unidad', '%'),
        'causa': request.GET.get('causa', '%'),
        'subcausa': request.GET.get('subcausa', '%'),
    }
    f = ctx['filtros']
    
    ctx['unidades'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_GetEstObes')
    ctx['causas'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_GetFunLinea_Causas', ['1'])
    # CORRECCIÓN: Usar el nombre correcto del SP (Plural)
    ctx['subcausas'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_GetListado_SubCausas')
    
    ctx['data'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuListadoMayores', [
        f['unidad'], ctx['mes'], f['causa'], f['subcausa']
    ])
    
    return render(request, 'tiu/mayores.html', ctx)

@login_required
def plan(request):
    ctx = get_contexto_base(request, 'Plan y Real de TIU Mensual')
    ctx['data_plan'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuPlan', [ctx['mes']])
    ctx['data_graf'] = ctx['data_plan']
    return render(request, 'tiu/plan.html', ctx)

@login_required
def subsistema(request):
    ctx = get_contexto_base(request, 'TIU Acumulado por SubSistemas')
    m = ctx['mes']
    ctx['data_prov'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuSubSistemasTotal', [m])
    ctx['data_mun'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuSubSistemas', [m])
    return render(request, 'tiu/subsistema.html', ctx)

@login_required
def distribucion(request):
    ctx = get_contexto_base(request, 'Desglose del TIU de Distribución')
    ctx['data'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuDistribucion', [ctx['mes']])
    return render(request, 'tiu/distribucion.html', ctx)

@login_required
def diario_listado(request):
    """
    Migrado de: TiuDiarioListado.asp
    SP: Webcmg_TiuDiarioListado
    Parámetros (4): Unidad, Mes, Dia, Voltaje
    """
    ctx = get_contexto_base(request, 'Listado de TIU Diario')
    
    # Recuperar parámetros con valores por defecto '0' según lógica ASP
    unidad = request.GET.get('unidad', '0')
    mes = request.GET.get('mes', '0')
    dia = request.GET.get('dia', '0')
    voltaje = request.GET.get('voltaje', '0')
    
    # --- CORRECCIÓN CRÍTICA ---
    # Sobrescribimos los valores del contexto base con los de la request 
    # para que el formulario muestre '0' en lugar de la fecha actual si no se ha seleccionado nada.
    ctx['unidad'] = unidad
    ctx['mes'] = mes
    ctx['dia'] = dia
    ctx['voltaje'] = voltaje
    # -------------------------

    params = [unidad, mes, dia, voltaje]
    ctx['data'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuDiarioListado', params)
    
    # Obtener nombre de la unidad
    # Nota: Si unidad es '0', es posible que el SP traiga una lista vacía o la provincia.
    ctx['unidad_nombre'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_GetTiu_Obe', [unidad])
    
    return render(request, 'tiu/diario_listado.html', ctx)

@login_required
def combustibles(request):
    ctx = get_contexto_base(request, 'Afectaciones Combustibles')
    
    obe = request.GET.get('obe', '%')
    fecha1 = request.GET.get('fecha1', '')
    fecha2 = request.GET.get('fecha2', '')
    cto = request.GET.get('cto', '%')
    
    params = [obe, fecha1, fecha2, cto]
    
    ctx['data_resumen'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuAfeCombResumen', params)
    ctx['data_detalle'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuAfectacionesCombustible', params)
    
    ctx['unidades'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_GetEstObes')
    # El dropdown de circuitos usa el mismo SP de resumen
    ctx['circuitos'] = ctx['data_resumen']
    
    return render(request, 'tiu/combustibles.html', ctx)

@login_required
def api_detalle_lista(request):
    try:
        id_registro = request.GET.get('id', '')
        data = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuListado', ['%', '', '', '%', '%', '%', '%', '%', '0'])
        return JsonResponse({'success': True, 'data': data})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)

@login_required
def api_detalle_secciones(request):
    try:
        b1 = request.GET.get('B1', '')
        l1 = request.GET.get('L1', '')
        m1 = request.GET.get('M1', '')
        b2 = request.GET.get('B2', '')
        l2 = request.GET.get('L2', '')
        m2 = request.GET.get('M2', '')
        data = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuDiarioListado', [b1, l1, m1, b2, l2, m2])
        return JsonResponse({'success': True, 'data': data})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)