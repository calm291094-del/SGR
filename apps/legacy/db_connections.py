# apps/legacy/db_connections.py
"""
Gestor de conexiones a bases de datos SQL Server Legacy.

CARACTERÍSTICAS:
- Auto-detección de drivers ODBC disponibles (cacheada por proceso).
- Cifrado TLS forzado (Encrypt=yes), compatible con drivers 11/13/17/18.
- Escape ODBC de valores sensibles (PWD con ';', '{', '}').
- Timeout de login (connection string) y timeout de CONSULTA separados.
- Stored procedures con parámetros nombrados.
- Límite opcional de filas en execute_query().

CAMBIOS v4.1 (revisión de seguridad):
- [FIX A1] Eliminadas las keywords "Pooling / Max Pool Size / Min Pool Size":
  son de ADO.NET (SqlClient), NO de ODBC; el driver las ignoraba y el pool
  que creían tener no existía. La agrupación real de pyodbc es a nivel de
  entorno (pyodbc.pooling=True) y viene activa por defecto; aquí se fija de
  forma explícita y documentada.
- [FIX A2] La contraseña se escapa con la regla ODBC ({...} con llaves
  internas duplicadas): una PWD con ';', '{' o '}' ya no rompe la cadena.
- [FIX A3] "Timeout=5" no es una keyword ODBC documentada (se sustituye por
  "Connection Timeout=5", la real para login) y se añade timeout de CONSULTA
  vía conn.timeout (configurable con LEGACY_QUERY_TIMEOUT en .env).
- [FIX C4] Añadido "Encrypt=yes": con drivers 17 o anteriores el cifrado va
  en "no" por defecto y credenciales/datos viajaban en texto claro.
  ⚠️ Verifica que tus SQL Server acepten TLS; si alguno falla, fuerza el
  Driver 18 para ese alias.
- [FIX A4] execute_query() admite max_rows (fetchmany) para no volcar tablas
  enteras a memoria.
- [FIX A5] execute_stored_procedure() usa parámetros NOMBRADOS con dict.
- [FIX M1] test_all_connections() prueba los 11 aliases, no solo 5.
- [FIX B1] Sin emojis en mensajes de logger (UnicodeEncodeError en consolas
  Windows cp1252).
- [FIX B2] Detección de drivers cacheada (antes se llamaba 2-3 veces por
  conexión). Nota: si instalas un driver nuevo, reinicia el proceso.
- [FIX A6] El canal settings.LEGACY_DATABASES_CONFIG queda DEPRECADO (secretos
  en código versionado). Migra todo al .env y borra ese diccionario.

Uso:
    from apps.legacy.db_connections import execute_query

    results = execute_query('sigere', 'SELECT * FROM tabla', max_rows=1000)
"""

import logging
import os
from functools import lru_cache

try:
    import pyodbc
    # [FIX A1] Pooling REAL de pyodbc (a nivel de entorno ODBC/HENV).
    pyodbc.pooling = True
except ImportError:  # pragma: no cover
    pyodbc = None

from django.conf import settings

logger = logging.getLogger(__name__)

# =============================================================================
# CONFIGURACIÓN DE TIMEOUTS
# =============================================================================
# [FIX TIMEOUT] El SP webHO_RealDemanda tarda 25-45s según carga.
# Con 30s fallaba intermitentemente con HYT00. Ahora default 90s.
# Ajustable desde .env sin tocar código:
#     LEGACY_QUERY_TIMEOUT=90
QUERY_TIMEOUT = int(os.getenv('LEGACY_QUERY_TIMEOUT', '90'))


# =============================================================================
# DETECCIÓN AUTOMÁTICA DE DRIVERS ODBC
# =============================================================================

@lru_cache(maxsize=1)
def _drivers_crudos():
    """
    [FIX B2] Detección cruda de drivers ODBC, cacheada por proceso.
    pyodbc.drivers() se consultaba varias veces por conexión; esto lo evita.
    """
    return tuple(pyodbc.drivers())


def get_available_sql_server_drivers():
    """
    Detectar qué drivers de SQL Server están instalados.

    Returns:
        list: Nombres de drivers disponibles (ordenados por preferencia).
    """
    if pyodbc is None:
        logger.error("pyodbc no está instalado. Ejecuta: pip install pyodbc")
        return []

    try:
        sql_drivers = [d for d in _drivers_crudos() if 'sql server' in d.lower()]

        # Ordenar por preferencia (nuevos primero)
        preferred_order = [
            'ODBC Driver 18 for SQL Server',
            'ODBC Driver 17 for SQL Server',
            'ODBC Driver 13 for SQL Server',
            'ODBC Driver 11 for SQL Server',
            'SQL Server Native Client 11.0',
            'SQL Server Native Client 10.0',
            'SQL Server',  # El más básico, viene con Windows
        ]

        sorted_drivers = []
        for preferred in preferred_order:
            for driver in sql_drivers:
                if preferred.lower() == driver.lower() and driver not in sorted_drivers:
                    sorted_drivers.append(driver)

        # Agregar los que no estén en la lista de preferidos
        for driver in sql_drivers:
            if driver not in sorted_drivers:
                sorted_drivers.append(driver)

        return sorted_drivers

    except Exception as e:
        logger.error("Error detectando drivers: %s", e)
        return []


