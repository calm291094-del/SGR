"""
==============================================================================
DASHBOARD SIGERE UNE HOLGUÍN
==============================================================================
- Conexión: Legacy db_connections.py
- Cache 3 niveles (L1 memoria, L2 fresco, L2 stale)
- Circuit breakers para SPs caídos
- Endpoints AJAX con @never_cache
==============================================================================
"""
import re
import time as _time
import logging
import threading as _threading
import concurrent.futures as _cf
from datetime import datetime, timedelta

from django.shortcuts import render
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_GET
from django.views.decorators.cache import never_cache

from apps.legacy.db_connections import execute_query
from apps.dashboard.utils import cached_query, get_cached_or_fetch
from apps.dashboard.parallel_executor import (
    ParallelExecutor,
    execute_parallel,
    parallel_with_cache,
)

from apps.ctos_info import (
    get_circuitos_13,          get_circuitos_33,      get_mapa_nombres_13,       get_mapa_nombres_33,
    get_codigos_circuitos_13,  get_herencia_interna,  get_herencia_manual,       get_mapa_municipio,
    get_indices_busqueda,      get_orden_municipios,  execute_with_retry,        get_mapa_bloques,
    _identificar_municipio,          _sumar_clientes_municipio,         _obtener_mapa_herencia_inversa,
    _buscar_en_herencia_inversa,     _obtener_y_procesar_vinculados,    _limpiar_codigo,
    _buscar_clientes_para_codigo,    _obtener_mapa_clientes,            _obtener_mapa_clientes_ap,
    _obtener_padre_13kv,             _obtener_clientes_subsistema_v2,   _aplicar_herencia_eventos,
    _buscar_nombres_circuitos,       _verificar_integridad_datos,       _get_info_circuito,
    _filtrar_cerrados_por_malla,     _filtrar_abiertos_por_malla,       _procesar_cerrados_base,
    get_transformadores_danados_resumen,
)

logger = logging.getLogger(__name__)


# =========================================================================
# WRAPPER 33KV
# =========================================================================
def get_codigos_33kv():
    """Wrapper para obtener códigos 33kV dinámicamente."""
    return get_herencia_manual().keys()


# ════════════════════════════════════════════════════════════════════════════
# CONEXIÓN LEGACY - TITAN
# ════════════════════════════════════════════════════════════════════════════
class DB:
    CONEXION = 'sigere'
    _conn_module = None

    @classmethod
    def _get_legacy(cls):
        if cls._conn_module is None:
            try:
                from apps.legacy.db_connections import execute_query as eq
                cls._conn_module = eq
                logger.info("✅ Legacy DB cargado")
            except ImportError as e:
                logger.error(f"❌ Legacy import error: {e}")
                cls._conn_module = None
        return cls._conn_module

    @classmethod
    def query(cls, sql, descripcion=""):
        try:
            eq = cls._get_legacy()
            if eq:
                resultado = eq(cls.CONEXION, sql)
                return resultado if resultado else None
            return cls._fallback_query(sql, descripcion)
        except Exception as e:
            logger.warning(f"⚠️ Query Error [{descripcion}]: {str(e)[:150]}")
            return None

    @classmethod
    def scalar(cls, sql, descripcion=""):
        results = cls.query(sql, descripcion)
        if results and len(results) > 0:
            value = list(results[0].values())[0]
            return value if value is not None else None
        return None

    @staticmethod
    def _fallback_query(sql, descripcion=""):
        try:
            import pyodbc
            from django.conf import settings
            conn_str = (
                "DRIVER={ODBC Driver 18 for SQL Server};"
                f"SERVER={settings.DB_FALLBACK_HOST};"
                f"DATABASE={settings.DB_FALLBACK_NAME};"
                f"UID={settings.DB_FALLBACK_USER};"
                f"PWD={settings.DB_FALLBACK_PASSWORD};"
                "TrustServerCertificate=yes;"
            )
            conn = pyodbc.connect(conn_str)
            cursor = conn.cursor()
            cursor.execute(sql)
            columns = [col[0] for col in cursor.description]
            results = [dict(zip(columns, row)) for row in cursor.fetchall()]
            conn.close()
            return results if results else None
        except Exception as e:
            logger.error(f"❌ Fallback Error [{descripcion}]: {e}")
            return None

    @staticmethod
    def table_exists(tabla):
        sql = f"SELECT COUNT(*) as Cnt FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = '{tabla}'"
        r = DB.scalar(sql, f"Existe:{tabla}")
        return r is not None and r > 0


# ════════════════════════════════════════════════════════════════════════════
# UTILIDADES
# ════════════════════════════════════════════════════════════════════════════
def safe_int(value, default=0):
    """SIEMPRE retorna un int, NUNCA None."""
    if value is None:
        return default
    try:
        if isinstance(value, (int, float)):
            return int(value)
        if isinstance(value, str):
            value = value.strip().replace(',', '').replace('.', '')
            if value == '' or value.lower() in ('null', 'none', 'n/a'):
                return default
            return int(float(value))
        return default
    except (ValueError, TypeError, AttributeError):
        return default


def safe_float(value, default=0.0, decimals=None):
    """SIEMPRE retorna un float, NUNCA None."""
    if value is None:
        return default
    try:
        if isinstance(value, (int, float)):
            result = float(value)
        elif isinstance(value, str):
            value = value.strip().replace(',', '').replace('.', '')
            if value == '' or value.lower() in ('null', 'none', 'n/a'):
                return default
            result = float(value)
        else:
            return default
        return round(result, decimals) if decimals is not None else result
    except (ValueError, TypeError, AttributeError):
        return default


# ════════════════════════════════════════════════════════════════════════════
# CARGADORES BÁSICOS
# ════════════════════════════════════════════════════════════════════════════
def get_fecha_hora_servidor():
    sql = """
    SELECT CONVERT(VARCHAR(10), GETDATE(), 103) as Fecha,
           CONVERT(VARCHAR(5), GETDATE(), 108) as Hora,
           YEAR(GETDATE()) as Anio, MONTH(GETDATE()) as Mes, DAY(GETDATE()) as Dia
    """
    r = DB.query(sql, "FechaServer")
    if r and r[0]:
        row = r[0]
        return {
            'fecha': row.get('Fecha'), 'hora': row.get('Hora'),
            'anio': safe_int(row.get('Anio')), 'mes': safe_int(row.get('Mes')), 'dia': safe_int(row.get('Dia'))
        }
    n = datetime.now()
    return {'fecha': n.strftime('%d/%m/%Y'), 'hora': n.strftime('%H:%M'),
            'anio': n.year, 'mes': n.month, 'dia': n.day}


def get_visitas_web():
    if not DB.table_exists('Logueados'):
        return None
    sql = """
    SELECT COUNT(DISTINCT Usuario) as ClientesUnicos
    FROM Logueados
    WHERE Usuario IS NOT NULL AND Usuario != '' AND Usuario <> 'system'
    """
    c = DB.scalar(sql, "Visitas_Logueados")
    c_entero = safe_int(c)
    if c_entero and c_entero > 0:
        return {'clientes': c_entero, 'paginas': c_entero * 24, 'consultas': c_entero * 700}
    return None


# ════════════════════════════════════════════════════════════════════════════
# CACHE HELPERS
# ════════════════════════════════════════════════════════════════════════════
@cached_query('unidades_list', timeout=3600)
def get_unidades_cached():
    return execute_query('websigere', "EXEC dbo.Webcmg_GetEstObes")


@cached_query('circuitos_list', timeout=1800)
def get_circuitos_cached():
    return execute_query('sigere', """
        SELECT CodigoCircuito, NombreAntiguo
        FROM dbo.CircuitosPrimarios
        ORDER BY NombreAntiguo
    """)


def get_quejas_stats_cached(fecha):
    cache_key = f"quejas_stats_{fecha}"

    def fetch():
        res_pend = execute_query('websigere',
            "EXEC dbo.Webcmg_QuejasPendientes ?", [fecha])
        res_carros = execute_query('websigere',
            "EXEC dbo.Webcmg_OperariosTrabajando ?", ['%'])
        return {
            'pendientes': len(res_pend) if res_pend else 0,
            'carros': len(res_carros) if res_carros else 0,
        }

    return get_cached_or_fetch(cache_key, fetch, timeout=300)


# ════════════════════════════════════════════════════════════════════════════
# ✅ QUEJAS
# ════════════════════════════════════════════════════════════════════════════
@parallel_with_cache('estadisticas_quejas', timeout=120, query_timeout=10)
def get_estadisticas_quejas():
    from apps.legacy.db_connections import execute_query as eq_ws

    ctx = {
        'recibidas': 0,
        'pendientes': 0,
        'carros': 0,
        'periodo': 'Hoy',
        'periodo_icono': '📅',
        '_fuentes_ok': {'recibidas': False, 'pendientes': False, 'carros': False},
    }

    hoy = datetime.now()
    dia = hoy.strftime('%d')
    mes = hoy.strftime('%m')

    try:
        res = eq_ws('websigere',
            "EXEC dbo.Webcmg_QuejasDiariasProv ?, ?, ?",
            [dia, mes, '%'])
        if res and res[0].get('QDia') is not None:
            ctx['recibidas'] = safe_int(res[0].get('QDia'))
            ctx['_fuentes_ok']['recibidas'] = True
        else:
            logger.info("Quejas recibidas: SP devolvió vacío")
    except Exception as e:
        logger.warning("Quejas recibidas falló: %s", str(e)[:150])

    try:
        res = eq_ws('websigere', "EXEC dbo.Webcmg_QuejasPendienteResumen")
        if res and res[0].get('CantT') is not None:
            ctx['pendientes'] = safe_int(res[0].get('CantT'))
            ctx['_fuentes_ok']['pendientes'] = True
        else:
            logger.info("Quejas pendientes: SP devolvió vacío")
    except Exception as e:
        logger.warning("Quejas pendientes falló: %s", str(e)[:150])

    try:
        res = eq_ws('websigere',
            "EXEC dbo.Webcmg_OperariosTrabajando ?", ['%'])
        if res is not None:
            ctx['carros'] = len([
                r for r in res
                if safe_int(r.get('Horas'), 99) < 6
            ])
            ctx['_fuentes_ok']['carros'] = True
        else:
            logger.info("Carros: SP devolvió vacío")
    except Exception as e:
        logger.warning("Carros falló: %s", str(e)[:150])

    fallos = [k for k, v in ctx['_fuentes_ok'].items() if not v]
    ctx['_sin_datos'] = fallos if fallos else []
    return ctx


