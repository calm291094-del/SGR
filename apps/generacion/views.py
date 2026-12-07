# apps/generacion/views.py
import logging
import hashlib
from django.core.cache import cache
from collections import defaultdict
from datetime import datetime, timedelta

from django.shortcuts import render
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator

from apps.legacy.db_connections import execute_query

from apps.ctos_info import (
    get_circuitos_13,          get_circuitos_33,      get_mapa_nombres_13,       get_mapa_nombres_33,
    get_codigos_circuitos_13,  get_herencia_interna,  get_herencia_manual,       get_mapa_municipio,
    get_indices_busqueda,      get_orden_municipios,  execute_with_retry,        get_mapa_bloques,
    get_municipio_normalizado,
    _identificar_municipio,          _sumar_clientes_municipio,         _obtener_mapa_herencia_inversa,
    _buscar_en_herencia_inversa,     _obtener_y_procesar_vinculados,    _limpiar_codigo,
    _buscar_clientes_para_codigo,    _obtener_mapa_clientes,            _obtener_mapa_clientes_ap,
    _obtener_padre_13kv,             _obtener_clientes_subsistema_v2,   _aplicar_herencia_eventos,
    _buscar_nombres_circuitos,       _verificar_integridad_datos,       _get_info_circuito,
    _filtrar_cerrados_por_malla,     _filtrar_abiertos_por_malla,       _procesar_cerrados_base,
    _obtener_consumo_circuitos,
)

logger = logging.getLogger(__name__)


# =========================================================================
# HELPERS
# =========================================================================
# TTLs (segundos) — sobrescriben el TIMEOUT=86400 del settings por clave
TTL_CIRCUITOS        = 600      # 10 min — catálogos circuitos 13/33 kV
TTL_MUNICIPIOS       = 3600     # 1 h    — normalización + orden canónico
TTL_CLIENTES         = 1800     # 30 min — clientes por circuito
TTL_CONSUMO          = 1800     # 30 min — consumo mensual
TTL_RENOVABLE_EXISTS = 3600     # 1 h    — flag "Web_Gen_EstadoRn existe o no"
TTL_RENOVABLE_DATA   = 60       # 1 min  — datos frescos de la pestaña renovable


def _safe_cache_get(key):
    """Lee caché con manejo defensivo de FileBasedCache.

    `FileBasedCache` puede lanzar `pickle.UnpicklingError` si el archivo
    quedó a medias (ej: reinicio durante escritura, o dos procesos
    escribiendo a la vez sin lock). En ese caso:
      1. loguea un WARNING
      2. borra la clave corrupta
      3. devuelve None → el caller hará cache MISS y recalculará
    """
    try:
        return cache.get(key)
    except Exception as e:
        logger.warning("Cache read error en %r: %s", key, e)
        try:
            cache.delete(key)
        except Exception:
            pass
        return None


def _safe_cache_set(key, value, ttl):
    """Escribe en caché con manejo defensivo de FileBasedCache."""
    try:
        cache.set(key, value, ttl)
    except Exception as e:
        logger.warning("Cache write error en %r: %s", key, e)


def _safe_cache_delete(key):
    """Borra clave con manejo defensivo."""
    try:
        cache.delete(key)
    except Exception as e:
        logger.warning("Cache delete error en %r: %s", key, e)


def _hash_key(*parts):
    """Hash corto y estable para construir claves de caché."""
    raw = '|'.join(str(p) for p in parts)
    return hashlib.md5(raw.encode('utf-8')).hexdigest()[:12]


def _cached(key, ttl, fn, *args, **kwargs):
    """Cachea el resultado de `fn(*args, **kwargs)` bajo `key` por `ttl` seg."""
    val = _safe_cache_get(key)
    if val is not None:
        logger.debug("cache HIT: %s", key)
        return val
    logger.debug("cache MISS: %s", key)
    val = fn(*args, **kwargs)
    _safe_cache_set(key, val, ttl)
    return val