def get_best_driver():
    drivers = get_available_sql_server_drivers()
    if drivers:
        logger.debug("Drivers SQL Server disponibles: %s", drivers)
        return drivers[0]

    logger.error(
        "No se encontraron drivers ODBC de SQL Server. "
        "Instala uno desde: https://go.microsoft.com/fwlink/?linkid=2162923"
    )
    return None


def validate_driver(driver_name):
    """
    Verificar si un driver específico está disponible.

    Args:
        driver_name: Nombre del driver a verificar

    Returns:
        bool: True si existe, False si no
    """
    available = get_available_sql_server_drivers()
    return driver_name in available or any(
        d.lower() == driver_name.lower() for d in available
    )


# =============================================================================
# CADENAS DE CONEXIÓN
# =============================================================================

def _odbc_escape(valor):
    """
    [FIX A2] Escapar un valor para connection string ODBC:
    se envuelve entre llaves y se duplican las llaves de cierre internas.
    Así una PWD con ';', '{' o '}' no rompe ni altera la cadena.
    """
    if valor is None:
        return ""
    return "{" + str(valor).replace("}", "}}") + "}"


def build_connection_string(db_config):
    """
    Construir cadena de conexión ODBC CON DETECCIÓN AUTOMÁTICA DE DRIVER.

    Si el driver especificado no existe, usa automáticamente el mejor disponible.
    """
    # Driver solicitado en configuración
    requested_driver = db_config.get('DRIVER', '')

    # Verificar si el driver solicitado existe
    if requested_driver and validate_driver(requested_driver):
        driver_to_use = requested_driver
        logger.debug("Usando driver configurado: %s", driver_to_use)
    else:
        # Auto-detectar mejor driver disponible
        driver_to_use = get_best_driver()

        if driver_to_use:
            if requested_driver:
                logger.warning(
                    "Driver '%s' no encontrado. Usando '%s' en su lugar",
                    requested_driver, driver_to_use
                )
            else:
                logger.debug("Auto-detectando driver: %s", driver_to_use)
        else:
            error_msg = (
                "ERROR CRITICO: No hay drivers ODBC de SQL Server disponibles. "
                "Instala: https://go.microsoft.com/fwlink/?linkid=2162923"
            )
            raise ValueError(error_msg)

    # [FIX C4 + A2 + A3] Connection string corregido:
    #   - Encrypt=yes: TLS también con drivers 11/13/17 (con el 18 es default,
    #     pero se deja explícito para uniformidad).
    #   - PWD/UID escapados con regla ODBC.
    #   - "Connection Timeout" (login) en vez de la keyword inexistente "Timeout".
    #   - SIN keywords de pooling de ADO.NET (ver FIX A1).
    conn_str = (
        "DRIVER={" + driver_to_use + "};"
        "SERVER=" + db_config['SERVER'] + ";"
        "DATABASE=" + db_config['NAME'] + ";"
        "UID=" + _odbc_escape(db_config['USER']) + ";"
        "PWD=" + _odbc_escape(db_config['PASSWORD']) + ";"
        "Encrypt=yes;"
        "TrustServerCertificate=yes;"
        "Connection Timeout=5;"
        "QueryTimeout=" + str(QUERY_TIMEOUT) + ";"
    )

    return conn_str


# =============================================================================
# FUNCIONES DE CONEXIÓN
# =============================================================================