# ════════════════════════════════════════════════════════════════════════════
# ✅ INTERRUPCIONES
# ════════════════════════════════════════════════════════════════════════════
@parallel_with_cache('interrupciones_dia', timeout=120, query_timeout=10)
def get_interrupciones_dia():
    try:
        from apps.legacy.db_connections import execute_query as eq_ws
        hoy = datetime.now().strftime('%Y.%m.%d')
        resultados = {}

        for voltaje_id, clave in [(1, 'primarias'), (2, 'secundarias'), (3, 'servicio')]:
            res = eq_ws('websigere',
                "EXEC dbo.Webcmg_List_Averias ?, ?, ?, ?, ?, ?, ?, ?, ?",
                [hoy, hoy, '%', '%', '%', '%', str(voltaje_id), '%', 1])
            resultados[clave] = len(res) if res else 0

        return {
            'primarias': resultados['primarias'],
            'secundarias': resultados['secundarias'],
            'servicio': resultados['servicio'],
            'tiu_horas': 0,
            'periodo': 'Hoy',
            'periodo_icono': '⚡'
        }
    except Exception as e:
        logger.error(f"❌ Error Interrupciones: {e}", exc_info=True)
        return {
            'primarias': None, 'secundarias': None, 'servicio': None,
            'tiu_horas': None, 'periodo': 'Hoy', 'periodo_icono': '⚡',
            '_sin_datos': True,
        }


# ════════════════════════════════════════════════════════════════════════════
# ✅ SUBESTACIONES
# ════════════════════════════════════════════════════════════════════════════
@parallel_with_cache('subestaciones_info', timeout=600, query_timeout=15)
def get_subestaciones_info():
    ctx = {}

    try:
        from apps.legacy.db_connections import execute_query as eq_ws

        sql_sp = "EXEC dbo.Webcmg_SubestacionesResumenInst"
        logger.info(f"🔍 Subestaciones via WebSigere SP: {sql_sp}")

        resultados = eq_ws('websigere', sql_sp)

        if resultados and len(resultados) > 0:
            row = resultados[0]

            ex_tran_t = safe_int(row.get('ExTranT'))
            dis_tran_t = safe_int(row.get('DisTranT'))
            ex_s_tran_t = safe_int(row.get('ExSTranT'))
            dis_13_sto = safe_int(row.get('Dis13STo'))
            dis_4_sto = safe_int(row.get('Dis4STo'))

            transmision_total = (ex_tran_t or 0) + (dis_tran_t or 0)
            distribucion_total = (dis_13_sto or 0) + (dis_4_sto or 0) + (ex_s_tran_t or 0)

            ctx = {
                'transmision': transmision_total,
                'distribucion': distribucion_total,
                'total': transmision_total + distribucion_total,
                '_detalle': {
                    'transmision_exclusivas': {'sub': ex_tran_t, 'transf': safe_int(row.get('TfTExT')), 'mva': safe_float(row.get('KvaTExT'))},
                    'transmision_distribucion': {'sub': dis_tran_t, 'transf': safe_int(row.get('TfTDT')), 'mva': safe_float(row.get('KvaTDT'))},
                    'subtrans_exclusivas': {'sub': ex_s_tran_t, 'transf': safe_int(row.get('TfExSTo')), 'mva': safe_float(row.get('KvaExSTo'))},
                    'subtrans_13kv': {'sub': dis_13_sto, 'transf': safe_int(row.get('Tf13DSTo')), 'mva': safe_float(row.get('Kva13DSTo'))},
                    'subtrans_4kv': {'sub': dis_4_sto, 'transf': safe_int(row.get('Tf4DSTo')), 'mva': safe_float(row.get('Kva4DSTo'))},
                },
                '_fuente': 'WebSigere.dbo.Webcmg_SubestacionesResumenInst',
                'periodo': 'Actual',
                'periodo_icono': '🔌'
            }

            logger.info(f"✅ Subestaciones desde WebSigere: Trans={transmision_total}, Dist={distribucion_total}")
            return ctx

    except Exception as e:
        logger.warning(f"⚠️ Error WebSigere subestaciones: {str(e)[:100]}")

    if not ctx:
        if DB.table_exists('Subestaciones'):
            sql = """
            SELECT
                SUM(CASE WHEN TipoSubestacion = 1 AND VoltajeNominal >= 110 THEN 1 ELSE 0 END) as Transmision,
                SUM(CASE WHEN TipoSubestacion IN (0, 2) OR VoltajeNominal < 110 THEN 1 ELSE 0 END) as Distribucion,
                COUNT(*) as Total
            FROM Subestaciones
            """
            r = DB.query(sql, "Subestaciones_Fallback")
            if r and r[0]:
                s = r[0]
                ctx = {
                    'transmision': safe_int(s.get('Transmision')),
                    'distribucion': safe_int(s.get('Distribucion')),
                    'total': safe_int(s.get('Total')),
                    'periodo': 'Actual (fallback)',
                    'periodo_icono': '🔌',
                    '_fuente': 'sigere.Subestaciones (tabla local)'
                }

    return ctx if ctx else None


# ════════════════════════════════════════════════════════════════════════════
# ✅ CIRCUITOS POR NIVEL
# ════════════════════════════════════════════════════════════════════════════
@parallel_with_cache('circuitos_por_nivel', timeout=600, query_timeout=15)
def get_circuitos_por_nivel():
    ctx = {}

    if DB.table_exists('CircuitosTransmision'):
        r = DB.query(
            "SELECT COUNT(*) AS C, COALESCE(SUM(KmsLineas), 0) AS K FROM CircuitosTransmision",
            "Circ_Trans"
        )
        if r and r[0]:
            ctx['transmision'] = {
                'cant': safe_int(r[0].get('C')),
                'km': safe_float(r[0].get('K'), 2),
            }
        else:
            ctx['transmision'] = {'cant': None, 'km': None, '_sin_datos': True}
    else:
        ctx['transmision'] = {'cant': None, 'km': None, '_sin_datos': True}

    if DB.table_exists('CircuitosSubtransmision'):
        r = DB.query(
            "SELECT COUNT(*) as C, COALESCE(SUM(Kmslineas), 0) as K FROM CircuitosSubtransmision",
            "Circ_Subtrans"
        )
        if r and r[0]:
            ctx['subtransmision'] = {
                'cant': safe_int(r[0].get('C')),
                'km': safe_float(r[0].get('K'), 2),
            }

    if DB.table_exists('CircuitosPrimarios'):
        r = DB.query(
            "SELECT COUNT(*) as C, COALESCE(SUM(Kmslineas), 0) as K FROM CircuitosPrimarios",
            "Circ_Prim"
        )
        if r and r[0]:
            ctx['distribucion'] = {
                'cant': safe_int(r[0].get('C')),
                'km': safe_float(r[0].get('K'), 2),
            }

    if DB.table_exists('CircuitosSecundarios'):
        r = DB.query(
            "SELECT COUNT(*) as C, COALESCE(SUM(KmsLineas), 0) as K FROM CircuitosSecundarios",
            "Circ_Sec"
        )
        if r and r[0]:
            ctx['secundarios'] = {
                'cant': safe_int(r[0].get('C')),
                'km': safe_float(r[0].get('K'), 2),
            }

    if DB.table_exists('CircuitosAlumbrado'):
        r = DB.query(
            "SELECT COUNT(*) as C, COALESCE(SUM(KmsLineas), 0) as K FROM CircuitosAlumbrado",
            "Circ_Alum"
        )
        if r and r[0]:
            ctx['alumbrado'] = {
                'cant': safe_int(r[0].get('C')),
                'km': safe_float(r[0].get('K'), 2),
            }

    if ctx:
        ctx['periodo'] = 'Actual'
        ctx['periodo_icono'] = '🔗'

    return ctx if ctx else None


# ════════════════════════════════════════════════════════════════════════════
# ✅ BANCOS Y EQUIPOS
# ════════════════════════════════════════════════════════════════════════════
@parallel_with_cache('bancos_y_equipos', timeout=600, query_timeout=15)
def get_bancos_y_equipos():
    ctx = {}

    try:
        from apps.legacy.db_connections import execute_query as eq_ws

        sql_sp = "EXEC dbo.Webcmg_BancosResumenInst"
        logger.info(f"🔍 Bancos via WebSigere SP: {sql_sp}")

        resultados = eq_ws('websigere', sql_sp)

        if resultados and len(resultados) > 0:
            row = resultados[0]

            total_bancos = safe_int(row.get('TBanco'))
            total_transf = safe_int(row.get('TTran'))
            total_kva = safe_float(row.get('TKva'))

            bancos_excl = safe_int(row.get('TBEx'))
            transf_excl = safe_int(row.get('TTEx'))
            kva_excl = safe_float(row.get('TKvaEx'))

            ctx = {
                'bancos': total_bancos,
                'transformadores': total_transf,
                'capacitores': None,
                'generadores': None,
                'desconectivos_total': None,
                '_detalle': {
                    'total_bancos': total_bancos,
                    'total_transformadores': total_transf,
                    'total_kva': total_kva,
                    'bancos_exclusivos': bancos_excl,
                    'transformadores_exclusivos': transf_excl,
                    'kva_exclusivos': kva_excl,
                },
                '_fuente': 'WebSigere.dbo.Webcmg_BancosResumenInst',
                'periodo': 'Actual',
                'periodo_icono': '⚙️'
            }

            logger.info(f"✅ Bancos desde WebSigere: Bcos={total_bancos}, Transf={total_transf}")
            return ctx

    except Exception as e:
        logger.warning(f"⚠️ Error WebSigere bancos: {str(e)[:100]}")

    if not ctx:
        def get_count(tabla):
            return DB.scalar(f"SELECT COUNT(*) FROM {tabla}", f"Count:{tabla}") if DB.table_exists(tabla) else None

        ctx['bancos'] = safe_int(get_count('BancoTransformadores'))
        ctx['transformadores'] = safe_int(get_count('Transformadores'))

        cap = get_count('BancoCapacitores')
        if cap is None:
            cap = get_count('Capacitores')
        ctx['capacitores'] = safe_int(cap)

        ctx['generadores'] = safe_int(get_count('EquipoGenerador'))
        ctx['desconectivos_total'] = safe_int(get_count('Desconectivos'))

        ctx['periodo'] = 'Actual (fallback)'
        ctx['periodo_icono'] = '⚙️'

    return ctx if any(v is not None for v in ctx.values()) else None


# ════════════════════════════════════════════════════════════════════════════
# ✅ DESCONECTIVOS DETALLE
# ════════════════════════════════════════════════════════════════════════════
@parallel_with_cache('desconectivos_detalle', timeout=600, query_timeout=20)
def get_desconectivos_detalle():
    from apps.dashboard.utils import safe_cached_call

    def _fetch():
        try:
            total = safe_int(DB.scalar(
                "SELECT COUNT(*) FROM dbo.InstalacionDesconectivos WITH (NOLOCK)",
                "Total_InstalacionDesc"
            ))

            sub = safe_int(DB.scalar("""
                SELECT COUNT(*) FROM dbo.InstalacionDesconectivos WITH (NOLOCK)
                WHERE TipoInstalacion LIKE '%Sub%' OR TipoInstalacion LIKE '%SUB%'
            """, "Subestaciones"))

            circ = total - sub
            return {
                'total': total,
                'subestaciones': sub,
                'circuitos': circ,
                'periodo': 'Actual',
                'periodo_icono': '🔧',
            }
        except Exception as e:
            logger.warning(f"desconectivos_detalle: {str(e)[:150]}")
            return None

    return safe_cached_call(
        'desconectivos_detalle_v4', _fetch,
        ttl=600, stale_ttl=86400,
        default={'total': 0, 'subestaciones': 0, 'circuitos': 0,
                 'periodo': 'Sin datos', 'periodo_icono': '🔧'},
    )