def _try_renovable_cached():
    """Devuelve dict {ok, datos, fecha} intentando `Web_Gen_EstadoRn`.

    * SP existe → ok=True, datos cacheados 60 s.
    * SP NO existe / falla → ok=False, flag cacheado 1 h para no martillar.
    """
    flag_key = 'gen:rn:exists'
    exists = _safe_cache_get(flag_key)

    if exists is False:
        return {'ok': False, 'datos': [], 'fecha': datetime.now()}

    data_key = 'gen:rn:data'
    cached = _safe_cache_get(data_key)
    if cached is not None:
        return cached

    try:
        datos = execute_query('websigere', "EXEC dbo.Web_Gen_EstadoRn")
        fecha = _parse_sp_datetime(_first(datos))
        for row in datos:
            _enriquecer_generadores(row)

        result = {'ok': True, 'datos': datos, 'fecha': fecha}
        _safe_cache_set(data_key, result, TTL_RENOVABLE_DATA)
        _safe_cache_set(flag_key, True, TTL_RENOVABLE_EXISTS)
        return result
    except Exception as e:
        # INFO, no ERROR: es normal que el SP no exista todavía
        logger.info("Web_Gen_EstadoRn no disponible (pestaña oculta): %s", e)
        _safe_cache_set(flag_key, False, TTL_RENOVABLE_EXISTS)
        return {'ok': False, 'datos': [], 'fecha': datetime.now()}


# Patrones claramente maliciosos en un parámetro que va a un EXEC
_PELIGROSOS = ('--', '/*', '*/', ';')


def _sp_param(value, default='%', max_len=100):
    """Sanitiza un valor para interpolarlo en un `EXEC ... 'param'` de MSSQL.

    Reglas:
      * None o vacío -> `default` (por convención `'%'`)
      * Trunca a `max_len` (evita DoS por strings gigantes)
      * Rechaza patrones peligrosos (comentarios SQL y `;`)
      * Escapa comillas simples de MSSQL: `'` → `''`

    ⚠️ NOTA: Esto es una defensa en profundidad. La solución *correcta* es
    parametrizar con `sp_executesql` (ver comentario al final de este archivo).
    Mientras `execute_query` no soporte parámetros, esta es la mejor barrera.
    """
    if value is None:
        return default
    s = str(value).strip()[:max_len]
    if not s:
        return default
    for pat in _PELIGROSOS:
        if pat in s:
            logger.warning("Parámetro SQL rechazado (%r): %r", pat, s[:50])
            return default
    return s.replace("'", "''")


def _first(rows):
    """Primera fila de un resultado (o dict vacío si no hay filas)."""
    return rows[0] if rows else {}


def _parse_sp_datetime(row, default=None):
    """Extrae Fecha+Hora de una fila del SP. Si no puede, devuelve `default` o `now()`."""
    if default is None:
        default = datetime.now()
    if not row:
        return default

    fecha_val = row.get('Fecha')
    if not fecha_val:
        return default
    if isinstance(fecha_val, datetime):
        return fecha_val

    hora_val = row.get('Hora', '') or ''
    combined = f"{fecha_val} {hora_val}".strip()

    for fmt in (
        '%d/%m/%Y %H:%M:%S', '%d/%m/%Y %H:%M', '%d/%m/%Y',
        '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%d',
    ):
        try:
            return datetime.strptime(combined, fmt)
        except (ValueError, TypeError):
            continue
    return default


def _parse_date_input(val, default_iso=None):
    """Convierte el valor del GET a `datetime.date` (acepta varios formatos)."""
    if not val or not str(val).strip():
        if default_iso is None:
            return None
        return datetime.strptime(default_iso, '%Y-%m-%d').date()

    s = str(val).strip()
    for sep in ('T', ' '):
        if sep in s:
            s = s.split(sep, 1)[0]
            break

    for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%Y.%m.%d'):
        try:
            return datetime.strptime(s, fmt).date()
        except (ValueError, TypeError):
            continue

    if default_iso is None:
        return None
    return datetime.strptime(default_iso, '%Y-%m-%d').date()


def _fmt_date_for_sp(d, fmt='%d/%m/%Y'):
    """Formatea un `date` para pasarlo como parámetro literal a un SP."""
    return d.strftime(fmt) if d else ''


def _fmt_date_iso(d):
    """Formatea un `date` para `<input type="date" value="...">`."""
    return d.strftime('%Y-%m-%d') if d else ''


def _build_querystring(request):
    """Querystring actual sin `page`, URL-encoded (para paginación)."""
    qs = request.GET.copy()
    qs.pop('page', None)
    return qs.urlencode()


# =========================================================================
# HELPERS (añadir a los existentes)
# =========================================================================

# Mapa estado (etiqueta o código) → código numérico que esperan los SPs
_ESTADO_MAP = {
    '1': '1', '2': '2', '3': '3', '4': '4', '5': '5', '6': '6',
    'Disponible': '1', 'Sincronizada': '2', 'Sincronizada ': '2',
    'Avería': '3', 'Averia': '3', 'Mantenimiento': '4',
    'Otras': '5', 'Otros': '5', 'ReMan': '6', 'Reman': '6',
}