def get_legacy_db_config(db_alias):
    """
    Obtener configuración de BD legacy STRICTAMENTE desde .env.
    Si falta una variable, lanza un error para garantizar seguridad.
    """

    # 1. [FIX A6] Canal DEPRECADO por seguridad: los secretos no deben vivir en
    #    settings.py (quedan en git). Se mantiene temporalmente por
    #    compatibilidad, avisando en cada uso. ELIMÍNALO de settings.py.
    if hasattr(settings, 'LEGACY_DATABASES_CONFIG'):
        logger.warning(
            "DEPRECACION: LEGACY_DATABASES_CONFIG en settings.py expone "
            "credenciales en el repositorio. Migra '%s' al archivo .env y "
            "elimina el diccionario de settings.", db_alias
        )
        configs = settings.LEGACY_DATABASES_CONFIG
        if db_alias in configs:
            return configs[db_alias]

    # 2. Leer desde Variables de Entorno (.env) SIN VALORES POR DEFECTO
    config_map = {
        'sigere': {
            'NAME': os.getenv('SIGERE_DB_NAME'),
            'SERVER': os.getenv('SIGERE_DB_SERVER'),
            'USER': os.getenv('SIGERE_DB_USER'),
            'PASSWORD': os.getenv('SIGERE_DB_PASSWORD'),
        },
        'sigere_report': {
            'NAME': os.getenv('SIGERE_REPORT_DB_NAME'),
            'SERVER': os.getenv('SIGERE_REPORT_DB_SERVER'),
            'USER': os.getenv('SIGERE_REPORT_DB_USER'),
            'PASSWORD': os.getenv('SIGERE_REPORT_DB_PASSWORD'),
        },
        'websigere': {
            'NAME': os.getenv('WEBSIGERE_DB_NAME'),
            'SERVER': os.getenv('WEBSIGERE_DB_SERVER'),
            'USER': os.getenv('WEBSIGERE_DB_USER'),
            'PASSWORD': os.getenv('WEBSIGERE_DB_PASSWORD'),
        },
        'generacion': {
            'NAME': os.getenv('GENERACION_DB_NAME'),
            'SERVER': os.getenv('GENERACION_DB_SERVER'),
            'USER': os.getenv('GENERACION_DB_USER'),
            'PASSWORD': os.getenv('GENERACION_DB_PASSWORD'),
        },
        'despacho': {
            'NAME': os.getenv('DESPACHO_DB_NAME'),
            'SERVER': os.getenv('DESPACHO_DB_SERVER'),
            'USER': os.getenv('DESPACHO_DB_USER'),
            'PASSWORD': os.getenv('DESPACHO_DB_PASSWORD'),
        },
        'sigerh': {
            'NAME': os.getenv('SIGERH_DB_NAME'),
            'SERVER': os.getenv('SIGERH_DB_SERVER'),
            'USER': os.getenv('SIGERH_DB_USER'),
            'PASSWORD': os.getenv('SIGERH_DB_PASSWORD'),
        },
        'assets_report': {
            'NAME': os.getenv('ASSETS_DB_NAME'),
            'SERVER': os.getenv('ASSETS_DB_SERVER'),
            'USER': os.getenv('ASSETS_DB_USER'),
            'PASSWORD': os.getenv('ASSETS_DB_PASSWORD'),
        },
        'inf_dnc': {
            'NAME': os.getenv('DNC_DB_NAME'),
            'SERVER': os.getenv('DNC_DB_SERVER'),
            'USER': os.getenv('DNC_DB_USER'),
            'PASSWORD': os.getenv('DNC_DB_PASSWORD'),
        },
        'quejas_h254': {
            'NAME': os.getenv('QUEJAS_DB_NAME'),
            'SERVER': os.getenv('QUEJAS_DB_SERVER'),
            'USER': os.getenv('QUEJAS_DB_USER'),
            'PASSWORD': os.getenv('QUEJAS_DB_PASSWORD'),
        },
        'switching': {
            'NAME': os.getenv('SWITCHING_DB_NAME'),
            'SERVER': os.getenv('SWITCHING_DB_SERVER'),
            'USER': os.getenv('SWITCHING_DB_USER'),
            'PASSWORD': os.getenv('SWITCHING_DB_PASSWORD'),
        },
        'diario': {
            'NAME': os.getenv('DIARIO_DB_NAME'),
            'SERVER': os.getenv('DIARIO_DB_SERVER'),
            'USER': os.getenv('DIARIO_DB_USER'),
            'PASSWORD': os.getenv('DIARIO_DB_PASSWORD'),
        },
    }

    if db_alias not in config_map:
        raise ValueError("Configuracion no encontrada para la BD: %s" % db_alias)

    config = config_map[db_alias]

    # 3. VALIDACIÓN DE SEGURIDAD: ninguna variable puede ser None
    missing_vars = [k for k, v in config.items() if v is None]

    if missing_vars:
        error_msg = (
            "Faltan variables de entorno en .env para '{alias}'. "
            "Variables faltantes: {vars}. "
            "Por favor revisa tu archivo .env.".format(
                alias=db_alias, vars=', '.join(missing_vars)
            )
        )
        logger.error(error_msg)
        raise ValueError(error_msg)

    return config