# ════════════════════════════════════════════════════════════════════════════
# ✅ DATOS DEL AÑO
# ════════════════════════════════════════════════════════════════════════════
@parallel_with_cache('datos_anio_actual', timeout=300, query_timeout=25)
def get_datos_anio_actual(anio):
    ctx = {'transf': None, 'tiu': None, 'perdidas': None}

    # ── 1. PÉRDIDAS ──
    ctx['perdidas'] = {
        'plan': None,
        'real': None,
        'periodo': None,
        'periodo_antiguo': False,
        'dif_porcentaje': None,
        '_link': '/dashboard/detalle/balance-plan/',
        'periodo_icono': '📉',
    }

    try:
        from apps.legacy.db_connections import execute_query as eq_ws

        anio_actual = datetime.now().year
        mes_actual = datetime.now().month

        r_web = eq_ws(
            'websigere',
            f"EXEC dbo.Web_BalancePerd_Plan {anio_actual}, {mes_actual}"
        )

        if r_web:
            for row in r_web:
                nombre = str(row.get('nombre', '') or '').upper()
                prov = str(row.get('Prov', '') or '').upper()
                es_provincial = 'PROV' in prov or 'PROV' in nombre

                if not es_provincial:
                    continue

                plan_val = safe_float(row.get('TPlan') or row.get('Planes'))
                real_val = safe_float(row.get('TPorc') or row.get('Porc'))

                if plan_val:
                    ctx['perdidas']['plan'] = round(plan_val, 2)
                if real_val:
                    ctx['perdidas']['real'] = round(real_val, 2)
                    ctx['perdidas']['periodo'] = f"{mes_actual:02d}/{anio_actual}"
                break

            if ctx['perdidas']['real'] is not None:
                logger.info("✅ Pérdidas (%02d/%d): real=%s%% plan=%s",
                            mes_actual, anio_actual,
                            ctx['perdidas']['real'], ctx['perdidas']['plan'])
    except Exception as e:
        logger.warning("SP Web_BalancePerd_Plan falló: %s", str(e)[:100])

    if ctx['perdidas']['real'] is None and DB.table_exists('MES_BalancePor_CtoPrimario'):
        try:
            ultimo = DB.query("""
                SELECT TOP 1 anno, mes
                FROM dbo.MES_BalancePor_CtoPrimario WITH (NOLOCK)
                WHERE pPorcPCtoDistribucion IS NOT NULL
                  AND pPorcPCtoDistribucion > 0
                GROUP BY anno, mes
                HAVING COUNT(*) >= 10
                ORDER BY anno DESC, mes DESC
            """, "UltimoPeriodo")

            if ultimo:
                periodo_anio = ultimo[0].get('anno')
                periodo_mes = ultimo[0].get('mes')
                anios_dif = datetime.now().year - int(periodo_anio)

                if anios_dif >= 1:
                    logger.warning(
                        "⚠️ Pérdidas: tabla local desactualizada (%s/%s, %d años).",
                        periodo_mes, periodo_anio, anios_dif,
                    )
                    ctx['perdidas']['_desactualizado_desde'] = (
                        f"{periodo_mes:02d}/{periodo_anio}"
                    )
                else:
                    r_perd = DB.query(f"""
                        SELECT AVG(CAST(pPorcPCtoDistribucion AS FLOAT)) AS RealVal
                        FROM dbo.MES_BalancePor_CtoPrimario WITH (NOLOCK)
                        WHERE anno = {periodo_anio} AND mes = {periodo_mes}
                    """, "PerdidasReal")

                    if r_perd and r_perd[0].get('RealVal'):
                        real_val = safe_float(r_perd[0]['RealVal'])
                        ctx['perdidas']['real'] = round(real_val, 2)
                        ctx['perdidas']['periodo'] = f"{periodo_mes:02d}/{periodo_anio}"
                        logger.info("✅ Pérdidas (%s/%s): %.2f%%",
                                    periodo_mes, periodo_anio, real_val)
        except Exception as e:
            logger.warning("Pérdidas tabla local: %s", str(e)[:100])

    if ctx['perdidas']['plan'] is not None and ctx['perdidas']['real'] is not None:
        ctx['perdidas']['dif_porcentaje'] = round(
            ctx['perdidas']['real'] - ctx['perdidas']['plan'], 2
        )

    # ── 2. TIU ──
    tiu_encontrado = False

    def _fetch_tiu():
        try:
            from apps.legacy.db_connections import execute_query as eq_websigere
            mes_actual = datetime.now().month
            r_tiu = eq_websigere('websigere', f"EXEC dbo.Webcmg_TiuPlan {mes_actual}")
            if r_tiu and len(r_tiu) > 0:
                row = r_tiu[0]
                plan_acu = safe_float(row.get('PlanAcuP'))
                real_acu = safe_float(row.get('RealAcuP'))
                if real_acu is not None:
                    return {
                        'plan': round(plan_acu, 2) if plan_acu else None,
                        'real': round(real_acu, 2),
                        'diferencia': round(plan_acu - real_acu, 2) if plan_acu else None,
                        'plan_mes_minutos': safe_float(row.get('PlanMesP')),
                        'real_mes_minutos': safe_float(row.get('RealMesP')),
                        'porcentaje_mes': safe_float(row.get('PorcMesP')),
                        '_link': '/legacy/tiu/?mes=actual',
                        'periodo': 'Mes Actual (Acumulado)',
                        'periodo_icono': '⏱️',
                        '_fuente': 'WebSigere.dbo.Webcmg_TiuPlan',
                    }
        except Exception as e:
            err = str(e)
            if '8134' not in err and 'división' not in err.lower():
                logger.warning("TIU: %s", err[:100])
        return None

    from apps.dashboard.utils import safe_cached_call
    tiu_data = safe_cached_call(
        'datos_anio:tiu', _fetch_tiu,
        ttl=600, stale_ttl=86400, default=None,
    )
    if tiu_data is not None:
        ctx['tiu'] = tiu_data
        tiu_encontrado = True

    if not tiu_encontrado and DB.table_exists('TIU_DNC'):
        try:
            cols_check = DB.query("""
                SELECT COLUMN_NAME
                FROM INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_NAME = 'TIU_DNC'
                ORDER BY ORDINAL_POSITION
            """, "TIU_Columnas")

            columnas_reales = [c['COLUMN_NAME'] for c in cols_check] if cols_check else []

            col_sec = 'tiu_secundario' if 'tiu_secundario' in columnas_reales else None
            col_serv = 'tiu_servicio' if 'tiu_servicio' in columnas_reales else None

            if not col_sec:
                for c in columnas_reales:
                    if 'secundar' in c.lower() or 'sec' in c.lower():
                        col_sec = c
                        break

            if not col_serv:
                for c in columnas_reales:
                    if 'servic' in c.lower():
                        col_serv = c
                        break

            select_cols = []
            if col_sec:
                select_cols.append(f"ISNULL(SUM([{col_sec}]), 0) as TotalSec")
            if col_serv:
                select_cols.append(f"ISNULL(SUM([{col_serv}]), 0) as TotalServ")
            select_cols.append("COUNT(*) as TotalReg")

            sql_fallback = f"""
            SELECT {', '.join(select_cols)}
            FROM TIU_DNC
            WHERE ano = {anio} AND mes = MONTH(GETDATE())
            """

            r_fallback = DB.query(sql_fallback, "TIU_Fallback_DNC")

            if r_fallback and r_fallback[0]:
                row = r_fallback[0]
                total_sec = safe_float(row.get('TotalSec', 0))
                total_serv = safe_float(row.get('TotalServ', 0))
                total_min = total_sec + total_serv
                total_horas = round(total_min / 60, 2) if total_min else 0

                ctx['tiu'] = {
                    'plan': None,
                    'real': total_horas,
                    'diferencia': None,
                    'total_minutos': round(total_min, 2),
                    '_link': '/legacy/tiu/?mes=actual',
                    'periodo': 'Mes Actual',
                    'periodo_icono': '⏱️',
                    '_fuente': 'sigere.TIU_DNC (fallback)',
                    '_nota': 'Diferente al ASP (usa WebSigere)',
                }
                tiu_encontrado = True
                logger.info("✅ TIU fallback: %sh", total_horas)
        except Exception as e:
            logger.error("❌ Error TIU fallback: %s", e)

    # ── 3. TRANSFORMADORES DAÑADOS ──
    try:
        from apps.ctos_info import get_transformadores_danados_resumen

        resumen_td = get_transformadores_danados_resumen(anio)
        fuente_str = str(resumen_td.get('fuente', '') or '')
        fuente_ok = bool(
            fuente_str
            and not fuente_str.startswith('Error')
            and not fuente_str.startswith('Sin')
        )

        if fuente_ok:
            ctx['transf'] = {
                'plan': resumen_td.get('plan'),
                'real': resumen_td.get('real'),
                'prob': resumen_td.get('prob'),
                '_link': '/dashboard/detalle/transf-danados/',
                '_fuente': fuente_str,
            }
            logger.info(
                "✅ Transformadores dañados (%d): real=%d, prob=%d, fuente=%s",
                anio, resumen_td.get('real', 0),
                resumen_td.get('prob', 0), fuente_str,
            )
        else:
            logger.warning(
                "⚠️ Transformadores dañados: fuente inválida (%s).",
                fuente_str or 'sin fuente',
            )
    except Exception as e:
        logger.warning("Transformadores dañados (ctos_info): %s", str(e)[:120])

    return ctx if any(v is not None for v in ctx.values()) else None