def _estado_codigo(val):
    """Normaliza el filtro `Estado` a código 1..6 (o '%' si no aplica).

    Acepta tanto etiquetas ('Disponible') como códigos ('1'), para que
    drill-down y selects funcionen sin importar qué formato use la UI.
    """
    if val is None:
        return '%'
    s = str(val).strip()
    if not s or s == '%':
        return '%'
    return _ESTADO_MAP.get(s, s)


def _enriquecer_generadores(row):
    """Añade `row['generadores']` = lista de 8 dicts (G1..G8).

    Evita 8 bloques `{% if %}` repetidos en el template y centraliza
    la lógica de drill-down. Cada item tiene:
        {'i': 1..8, 'mw': <valor>, 'est': <código 1..6 o None>,
         'css': 'estado-disp'|..., 'href': '?Emplazamiento=..&Maquina=..&Estado=..'}
    """
    from urllib.parse import urlencode

    emp = row.get('Nom_Emplazamiento') or row.get('Emp') or ''
    generadores = []
    for i in range(1, 9):
        mw = row.get(f'G{i}')
        est = row.get(f'Est_G{i}')
        params = {'Emplazamiento': emp, 'Maquina': str(i)}
        if est not in (None, '', 0, '0'):
            params['Estado'] = str(est)
        generadores.append({
            'i': i,
            'mw': mw,
            'est': est,
            'css': get_estado_class(est),
            'href': '?' + urlencode(params),
        })
    row['generadores'] = generadores
    return row


def registrar_visita(pagina, request):
    """Registra la visita en la tabla Web_Visitadas_cmg."""
    usuario = request.META.get('REMOTE_USER', 'Anonimo') or 'Anonimo'
    try:
        pagina_safe = _sp_param(pagina, default='?', max_len=80)
        usuario_safe = _sp_param(usuario, default='Anonimo', max_len=50)
        execute_query(
            'websigere',
            f"EXEC dbo.Webcmg_InsertarVisita '{pagina_safe}', '{usuario_safe}'"
        )
    except Exception as e:
        logger.error("Error registrando visita en %s: %s", pagina, e, exc_info=True)


def get_estado_class(est_val):
    """Mapea el estado numérico del SP a clases CSS del Design System."""
    try:
        est = int(est_val)
    except (ValueError, TypeError):
        return 'estado-none'
    return {
        1: 'estado-disp', 2: 'estado-sinc', 3: 'estado-aver',
        4: 'estado-mtto', 5: 'estado-otro', 6: 'estado-reman',
    }.get(est, 'estado-none')


# =========================================================================
# VISTA: Home del Módulo Generación
# =========================================================================
@login_required
def generacion_home(request):
    registrar_visita("Home Generación", request)
    return render(request, 'generacion/home.html')


# =========================================================================
# VISTA: Estado de la Generación (Tiempo Real)
# =========================================================================
@login_required
def generacion_estado(request):
    registrar_visita("Datos de la Generación", request)
    try:
        datos = execute_query('websigere', "EXEC dbo.Web_Gen_Estado")
        maquinas = _first(execute_query('websigere', "EXEC dbo.Web_Gen_Maquinas"))
        total = _first(execute_query('websigere', "EXEC dbo.Web_Gen_MW_Total"))
        estado = _first(execute_query('websigere', "EXEC dbo.Web_Gen_MW_Tipo"))
        fecha = _parse_sp_datetime(_first(datos))

        for row in datos:
            _enriquecer_generadores(row)
    except Exception as e:
        logger.error("Error en generacion_estado: %s", e, exc_info=True)
        datos, maquinas, total, estado, fecha = [], {}, {}, {}, datetime.now()

    # ✅ #10 — pestaña Renovable (defensiva, cacheada con FileBasedCache)
    renovable = _try_renovable_cached()

    context = {
        'datos': datos, 'maquinas': maquinas, 'total': total,
        'estado': estado, 'fecha': fecha, 'tipo': 'normal',
        'renovable': renovable,   # ← nuevo
    }
    return render(request, 'generacion/estado.html', context)