class LegacyConnection:
    """Context manager para conexiones legacy."""

    def __init__(self, db_alias):
        self.db_alias = db_alias
        self.conn = None

    def __enter__(self):
        if pyodbc is None:
            raise RuntimeError("pyodbc no está instalado. Ejecuta: pip install pyodbc")

        db_config = get_legacy_db_config(self.db_alias)
        conn_string = build_connection_string(db_config)

        logger.debug("Conectando a %s (%s)...", self.db_alias, db_config['SERVER'])

        self.conn = pyodbc.connect(conn_string)

        # [FIX A3] Timeout de CONSULTA (no de login). Antes no existía: un query
        # pesado podía colgar el worker indefinidamente. Los cursores creados a
        # partir de ahora heredan este timeout.
        self.conn.timeout = QUERY_TIMEOUT

        logger.debug("Conexion OK: %s", self.db_alias)
        return self.conn

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.conn:
            self.conn.close()
            logger.debug("Conexion cerrada: %s", self.db_alias)
        return False


# Funciones convenientes
def get_connection(db_alias):
    return LegacyConnection(db_alias)

def get_sigere_connection():
    return LegacyConnection('sigere')

def get_websigere_connection():
    return LegacyConnection('websigere')

def get_despacho_connection():
    return LegacyConnection('despacho')

def get_sigerh_connection():
    return LegacyConnection('sigerh')


# =============================================================================
# FUNCIONES DE CONSULTA
# =============================================================================

def execute_query(db_alias, query, params=None, max_rows=None):
    """
    Ejecutar query y retornar lista de diccionarios.

    [FIX A4] max_rows limita la memoria usada (cursor.fetchmany). Antes se hacía
    fetchall() incondicional: un SELECT sin filtro sobre una tabla grande
    cargaba TODO a RAM. max_rows=None mantiene el comportamiento previo.

    Nota: `params` debe ser secuencia/tupla (placeholders '?') — pyodbc no
    acepta dicts en queries directas.
    """
    with get_connection(db_alias) as conn:
        cursor = conn.cursor()

        if params:
            cursor.execute(query, params)
        else:
            cursor.execute(query)

        columns = [col[0] for col in cursor.description]
        rows = cursor.fetchmany(max_rows) if max_rows else cursor.fetchall()

        return [dict(zip(columns, row)) for row in rows]


def execute_stored_procedure(db_alias, procedure_name, params=None):
    """
    Ejecutar Stored Procedure.

    [FIX A5] Si `params` es un dict se usan parámetros NOMBRADOS (@nombre = ?):
    el orden del dict ya no puede desincronizarse de la firma del SP (antes
    tuple(params.values()) era posicional encubierto: bug silencioso en potencia).
    Si `params` es lista/tupla, se mantienen posicionales.
    """
    with get_connection(db_alias) as conn:
        cursor = conn.cursor()

        if isinstance(params, dict) and params:
            call_query = "EXEC " + procedure_name + " " + ", ".join(
                "@{} = ?".format(k) for k in params
            )
            cursor.execute(call_query, tuple(params.values()))
        elif params:  # lista/tupla posicional
            placeholders = ', '.join(['?'] * len(params))
            call_query = "EXEC " + procedure_name + " " + placeholders
            cursor.execute(call_query, tuple(params))
        else:
            call_query = "EXEC " + procedure_name
            cursor.execute(call_query)

        columns = [col[0] for col in cursor.description]
        rows = cursor.fetchall()

        return columns, rows


def test_all_connections():
    """Probar TODAS las bases de datos legacy configuradas."""
    results = {}

    # [FIX M1] Antes solo se probaban 5 aliases de los 11 definidos: un
    # "todo OK" que no probaba todo. Lista completa ahora.
    databases = [
        'sigere', 'sigere_report', 'websigere', 'generacion', 'despacho',
        'sigerh', 'assets_report', 'inf_dnc', 'quejas_h254', 'switching',
        'diario',
    ]

    # Info de drivers
    drivers = get_available_sql_server_drivers()
    results['_drivers_info'] = {
        'available': drivers,
        'using': get_best_driver() if drivers else None,
        'count': len(drivers)
    }

    for db_alias in databases:
        try:
            with get_connection(db_alias) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT @@VERSION")
                row = cursor.fetchone()
                version = row[0] if row else 'OK'

                results[db_alias] = {
                    'status': True,
                    'version': str(version)[:100],
                    'error': None
                }
        except ValueError as e:
            # Configuración faltante en .env
            results[db_alias] = {
                'status': False,
                'version': None,
                'error': 'Configuración incompleta: %s' % e
            }
        except Exception as e:
            results[db_alias] = {
                'status': False,
                'version': None,
                'error': str(e)
            }

    return results
