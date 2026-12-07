# apps/demanda/views.py
import logging
from datetime import datetime

from django.shortcuts import render
from django.contrib.auth.decorators import login_required

from apps.legacy.db_connections import execute_query

logger = logging.getLogger(__name__)

# =============================================================================
# HELPERS
# =============================================================================

def ejecutar_sp_seguro(db_alias, query, params=None):
    """Ejecuta query/SP. Devuelve [] si falla (compatibilidad)."""
    try:
        return execute_query(db_alias, query, params) or []
    except Exception as e:
        logger.error(f"Error ejecutando query: {e}")
        return []

def _ejecutar_sp_con_error(db_alias, query, params=None):
    """
    Igual que ejecutar_sp_seguro pero DEVUELVE (data, error_msg).
    Permite distinguir timeout de '0 filas reales'.
    """
    try:
        data = execute_query(db_alias, query, params) or []
        return data, None
    except Exception as e:
        err_str = str(e)
        if 'HYT00' in err_str or 'timeout' in err_str.lower():
            logger.error(
                f"TIMEOUT del SP (>{90}s): {query[:80]}... "
                f"Considerar optimizar el SP o subir LEGACY_QUERY_TIMEOUT."
            )
            return [], 'El servidor tardó más de 90 s respondiendo. Intente de nuevo.'
        logger.error(f"Error de BD: {e}")
        return [], f'Error de BD: {str(e)[:200]}'
    

def get_fecha_formato_yyyymmdd(fecha_str):
    """ISO (YYYY-MM-DD) → YYYY.MM.DD (formato SPs legacy)."""
    if not fecha_str:
        return datetime.now().strftime('%Y.%m.%d')
    if '-' in fecha_str:
        try:
            dt_obj = datetime.strptime(fecha_str, '%Y-%m-%d')
            return dt_obj.strftime('%Y.%m.%d')
        except ValueError:
            pass
    return fecha_str


def _fecha_a_iso(fecha_yyyymmdd):
    """YYYY.MM.DD → YYYY-MM-DD (para `<input type='date'>`)."""
    try:
        return datetime.strptime(fecha_yyyymmdd, '%Y.%m.%d').strftime('%Y-%m-%d')
    except (ValueError, TypeError):
        return datetime.now().strftime('%Y-%m-%d')


def _normalizar_clave(k):
    """'P-304' → 'p304', 'PROVINCIA' → 'provincia'."""
    return (
        str(k).lower()
        .replace('-', '')
        .replace('_', '')
        .replace(' ', '')
        .replace('.', '')
    )



def normalizar_claves_dict(data_list):
    if not data_list:
        return []
    return [
        {_normalizar_clave(k): v for k, v in row.items()}
        for row in data_list
    ]


# =============================================================================
# VISTAS
# =============================================================================

@login_required
def demanda_real(request):
    """Demanda Real Provincial (SP: webHO_RealDemanda)."""
    fecha_get = request.GET.get('Fecha1')
    fecha_fmt = get_fecha_formato_yyyymmdd(fecha_get)

    # ⚠️ FIX: distinguir timeout de 0-filas
    data_raw, error = _ejecutar_sp_con_error(
        'websigere',
        "EXEC dbo.webHO_RealDemanda ?",
        [fecha_fmt],
    )
    data = normalizar_claves_dict(data_raw)

    if error:
        logger.error(f"Demanda Real: {error} (fecha={fecha_fmt})")
    elif data:
        logger.info(
            f"Demanda Real: {len(data)} filas, "
            f"claves={list(data[0].keys())}"
        )
    else:
        logger.warning(
            f"Demanda Real: SP OK pero 0 filas para {fecha_fmt} "
            f"(¿fecha sin registros?)"
        )

    ctx = {
        'title': 'Demanda Real',
        'fecha': fecha_fmt,                          # para mostrar/consultar
        'fecha_iso': _fecha_a_iso(fecha_fmt),        # ⚠️ FIX: para <input type=date>
        'data': data,
        'total_registros': len(data),
        'error': error,                              # None si OK
        'columns': [
            'hora', 'hg13', 'hg33', 'mayabe', 'guirabo', 'hg220',
            'canela', 'caridad', 'nipe', 'nicaro', 'moa',
            'p304', 'psa', 'fe101', 'provincia',
        ],
    }
    return render(request, 'demanda/demanda_real.html', ctx)