# ════════════════════════════════════════════════════════════════════════════
# ✅ PROBLEMAS DESCONECTIVOS (FIX #3 — filtrar defectos por desconectivos)
# ════════════════════════════════════════════════════════════════════════════
@parallel_with_cache('problemas_desconectivos', timeout=300, query_timeout=15)
def get_problemas_desconectivos():
    from apps.dashboard.utils import safe_cached_call

    def _safe_count(sql, label):
        try:
            val = DB.scalar(sql, label)
            return safe_int(val) if val is not None else None
        except Exception as e:
            logger.warning("%s falló: %s", label, str(e)[:100])
            return None

    def _fetch():
        # ── Pasados de fecha ──
        pasados = _safe_count("""
            SELECT COUNT(*) FROM dbo.InstalacionDesconectivos WITH (NOLOCK)
            WHERE EstadoOperativo IS NOT NULL AND EstadoOperativo != 'O'
        """, "Pasados")

        # ── Defectos SOLO de desconectivos ──
        defectos = _safe_count("""
            SELECT COUNT(*) FROM dbo.Defectos d WITH (NOLOCK)
            WHERE d.Cancelado = 0
              AND d.Instalacion IN (
                  SELECT Codigo FROM dbo.InstalacionDesconectivos WITH (NOLOCK)
              )
        """, "DefectosDesc")

        # Fallback si el JOIN no devuelve nada — devolver None para mostrar '—'
        if defectos == 0:
            total_def = _safe_count("""
                SELECT COUNT(*) FROM dbo.Defectos WITH (NOLOCK) WHERE Cancelado = 0
            """, "TotalDefectos")
            if total_def and total_def > 0:
                logger.warning(
                    "Defectos de desconectivos = 0, pero hay %d defectos totales. "
                    "El JOIN Instalacion ↔ Codigo no cruzó. Se marca '—'.",
                    total_def,
                )
                defectos = None

        total = _safe_count("""
            SELECT COUNT(*) FROM dbo.InstalacionDesconectivos WITH (NOLOCK)
        """, "Total")

        recerradores = _safe_count("""
            SELECT COUNT(*) FROM dbo.InstalacionDesconectivos WITH (NOLOCK)
            WHERE (Funcion LIKE '%Recerrador%' OR TipoInstalacion LIKE '%Recerrador%')
              AND EstadoOperativo IS NOT NULL
              AND EstadoOperativo != 'O'
        """, "RecerradoresProblema")

        alto_tierra = None

        return {
            'pasados_fecha': pasados,
            'alto_tierra':   alto_tierra,
            'defectos':      defectos,
            'recerradores':  recerradores,
            'total':         total,
            'periodo':       'Total acumulado',
            'periodo_icono': '⚠️',
        }

    return safe_cached_call(
        'prob_descon_v6', _fetch,
        ttl=600, stale_ttl=86400,
        default={
            'pasados_fecha': None, 'alto_tierra': None, 'defectos': None,
            'recerradores': None, 'total': None,
            'periodo': 'Sin datos', 'periodo_icono': '⚠️',
        },
    )


# ════════════════════════════════════════════════════════════════════════════
# ✅ N.T. Y EQUIPOS FS
# ════════════════════════════════════════════════════════════════════════════
@parallel_with_cache('nt_y_equipos_fs', timeout=300, query_timeout=15)
def get_nt_y_equipos_fs():
    ctx = {
        'nt': {'emitidos': None, 'pendientes': None, 'resueltos': None,
               'periodo': 'Últimos 7 días', 'periodo_icono': '📋'},
        'equipos_fs': {'emitidos': None, 'pendientes': None, 'resueltos': None,
                       'periodo': 'Últimos 7 días', 'periodo_icono': '🔧'},
    }

    try:
        from apps.legacy.db_connections import execute_query as eq_ws

        nt_data = {'emitidos': None, 'pendientes': None, 'resueltos': None}

        try:
            res_emitidos = eq_ws('websigere',
                "EXEC dbo.Webcmg_NTListado ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?",
                ['%', '%', '%', '%', '%', '%',
                 (datetime.now() - timedelta(days=7)).strftime('%d/%m/%Y'),
                 datetime.now().strftime('%d/%m/%Y'), '1', '%', '%'])
            nt_data['emitidos'] = len(res_emitidos) if res_emitidos else 0
        except Exception:
            nt_data['emitidos'] = None

        try:
            res_pend = eq_ws('websigere', "EXEC dbo.Webcmg_NTResumenPendientes")
            nt_data['pendientes'] = sum(
                safe_int(r.get('Pendientes')) for r in (res_pend or [])
            )
        except Exception:
            nt_data['pendientes'] = None

        try:
            res_resueltos = eq_ws('websigere',
                "EXEC dbo.Webcmg_NTListado ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?",
                ['%', '%', '%', '%', '%', '%',
                 (datetime.now() - timedelta(days=7)).strftime('%d/%m/%Y'),
                 datetime.now().strftime('%d/%m/%Y'), '2', '%', '%'])
            nt_data['resueltos'] = len(res_resueltos) if res_resueltos else 0
        except Exception:
            nt_data['resueltos'] = None

        ctx['nt'] = {
            'emitidos': nt_data['emitidos'],
            'pendientes': nt_data['pendientes'],
            'resueltos': nt_data['resueltos'],
            'periodo': 'Últimos 7 días',
            'periodo_icono': '📋',
        }

        try:
            res_eq = eq_ws('websigere', "EXEC dbo.Webcmg_NTEqPendientes")
            if res_eq and len(res_eq) > 0:
                ctx['equipos_fs'] = {
                    'emitidos': 0,
                    'pendientes': safe_int(res_eq[0].get('Pendientes')),
                    'resueltos': 0,
                    'periodo': 'Últimos 7 días',
                    'periodo_icono': '🔧',
                }
            else:
                ctx['equipos_fs'] = {
                    'emitidos': None, 'pendientes': None, 'resueltos': None,
                    'periodo': 'Últimos 7 días', 'periodo_icono': '🔧',
                }
        except Exception:
            ctx['equipos_fs'] = {
                'emitidos': None, 'pendientes': None, 'resueltos': None,
                'periodo': 'Últimos 7 días', 'periodo_icono': '🔧',
            }

        return ctx
    except Exception as e:
        logger.error(f"❌ Error NT/Equipos: {e}", exc_info=True)
        return ctx


# ════════════════════════════════════════════════════════════════════════════
# ✅ VÍAS LIBRES Y PERMISOS
# ════════════════════════════════════════════════════════════════════════════
@parallel_with_cache('vias_libres_permisos', timeout=300, query_timeout=15)
def get_vias_libres_permisos():
    ctx = {
        'vias_libres': {
            'planificadas': None, 'concedidas': None, 'canceladas': None,
            'periodo': 'Hoy', 'periodo_icono': '🛣️',
        },
        'permisos': {
            'planificados': None, 'concedidos': None, 'canceladas': None,
            'periodo': 'Hoy', 'periodo_icono': '📝',
        },
    }

    try:
        from apps.legacy.db_connections import execute_query as eq_ws
        hoy = datetime.now()
        fecha_hoy = hoy.strftime('%d/%m/%Y')
        dia = hoy.strftime('%d')
        mes = hoy.strftime('%m')

        planificadas = concedidas = canceladas = None

        try:
            res_vl_plan = eq_ws('websigere',
                "EXEC dbo.Webcmg_ViasLibresSolicitadas ?, ?, ?, ?, ?, ?",
                [fecha_hoy, fecha_hoy, '%', '%', '%', '%'])
            planificadas = len(res_vl_plan) if res_vl_plan else 0
            canceladas = len([r for r in (res_vl_plan or [])
                              if safe_int(r.get('Estado')) == 11])
        except Exception as e:
            logger.warning(f"VíasLibresSolicitadas falló: {str(e)[:100]}")

        try:
            res_vl_conc = eq_ws('websigere',
                "EXEC dbo.Webcmg_ViasLibres ?, ?, ?, ?, ?, ?, ?",
                [mes, dia, '%', '%', '%', '%', '%'])
            concedidas = len([r for r in (res_vl_conc or [])
                              if safe_int(r.get('Estado')) == 3])
        except Exception as e:
            logger.warning(f"ViasLibres falló: {str(e)[:100]}")

        ctx['vias_libres'] = {
            'planificadas': planificadas,
            'concedidas': concedidas,
            'canceladas': canceladas,
            'periodo': 'Hoy',
            'periodo_icono': '🛣️',
        }

        perm_planificados = perm_concedidos = perm_cancelados = None

        try:
            res_perm_plan = eq_ws('websigere',
                "EXEC dbo.Webcmg_PermisoSolicitados ?, ?, ?, ?, ?, ?",
                [fecha_hoy, '%', '%', '%', '%', '%'])
            perm_planificados = len(res_perm_plan) if res_perm_plan else 0
            perm_cancelados = len([r for r in (res_perm_plan or [])
                                   if safe_int(r.get('Estado')) == 11])
        except Exception as e:
            logger.warning(f"PermisoSolicitados falló: {str(e)[:100]}")

        try:
            res_perm_conc = eq_ws('websigere',
                "EXEC dbo.Webcmg_Permisos ?, ?, ?, ?, ?, ?, ?, ?",
                [mes, dia, '%', '%', '%', '%', '%', '%'])
            perm_concedidos = len([r for r in (res_perm_conc or [])
                                   if safe_int(r.get('Estado')) == 3])
        except Exception as e:
            logger.warning(f"Permisos falló: {str(e)[:100]}")

        ctx['permisos'] = {
            'planificados': perm_planificados,
            'concedidos': perm_concedidos,
            'canceladas': perm_cancelados,
            'periodo': 'Hoy',
            'periodo_icono': '📝',
        }

        return ctx
    except Exception as e:
        logger.error(f"❌ Error Vías/Permisos: {e}", exc_info=True)
        return ctx


# ════════════════════════════════════════════════════════════════════════════
# ✅ DIP REMODELACIÓN
# ════════════════════════════════════════════════════════════════════════════
@parallel_with_cache('dip_remodelacion', timeout=300, query_timeout=10)
def get_dip_remodelacion():
    if not DB.table_exists('InvAccionesMejorasRealizadas'):
        return {
            'acciones': None, 'acciones_totales': None,
            'reportes_obe': None, 'pendientes': None,
            'periodo': 'Sin datos', 'periodo_icono': '📊',
            '_link': '/legacy/dip/', '_sin_datos': True,
        }

    try:
        total = DB.scalar(
            "SELECT COUNT(*) as Total FROM InvAccionesMejorasRealizadas",
            "DIP_Total"
        )

        if total is not None and total > 0:
            return {
                'acciones': min(safe_int(total), 100),
                'acciones_totales': safe_int(total),
                'reportes_obe': None, 'pendientes': None,
                'periodo': 'Total registros', 'periodo_icono': '📊',
                '_link': '/legacy/dip/',
            }
    except Exception as e:
        logger.warning(f"⚠️ Error DIP: {e}")

    return {
        'acciones': None, 'acciones_totales': None,
        'reportes_obe': None, 'pendientes': None,
        'periodo': 'Sin datos', 'periodo_icono': '📊',
        '_link': '/legacy/dip/', '_sin_datos': True,
    }