# =========================================================================
# VISTA: Estado de la Generación GEE (Tiempo Real)
# =========================================================================
@login_required
def generacion_estado_gee(request):
    registrar_visita("Datos de la Generación GEE", request)
    try:
        datos = execute_query('websigere', "EXEC dbo.Web_Gen_Estadogee")
        maquinas = _first(execute_query('websigere', "EXEC dbo.Web_Gen_Maquinasgee"))
        total = _first(execute_query('websigere', "EXEC dbo.Web_Gen_MW_Totalgee"))
        fecha = _parse_sp_datetime(_first(datos))

        for row in datos:
            _enriquecer_generadores(row)
    except Exception as e:
        logger.error("Error en generacion_estado_gee: %s", e, exc_info=True)
        datos, maquinas, total, fecha = [], {}, {}, datetime.now()

    context = {
        'datos': datos, 'maquinas': maquinas, 'total': total,
        'fecha': fecha, 'tipo': 'gee',
    }
    return render(request, 'generacion/estado_gee.html', context)


# =========================================================================
# VISTA: Listado de Eventos (Histórico con Filtros)
# =========================================================================
@login_required
def generacion_eventos(request):
    registrar_visita("Listado de Eventos", request)

    # ✅ Bug #1 + #4: default `%` + sanitize
    emp = _sp_param(request.GET.get('Emplazamiento'))
    bat = _sp_param(request.GET.get('Bateria'))
    maq = _sp_param(request.GET.get('Maquina'))
    eve = _sp_param(request.GET.get('Evento'))

    hoy = datetime.now().date()
    hoy_iso = hoy.strftime('%Y-%m-%d')
    fecha1_dt = _parse_date_input(request.GET.get('Fecha1'), hoy_iso)
    fecha2_dt = _parse_date_input(request.GET.get('Fecha2'), hoy_iso)
    fecha1_iso, fecha2_iso = _fmt_date_iso(fecha1_dt), _fmt_date_iso(fecha2_dt)
    fecha1 = _fmt_date_for_sp(fecha1_dt, '%d/%m/%Y')
    fecha2 = _fmt_date_for_sp(fecha2_dt, '%d/%m/%Y')

    try:
        emplazamientos = execute_query('websigere', "EXEC dbo.Web_Gen_Emplazamiento")
        eventos_tipos = execute_query('websigere', "EXEC dbo.Web_Gen_Eventos")

        listado_raw = execute_query(
            'websigere',
            f"EXEC dbo.Web_Gen_ListadoEventos "
            f"'{emp}', '{bat}', '{maq}', '{fecha1}', '{fecha2}', '{eve}'"
        )
        resumen = _first(execute_query(
            'websigere',
            f"EXEC dbo.Web_Gen_ListadoTiempo "
            f"'{emp}', '{bat}', '{maq}', '{fecha1}', '{fecha2}', '{eve}'"
        )) if listado_raw else {}

        paginator = Paginator(listado_raw, 40)
        listado = paginator.get_page(request.GET.get('page', 1))
    except Exception as e:
        logger.error("Error en generacion_eventos: %s", e, exc_info=True)
        emplazamientos, eventos_tipos, listado, resumen = [], [], [], {}

    context = {
        'emplazamientos': emplazamientos, 'eventos_tipos': eventos_tipos,
        'listado': listado, 'resumen': resumen,
        'emp': emp, 'bat': bat, 'maq': maq, 'eve': eve,
        'fecha1': fecha1, 'fecha2': fecha2,
        'fecha1_iso': fecha1_iso, 'fecha2_iso': fecha2_iso,
        'querystring': _build_querystring(request),
    }
    return render(request, 'generacion/eventos.html', context)


