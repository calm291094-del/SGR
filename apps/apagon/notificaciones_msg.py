"""
Sistema de notificaciones por mensaje nativo (msg.exe) para circuitos cerrados.
Detecta cierres recientes en la BD y envía un mensaje emergente a las PCs configuradas.
"""
import logging
import re
import subprocess
from datetime import datetime, timedelta

from apps.legacy.db_connections import execute_query
from apps.ctos_info import _buscar_nombres_circuitos

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════
# CONFIGURACIÓN
# ═══════════════════════════════════════════════════════════════════

# IPs o nombres de equipo a los que se enviará el mensaje.
# Puedes mezclar IPs y nombres (ej: 'PC-DESPACHO-01').
EQUIPOS_A_NOTIFICAR = [
    '127.0.0.1',      # PC del Jefe de Despacho
    '172.19.210.4',
    # Agrega aquí las que necesites
]

# Ventana de tiempo (minutos) hacia atrás para buscar cierres.
# Debe ser >= al intervalo del scheduler. Si el scheduler corre cada 2 min,
# con 3 minutos de ventana vas bien.
VENTANA_MINUTOS = 3

# Tiempo mínimo (minutos) entre avisos del MISMO circuito (anti-spam).
MINUTOS_ANTI_SPAM = 5

# Timeout (segundos) para el comando msg.exe
TIMEOUT_MSG = 15


# ═══════════════════════════════════════════════════════════════════
# CACHÉ EN MEMORIA (evita notificar el mismo circuito dos veces seguidas)
# ═══════════════════════════════════════════════════════════════════
_ULTIMO_AVISO = {}


def _puede_notificar(desc, ventana_min=MINUTOS_ANTI_SPAM):
    """Devuelve True si el circuito no ha sido notificado en los últimos N minutos."""
    ahora = datetime.now()
    ultimo = _ULTIMO_AVISO.get(desc)
    if ultimo and (ahora - ultimo) < timedelta(minutes=ventana_min):
        return False
    _ULTIMO_AVISO[desc] = ahora
    return True


def _limpiar_codigo(desc):
    return re.sub(r'[^A-Za-z0-9]', '', str(desc).upper())


# ═══════════════════════════════════════════════════════════════════
# 1. BÚSQUEDA DE CIERRES RECIENTES
# ═══════════════════════════════════════════════════════════════════
def _buscar_cierres_recientes(minutos=VENTANA_MINUTOS):
    """
    Busca cierres (Accion=2) en los últimos N minutos.
    Retorna lista de dicts: [{desc, nombre, hora_str}, ...]
    """
    desde = datetime.now() - timedelta(minutes=minutos)

    # ★ Formato ISO 8601 (yyyy-mm-ddThh:mm:ss) — SQL Server lo interpreta
    #   igual sin importar el idioma/región del servidor.
    desde_iso = desde.strftime('%Y-%m-%dT%H:%M:%S')

    desde_iso = desde.strftime('%Y-%m-%dT%H:%M:%S')

    query = f"""
        SELECT 
            m.Desconectivo,
            m.HoraFecha
        FROM dbo.BloquesManip b WITH (NOLOCK)
        INNER JOIN dbo.manipulaciones m WITH (NOLOCK) 
            ON b.Id_Bloque = m.Id_Bloque
        WHERE b.Tipo = 13
          AND m.Accion = 2
          AND m.HoraFecha >= CONVERT(datetime, '{desde_iso}', 126)
          AND (m.Anulada IS NULL OR m.Anulada = 0)
          AND m.Desconectivo NOT LIKE 'MB%'
        ORDER BY m.HoraFecha DESC
    """

    try:
        rows = execute_query('sigere', query) or []
    except Exception as e:
        logger.error(f"Error buscando cierres: {e}")
        return []

    if not rows:
        return []

    # Buscar nombres de circuitos en lote
    descs = list(set([
        str(r.get('Desconectivo', '')).strip()
        for r in rows if r.get('Desconectivo')
    ]))

    mapa_nombres = {}
    if descs:
        try:
            mapa_nombres = _buscar_nombres_circuitos(descs)
        except Exception as e:
            logger.warning(f"No se pudieron obtener nombres: {e}")

    resultado = []
    for r in rows:
        desc = str(r.get('Desconectivo', '')).strip()
        hora = r.get('HoraFecha')
        desc_limpio = _limpiar_codigo(desc)
        nombre = mapa_nombres.get(desc_limpio) or f"DESC: {desc_limpio}"

        resultado.append({
            'desc': desc,
            'nombre': nombre,
            'hora': hora,
            'hora_str': hora.strftime('%d/%m %H:%M') if isinstance(hora, datetime) else str(hora),
        })

    return resultado