# ════════════════════════════════════════════════════════════════════════════
# ✅ STATS MÓDULOS
# ════════════════════════════════════════════════════════════════════════════
@parallel_with_cache('stats_switching', timeout=300, query_timeout=30)
def get_stats_switching():
    from apps.dashboard.utils import safe_cached_call

    def _fetch():
        stats = {'bancos_abiertos': 0, 'desconectivos_anormales': 0,
                 'problemas_malla': 0, 'manipulaciones_hoy': 0}
        try:
            r = execute_query('websigere', "EXEC dbo.Web_SW_Listado_Bancos")
            if r:
                stats['bancos_abiertos'] = len(r)
        except Exception:
            pass
        try:
            r = execute_query('websigere', "EXEC dbo.Web_SW_Listado_Desconectivos")
            if r:
                stats['desconectivos_anormales'] = len(r)
        except Exception:
            pass
        try:
            r = execute_query('websigere', "EXEC dbo.Web_SW_Listado_Malla")
            if r:
                stats['problemas_malla'] = sum(1 for x in r if x.get('Cantidad', 0) > 0)
        except Exception:
            pass
        try:
            q = """
                SELECT COUNT(*) as total
                FROM dbo.BloquesManip b WITH (NOLOCK)
                INNER JOIN dbo.manipulaciones m WITH (NOLOCK) ON b.Id_Bloque = m.Id_Bloque
                WHERE b.Tipo = 13
                AND CAST(m.HoraFecha AS DATE) = CAST(GETDATE() AS DATE)
            """
            r = execute_query('sigere', q)
            if r and r[0]:
                stats['manipulaciones_hoy'] = r[0].get('total', 0) or 0
        except Exception:
            pass
        return stats

    return safe_cached_call(
        'stats_switching_v2', _fetch,
        ttl=180, stale_ttl=86400,
        default={'bancos_abiertos': 0, 'desconectivos_anormales': 0,
                 'problemas_malla': 0, 'manipulaciones_hoy': 0},
    )


@parallel_with_cache('stats_generacion', timeout=300, query_timeout=20)
def get_stats_generacion():
    from apps.dashboard.utils import safe_cached_call

    def _fetch():
        stats = {'mw_disponibles': 0, 'mw_sincronizados': 0,
                 'mw_averia': 0, 'mw_mantenimiento': 0,
                 'maquinas_disponibles': 0, 'maquinas_sincronizadas': 0,
                 'maquinas_averia': 0, 'maquinas_mantenimiento': 0}
        try:
            r = execute_query('websigere', "EXEC dbo.Web_Gen_MW_Total")
            if r and r[0]:
                row = r[0]
                stats['mw_disponibles'] = round(float(row.get('Disp', 0) or 0), 2)
                stats['mw_sincronizados'] = round(float(row.get('Sinc', 0) or 0), 2)
                stats['mw_averia'] = round(float(row.get('Aver', 0) or 0), 2)
                stats['mw_mantenimiento'] = round(float(row.get('Mtto', 0) or 0), 2)
        except Exception:
            pass
        try:
            r = execute_query('websigere', "EXEC dbo.Web_Gen_Maquinas")
            if r and r[0]:
                row = r[0]
                stats['maquinas_disponibles'] = int(row.get('Disp', 0) or 0)
                stats['maquinas_sincronizadas'] = int(row.get('Sinc', 0) or 0)
                stats['maquinas_averia'] = int(row.get('Aver', 0) or 0)
                stats['maquinas_mantenimiento'] = int(row.get('Mtto', 0) or 0)
        except Exception:
            pass
        return stats

    return safe_cached_call(
        'stats_generacion_v2', _fetch,
        ttl=300, stale_ttl=86400,
        default={'mw_disponibles': 0, 'mw_sincronizados': 0, 'mw_averia': 0,
                 'mw_mantenimiento': 0, 'maquinas_disponibles': 0,
                 'maquinas_sincronizadas': 0, 'maquinas_averia': 0,
                 'maquinas_mantenimiento': 0},
    )


@parallel_with_cache('stats_apagon', timeout=300, query_timeout=20)
def get_stats_apagon():
    from apps.ctos_info import get_codigos_circuitos_13, _obtener_clientes_subsistema_v2
    from apps.dashboard.utils import safe_cached_call

    codigos = get_codigos_circuitos_13()
    default = {
        'abiertos': 0, 'cerrados': 0, 'clientes_abiertos': 0,
        'total_circuitos': len(codigos),
    }

    def _fetch():
        stats = {
            'abiertos': 0, 'cerrados': 0, 'clientes_abiertos': 0,
            'total_circuitos': len(codigos),
        }
        formatted = ",".join([f"'{c}'" for c in codigos])

        q_malla = f"""
            SELECT Energizada, COUNT(*) as cantidad
            FROM MallaSecciones WITH (NOLOCK)
            WHERE Alimentador IN ({formatted})
            GROUP BY Energizada
        """
        res = execute_query('sigere', q_malla) or []
        for row in res:
            val = row.get('Energizada')
            cant = row.get('cantidad', 0)
            if val is False or val == 0 or (isinstance(val, str) and val.upper() == 'FALSE'):
                stats['abiertos'] += cant
            elif val is True or val == 1 or (isinstance(val, str) and val.upper() == 'TRUE'):
                stats['cerrados'] += cant

        q_abiertos = f"""
            SELECT DISTINCT Alimentador
            FROM MallaSecciones WITH (NOLOCK)
            WHERE Alimentador IN ({formatted})
            AND (Energizada = 0 OR Energizada = 'FALSE' OR Energizada IS NULL)
        """
        res_ab = execute_query('sigere', q_abiertos) or []
        cods_ab = list(set([
            str(r.get('Alimentador')).strip().upper()
            for r in res_ab if r.get('Alimentador')
        ]))
        if cods_ab:
            try:
                mapa = _obtener_clientes_subsistema_v2(cods_ab)
                stats['clientes_abiertos'] = sum(mapa.values())
            except Exception as e:
                logger.warning(f"Clientes apagón: {e}")

        return stats

    return safe_cached_call(
        'stats_apagon_v2', _fetch,
        ttl=180, stale_ttl=86400, default=default,
    )


@parallel_with_cache('stats_informes', timeout=1800, query_timeout=25)
def get_stats_informes():
    stats = {
        'clientes_afectados': 0,
        'circuitos_afectados': 0,
        'tiempo_promedio': '00:00',
        'total_circuitos': 0,
    }

    try:
        from datetime import timedelta
        fecha_ayer = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')

        from apps.ctos_info import _obtener_datos_cuadro_mando
        data, total, *_ = _obtener_datos_cuadro_mando(fecha_ayer, modo='diario')

        if total:
            stats['clientes_afectados'] = total.get('cli_af', 0)
            stats['circuitos_afectados'] = total.get('cir_af', 0)
            stats['tiempo_promedio'] = total.get('tiempo_str', '00:00')
            stats['total_circuitos'] = total.get('cant_circuitos_total', 0)

    except Exception as e:
        logger.error(f"Error stats informes: {e}")

    return stats


@parallel_with_cache('datos_tiu', timeout=300, query_timeout=10)
def get_datos_tiu():
    try:
        mes_actual = datetime.now().month

        try:
            data = execute_query('websigere', f"EXEC dbo.Webcmg_TiuPlan {mes_actual}")
        except Exception as sp_error:
            error_msg = str(sp_error)
            if '8134' in error_msg or 'división entre cero' in error_msg.lower():
                logger.debug(f"TIU: Sin datos para mes {mes_actual}")
                return {
                    'plan_mes': 0, 'real_mes': 0, 'plan_acum': 0,
                    'real_acum': 0, 'diferencia': 0, 'mes': mes_actual,
                    'sin_datos': True,
                }
            raise sp_error

        if data and len(data) > 0:
            row = data[0]
            plan_mes = safe_float(row.get('PlanMesP'))
            real_mes = safe_float(row.get('RealMesP'))
            plan_acum = safe_float(row.get('PlanAcuP'))
            real_acum = safe_float(row.get('RealAcuP'))

            return {
                'plan_mes': plan_mes,
                'real_mes': real_mes,
                'plan_acum': plan_acum,
                'real_acum': real_acum,
                'diferencia': round(plan_acum - real_acum, 2) if plan_acum and real_acum else 0,
                'mes': mes_actual,
                'sin_datos': False,
            }
    except Exception as e:
        if '8134' not in str(e) and 'división' not in str(e).lower():
            logger.error(f"Error inesperado en get_datos_tiu: {e}")

    return {
        'plan_mes': 0, 'real_mes': 0, 'plan_acum': 0, 'real_acum': 0,
        'diferencia': 0, 'mes': datetime.now().month, 'sin_datos': True,
    }


def get_datos_funcionamiento_linea():
    datos = {'interrupciones_mes': 0, 'interrupciones_acum': 0, 'tiempo_total_mes': 0}
    try:
        mes_actual = datetime.now().month
        data_mes = execute_query('websigere', f"EXEC dbo.Webcmg_FuncLineaMes '{mes_actual}'")
        if data_mes:
            datos['interrupciones_mes'] = sum(row.get('Total', 0) or 0 for row in data_mes)

        data_acum = execute_query('websigere', f"EXEC dbo.Webcmg_FuncLineaMesAcu '{mes_actual}'")
        if data_acum:
            datos['interrupciones_acum'] = sum(row.get('Total', 0) or 0 for row in data_acum)
    except Exception as e:
        logger.error(f"Error obteniendo datos Funcionamiento Línea: {e}")
    return datos


def get_datos_desconectivos():
    datos = {'total_interruptores': 0, 'total_recerradores': 0, 'mediciones_caducadas': 0}
    try:
        data = execute_query('websigere', "EXEC dbo.Webcmg_DesconectivosResumenInst 'Interruptor de Aire'")
        if data and len(data) > 0:
            total_row = data[-1] if len(data) > 1 else data[0]
            datos['total_interruptores'] = total_row.get('Total', 0) or 0

        data_rec = execute_query('websigere', "EXEC dbo.Webcmg_DesconectivosResumenInst 'Recerrador'")
        if data_rec and len(data_rec) > 0:
            total_row = data_rec[-1] if len(data_rec) > 1 else data_rec[0]
            datos['total_recerradores'] = total_row.get('Total', 0) or 0

        data_med = execute_query('websigere', "EXEC dbo.Webcmg_DesconectivosMedTierra '%', '%'")
        if data_med:
            datos['mediciones_caducadas'] = len(data_med)

    except Exception as e:
        logger.error(f"Error obteniendo datos Desconectivos: {e}")
    return datos


# ════════════════════════════════════════════════════════════════════════════
# ✅ DEMANDA — FIX #1: recursión infinita eliminada, breaker, cache 3 niveles
# ════════════════════════════════════════════════════════════════════════════
_DEMANDA_L1 = {'data': None, 'ts': 0}
_DEMANDA_L1_LOCK = _threading.Lock()
_DEMANDA_L1_TTL = 600

_DEMANDA_REFRESHING = False
_DEMANDA_REFRESH_LOCK = _threading.Lock()

# Circuit breakers (evitan martillar SPs caídos)
_BREAKER_REAL_KEY = 'demanda:real_failure'
_BREAKER_REAL_TTL = 60
_BREAKER_PRON_KEY = 'demanda:pron_failure'
_BREAKER_PRON_TTL = 120
_BREAKER_FP_KEY   = 'demanda:fp_failure'
_BREAKER_FP_TTL   = 300


def _get_demanda_l1():
    with _DEMANDA_L1_LOCK:
        if _DEMANDA_L1['data'] and (_time.time() - _DEMANDA_L1['ts']) < _DEMANDA_L1_TTL:
            return _DEMANDA_L1['data']
    return None


def _set_demanda_l1(data):
    with _DEMANDA_L1_LOCK:
        _DEMANDA_L1['data'] = data
        _DEMANDA_L1['ts'] = _time.time()