@login_required
def demanda_pronos(request):
    """Pronóstico de Demanda (SP: webHO_PronosticoDemanda)."""
    fecha_get = request.GET.get('Fecha1')
    fecha_fmt = get_fecha_formato_yyyymmdd(fecha_get)

    data_raw, error = _ejecutar_sp_con_error(
        'websigere',
        "EXEC dbo.webHO_PronosticoDemanda ?",
        [fecha_fmt],
    )
    data = normalizar_claves_dict(data_raw)

    ctx = {
        'title': 'Pronóstico de Demanda',
        'fecha': fecha_fmt,
        'fecha_iso': _fecha_a_iso(fecha_fmt),
        'data': data,
        'total_registros': len(data),
        'error': error,
        'columns': [
            'hora', 'hg13', 'hg33', 'mayabe', 'guirabo', 'hg220',
            'canela', 'caridad', 'nipe', 'nicaro', 'moa',
            'p304', 'psa', 'fe101', 'provincia',
        ],
    }
    return render(request, 'demanda/demanda_pronos.html', ctx)


@login_required
def demanda_horaria(request):
    """Demanda Horaria (SP: webHO_DemandaHoraria)."""
    fecha_get = request.GET.get('Fecha1')
    fecha_fmt = get_fecha_formato_yyyymmdd(fecha_get)

    punto = request.GET.get('PuntoMedicion', '')
    variable = request.GET.get('Variable', '')

    # ── Combos: probar varias BD/nombres, con fallback hardcodeado ──
    puntos = []
    for db, q in [
        ("websigere", "SELECT DISTINCT nombre AS PuntoMedicion FROM dbo.ML_PuntosMediciones"),
        ("sigere",    "SELECT DISTINCT nombre AS PuntoMedicion FROM dbo.ML_PuntosMediciones"),
        ("websigere", "SELECT DISTINCT nombre AS PuntoMedicion FROM dbo.PuntosMediciones"),
        ("sigere",    "SELECT DISTINCT nombre AS PuntoMedicion FROM dbo.PuntosMediciones"),
    ]:
        puntos = ejecutar_sp_seguro(db, q)
        if puntos:
            logger.info(f"PuntosMedicion desde {db}: {len(puntos)}")
            break
    if not puntos:
        logger.warning("Tabla PuntosMedicion no existe — usando fallback")
        puntos = [
            {'PuntoMedicion': 'TOTAL_PROVINCIA'},
            {'PuntoMedicion': 'HOLGUIN'},
            {'PuntoMedicion': 'HG220'},
        ]

    variables = []
    for db, q in [
        ("websigere", "SELECT DISTINCT nombre AS Variable FROM dbo.ML_Mediciones"),
        ("sigere",    "SELECT DISTINCT nombre AS Variable FROM dbo.ML_Mediciones"),
    ]:
        variables = ejecutar_sp_seguro(db, q)
        if variables:
            logger.info(f"Variables desde {db}: {len(variables)}")
            break
    if not variables:
        logger.warning("Tabla Variables no existe — usando fallback")
        variables = [
            {'Variable': 'MW'},
            {'Variable': 'MVAR'},
            {'Variable': 'FP'},
        ]

    if not punto and puntos:
        punto = puntos[0]['PuntoMedicion']
    if not variable and variables:
        variable = variables[0]['Variable']

    data_raw, error = _ejecutar_sp_con_error(
        'websigere',
        "EXEC dbo.webHO_DemandaHoraria ?, ?, ?",
        [fecha_fmt, punto, variable],
    )
    data = normalizar_claves_dict(data_raw)

    ctx = {
        'title': 'Demanda Horaria',
        'fecha': fecha_fmt,
        'fecha_iso': _fecha_a_iso(fecha_fmt),
        'puntos': puntos,
        'variables': variables,
        'punto_sel': punto,
        'variable_sel': variable,
        'data': data,
        'total_registros': len(data),
        'error': error,
        'horas': range(1, 25),
    }
    return render(request, 'demanda/demanda_horaria.html', ctx)


@login_required
def demanda_municipios(request):
    """Demanda Real por Municipios (SP: webHO_RealDemandaxMcpios)."""
    f1_get = request.GET.get('Fecha1')
    f2_get = request.GET.get('Fecha2')

    f1_fmt = get_fecha_formato_yyyymmdd(f1_get)
    f2_fmt = get_fecha_formato_yyyymmdd(f2_get)

    data_raw, error = _ejecutar_sp_con_error(
        'websigere',
        "EXEC dbo.webHO_RealDemandaxMcpios ?, ?",
        [f1_fmt, f2_fmt],
    )
    data = normalizar_claves_dict(data_raw)

    ctx = {
        'title': 'Demanda Real por Municipios',
        'fecha1': f1_fmt,
        'fecha2': f2_fmt,
        'fecha1_iso': _fecha_a_iso(f1_fmt),
        'fecha2_iso': _fecha_a_iso(f2_fmt),
        'data': data,
        'total_registros': len(data),
        'error': error,
        'columns': [
            'hora', 'holguin', 'cacocum', 'calixto', 'unoris', 'mayari',
            'cueto', 'banes', 'antilla', 'baguano', 'moa', 'sagua',
            'fpais', 'gibara', 'freyre',
        ],
    }
    return render(request, 'demanda/demanda_municipios.html', ctx)