# ═══════════════════════════════════════════════════════════════════
# 2. ENVÍO DEL MENSAJE POR msg.exe
# ═══════════════════════════════════════════════════════════════════
def enviar_msg_a_equipo(equipo, mensaje):
    """
    Envía un mensaje a un equipo con msg.exe.
    Devuelve dict: {equipo, status, detalle}
    """
    # Sanitizar comillas dobles (rompen el argumento en Windows)
    mensaje_seguro = mensaje.replace('"', '\\"')

    comando = ['msg', '*', f'/SERVER:{equipo}', mensaje_seguro]

    try:
        proceso = subprocess.run(
            comando,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_MSG,
            shell=False,
        )

        if proceso.returncode == 0:
            logger.info(f"✅ msg enviado a {equipo}")
            return {'equipo': equipo, 'status': 'OK'}
        else:
            error = (proceso.stderr or proceso.stdout or '').strip()
            logger.warning(f"⚠️ Fallo msg a {equipo}: {error}")
            return {'equipo': equipo, 'status': 'Error', 'detalle': error}

    except subprocess.TimeoutExpired:
        logger.error(f"⏱️ Timeout msg a {equipo}")
        return {'equipo': equipo, 'status': 'Timeout'}

    except FileNotFoundError:
        logger.error("❌ 'msg.exe' no encontrado. Windows Home no lo incluye.")
        return {'equipo': equipo, 'status': 'Sin_msg.exe'}

    except Exception as e:
        logger.exception(f"❌ Error inesperado msg a {equipo}: {e}")
        return {'equipo': equipo, 'status': 'Error', 'detalle': str(e)}


def enviar_mensaje_a_todos(mensaje):
    """Envía el mensaje a todos los equipos configurados."""
    resultados = []
    for equipo in EQUIPOS_A_NOTIFICAR:
        resultados.append(enviar_msg_a_equipo(equipo, mensaje))
    return resultados


# ═══════════════════════════════════════════════════════════════════
# 3. FUNCIÓN PRINCIPAL
# ═══════════════════════════════════════════════════════════════════
def procesar_cierres():
    """
    Detecta cierres recientes y envía el mensaje a las PCs.
    Esta función es la que llama el management command.
    """
    cierres = _buscar_cierres_recientes(minutos=VENTANA_MINUTOS)

    if not cierres:
        logger.debug("Sin cierres recientes.")
        return 0

    enviados = 0
    for cierre in cierres:
        # Anti-spam: no repetir el mismo circuito en X minutos
        if not _puede_notificar(cierre['desc']):
            logger.debug(f"⏭️ Saltado (anti-spam): {cierre['desc']}")
            continue

        # Construir el mensaje (aparece como ventana emergente)
        mensaje = (
            f"✅ CIRCUITO CERRADO\n\n"
            f"Circuito: {cierre['nombre']}\n"
            f"Desconectivo: {cierre['desc']}\n"
            f"Hora: {cierre['hora_str']}"
        )

        # Enviar a todos los equipos
        resultados = enviar_mensaje_a_todos(mensaje)
        ok = sum(1 for r in resultados if r['status'] == 'OK')

        logger.info(
            f"📢 {cierre['nombre']} ({cierre['desc']}) → "
            f"{ok}/{len(resultados)} equipos notificados"
        )
        enviados += 1

    return enviados