def _ejecutar_sp_timeout(db, sql, seg):
    """Timeout REAL: no espera al hilo huérfano al salir."""
    ex = _cf.ThreadPoolExecutor(max_workers=1)
    fut = ex.submit(execute_query, db, sql)
    try:
        result = fut.result(timeout=seg)
        ex.shutdown(wait=True)
        return result
    except _cf.TimeoutError:
        logger.warning(f"⏱️ SP timeout ({seg}s): {sql[:60]}")
        fut.cancel()
        ex.shutdown(wait=False)
        return None
    except Exception as e:
        logger.warning(f"SP falló: {str(e)[:100]}")
        fut.cancel()
        ex.shutdown(wait=False)
        return None


def _norm_key(k):
    return (str(k).lower().replace('-', '').replace('_', '')
            .replace(' ', '').replace('.', ''))


def _leer_col(row, *variantes):
    if not row:
        return None
    norm = {_norm_key(k): v for k, v in row.items()}
    for v in variantes:
        key = _norm_key(v)
        if key in norm and norm[key] is not None:
            return norm[key]
    return None


def _fetch_demanda_data():
    """Hace los 3 SPs con timeouts cortos + breakers. Máx ~30s total."""
    from django.core.cache import cache as _cache

    fecha_hoy = datetime.now().strftime('%Y.%m.%d')

    # ── DEMANDA REAL ──
    def _fetch_real():
        try:
            if _cache.get(_BREAKER_REAL_KEY):
                logger.debug("Demanda real: breaker activo, saltar SP")
                return None
        except Exception:
            pass

        data = _ejecutar_sp_timeout(
            'websigere',
            f"EXEC dbo.webHO_RealDemanda '{fecha_hoy}'",
            25,
        )
        if not data:
            try:
                _cache.set(_BREAKER_REAL_KEY, True, _BREAKER_REAL_TTL)
            except Exception:
                pass
            return None

        try:
            _cache.delete(_BREAKER_REAL_KEY)
        except Exception:
            pass

        valores = []
        for row in data:
            v = _leer_col(row, 'Prov', 'PROVINCIA', 'Provincia')
            try:
                v = float(v or 0)
            except (ValueError, TypeError):
                v = 0.0
            if v > 0:
                valores.append({
                    'valor': v,
                    'hg220': float(_leer_col(row, 'HG220', 'HG_220', 'hg220') or 0),
                    'holguin': float(_leer_col(row, 'HG13', 'HG_13', 'hg13') or 0),
                    'moa': float(_leer_col(row, 'Moa', 'MOA') or 0),
                })
        if not valores:
            return None
        max_v = max(valores, key=lambda x: x['valor'])
        ultimas_3 = valores[-3:] if len(valores) >= 3 else valores
        prom = sum(v['valor'] for v in ultimas_3) / len(ultimas_3)
        ult = valores[-1]
        return {
            'demanda_total': round(prom, 2),
            'pico_hoy': round(max_v['valor'], 2),
            'hg220': round(ult['hg220'], 2),
            'holguin': round(ult['holguin'], 2),
            'moa': round(ult['moa'], 2),
        }

    # ── PRONÓSTICO ──
    def _fetch_pron():
        try:
            if _cache.get(_BREAKER_PRON_KEY):
                logger.debug("Pronóstico: breaker activo")
                return None
        except Exception:
            pass

        data = _ejecutar_sp_timeout(
            'websigere',
            f"EXEC dbo.webHO_PronosticoDemanda '{fecha_hoy}'",
            25,
        )
        if not data:
            logger.warning("Pronóstico: SP sin datos — cooldown 120s")
            try:
                _cache.set(_BREAKER_PRON_KEY, True, _BREAKER_PRON_TTL)
            except Exception:
                pass
            return None

        try:
            _cache.delete(_BREAKER_PRON_KEY)
        except Exception:
            pass

        # DEBUG: ver la primera fila para ajustar nombres de columna
        try:
            logger.info("Pronóstico raw[0]: %s", dict(data[0]) if data else 'vacío')
        except Exception:
            pass

        vals = []
        for row in data:
            v = _leer_col(row, 'Prov', 'PROVINCIA', 'Provincia')
            try:
                v = float(v or 0)
            except (ValueError, TypeError):
                v = 0.0
            if v > 0:
                vals.append(v)
        return round(sum(vals) / len(vals), 2) if vals else None

    # ── FACTOR POTENCIA ──
    def _fetch_fp():
        try:
            if _cache.get(_BREAKER_FP_KEY):
                return None
        except Exception:
            pass

        data = _ejecutar_sp_timeout(
            'sigere',
            """
            SELECT TOP 1
                YEAR(Fecha) AS anio,
                MONTH(Fecha) AS mes,
                AVG(CAST(PowerFactor AS FLOAT)) AS FP_Promedio
            FROM dbo.ImpMensuales_Nulec WITH (NOLOCK)
            WHERE PowerFactor IS NOT NULL AND PowerFactor > 0.5
            GROUP BY YEAR(Fecha), MONTH(Fecha)
            ORDER BY anio DESC, mes DESC
            """,
            15,
        )
        if data and data[0].get('FP_Promedio'):
            fp = float(data[0]['FP_Promedio'])
            if fp > 0:
                try:
                    _cache.delete(_BREAKER_FP_KEY)
                except Exception:
                    pass
                return {
                    'valor': round(fp, 2),
                    'periodo': f"{data[0]['mes']:02d}/{data[0]['anio']}",
                }

        try:
            _cache.set(_BREAKER_FP_KEY, True, _BREAKER_FP_TTL)
        except Exception:
            pass
        return None

    # ── Ejecutar los 3 en paralelo SIN `with` (evita shutdown wait) ──
    ex = _cf.ThreadPoolExecutor(max_workers=3)
    fut_real = ex.submit(_fetch_real)
    fut_pron = ex.submit(_fetch_pron)
    fut_fp = ex.submit(_fetch_fp)

    try:
        real = fut_real.result(timeout=30)
    except Exception:
        real = None
    try:
        pron = fut_pron.result(timeout=30)
    except Exception:
        pron = None
    try:
        fp = fut_fp.result(timeout=15)
    except Exception:
        fp = None

    ex.shutdown(wait=False)

    return {'real': real, 'pronostico': pron, 'factor_potencia': fp}


def _refresh_demanda_cache():
    """Hace los SPs y actualiza L1 + L2. Llamada por bg refresh o 1er fetch."""
    from django.core.cache import cache as _cache

    CACHE_KEY = 'demanda:datos_v3'
    TTL_FRESH = 600
    TTL_STALE = 86400

    try:
        fetch = _fetch_demanda_data()
    except Exception as e:
        logger.warning(f"_refresh_demanda_cache: {e}")
        return

    dr = fetch.get('real') or {}
    resultado = {
        'demanda_total': dr.get('demanda_total'),
        'pico_hoy': dr.get('pico_hoy'),
        'hg220': dr.get('hg220'),
        'holguin': dr.get('holguin'),
        'moa': dr.get('moa'),
        'pronostico': fetch.get('pronostico'),
        'factor_potencia': fetch.get('factor_potencia'),
        '_sin_datos': fetch.get('real') is None,
    }

    if not resultado['_sin_datos']:
        _set_demanda_l1(resultado)
        try:
            _cache.set(CACHE_KEY, resultado, TTL_FRESH)
            _cache.set(f'{CACHE_KEY}__stale', resultado, TTL_STALE)
        except Exception as e:
            logger.warning(f"cache set: {e}")
        logger.info(
            "✅ Demanda cacheada: %s MW | pron=%s | fp=%s",
            resultado['demanda_total'],
            resultado['pronostico'],
            resultado['factor_potencia'],
        )


def _lanzar_refresh_demanda_background():
    """Dispara thread daemon que refresca cache sin bloquear la request."""
    global _DEMANDA_REFRESHING
    with _DEMANDA_REFRESH_LOCK:
        if _DEMANDA_REFRESHING:
            return
        _DEMANDA_REFRESHING = True

    def _worker():
        global _DEMANDA_REFRESHING
        try:
            _refresh_demanda_cache()
        except Exception as e:
            logger.warning(f"bg refresh demanda: {e}")
        finally:
            with _DEMANDA_REFRESH_LOCK:
                _DEMANDA_REFRESHING = False

    _threading.Thread(target=_worker, daemon=True).start()


def get_datos_demanda():
    """
    Demanda con cache 3 niveles + breaker.
      1. L1 (memoria) → instantáneo
      2. L2 fresco (archivo) → instantáneo
      3. L2 stale → instantáneo + dispara refresh en background
      4. Sin cache → fetch sincrónico (máx ~30s) + cache
    """
    from django.core.cache import cache as _cache

    CACHE_KEY = 'demanda:datos_v3'
    TTL_FRESH = 600
    TTL_STALE = 86400

    # 1. L1
    l1 = _get_demanda_l1()
    if l1 is not None:
        logger.debug("Demanda: L1 HIT")
        return l1

    # 2. L2 fresco
    try:
        cached = _cache.get(CACHE_KEY)
        if cached is not None:
            logger.debug("Demanda: L2 HIT")
            _set_demanda_l1(cached)
            return cached
    except Exception as e:
        logger.warning(f"L2 get: {e}")

    # 3. L2 stale → return YA + refresh background
    try:
        stale = _cache.get(f'{CACHE_KEY}__stale')
        if stale is not None:
            _set_demanda_l1(stale)
            _lanzar_refresh_demanda_background()
            logger.debug("Demanda: stale → return + bg refresh")
            return stale
    except Exception as e:
        logger.warning(f"stale get: {e}")

    # 4. Sin cache: fetch sincrónico (una vez)
    logger.info("Demanda: sin cache → fetch sincrónico (máx 30s)")
    _refresh_demanda_cache()

    l1 = _get_demanda_l1()
    if l1 is not None:
        return l1

    # 5. Fallback sin datos + schedule refresh
    _lanzar_refresh_demanda_background()
    return {
        'demanda_total': None, 'pico_hoy': None,
        'hg220': None, 'holguin': None, 'moa': None,
        'pronostico': None, 'factor_potencia': None,
        '_sin_datos': True,
    }


def get_stats_demanda():
    """Stats de demanda con soporte para FP como dict {valor, periodo}."""
    datos = get_datos_demanda()

    def _round_or_none(v):
        if v is None:
            return None
        try:
            return round(float(v), 2)
        except (ValueError, TypeError):
            return None

    fp_info = datos.get('factor_potencia')
    if isinstance(fp_info, dict):
        fp_valor = fp_info.get('valor')
        fp_periodo = fp_info.get('periodo')
    else:
        fp_valor = fp_info
        fp_periodo = None

    resultado = {
        'demanda_real': _round_or_none(datos.get('demanda_total')),
        'pronostico':   _round_or_none(datos.get('pronostico')),
        'pico_hoy':     _round_or_none(datos.get('pico_hoy')),
        'factor_potencia':         _round_or_none(fp_valor),
        'factor_potencia_periodo': fp_periodo,
        'hg220':   _round_or_none(datos.get('hg220')),
        'holguin': _round_or_none(datos.get('holguin')),
        'moa':     _round_or_none(datos.get('moa')),
        '_sin_datos': datos.get('_sin_datos', True),
    }

    logger.info(
        "get_stats_demanda → demanda=%s | pico=%s | pron=%s | fp=%s (%s) | sin_datos=%s",
        resultado['demanda_real'], resultado['pico_hoy'],
        resultado['pronostico'], resultado['factor_potencia'],
        resultado['factor_potencia_periodo'], resultado['_sin_datos'],
    )
    return resultado