# =========================================================================
# VISTA: Listado de Eventos GEE
# =========================================================================
@login_required
def generacion_eventos_gee(request):
    registrar_visita("Listado de Eventos GEE", request)

    emp = _sp_param(request.GET.get('Emplazamiento'))
    maq = _sp_param(request.GET.get('Maquina'))
    eve = _sp_param(request.GET.get('Evento'))

    hoy = datetime.now().date()
    hoy_iso = hoy.strftime('%Y-%m-%d')
    fecha1_dt = _parse_date_input(request.GET.get('Fecha1'), hoy_iso)
    fecha2_dt = _parse_date_input(request.GET.get('Fecha2'), hoy_iso)
    fecha1_iso, fecha2_iso = _fmt_date_iso(fecha1_dt), _fmt_date_iso(fecha2_dt)
    fecha1 = _fmt_date_for_sp(fecha1_dt, '%d/%m/%Y')
    fecha2 = _fmt_date_for_sp(fecha2_dt, '%d/%m/%Y')

    try:
        emplazamientos = execute_query('websigere', "EXEC dbo.Web_Gen_EmplazamientoGEE")
        eventos_tipos = execute_query('websigere', "EXEC dbo.Web_Gen_Eventos")

        listado_raw = execute_query(
            'websigere',
            f"EXEC dbo.Web_Gen_ListadoEventosGEE "
            f"'{emp}', '%', '{maq}', '{fecha1}', '{fecha2}', '{eve}'"
        )
        resumen = _first(execute_query(
            'websigere',
            f"EXEC dbo.Web_Gen_ListadoTiempoGEE "
            f"'{emp}', '%', '{maq}', '{fecha1}', '{fecha2}', '{eve}'"
        )) if listado_raw else {}

        paginator = Paginator(listado_raw, 40)
        listado = paginator.get_page(request.GET.get('page', 1))
    except Exception as e:
        logger.error("Error en generacion_eventos_gee: %s", e, exc_info=True)
        emplazamientos, eventos_tipos, listado, resumen = [], [], [], {}

    context = {
        'emplazamientos': emplazamientos, 'eventos_tipos': eventos_tipos,
        'listado': listado, 'resumen': resumen,
        'emp': emp, 'maq': maq, 'eve': eve,
        'fecha1': fecha1, 'fecha2': fecha2,
        'fecha1_iso': fecha1_iso, 'fecha2_iso': fecha2_iso,
        'querystring': _build_querystring(request),
    }
    return render(request, 'generacion/eventos_gee.html', context)


# =========================================================================
# VISTA: Estado Actual de Máquinas (CON PAGINACIÓN)
# =========================================================================
@login_required
def generacion_maquinas(request):
    registrar_visita("Estado de Máquinas", request)
    emp = _sp_param(request.GET.get('Emplazamiento'))
    bat = _sp_param(request.GET.get('Bateria'))
    maq = _sp_param(request.GET.get('Maquina'))
    est = _estado_codigo(request.GET.get('Estado'))   # ← acepta etiqueta o código

    try:
        emplazamientos = execute_query('websigere', "EXEC dbo.Web_Gen_Emplazamiento")
        listado_raw = execute_query(
            'websigere',
            f"EXEC dbo.Web_Gen_EstadoMaquinas '{emp}', '{bat}', '{maq}', '{est}'"
        )
        pot_disp = _first(listado_raw).get('PotDisp', 0)

        paginator = Paginator(listado_raw, 50)
        listado = paginator.get_page(request.GET.get('page', 1))
        fecha = datetime.now()
    except Exception as e:
        logger.error("Error en generacion_maquinas: %s", e, exc_info=True)
        emplazamientos, listado, fecha, pot_disp = [], [], datetime.now(), 0

    context = {
        'emplazamientos': emplazamientos, 'listado': listado, 'fecha': fecha,
        'pot_disp': pot_disp, 'emp': emp, 'bat': bat, 'maq': maq, 'est': est,
        'querystring': _build_querystring(request),
    }
    return render(request, 'generacion/maquinas.html', context)


# =========================================================================
# VISTA: Estado Actual de Máquinas GEE (CON PAGINACIÓN)
# =========================================================================
@login_required
def generacion_maquinas_gee(request):
    registrar_visita("Estado de Máquinas GEE", request)
    emp = _sp_param(request.GET.get('Emplazamiento'))
    maq = _sp_param(request.GET.get('Maquina'))
    est = _estado_codigo(request.GET.get('Estado'))

    try:
        emplazamientos = execute_query('websigere', "EXEC dbo.Web_Gen_EmplazamientoGEE")
        listado_raw = execute_query(
            'websigere',
            f"EXEC dbo.Web_Gen_EstadoMaquinasGEE '{emp}', '%', '{maq}', '{est}'"
        )
        pot_disp = _first(listado_raw).get('PotDisp', 0)

        paginator = Paginator(listado_raw, 50)
        listado = paginator.get_page(request.GET.get('page', 1))
        fecha = datetime.now()
    except Exception as e:
        logger.error("Error en generacion_maquinas_gee: %s", e, exc_info=True)
        emplazamientos, listado, fecha, pot_disp = [], [], datetime.now(), 0

    context = {
        'emplazamientos': emplazamientos, 'listado': listado, 'fecha': fecha,
        'pot_disp': pot_disp, 'emp': emp, 'maq': maq, 'est': est,
        'querystring': _build_querystring(request),
    }
    return render(request, 'generacion/maquinas_gee.html', context)


