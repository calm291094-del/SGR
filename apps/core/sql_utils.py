"""
apps/core/sql_utils.py
Utilidades para sanear parámetros que se interpolan en consultas SQL
legacy construidas con f-strings (EXEC dbo.X '{param}', ...).

NOTA: lo ideal es parametrizar con sp_executesql. Mientras execute_query
no lo soporte en estos módulos, esto es defensa en profundidad.
"""
import logging
import re

logger = logging.getLogger(__name__)

PELIGROSOS = ('--', '/*', '*/', ';')
_RE_CONTROL = re.compile(r'[\x00-\x1f\x7f]')
_RE_FECHA_ISO = re.compile(r'^\d{4}[-.]\d{1,2}[-.]\d{1,2}([ T]\d{1,2}:\d{2}(:\d{2})?)?$')
_RE_FECHA_DMY = re.compile(r'^\d{1,2}/\d{1,2}/\d{4}( \d{1,2}:\d{2}(:\d{2})?)?$')


def sql_param(value, default='%', max_len=100):
    """Sanea un valor para interpolar en EXEC dbo.X '{valor}'."""
    if value is None:
        return default
    s = _RE_CONTROL.sub('', str(value)).strip()[:max_len]
    if not s:
        return default
    for pat in PELIGROSOS:
        if pat in s:
            logger.warning("Parámetro SQL rechazado (%r): %r", pat, s[:50])
            return default
    return s.replace("'", "''")


def sql_numerico(value, default='0', max_len=20):
    """Solo acepta dígitos (para IDs, tipos, causas)."""
    if value is None:
        return default
    s = str(value).strip()[:max_len]
    if not s or not s.isdigit():
        return default
    return s


def sql_fecha(value, default='', max_len=30):
    """Acepta formatos de fecha comunes; rechaza el resto."""
    if value is None:
        return default
    s = str(value).strip()[:max_len]
    if not s:
        return default
    if _RE_FECHA_ISO.match(s) or _RE_FECHA_DMY.match(s):
        return s
    return default


def sql_codigo(value, default='%', max_len=50):
    """Código alfanumérico tipo H123, 4230, O536. Mayúsculas."""
    if value is None:
        return default
    s = _RE_CONTROL.sub('', str(value)).strip().upper()[:max_len]
    if not s:
        return default
    for pat in PELIGROSOS:
        if pat in s:
            return default
    return s.replace("'", "''")


def sql_like(value, default='%', max_len=100):
    """
    Sanea un patrón para usar en WHERE columna LIKE '%valor%'.
    Rechaza caracteres de control y secuencias peligrosas de SQL.
    Si llega vacío, devuelve default (por convención '%').
    """
    if value is None:
        return default
    s = _RE_CONTROL.sub('', str(value)).strip()[:max_len]
    if not s:
        return default
    for pat in PELIGROSOS:
        if pat in s:
            logger.warning("Parámetro LIKE rechazado (%r): %r", pat, s[:50])
            return default
    return s.replace("'", "''")


def ejecutar_sp_seguro(db_alias, sp_name, params=None):
    """
    Ejecuta un Stored Procedure sin romper la app si falla.

    - Construye EXEC dbo.NombreSP ?, ?, ? si hay params.
    - Devuelve SIEMPRE una lista (vacía si hubo error o no hubo filas).

    Uso:
        ejecutar_sp_seguro('websigere', 'dbo.Webcmg_GetEstObes')
        ejecutar_sp_seguro('websigere', 'dbo.Webcmg_TiuPlan', [mes])
    """
    # Import local: evita import circular al cargar los módulos de apps.*
    from apps.legacy.db_connections import execute_query

    try:
        if params:
            placeholders = ', '.join(['?'] * len(params))
            query = f"EXEC {sp_name} {placeholders}"
        else:
            query = f"EXEC {sp_name}"

        return execute_query(db_alias, query, params) or []

    except Exception as e:
        logger.error(f"Error ejecutando {sp_name}: {e}")
        return []