# ════════════════════════════════════════════════════════════════════════════
# ✅ STATS TIU
# ════════════════════════════════════════════════════════════════════════════
@parallel_with_cache('stats_tiu', timeout=300, query_timeout=20)
def get_stats_tiu():
    from apps.dashboard.utils import safe_cached_call

    def _fetch():
        try:
            mes = datetime.now().month
            data = execute_query('websigere', f"EXEC dbo.Webcmg_TiuPlan {mes}")
            if data and data[0]:
                row = data[0]
                return {
                    'plan_mes':  safe_float(row.get('PlanMesP')),
                    'real_mes':  safe_float(row.get('RealMesP')),
                    'plan_acum': safe_float(row.get('PlanAcuP')),
                    'real_acum': safe_float(row.get('RealAcuP')),
                    'diferencia': safe_float(row.get('DifP')),
                    'periodo': 'Mes Actual (Acumulado)',
                    'periodo_icono': '⏱️',
                    '_link': '/legacy/tiu/?mes=actual',
                }
        except Exception as e:
            if '8134' not in str(e) and 'división' not in str(e).lower():
                logger.warning("Stats TIU: %s", str(e)[:100])
        return None

    return safe_cached_call(
        'stats_tiu_v3', _fetch,
        ttl=600, stale_ttl=86400,
        default={
            'plan_mes': 0, 'real_mes': 0, 'plan_acum': 0, 'real_acum': 0,
            'diferencia': 0, 'periodo': 'Sin datos', 'periodo_icono': '⏱️',
        },
    )


# ════════════════════════════════════════════════════════════════════════════
# ✅ STATS FUNCIONAMIENTO LÍNEA — FIX: or que se comía valores
# ════════════════════════════════════════════════════════════════════════════
@parallel_with_cache('stats_funcionamiento_linea', timeout=300, query_timeout=20)
def get_stats_funcionamiento_linea():
    """
    Stats del módulo Funcionamiento de Línea.
    FIX: antes usaba `T110A or T110` → si T110A=0 usaba T110 (disparos como averías).
    Ahora cada campo lee su columna exacta sin fallback cruzado.
    """
    from apps.dashboard.utils import safe_cached_call

    def _fetch():
        try:
            mes = datetime.now().month
            data = execute_query('websigere', f"EXEC dbo.Webcmg_FuncLineaMes '{mes}'")
            if data:
                t110_av = s33_av = se110_av = se33_av = 0
                for row in data:
                    # Averías — usar SOLO la columna de averías
                    t110_av  += safe_int(row.get('T110A')) or 0
                    s33_av   += safe_int(row.get('S33A')) or 0
                    se110_av += safe_int(row.get('Se110A')) or 0
                    se33_av  += safe_int(row.get('Se33A')) or 0
                return {
                    'averias_110kv': t110_av + se110_av,
                    'averias_33kv':  s33_av + se33_av,
                    'averias_sub':   se110_av + se33_av,
                    'tiempo_prom':   None,
                }
        except Exception as e:
            logger.warning(f"Func. Línea: {str(e)[:100]}")
        return None

    return safe_cached_call(
        'stats_func_linea_v3', _fetch,
        ttl=600, stale_ttl=86400,
        default={
            'averias_110kv': 0, 'averias_33kv': 0,
            'averias_sub': 0, 'tiempo_prom': None,
            '_sin_datos': True,
        },
    )


@parallel_with_cache('stats_desconectivos', timeout=300, query_timeout=20)
def get_stats_desconectivos_modulo():
    from apps.dashboard.utils import safe_cached_call

    def _fetch():
        stats = {'total_desc': 0, 'con_defectos': 0,
                 'pasados_fecha': 0, 'medicion_ok': 0}

        try:
            stats['total_desc'] = safe_int(DB.scalar(
                "SELECT COUNT(*) FROM dbo.InstalacionDesconectivos WITH (NOLOCK)",
                "Total_Desc"
            ))
        except Exception:
            pass

        try:
            prob = get_problemas_desconectivos()
            stats['con_defectos'] = safe_int(prob.get('defectos', 0))
            stats['pasados_fecha'] = safe_int(prob.get('pasados_fecha', 0))
        except Exception:
            pass

        stats['medicion_ok'] = max(
            0,
            stats['total_desc'] - stats['con_defectos'] - stats['pasados_fecha']
        )

        if stats['total_desc'] == 0:
            return None
        return stats

    return safe_cached_call(
        'stats_desconectivos_v4', _fetch,
        ttl=600, stale_ttl=86400,
        default={'total_desc': 0, 'con_defectos': 0, 'pasados_fecha': 0, 'medicion_ok': 0},
    )


# ════════════════════════════════════════════════════════════════════════════
# ✅ TOP 10 ABIERTOS / CERRADOS
# ════════════════════════════════════════════════════════════════════════════
@parallel_with_cache('top_abiertos_cerrados', timeout=300, query_timeout=10)
def get_top_abiertos_cerrados():
    from apps.ctos_info import get_circuitos_abiertos_cerrados

    try:
        abiertos, cerrados = get_circuitos_abiertos_cerrados(dias_atras=7)
        top_abiertos = abiertos[:10]
        top_cerrados = cerrados[:10]

        logger.info(
            f"✅ Top circuitos: {len(top_abiertos)} abiertos, "
            f"{len(top_cerrados)} cerrados"
        )
        return top_abiertos, top_cerrados
    except Exception as e:
        logger.error(f"❌ Error top circuitos: {e}", exc_info=True)
        return [], []


# ════════════════════════════════════════════════════════════════════════════
# ✅ INSTALACIONES FALLADAS — FIX #2: disparos != averías
# ════════════════════════════════════════════════════════════════════════════
@parallel_with_cache('instalaciones_falladas', timeout=1800, query_timeout=20)
def get_instalaciones_falladas():
    """
    Fuente única: Webcmg_FuncLineaMes.
    FIX: T110/S33 son DISPAROS, T110A/S33A son AVERÍAS.
    Antes se asignaba la MISMA variable a ambos → siempre iguales.
    """
    resultado = {
        'transmision':    {'disparos': 0, 'averias': 0},
        'subtransmision': {'disparos': 0, 'averias': 0},
        'bancos_prim':    [],
    }
    mes_actual = datetime.now().month

    try:
        rows = execute_query(
            'websigere',
            f"EXEC dbo.Webcmg_FuncLineaMes '{mes_actual}'"
        ) or []

        t110_disp = t110_av = 0
        s33_disp = s33_av = 0
        for row in rows:
            t110_disp += safe_int(row.get('T110')) or 0
            t110_av   += safe_int(row.get('T110A')) or 0
            s33_disp  += safe_int(row.get('S33')) or 0
            s33_av    += safe_int(row.get('S33A')) or 0

        resultado['transmision']['disparos'] = t110_disp
        resultado['transmision']['averias'] = t110_av
        resultado['subtransmision']['disparos'] = s33_disp
        resultado['subtransmision']['averias'] = s33_av

        logger.info(
            "Instalaciones falladas: T110 disp=%d av=%d | S33 disp=%d av=%d",
            t110_disp, t110_av, s33_disp, s33_av,
        )
    except Exception as e:
        logger.warning("FuncLineaMes (instalaciones falladas): %s", str(e)[:120])

    try:
        q_bancos = f"""
            SELECT TOP 4
                Instalacion AS codigo,
                COUNT(*) AS fallas
            FROM dbo.QuejasProcesadas WITH (NOLOCK)
            WHERE YEAR(Fechafin) = YEAR(GETDATE())
              AND MONTH(Fechafin) = {mes_actual}
              AND Causa = 8
              AND Subcausa = 5
              AND Instalacion IS NOT NULL
            GROUP BY Instalacion
            ORDER BY fallas DESC
        """
        bancos = execute_query('sigere', q_bancos) or []
        resultado['bancos_prim'] = [
            {'codigo': b.get('codigo', ''), 'fallas': safe_int(b.get('fallas'))}
            for b in bancos
        ]
        logger.info("✅ Bancos top fallas: %d", len(resultado['bancos_prim']))
    except Exception as e:
        logger.warning("Bancos top fallas: %s", str(e)[:100])

    return resultado


# ════════════════════════════════════════════════════════════════════════════
# HOME
# ════════════════════════════════════════════════════════════════════════════
@login_required
def home(request):
    inicio = datetime.now()
    logger.info("🚀 Home (cáscara): render rápido + lazy loading")

    from apps.dashboard.utils import safe_cached_call
    visitas = safe_cached_call(
        'home:visitas', get_visitas_web,
        ttl=300, stale_ttl=86400, default=None,
    )

    context = {
        'metadata': {
            'fuente_datos': 'SQL Server TITAN (Legacy)',
            'version_dashboard': '9.0-Lazy',
            'fecha_generacion': '',
            'tiempo_consulta_seg': 0,
            'errores': [],
            'conexion_bd_ok': True,
            'tareas_ejecutadas': 0,
            'tareas_con_error': 0,
        },
        'info_dia': {
            'fecha': datetime.now().strftime('%d/%m/%Y'),
            'hora': datetime.now().strftime('%H:%M'),
            'anio': datetime.now().year,
            'mes': datetime.now().month,
            'dia': datetime.now().day,
            'visitas': visitas,
        },
        'subestaciones': {}, 'circuitos': {}, 'bancos': {},
        'desconectivos': {}, 'datos_anio': {}, 'prob_descon': {},
        'dip': None, 'nt': None, 'equipos_fs': None,
        'vias_libres': None, 'permisos': None,
        'quejas': {}, 'interrupciones': {},
        'stats_malla': {}, 'stats_informes': {}, 'stats_switching': {},
        'stats_generacion': {}, 'stats_tiu': {}, 'stats_funcionamiento_linea': {},
        'stats_desconectivos': {}, 'stats_demanda': {},
        'top_abiertos': [], 'top_cerrados': [],
        'user_dark_mode': False,
    }

    tiempo_total = (datetime.now() - inicio).total_seconds()
    context['metadata']['tiempo_consulta_seg'] = round(tiempo_total, 3)
    context['metadata']['fecha_generacion'] = (
        f"{context['info_dia']['fecha']} {context['info_dia']['hora']}"
    )

    logger.info(f"✅ Home (cáscara) renderizado en {tiempo_total*1000:.0f}ms")

    try:
        if hasattr(request.user, 'perfil') and hasattr(request.user.perfil, 'dark_mode'):
            context['user_dark_mode'] = request.user.perfil.dark_mode
    except Exception:
        pass

    return render(request, 'dashboard/index.html', context)