# =========================================================================
# VISTA: Generación Histórica (MW Sinc) - WORKAROUND
# =========================================================================
@login_required
def generacion_historica(request):
    registrar_visita("Generación Histórica", request)

    ayer = (datetime.now() - timedelta(days=1)).date()
    ayer_iso = ayer.strftime('%Y-%m-%d')
    fecha1_dt = _parse_date_input(request.GET.get('Fecha1'), ayer_iso)
    fecha1_iso = _fmt_date_iso(fecha1_dt)
    fecha1 = _fmt_date_for_sp(fecha1_dt, '%Y.%m.%d')

    listado_raw = []
    try:
        eventos = execute_query(
            'sigere',
            f"EXEC dbo.HO_GetHistoriaEventos '%', '{fecha1}'"
        )
        logger.info("Eventos obtenidos: %d", len(eventos))

        fechas_dict = defaultdict(lambda: {'Fecha': '', 'MW_Sinc': 0, 'eventos': 0})
        for ev in eventos:
            fecha_str = str(ev.get('Fecha', ''))[:10]
            if not fecha_str or fecha_str == 'None':
                continue
            fechas_dict[fecha_str]['Fecha'] = fecha_str
            fechas_dict[fecha_str]['eventos'] += 1
            try:
                fechas_dict[fecha_str]['MW_Sinc'] += float(ev.get('pot', 0) or 0)
            except (ValueError, TypeError):
                pass

        listado_raw = sorted(fechas_dict.values(), key=lambda x: x['Fecha'], reverse=True)
    except Exception as e:
        logger.error("Error en generacion_historica (workaround): %s", e, exc_info=True)
        messages.error(request, f"Error al consultar generación histórica: {str(e)[:150]}")

    paginator = Paginator(listado_raw, 50)
    listado = paginator.get_page(request.GET.get('page', 1))

    context = {
        'listado': listado, 'fecha1': fecha1,
        'fecha1_iso': fecha1_iso,
        'querystring': _build_querystring(request),
    }
    return render(request, 'generacion/historica.html', context)


# =========================================================================
# VISTA: Órdenes de Recorrido / Eventos Históricos
# =========================================================================
@login_required
def generacion_historica_eventos(request):
    registrar_visita("Historia Eventos", request)

    unidad = _sp_param(request.GET.get('Unidad'))
    ayer = (datetime.now() - timedelta(days=1)).date()
    ayer_iso = ayer.strftime('%Y-%m-%d')
    fecha1_dt = _parse_date_input(request.GET.get('Fecha1'), ayer_iso)
    fecha1_iso = _fmt_date_iso(fecha1_dt)
    fecha1 = _fmt_date_for_sp(fecha1_dt, '%Y.%m.%d')

    unidades, listado_raw = [], []
    try:
        unidades = execute_query(
            'sigere',
            "SELECT nombre FROM dnc.centg WHERE idprov = 'HOG' ORDER BY nombre"
        )
    except Exception as e:
        logger.error("Error obteniendo unidades desde sigere: %s", e, exc_info=True)

    try:
        listado_raw = execute_query(
            'sigere',
            f"EXEC dbo.HO_GetHistoriaEventos '{unidad}', '{fecha1}'"
        )
        logger.info("Historia Eventos: %d registros para %s en %s",
                    len(listado_raw), unidad, fecha1)
    except Exception as e:
        logger.error("Error en generacion_historica_eventos: %s", e, exc_info=True)
        messages.error(request, f"Error al consultar eventos históricos: {str(e)[:150]}")

    paginator = Paginator(listado_raw, 50)
    listado = paginator.get_page(request.GET.get('page', 1))

    context = {
        'listado': listado, 'unidades': unidades,
        'unidad': unidad, 'fecha1': fecha1, 'fecha1_iso': fecha1_iso,
        'querystring': _build_querystring(request),
    }
    return render(request, 'generacion/historica_eventos.html', context)


