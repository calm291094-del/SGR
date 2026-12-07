import logging
from datetime import datetime
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from apps.legacy.db_connections import execute_query

logger = logging.getLogger(__name__)


# =============================================================================
# CONSTANTES Y HELPERS (Reutilizadas de tiu)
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


def ejecutar_sp_seguro(db_alias, sp_name, params=None):
    """Ejecuta un SP de forma segura y maneja errores."""
    try:
        if params:
            placeholders = ', '.join(['?'] * len(params))
            query = f"EXEC {sp_name} {placeholders}"
        else:
            query = f"EXEC {sp_name}"
        return execute_query(db_alias, query, params) or []
    except Exception as e:
        logger.error(f"❌ Error ejecutando {sp_name}: {e}")
        return []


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
# VISTAS DEL MÓDULO ACCIONES SIGERE
# =============================================================================

@login_required
def acciones_mensuales(request):
    """
    Migrado de: AccioneSigereMensuales.asp
    Lógica: Muestra días trabajados y promedio de acciones por usuario.
    Filtros: Unidad (Ueb), Mes, Módulo (IdMod).
    SPs: Webcmg_GetObesAcciones, Webcmg_GetModulosAcciones, Webcmg_AccionesMensuales
    """
    ctx = get_contexto_base(request, 'Acciones Mensuales por Usuario')
    
    # Obtener filtros del GET (valores por defecto según ASP)
    mes = request.GET.get('Mes', ctx['mes'])
    ueb = request.GET.get('Ueb', '%')
    id_mod = request.GET.get('IdMod', '%')
    
    # Pasar filtros al contexto para que el formulario los mantenga seleccionados
    ctx['filtros'] = {'Mes': mes, 'Ueb': ueb, 'IdMod': id_mod}

    # Cargar Dropdowns
    ctx['unidades'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_GetObesAcciones')
    ctx['modulos'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_GetModulosAcciones')

    # Ejecutar SP principal (Webcmg_AccionesMensuales)
    # Parámetros: Mes, Ueb, Modulo
    params = [mes, ueb, id_mod]
    ctx['data'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_AccionesMensuales', params)
    
    return render(request, 'accionesigere/mensuales.html', ctx)


@login_required
def acciones_diarias(request):
    """
    Migrado de: AccioneSigereDiarias.asp
    Lógica: Detalle diario de acciones realizadas.
    Filtros: Usuario, Día, Mes, Módulo.
    SPs: Webcmg_GetUsuariosAcciones, Webcmg_GetModulosAcciones, Webcmg_AccionesDiarias
    """
    ctx = get_contexto_base(request, 'Acciones Diarias Detalladas')
    
    # Obtener filtros
    mes = request.GET.get('Mes', ctx['mes'])
    dia = request.GET.get('Dia', '%')
    usuario = request.GET.get('Usuario', '%')
    id_mod = request.GET.get('IdMod', '%')
    
    ctx['filtros'] = {'Mes': mes, 'Dia': dia, 'Usuario': usuario, 'IdMod': id_mod}

    # Cargar Dropdowns
    ctx['usuarios'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_GetUsuariosAcciones')
    ctx['modulos'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_GetModulosAcciones')

    # Ejecutar SP principal (Webcmg_AccionesDiarias)
    # Parámetros: Dia, Mes, Usuario, Modulo
    params = [dia, mes, usuario, id_mod]
    ctx['data'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_AccionesDiarias', params)
    
    return render(request, 'accionesigere/diarias.html', ctx)


@login_required
def acciones_anuales(request):
    """
    Migrado de: AccioneSigereAnuales.asp
    Lógica: Matriz anual de actualizaciones realizadas por Unidades.
    Muestra una tabla con columnas Ene-Dic y filas por Unidad.
    Filtros: Módulo (IdMod).
    SPs: Webcmg_GetModulosAcciones, Webcmg_AccionesAnuales
    """
    ctx = get_contexto_base(request, 'Acciones Anuales por Unidades')
    
    # Obtener filtros
    id_mod = request.GET.get('IdMod', '%')
    ctx['filtros'] = {'IdMod': id_mod}

    # Cargar Dropdowns
    ctx['modulos'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_GetModulosAcciones')

    # Ejecutar SP principal (Webcmg_AccionesAnuales)
    # Parámetros: Modulo
    params = [id_mod]
    ctx['data'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_AccionesAnuales', params)
    
    return render(request, 'accionesigere/anuales.html', ctx)


@login_required
def acciones_anuales_modulo(request):
    """
    Migrado de: AccioneSigereAnualesxMod.asp
    Lógica: Matriz anual de actualizaciones realizadas por Módulos.
    Muestra una tabla con columnas Ene-Dic y filas por Módulo.
    Filtros: Unidad (IdEA).
    SPs: Webcmg_GetObesAcciones, Webcmg_AccionesAnualesxModulo
    """
    ctx = get_contexto_base(request, 'Acciones Anuales por Módulos')
    
    # Obtener filtros (En ASP se llama IdEA, aquí usamos unidad para consistencia interna)
    # Nota: El ASP usa request("IdEA") para filtrar por Unidad.
    id_ea = request.GET.get('IdEA', '%')
    ctx['filtros'] = {'IdEA': id_ea}

    # Cargar Dropdowns
    ctx['unidades'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_GetObesAcciones')

    # Ejecutar SP principal (Webcmg_AccionesAnualesxModulo)
    # Parámetros: Unidad (OBE)
    params = [id_ea]
    ctx['data'] = ejecutar_sp_seguro('websigere', 'dbo.Webcmg_AccionesAnualesxModulo', params)
    
    return render(request, 'accionesigere/anuales_modulo.html', ctx)