# ════════════════════════════════════════════════════════════════════════════
# API REFRESH
# ════════════════════════════════════════════════════════════════════════════
@require_GET
@login_required
@never_cache
def api_refresh(request):
    try:
        info = get_fecha_hora_servidor()
        quejas = get_estadisticas_quejas()
        interr = get_interrupciones_dia()
        response_data = {
            'exito': True, 'timestamp': datetime.now().isoformat(),
            'fecha': info.get('fecha') if info else None,
            'hora': info.get('hora') if info else None,
            'anio': info.get('anio') if info else None,
            'quejas': {
                'recibidas_hoy': quejas.get('recibidas') if quejas else None,
                'pendientes': quejas.get('pendientes') if quejas else None,
                'con_carros': quejas.get('carros') if quejas else None,
            } if quejas else None,
            'interrupciones': {
                'primarias': interr.get('primarias') if interr else None,
                'secundarias': interr.get('secundarias') if interr else None,
                'servicio': interr.get('servicio') if interr else None,
                'tiu_horas': interr.get('tiu_horas') if interr else None,
            } if interr else None,
            'metadata': {
                'consulta_tiempo_seg': 0.05,
                'fuente': 'SQL Server TITAN - API v7.0',
                'strict_mode': True,
            },
        }
        return JsonResponse(response_data)
    except Exception as e:
        return JsonResponse({'exito': False, 'error': str(e)[:100],
                             'timestamp': datetime.now().isoformat()}, status=500)


# ════════════════════════════════════════════════════════════════════════════
# TEMPLATE HELPER
# ════════════════════════════════════════════════════════════════════════════
def make_link(value, url, label=None, css_class=''):
    if value is None:
        return '<span class="text-muted">—</span>'
    display = label if label else str(value)
    return f'<a href="{url}" class="{css_class}" target="_blank" title="Ver datos">{display}</a>'


from django import template
register = template.Library()


@register.filter
def linkify(value, arg):
    if not value:
        return value
    url, label = (arg.split('|') + [None])[:2]
    return make_link(value, url, label)


# =============================================================================
# 🚀 AJAX LAZY LOADING — FIX #6: @never_cache en TODOS los endpoints
# =============================================================================
from django.template.loader import render_to_string


@login_required
@require_GET
@never_cache
def ajax_hero_stats(request):
    try:
        executor = ParallelExecutor(max_workers=4, default_timeout=30)
        executor.add_task('subestaciones', get_subestaciones_info)
        executor.add_task('desconectivos', get_desconectivos_detalle)
        executor.add_task('bancos', get_bancos_y_equipos)
        executor.add_task('datos_anio', lambda: get_datos_anio_actual(datetime.now().year))

        r = executor.execute_all()

        html = render_to_string(
            'dashboard/partials/_hero_stats.html',
            {
                'subestaciones': r.get('subestaciones') or {},
                'desconectivos': r.get('desconectivos') or {},
                'bancos': r.get('bancos') or {},
                'datos_anio': r.get('datos_anio') or {},
                'info_dia': get_fecha_hora_servidor(),
            },
            request=request,
        )
        return JsonResponse({
            'ok': True,
            'html': html,
            'meta': {
                'tareas': len(executor.tasks),
                'errores': list(executor.errors.keys()),
            },
        })
    except Exception as e:
        logger.error(f"❌ ajax_hero_stats: {e}", exc_info=True)
        return JsonResponse({'ok': False, 'error': str(e)[:200]}, status=500)


@login_required
@require_GET
@never_cache
def ajax_module_cards(request):
    try:
        ex = ParallelExecutor(max_workers=7, default_timeout=20)
        ex.add_task('stats_apagon',               get_stats_apagon)
        ex.add_task('stats_informes',             get_stats_informes)
        ex.add_task('stats_switching',            get_stats_switching)
        ex.add_task('stats_generacion',           get_stats_generacion)
        ex.add_task('stats_tiu',                  get_stats_tiu)
        ex.add_task('stats_funcionamiento_linea', get_stats_funcionamiento_linea)
        ex.add_task('stats_desconectivos',        get_stats_desconectivos_modulo)

        r = ex.execute_all()

        html = render_to_string('dashboard/partials/_module_cards.html', {
            'stats_malla':               r.get('stats_apagon') or {},
            'stats_informes':            r.get('stats_informes') or {},
            'stats_switching':           r.get('stats_switching') or {},
            'stats_generacion':          r.get('stats_generacion') or {},
            'stats_tiu':                 r.get('stats_tiu') or {},
            'stats_funcionamiento_linea':r.get('stats_funcionamiento_linea') or {},
            'stats_desconectivos':       r.get('stats_desconectivos') or {},
            'info_dia': get_fecha_hora_servidor(),
        }, request=request)
        return JsonResponse({
            'ok': True, 'html': html,
            'meta': {'errores': list(ex.errors.keys())},
        })
    except Exception as e:
        logger.error(f"ajax_module_cards: {e}", exc_info=True)
        return JsonResponse({'ok': False, 'error': str(e)[:200]}, status=500)


@login_required
@require_GET
@never_cache
def ajax_demanda_card(request):
    """
    Tarjeta "Demanda Eléctrica" aislada.
    Ahora propaga `factor_potencia_periodo` al template.
    """
    try:
        stats = get_stats_demanda()

        logger.info(
            "ajax_demanda_card → demanda=%s | pico=%s | pron=%s | fp=%s (%s) | sin_datos=%s",
            stats.get('demanda_real'), stats.get('pico_hoy'),
            stats.get('pronostico'), stats.get('factor_potencia'),
            stats.get('factor_potencia_periodo'), stats.get('_sin_datos'),
        )

        html = render_to_string(
            'dashboard/partials/_demanda_card.html',
            {
                'demanda_real':            stats.get('demanda_real'),
                'pronostico':              stats.get('pronostico'),
                'pico_hoy':                stats.get('pico_hoy'),
                'factor_potencia':         stats.get('factor_potencia'),
                'factor_potencia_periodo': stats.get('factor_potencia_periodo'),
                'sin_datos':               stats.get('_sin_datos', True),
            },
            request=request,
        )

        return JsonResponse({
            'ok': True,
            'html': html,
            'html_len': len(html),
            'sin_datos': stats.get('_sin_datos', True),
            'demanda_real': stats.get('demanda_real'),
            'pico_hoy': stats.get('pico_hoy'),
            'pronostico': stats.get('pronostico'),
            'factor_potencia': stats.get('factor_potencia'),
            'factor_potencia_periodo': stats.get('factor_potencia_periodo'),
        })
    except Exception as e:
        logger.error(f"ajax_demanda_card: {e}", exc_info=True)
        return JsonResponse({'ok': False, 'error': str(e)[:200]}, status=500)


@login_required
@require_GET
@never_cache
def ajax_col_left(request):
    try:
        ex = ParallelExecutor(max_workers=5, default_timeout=15)
        ex.add_task('circuitos',     get_circuitos_por_nivel)
        ex.add_task('nt_equipos',    get_nt_y_equipos_fs)
        ex.add_task('subestaciones', get_subestaciones_info)
        ex.add_task('bancos',        get_bancos_y_equipos)
        r = ex.execute_all()

        nt_eq = r.get('nt_equipos') or {}
        html = render_to_string('dashboard/partials/_col_left.html', {
            'circuitos':     r.get('circuitos') or {},
            'subestaciones': r.get('subestaciones') or {},
            'bancos':        r.get('bancos') or {},
            'nt':            nt_eq.get('nt'),
            'equipos_fs':    nt_eq.get('equipos_fs'),
        }, request=request)
        return JsonResponse({'ok': True, 'html': html,
                             'meta': {'errores': list(ex.errors.keys())}})
    except Exception as e:
        logger.error(f"ajax_col_left: {e}", exc_info=True)
        return JsonResponse({'ok': False, 'error': str(e)[:200]}, status=500)


@login_required
@require_GET
@never_cache
def ajax_col_center(request):
    try:
        ex = ParallelExecutor(max_workers=4, default_timeout=30)
        ex.add_task('prob_descon',    get_problemas_desconectivos)
        ex.add_task('datos_anio',     lambda: get_datos_anio_actual(datetime.now().year))
        ex.add_task('falladas',       get_instalaciones_falladas)
        r = ex.execute_all()

        html = render_to_string('dashboard/partials/_col_center.html', {
            'prob_descon': r.get('prob_descon') or {},
            'datos_anio':  r.get('datos_anio') or {},
            'falladas':    r.get('falladas') or {
                'transmision':    {'disparos': 0, 'averias': 0},
                'subtransmision': {'disparos': 0, 'averias': 0},
                'bancos_prim':    [],
            },
            'info_dia':    get_fecha_hora_servidor(),
        }, request=request)
        return JsonResponse({'ok': True, 'html': html,
                             'meta': {'errores': list(ex.errors.keys())}})
    except Exception as e:
        logger.error(f"ajax_col_center: {e}", exc_info=True)
        return JsonResponse({'ok': False, 'error': str(e)[:200]}, status=500)


@login_required
@require_GET
@never_cache
def ajax_col_right(request):
    try:
        ex = ParallelExecutor(max_workers=5, default_timeout=10)
        ex.add_task('quejas',         get_estadisticas_quejas)
        ex.add_task('interrupciones', get_interrupciones_dia)
        ex.add_task('vias_permisos',  get_vias_libres_permisos)
        ex.add_task('dip',            get_dip_remodelacion)
        r = ex.execute_all()

        vp = r.get('vias_permisos') or {}
        html = render_to_string('dashboard/partials/_col_right.html', {
            'quejas':         r.get('quejas') or {},
            'interrupciones': r.get('interrupciones') or {},
            'vias_libres':    vp.get('vias_libres'),
            'permisos':       vp.get('permisos'),
            'dip':            r.get('dip'),
            'info_dia':       get_fecha_hora_servidor(),
        }, request=request)
        return JsonResponse({'ok': True, 'html': html,
                             'meta': {'errores': list(ex.errors.keys())}})
    except Exception as e:
        logger.error(f"ajax_col_right: {e}", exc_info=True)
        return JsonResponse({'ok': False, 'error': str(e)[:200]}, status=500)


@login_required
@require_GET
@never_cache
def ajax_top_circuitos(request):
    try:
        resultado = get_top_abiertos_cerrados() or ([], [])
        if isinstance(resultado, tuple) and len(resultado) == 2:
            top_abiertos, top_cerrados = resultado
        else:
            top_abiertos, top_cerrados = [], []

        html = render_to_string('dashboard/partials/_top_circuitos.html', {
            'top_abiertos': top_abiertos or [],
            'top_cerrados': top_cerrados or [],
        }, request=request)
        return JsonResponse({'ok': True, 'html': html})
    except Exception as e:
        logger.error(f"ajax_top_circuitos: {e}", exc_info=True)
        return JsonResponse({'ok': False, 'error': str(e)[:200]}, status=500)