# =========================================================================
# VISTA: Consumo Real de Desconectivos (Circuitos)
# =========================================================================
@login_required
def generacion_consumo_desc(request):
    registrar_visita("Consumo de Desconectivos", request)

    municipio_filtro = request.GET.get('municipio') or '%'
    tipo_filtro = request.GET.get('tipo') or 'todos'
    busqueda = request.GET.get('busqueda', '').strip()

    try:
        mes_filtro = int(request.GET.get('mes', 0)) or None
        anno_filtro = int(request.GET.get('anno', 0)) or None
    except (ValueError, TypeError):
        mes_filtro = None
        anno_filtro = None

    # =====================================================================
    # 1. Catálogos cacheados (cambian muy poco)
    # =====================================================================
    circuitos_13 = _cached('gen:circuitos_13', TTL_CIRCUITOS, get_circuitos_13)
    circuitos_33 = _cached('gen:circuitos_33', TTL_CIRCUITOS, get_circuitos_33)
    municipio_norm_map = _cached(
        'gen:municipio_norm', TTL_MUNICIPIOS, get_municipio_normalizado
    )
    orden_municipios_list = _cached(
        'gen:orden_mun', TTL_MUNICIPIOS, get_orden_municipios
    )

    todos_los_desc = []

    if tipo_filtro in ('todos', '13kv', '13kV'):
        for item in circuitos_13:
            codigo = str(item.get('codigo', '')).strip().upper()
            if codigo:
                muni_raw = item.get('municipio', '')
                todos_los_desc.append({
                    'codigo': codigo,
                    'codigo_limpio': _limpiar_codigo(codigo),
                    'nombre': item.get('circuito', ''),
                    'municipio': municipio_norm_map.get(muni_raw, muni_raw),
                    'tipo': '13kV',
                    'no': item.get('no', 0),
                })

    if tipo_filtro in ('todos', '33kv', '33kV'):
        for item in circuitos_33:
            codigo = str(item.get('codigo', '')).strip().upper()
            if codigo:
                muni_raw = item.get('municipio', '')
                todos_los_desc.append({
                    'codigo': codigo,
                    'codigo_limpio': _limpiar_codigo(codigo),
                    'nombre': item.get('circuito', ''),
                    'municipio': municipio_norm_map.get(muni_raw, muni_raw),
                    'tipo': '33kV',
                    'no': item.get('no', 0),
                })

    # =====================================================================
    # 2. Filtros
    # =====================================================================
    if municipio_filtro and municipio_filtro != '%':
        muni_norm = municipio_norm_map.get(municipio_filtro, municipio_filtro)
        todos_los_desc = [d for d in todos_los_desc if d['municipio'] == muni_norm]

    if busqueda:
        b = busqueda.lower()
        todos_los_desc = [
            d for d in todos_los_desc
            if b in d['nombre'].lower()
            or b in d['codigo'].lower()
            or b in d['municipio'].lower()
        ]

    # =====================================================================
    # 3-5. Clientes + consumo (con caché por conjunto de códigos)
    # =====================================================================
    codigos = sorted(d['codigo_limpio'] for d in todos_los_desc)
    mapa_clientes, mapa_consumo = {}, {}

    if codigos:
        codigos_hash = _hash_key(*codigos)

        try:
            mapa_clientes = _cached(
                f'gen:clientes:{codigos_hash}',
                TTL_CLIENTES,
                _obtener_clientes_subsistema_v2,
                codigos,
            )
        except Exception as e:
            logger.error("Error obteniendo clientes: %s", e, exc_info=True)

        try:
            mapa_consumo = _cached(
                f'gen:consumo:{codigos_hash}:m{mes_filtro}:a{anno_filtro}',
                TTL_CONSUMO,
                _obtener_consumo_circuitos,
                codigos,
                mes=mes_filtro,
                anno=anno_filtro,
            )
            logger.info("Consumo obtenido para %d circuitos", len(mapa_consumo))
        except Exception as e:
            logger.error("Error obteniendo consumo: %s", e, exc_info=True)

    total_clientes = total_consumo = total_facturacion = total_perdidas = 0
    circuitos_con_consumo = 0

    for desc in todos_los_desc:
        cl = desc['codigo_limpio']
        clientes = mapa_clientes.get(cl, 0)
        desc['clientes'] = clientes
        total_clientes += clientes

        datos = mapa_consumo.get(cl, {})
        consumo_kwh = datos.get('consumo_kwh', 0)
        desc.update({
            'consumo_kwh': consumo_kwh,
            'facturacion_kwh': datos.get('facturacion_kwh', 0),
            'perdidas_kwh': datos.get('perdidas_kwh', 0),
            'porc_perdidas': datos.get('porc_perdidas', 0),
            'consumo_empresa': datos.get('consumo_empresa', 0),
            'residencial': datos.get('residencial', 0),
            'estatal_mayor': datos.get('estatal_mayor', 0),
            'estatal_menor': datos.get('estatal_menor', 0),
            'fuente_consumo': datos.get('fuente', 'Sin datos'),
            'mes_datos': datos.get('mes', '-'),
            'anno_datos': datos.get('anno', '-'),
        })

        if consumo_kwh > 0:
            circuitos_con_consumo += 1
            total_consumo += consumo_kwh
            total_facturacion += datos.get('facturacion_kwh', 0)
            total_perdidas += datos.get('perdidas_kwh', 0)

    # =====================================================================
    # 6. Ordenar y agrupar (con orden de municipios cacheado)
    # =====================================================================
    orden_municipios = {m: i for i, m in enumerate(orden_municipios_list)}
    todos_los_desc.sort(key=lambda x: (
        orden_municipios.get(x['municipio'], 999), x['tipo'], x['codigo'],
    ))

    municipios_dict = {}
    for desc in todos_los_desc:
        mun = desc['municipio']
        if mun not in municipios_dict:
            municipios_dict[mun] = {
                'municipio': mun, 'desc_13kv': [], 'desc_33kv': [],
                'total_clientes': 0, 'total_consumo': 0,
                'total_facturacion': 0, 'total_perdidas': 0,
                'circuitos_con_consumo': 0,
            }
        key = 'desc_13kv' if desc['tipo'] == '13kV' else 'desc_33kv'
        municipios_dict[mun][key].append(desc)
        municipios_dict[mun]['total_clientes'] += desc['clientes']
        municipios_dict[mun]['total_consumo'] += desc['consumo_kwh']
        municipios_dict[mun]['total_facturacion'] += desc['facturacion_kwh']
        municipios_dict[mun]['total_perdidas'] += desc['perdidas_kwh']
        if desc['consumo_kwh'] > 0:
            municipios_dict[mun]['circuitos_con_consumo'] += 1

    municipios_lista = sorted(
        municipios_dict.values(),
        key=lambda x: orden_municipios.get(x['municipio'], 999),
    )

    # =====================================================================
    # 7. Stats
    # =====================================================================
    porc_perdidas_total = (total_perdidas / total_consumo * 100) if total_consumo > 0 else 0

    ahora = datetime.now()
    mes_mostrado = mes_filtro or (ahora.month - 1 if ahora.month > 1 else 12)
    anno_mostrado = anno_filtro or (ahora.year if ahora.month > 1 else ahora.year - 1)

    meses_nombres = {
        1: 'Enero', 2: 'Febrero', 3: 'Marzo', 4: 'Abril',
        5: 'Mayo', 6: 'Junio', 7: 'Julio', 8: 'Agosto',
        9: 'Septiembre', 10: 'Octubre', 11: 'Noviembre', 12: 'Diciembre',
    }

    stats = {
        'total_desc': len(todos_los_desc),
        'total_13kv': len([d for d in todos_los_desc if d['tipo'] == '13kV']),
        'total_33kv': len([d for d in todos_los_desc if d['tipo'] == '33kV']),
        'total_clientes': total_clientes,
        'total_consumo': round(total_consumo, 2),
        'total_facturacion': round(total_facturacion, 2),
        'total_perdidas': round(total_perdidas, 2),
        'porc_perdidas': round(porc_perdidas_total, 2),
        'circuitos_con_consumo': circuitos_con_consumo,
        'municipios': len(municipios_dict),
        'mes_mostrado': meses_nombres.get(mes_mostrado, str(mes_mostrado)),
        'anno_mostrado': anno_mostrado,
        'mes_numero': mes_mostrado,
    }

    municipios_disponibles = sorted(
        {d['municipio'] for d in todos_los_desc},
        key=lambda x: orden_municipios.get(x, 999),
    )

    context = {
        'todos_los_desc': todos_los_desc,
        'municipios': municipios_lista,
        'stats': stats,
        'municipios_disponibles': municipios_disponibles,
        'municipio_filtro': municipio_filtro,
        'tipo_filtro': tipo_filtro,
        'busqueda': busqueda,
        'mes_filtro': mes_filtro,
        'anno_filtro': anno_filtro,
        'meses_opciones': [(i, meses_nombres[i]) for i in range(1, 13)],
        'annos_opciones': list(range(ahora.year, ahora.year - 6, -1)),
        'fecha_actual': ahora,
    }
    return render(request, 'generacion/consumo_desc.html', context)