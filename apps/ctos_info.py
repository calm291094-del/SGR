# apps/ctos_info.py
"""
Módulo centralizado de datos estáticos y cálculos compartidos.
TODAS las funciones puras (sin request) viven aquí.
Los views solo orquestan: llaman a _get_*_context() y renderizan/exportan.
"""
import re
import logging
import hashlib
import json
from time import sleep
from collections import defaultdict
from datetime import datetime, timedelta, date, timezone

from django.core.cache import cache
from apps.legacy.db_connections import execute_query
from apps.legacy.models import (
    Circuito, Municipio, HerenciaCircuito, BloqueAsignacion,
)

logger = logging.getLogger(__name__)


# =============================================================================
# CAPA DE ABSTRACCIÓN: LECTURA DESDE SQLITE + CACHÉ
# =============================================================================
def _cargar_datos_en_memoria():
    logger.info("🔄 Recargando datos estáticos desde SQLite...")

    municipios_db = Municipio.objects.all().order_by('orden')
    mapa_municipio = {}
    municipio_normalizado = {}
    orden_municipios = []

    for mun in municipios_db:
        orden_municipios.append(mun.nombre_canonico)
        aliases = mun.alias.all()
        patrones = [a.valor for a in aliases if a.tipo == 'patron']
        for a in aliases:
            if a.tipo == 'normalizacion':
                municipio_normalizado[a.valor] = mun.nombre_canonico
        mapa_municipio[mun.nombre_canonico] = {
            'estadisticas': {
                'poblacion': mun.poblacion, 'cp': mun.cp,
                'circ': mun.circ, 'clientes': mun.clientes,
                'cant_circuitos': mun.cant_circuitos,
            },
            'codigos': list(mun.circuitos.values_list('codigo', flat=True)),
            'patrones_texto': patrones,
            'alias_bd': [],
        }

    circuitos_13, circuitos_33 = [], []
    for c in Circuito.objects.all():
        item = {
            'no': c.numero, 'circuito': c.nombre,
            'municipio': c.municipio.nombre_canonico if c.municipio else '',
            'codigo': c.codigo,
        }
        (circuitos_13 if c.voltaje == '13kV' else circuitos_33).append(item)

    mapa_nombres_13 = {c['codigo']: c['circuito'] for c in circuitos_13}
    mapa_nombres_33 = {c['codigo']: c['circuito'] for c in circuitos_33}

    herencia_interna = defaultdict(list)
    herencia_manual = defaultdict(list)
    for h in HerenciaCircuito.objects.all():
        if h.tipo == '13a13':
            herencia_interna[h.codigo_padre].append(h.codigo_hijo)
        else:
            herencia_manual[h.codigo_padre].append(h.codigo_hijo)

    # Deduplicar hijos de herencia manual (evita 'O395': [..., 'H2620', ...] doble)
    herencia_manual = {
        k: list(dict.fromkeys(v)) for k, v in herencia_manual.items()
    }

    bloques_raw = list(BloqueAsignacion.objects.values_list(
        'nombre_original', 'codigo', 'bloque'
    ))
    mapa_bloques = {}
    for nombre, codigo, bloque in bloques_raw:
        key_clean = re.sub(r'[^A-Za-z0-9]', '', nombre).upper()
        mapa_bloques[key_clean] = {
            'nombre_original': nombre, 'codigo': codigo, 'bloque': bloque,
        }
        key_code = re.sub(r'[^A-Za-z0-9]', '', codigo).upper()
        mapa_bloques.setdefault(key_code, {
            'nombre_original': nombre, 'codigo': codigo, 'bloque': bloque,
        })

    return {
        'mapa_municipio': mapa_municipio,
        'municipio_normalizado': municipio_normalizado,
        'orden_municipios': orden_municipios,
        'circuitos_13': circuitos_13,
        'circuitos_33': circuitos_33,
        'mapa_nombres_13': mapa_nombres_13,
        'mapa_nombres_33': mapa_nombres_33,
        'herencia_interna': dict(herencia_interna),
        'herencia_manual': dict(herencia_manual),
        'mapa_bloques': mapa_bloques,
        'codigos_circuitos_13': [c['codigo'] for c in circuitos_13],
        'codigos_33kv': list(herencia_manual.keys()),
    }


def get_data():
    data = cache.get('ctos_info_data')
    if not data:
        data = _cargar_datos_en_memoria()
        cache.set('ctos_info_data', data, None)
    return data


# --- Getters (acceso recomendado) ---
def get_mapa_municipio():        return get_data()['mapa_municipio']
def get_municipio_normalizado(): return get_data()['municipio_normalizado']
def get_orden_municipios():      return get_data()['orden_municipios']
def get_circuitos_13():          return get_data()['circuitos_13']
def get_circuitos_33():          return get_data()['circuitos_33']
def get_mapa_nombres_13():       return get_data()['mapa_nombres_13']
def get_mapa_nombres_33():       return get_data()['mapa_nombres_33']
def get_herencia_interna():      return get_data()['herencia_interna']
def get_herencia_manual():       return get_data()['herencia_manual']
def get_mapa_bloques():          return get_data()['mapa_bloques']
def get_codigos_circuitos_13():  return get_data()['codigos_circuitos_13']
def get_codigos_33kv():          return get_data()['codigos_33kv']


# =============================================================================
# ALIASES RETROCOMPATIBLES (para imports viejos tipo `from ctos_info import DATA_CIRCUITOS_13`)
# ⚠️ Se resuelven al primer acceso vía PEP 562 (module __getattr__).
# =============================================================================
_ALIAS_MAP = {
    'DATA_CIRCUITOS_13':        get_circuitos_13,
    'DATA_CIRCUITOS_33':        get_circuitos_33,
    'MAPA_NOMBRES_ESTATICOS':   get_mapa_nombres_13,
    'MAPA_NOMBRES_33KV':        get_mapa_nombres_33,
    'HERENCIA_INTERNA_13':      get_herencia_interna,
    'HERENCIA_MANUAL_33':       get_herencia_manual,
    'MAPA_MUNICIPIO_COMPLETO':  get_mapa_municipio,
    'MUNICIPIO_NORMALIZADO':    get_municipio_normalizado,
    'ORDEN_MUNICIPIOS':         get_orden_municipios,
    'CODIGOS_CIRCUITOS_13':     get_codigos_circuitos_13,
    'CODIGOS_33KV':             get_codigos_33kv,
    'MAPA_BLOQUES':             get_mapa_bloques,
}

def __getattr__(name):
    """PEP 562: resuelve aliases viejos bajo demanda sin cargar al import."""
    if name in _ALIAS_MAP:
        return _ALIAS_MAP[name]()
    if name == 'CODIGO_A_MUNICIPIO':
        return get_indices_busqueda()[0]
    if name == 'PATRON_A_MUNICIPIO':
        return get_indices_busqueda()[1]
    raise AttributeError(f"module 'apps.ctos_info' has no attribute {name!r}")

# =============================================================================
# HELPERS BÁSICOS
# =============================================================================
def _limpiar_codigo(codigo):
    if not codigo:
        return ''
    return re.sub(r'[^A-Za-z0-9]', '', str(codigo).upper())


def _normalizar_municipio(nombre):
    """Normaliza 'Fpais' → 'Frank País', 'Holguin' → 'Holguín', etc."""
    if not nombre:
        return nombre
    s = nombre.strip()
    mapa = {
        'Fpais': 'Frank País', 'FPAIS': 'Frank País',
        'Frank Pais': 'Frank País', 'F. Pais': 'Frank País',
        'Holguin': 'Holguín', 'HOLGUIN': 'Holguín',
        'Baguano': 'Báguano', 'BAGUANO': 'Báguano', 'Baguanos': 'Báguano',
        'Calixto Garcia': 'Calixto García', 'CALIXTO GARCIA': 'Calixto García',
        'Mayari': 'Mayarí', 'MAYARI': 'Mayarí',
        'CUETO': 'Cueto', 'SAGUA': 'Sagua', 'MOA': 'Moa',
    }
    return mapa.get(s, s)

# =============================================================================
# FUNCIÓN: Construir índice de búsqueda rápida
# =============================================================================
# Esta función prepara el terreno para que las búsquedas sean muy rápidas.
# Imagina que tenemos una guía telefónica gigante; buscar nombre por nombre sería lento.
# Esta función crea dos "índices" (listas cortas):
# 1. Una lista que conecta 'Códigos' con 'Municipios' (ej: H123 -> Holguín).
# 2. Una lista que conecta 'Palabras clave' con 'Municipios' (ej: CALIXTO -> Calixto García).
# También limpia los datos para que "H123" y "123" se consideren lo mismo.
# =============================================================================
def _construir_indice_busqueda():
    """Construye índices para búsqueda rápida de municipios."""
    codigo_a_municipio = {}
    patron_a_municipio = {}
    for municipio, datos in get_mapa_municipio().items():
        for cod in datos['codigos']:
            cod_limpio = re.sub(r'[^A-Za-z0-9]', '', str(cod).upper())
            if cod_limpio:
                codigo_a_municipio[cod_limpio] = municipio
                if cod_limpio.startswith('H') and len(cod_limpio) > 1:
                    codigo_a_municipio[cod_limpio[1:]] = municipio
                elif not cod_limpio.startswith('H'):
                    codigo_a_municipio[f"H{cod_limpio}"] = municipio
        
        for patron in datos['patrones_texto']:
            patron_limpio = re.sub(r'[^A-Za-z0-9]', '', patron.upper())
            if patron_limpio and len(patron_limpio) >= 3:
                patron_a_municipio[patron_limpio] = municipio

    for item in get_circuitos_33():
        codigo_raw = str(item.get('codigo', '')).strip()
        municipio_raw = str(item.get('municipio', '')).strip()
        if codigo_raw and municipio_raw:
            cod_limpio = re.sub(r'[^A-Za-z0-9]', '', codigo_raw).upper()
            if cod_limpio:
                codigo_a_municipio[cod_limpio] = municipio_raw

    return codigo_a_municipio, patron_a_municipio

def get_indices_busqueda():
    """Obtiene los índices de búsqueda (también cacheados)."""
    indices = cache.get('indices_busqueda')
    if not indices:
        indices = _construir_indice_busqueda()
        cache.set('indices_busqueda', indices, None)
    return indices

# =========================================================================
# FUNCIÓN AUXILIAR: Identificar Municipio Robusto
# =========================================================================
def _identificar_municipio_robusto(desconectivo_raw):
    if not desconectivo_raw: return None, None
    CODIGO_A_MUNICIPIO, PATRON_A_MUNICIPIO = get_indices_busqueda()
    desc = re.sub(r'[^A-Za-z0-9]', '', str(desconectivo_raw).upper())

    if not desc: return None, None

    if desc in CODIGO_A_MUNICIPIO: return CODIGO_A_MUNICIPIO[desc], 'alta'
    for codigo, municipio in CODIGO_A_MUNICIPIO.items():
        if len(codigo) >= 3 and codigo in desc: return municipio, 'alta'
    for patron, municipio in PATRON_A_MUNICIPIO.items():
        if len(patron) >= 4 and patron in desc: return municipio, 'media'
    for patron, municipio in PATRON_A_MUNICIPIO.items():
        if len(patron) >= 3 and patron in desc: return municipio, 'baja'
    return 'Fuera', 'ninguna'


# =============================================================================
# CLIENTES REALES — con CACHÉ por conjunto de códigos
# =============================================================================
_TTL_CLIENTES = 1800   # 30 min

def _hash_codigos(codigos):
    raw = '|'.join(sorted(codigos))
    return hashlib.md5(raw.encode()).hexdigest()[:12]

def _obtener_clientes_subsistema_v2(lista_codigos):
    if not lista_codigos:
        return {}

    codigos_limpios = sorted(set(
        _limpiar_codigo(c) for c in lista_codigos if c
    ))
    if not codigos_limpios:
        return {}

    cache_key = f'clientes_sub_v2:{_hash_codigos(codigos_limpios)}'
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    mapa_clientes_final = {}
    mapa_codigo_a_subsistema = {}
    subsistemas_a_buscar = set()
    try:
        codigos_sql = ",".join([f"'{c}'" for c in codigos_limpios])
        q_seccion = f"""
            SELECT Codigo, Circuito
            FROM dbo.DesconectivoSeccion WITH (NOLOCK)
            WHERE Codigo IN ({codigos_sql})
        """
        for row in (execute_query('sigere', q_seccion) or []):
            cod = _limpiar_codigo(row.get('Codigo', ''))
            circ = _limpiar_codigo(row.get('Circuito', ''))
            if cod and circ:
                mapa_codigo_a_subsistema[cod] = circ
                subsistemas_a_buscar.add(circ)

        if subsistemas_a_buscar:
            subsis_sql = ",".join([f"'{s}'" for s in subsistemas_a_buscar])
            q_sub = f"""
                WITH ClientesRecientes AS (
                    SELECT codigoSubsistema, cant_Clientes,
                        ROW_NUMBER() OVER(
                            PARTITION BY codigoSubsistema ORDER BY fecha DESC
                        ) as rn
                    FROM dbo.Clientes_Totales_Subsistema WITH (NOLOCK)
                    WHERE codigoSubsistema IN ({subsis_sql})
                )
                SELECT codigoSubsistema, cant_Clientes
                FROM ClientesRecientes WHERE rn = 1
            """
            for row in (execute_query('sigere', q_sub) or []):
                key = _limpiar_codigo(row.get('codigoSubsistema', ''))
                if key:
                    mapa_clientes_final[key] = row.get('cant_Clientes') or 0

        # Reordenar por código original (no por subsistema)
        result = {
            cod: mapa_clientes_final.get(mapa_codigo_a_subsistema.get(cod, ''), 0)
            for cod in codigos_limpios
        }
        cache.set(cache_key, result, _TTL_CLIENTES)
        return result
    except Exception as e:
        logger.error(f"_obtener_clientes_subsistema_v2: {e}")
        return {c: 0 for c in codigos_limpios}
    

def _obtener_mapa_clientes_ap(lista_desconectivos):
    if not lista_desconectivos:
        return {}

    codigos = sorted(set(_limpiar_codigo(d) for d in lista_desconectivos if d))
    if not codigos:
        return {}

    cache_key = f'clientes_ap:{_hash_codigos(codigos)}'
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    search_terms = set()
    for c in codigos:
        search_terms.add(c)
        if c.startswith('H'):
            search_terms.add(c[1:])
        else:
            search_terms.add(f"H{c}")

    resultados = defaultdict(int)
    try:
        q = """
            SELECT CircuitoP, Circuito33, Clientes
            FROM dbo.ap_circuitos WITH (NOLOCK)
            WHERE Clientes IS NOT NULL AND Clientes > 0
        """
        for row in (execute_query('sigere', q) or []):
            cp = _limpiar_codigo(row.get('CircuitoP', ''))
            c33 = _limpiar_codigo(row.get('Circuito33', ''))
            clientes = row.get('Clientes') or 0
            matched = None
            if cp in search_terms:
                matched = cp
            elif c33:
                for term in search_terms:
                    if term in c33:
                        matched = term
                        break
            if matched:
                if cp == matched:
                    resultados[matched] = max(resultados[matched], clientes)
                else:
                    resultados[matched] += clientes
    except Exception as e:
        logger.error(f"_obtener_mapa_clientes_ap: {e}")

    final = {}
    for term in search_terms:
        v = resultados.get(term, 0)
        if v == 0:
            alt = term[1:] if term.startswith('H') else f"H{term}"
            v = resultados.get(alt, 0)
        final[term] = v
    cache.set(cache_key, final, _TTL_CLIENTES)
    return final


def _obtener_mapa_clientes():
    mapa = {}
    try:
        q = """
            SELECT CircuitoP, Circuito33, Clientes
            FROM dbo.ap_circuitos WITH (NOLOCK)
            WHERE Clientes IS NOT NULL AND Clientes > 0
        """
        for row in (execute_with_retry('sigere', q) or []):
            cp = _limpiar_codigo(row.get('CircuitoP', ''))
            c33 = _limpiar_codigo(row.get('Circuito33', ''))
            clientes = row.get('Clientes') or 0
            if cp and clientes > 0: mapa[cp] = clientes
            if c33 and clientes > 0: mapa[c33] = clientes
    except Exception as e:
        logger.error(f"_obtener_mapa_clientes: {e}")
    return mapa


def _buscar_clientes_para_codigo(codigo_limpio, mapa_clientes):
    if codigo_limpio in mapa_clientes:
        return mapa_clientes[codigo_limpio]
    if codigo_limpio.startswith('H'):
        alt = codigo_limpio[1:]
        if alt in mapa_clientes: return mapa_clientes[alt]
    else:
        alt = f"H{codigo_limpio}"
        if alt in mapa_clientes: return mapa_clientes[alt]
    for cod, cli in mapa_clientes.items():
        if codigo_limpio in cod or cod in codigo_limpio:
            return cli
    return 0


def _sumar_clientes_municipio(codigos_lista, mapa_subsistema, mapa_legacy):
    """Suma deduplicando variantes H/0/O."""
    total, vistos = 0, set()
    for codigo in codigos_lista:
        cod = _limpiar_codigo(codigo)
        clave_dedup = cod.lstrip('H') if cod.startswith('H') else cod
        if clave_dedup in vistos:
            continue
        vistos.add(clave_dedup)
        v = mapa_subsistema.get(cod) or mapa_legacy.get(cod) or 0
        total += v
    return total


def _obtener_mapa_herencia_inversa(desconectivos_no_identificados):
    if not desconectivos_no_identificados:
        return {}
    mapa_herencia_inversa = {}
    cod_map, pat_map = get_indices_busqueda()
    try:
        condiciones = []
        for desc in desconectivos_no_identificados:
            desc_limpio = _limpiar_codigo(desc)
            if desc_limpio:
                condiciones.append(f"Circuito33 LIKE '%{desc_limpio}%'")
        if not condiciones:
            return {}
        condiciones_sql = " OR ".join(condiciones[:100])
        q = f"""
            SELECT CircuitoP, Circuito33, Clientes
            FROM dbo.ap_circuitos WITH (NOLOCK)
            WHERE {condiciones_sql}
        """
        for row in (execute_query('sigere', q) or []):
            c33 = _limpiar_codigo(row.get('Circuito33', ''))
            cp = _limpiar_codigo(row.get('CircuitoP', ''))
            clientes = row.get('Clientes') or 0
            mun = None
            for codigo, m in cod_map.items():
                if len(codigo) >= 3 and codigo in cp:
                    mun = m; break
            if not mun:
                for pat, m in pat_map.items():
                    if len(pat) >= 4 and pat in cp:
                        mun = m; break
            if mun and mun in get_mapa_municipio():
                prev = mapa_herencia_inversa.get(c33)
                if not prev or clientes > prev[1]:
                    mapa_herencia_inversa[c33] = (mun, clientes)
    except Exception as e:
        logger.error(f"_obtener_mapa_herencia_inversa: {e}")
    return mapa_herencia_inversa


def _buscar_en_herencia_inversa(desc_limpio, mapa):
    if desc_limpio in mapa:
        return mapa[desc_limpio]
    for c33, datos in mapa.items():
        if len(c33) >= 4 and c33 in desc_limpio:
            return datos
    for c33, datos in mapa.items():
        if len(desc_limpio) >= 4 and desc_limpio in c33:
            return datos
    return None, 0


def _obtener_padre_13kv(codigo_hijo):
    for padre, hijos in get_herencia_manual().items():
        if codigo_hijo in hijos:
            return padre
    return None


# =========================================================================
# Helper para limpiar códigos (si no está definido en tu archivo)
# =========================================================================
def execute_with_retry(db_name, query, params=None, retries=2):
    for i in range(retries):
        try:
            return execute_query(db_name, query, params)
        except Exception as e:
            if i < retries - 1 and '1205' in str(e):
                logger.warning(f"Deadlock, reintentando ({i+1}/{retries})...")
                sleep(0.5)
                continue
            raise


# =============================================================================
# FUNCIÓN COMPARTIDA: Buscar Nombres de Circuitos
# =============================================================================
def _buscar_nombres_circuitos(lista_desconectivos):
    if not lista_desconectivos:
        return {}
    mapa_nombres_final = {}
    try:
        lista_busqueda = []
        for d in lista_desconectivos:
            d_clean = _limpiar_codigo(d)
            if not d_clean:
                continue
            lista_busqueda.append(f"'{d_clean}'")
            if d_clean.startswith('H'):
                lista_busqueda.append(f"'{d_clean[1:]}'")
            else:
                lista_busqueda.append(f"'H{d_clean}'")
            if d_clean.startswith('O') and len(d_clean) > 1 and d_clean[1:].isdigit():
                lista_busqueda.append(f"'{d_clean[1:]}'")
                lista_busqueda.append(f"'0{d_clean[1:]}'")
            if d_clean.startswith('0') and len(d_clean) > 1:
                lista_busqueda.append(f"'O{d_clean[1:]}'")
        if not lista_busqueda:
            return {}
        search_str = ", ".join(list(set(lista_busqueda)))

        res_secc = execute_with_retry('sigere', f"""
            SELECT codigo, Circuito
            FROM dbo.DesconectivoSeccion WITH (NOLOCK)
            WHERE codigo IN ({search_str})
        """) or []
        map_desc_to_circ, codigos_circuito = {}, set()
        for r in res_secc:
            k = str(r.get('codigo', '')).strip().upper()
            v = str(r.get('Circuito', '')).strip().upper()
            if k and v:
                map_desc_to_circ[k] = v
                codigos_circuito.add(v)

        map_nombres_bd = {}
        if codigos_circuito:
            circ_str = ", ".join([f"'{c}'" for c in codigos_circuito])
            for r in (execute_with_retry('sigere', f"""
                SELECT CodigoCircuito, NombreAntiguo
                FROM dbo.CircuitosPrimarios WITH (NOLOCK)
                WHERE CodigoCircuito IN ({circ_str})
            """) or []):
                map_nombres_bd[str(r.get('CodigoCircuito', '')).strip().upper()] = str(r.get('NombreAntiguo', '')).strip()
            for r in (execute_with_retry('sigere', f"""
                SELECT CodigoCircuito, NombreCircuito
                FROM CircuitosSubtransmision WITH (NOLOCK)
                WHERE CodigoCircuito IN ({circ_str})
            """) or []):
                map_nombres_bd[str(r.get('CodigoCircuito', '')).strip().upper()] = str(r.get('NombreCircuito', '')).strip()

        for desc_raw in lista_desconectivos:
            desc = str(desc_raw).strip().upper()
            desc_limpio = _limpiar_codigo(desc)
            nombre = None
            cod_circ = map_desc_to_circ.get(desc)
            if not cod_circ and desc.startswith('O') and len(desc) > 1 and desc[1:].isdigit():
                cod_circ = map_desc_to_circ.get(desc[1:])
            if not cod_circ and desc.startswith('H'):
                cod_circ = map_desc_to_circ.get(desc[1:])
            if not cod_circ and desc.startswith('0') and len(desc) > 1:
                cod_circ = map_desc_to_circ.get(f"O{desc[1:]}")
            if cod_circ:
                nombre = map_nombres_bd.get(cod_circ.strip().upper())
            if not nombre:
                nombre = get_mapa_nombres_13().get(desc_limpio)
                if not nombre and desc_limpio.startswith('H'):
                    nombre = get_mapa_nombres_13().get(desc_limpio[1:])
                if not nombre:
                    nombre = get_mapa_nombres_33().get(desc_limpio)
            mapa_nombres_final[desc_limpio] = nombre or f"DESC: {desc_limpio}"
    except Exception as e:
        logger.error(f"_buscar_nombres_circuitos: {e}")
    return mapa_nombres_final


# =============================================================================
# FUNCIÓN COMPARTIDA: Aplicar Herencia de Eventos
# =============================================================================
def _aplicar_herencia_eventos(eventos_por_desc, apply_inheritance=True, include_33kv=False):
    """
    Aplica herencia de eventos:
      - Interna 13kV → 13kV  (get_herencia_interna)
      - Manual  33kV → 13kV  (get_herencia_manual)

    CORREGIDO:
      - Elimina TODOS los padres 33kV del resultado (no solo el último).
      - No lanza NameError si get_herencia_manual() está vacío.
    """
    if not apply_inheritance:
        return eventos_por_desc

    CAMPOS_NO_HEREDADOS = {
        'NOMBRECIRCUITO', 'nombre', 'Nombre', 'nombre_circuito', 'Circuito',
    }

    # 1. Interna 13kV → 13kV
    for fuente, destinos in get_herencia_interna().items():
        cf = _limpiar_codigo(fuente)
        if cf not in eventos_por_desc:
            continue
        orig = eventos_por_desc[cf]
        for destino in destinos:
            cd = _limpiar_codigo(destino)
            eventos_por_desc.setdefault(cd, [])
            for ev in orig:
                copia = {k: v for k, v in ev.items() if k not in CAMPOS_NO_HEREDADOS}
                copia['heredado_de'] = cf
                eventos_por_desc[cd].append(copia)

    # 2. Manual 33kV → 13kV
    padres_33 = []
    for fuente_33, lista_13 in get_herencia_manual().items():
        cf33 = _limpiar_codigo(fuente_33)
        padres_33.append(cf33)
        if cf33 not in eventos_por_desc:
            continue
        orig = eventos_por_desc[cf33]
        for destino in lista_13:
            cd = _limpiar_codigo(destino)
            eventos_por_desc.setdefault(cd, [])
            for ev in orig:
                copia = {k: v for k, v in ev.items() if k not in CAMPOS_NO_HEREDADOS}
                copia['heredado_de'] = cf33
                copia['es_padre_33kv'] = True
                eventos_por_desc[cd].append(copia)

    # 3. Eliminar padres 33kV si no se piden
    if not include_33kv:
        for cf33 in padres_33:
            eventos_por_desc.pop(cf33, None)
    return eventos_por_desc


# =========================================================================
# FUNCIÓN: Verificar Integridad de Datos Estáticos
# =========================================================================
def _verificar_integridad_datos():
    vistos, duplicados = set(), []
    for item in get_circuitos_13():
        cod = str(item.get('codigo', '')).strip().upper()
        if cod in vistos:
            duplicados.append(cod)
        else:
            vistos.add(cod)
    return duplicados


# =========================================================================
# FUNCIÓN: Obtener Info Completa del Circuito
# =========================================================================
def _get_info_circuito(codigo):
    cod = _limpiar_codigo(codigo)
    for item in get_circuitos_13():
        if _limpiar_codigo(item.get('codigo')) == cod:
            return {
                'nombre': item.get('circuito'),
                'municipio': item.get('municipio'),
                'codigo': item.get('codigo'),
                'fuente': 'Estático (SQLite)',
            }
    nombre = get_mapa_nombres_13().get(cod)
    if nombre:
        return {'nombre': nombre, 'municipio': 'Desconocido (Mapa)',
                'codigo': codigo, 'fuente': 'Mapa Dinámico'}
    return {'nombre': f'Circuito {codigo}', 'municipio': 'No Identificado',
            'codigo': codigo, 'fuente': 'Desconocido'}


# =============================================================================
# HELPER: Emparejar eventos (apertura/cierre) de forma CORRECTA
# =============================================================================
def _emparejar_eventos_para_reporte(lista_eventos):
    """Devuelve el ÚLTIMO par significativo (apertura, cierre, es_abierto)."""
    if not lista_eventos:
        return None, None, None
    ord_evs = sorted(lista_eventos, key=lambda x: x.get('fecha') or datetime.min)
    ultimo = ord_evs[-1]
    if int(ultimo.get('accion', 0) or 0) == 1:
        return ultimo['fecha'], None, True
    if int(ultimo.get('accion', 0) or 0) == 2:
        cierre = ultimo['fecha']
        for ev in reversed(ord_evs[:-1]):
            if int(ev.get('accion', 0) or 0) == 1:
                return ev['fecha'], cierre, False
        return None, cierre, False
    return None, None, None


# =============================================================================
# FUNCIÓN _obtener_y_procesar_vinculados
# =============================================================================
def _obtener_y_procesar_vinculados(dias_atras=7, include_33kv=False):
    q = f"""
    SELECT m.Desconectivo, m.HoraFecha, m.Accion, m.Anulada, b.Id_Bloque
    FROM dbo.BloquesManip b WITH (NOLOCK)
    INNER JOIN dbo.manipulaciones m WITH (NOLOCK) ON b.Id_Bloque = m.Id_Bloque
    WHERE b.Tipo = 13 
      AND m.Accion IN (1, 2) 
      AND (m.Anulada IS NULL OR m.Anulada = 0)
      AND m.Desconectivo NOT LIKE 'MB%%' 
      AND CAST(m.HoraFecha AS DATE) >= DATEADD(day, -{dias_atras}, GETDATE())
    ORDER BY m.Desconectivo, m.HoraFecha ASC
    """
    raw = execute_with_retry('sigere', q) or []
    now = datetime.now()
    eventos_agrupados = defaultdict(list)
    for row in raw:
        desc = row.get('Desconectivo')
        if desc:
            eventos_agrupados[desc].append({
                'fecha': row.get('HoraFecha'),
                'accion': row.get('Accion'),
                'Id_Bloque': row.get('Id_Bloque'),
            })
    # eventos_agrupados = _aplicar_herencia_eventos(eventos_agrupados, include_33kv=include_33kv)

    processed = []
    for desc, lista in eventos_agrupados.items():
        if not lista:
            continue

        bloques = defaultdict(list)
        for ev in lista:
            bl = ev.get('Id_Bloque')
            clave = f"{bl}__{desc}" if bl is not None else f"__sb__{desc}"
            bloques[clave].append(ev)

        # Detectar aperturas duplicadas por timestamp
        aperturas_ts = defaultdict(list)
        for clave, evs in bloques.items():
            for ev in evs:
                if int(ev.get('accion', 0) or 0) == 1:
                    ts = ev.get('fecha')
                    if ts is not None:
                        aperturas_ts[ts].append(clave)
        descartar = set()
        for ts, claves in aperturas_ts.items():
            if len(claves) < 2:
                continue
            con_c = [c for c in claves if any(
                int(e.get('accion', 0) or 0) == 2
                and e.get('fecha') is not None and e.get('fecha') > ts
                for e in bloques[c]
            )]
            sin_c = [c for c in claves if c not in con_c]
            if con_c and sin_c:
                descartar.update(sin_c)
        for k in descartar:
            bloques.pop(k, None)

        # Emparejar por bloque y quedarnos con el par más reciente
        mejor_a1, mejor_a2, mejor_ab = None, None, False
        for evs in bloques.values():
            a1, a2, ab = _emparejar_eventos_para_reporte(evs)
            if a1 is None:
                continue
            if mejor_a1 is None or a1 > mejor_a1:
                mejor_a1, mejor_a2, mejor_ab = a1, a2, ab
        if mejor_a1 is None:
            continue

        min_cont = int((now - mejor_a1).total_seconds() / 60) if mejor_a1 else 0
        min_serv = int((now - mejor_a2).total_seconds() / 60) if mejor_a2 else 0
        min_calc = 0
        if mejor_a1 and mejor_a2:
            min_calc = int((mejor_a2 - mejor_a1).total_seconds() / 60)

        color = 'bg-secondary'
        if mejor_ab:
            if min_cont >= 1440: color = 'bg-danger'
            elif min_cont >= 240: color = 'bg-warning text-dark'
            else: color = 'bg-success'

        processed.append({
            'DESCONECTIVO': desc,
            'NOMBRECIRCUITO': '(Pendiente)',
            'FECHA_A1': mejor_a1,
            'FECHA_A2': mejor_a2,
            'TIEMPO_CALCULADO': f"{min_calc // 60:02d}:{min_calc % 60:02d}" if mejor_a1 and mejor_a2 else "---",
            'TIEMPO_SERVICIO': f"{min_serv // 60:02d}:{min_serv % 60:02d}" if mejor_a2 else "---",
            'TIEMPO_CONTINUO': f"{min_cont // 60:02d}:{min_cont % 60:02d}" if mejor_a1 else "---",
            'BADGE_COLOR': color,
            'CLIENTES_AFECTADOS': 0,
            'MIN_CONTINUO': min_cont,
            'MIN_SERVICIO': min_serv,
            'es_abierto': mejor_ab,
        })

    if processed:
        descs = list(set([d['DESCONECTIVO'] for d in processed if d.get('DESCONECTIVO')]))
        mapa_nombres = _buscar_nombres_circuitos(descs)
        for row in processed:
            row['NOMBRECIRCUITO'] = mapa_nombres.get(
                _limpiar_codigo(row['DESCONECTIVO']), row['NOMBRECIRCUITO']
            )

        descs_limpios = list(set(
            _limpiar_codigo(d['DESCONECTIVO'])
            for d in processed if d.get('DESCONECTIVO')
        ))
        mapa_cli = _obtener_clientes_subsistema_v2(descs_limpios)
        # Fallback AP si menos del 50% encontrados
        if sum(1 for v in mapa_cli.values() if v > 0) < len(descs_limpios) * 0.5:
            mapa_ap = _obtener_mapa_clientes_ap(descs_limpios)
            for desc, cli in mapa_ap.items():
                if cli > 0 and not mapa_cli.get(desc):
                    mapa_cli[desc] = cli
        for row in processed:
            row['CLIENTES_AFECTADOS'] = mapa_cli.get(
                _limpiar_codigo(row['DESCONECTIVO']), 0
            )

    if not include_33kv:
        codigos_33 = set(get_codigos_33kv())
        processed = [r for r in processed if r['DESCONECTIVO'] not in codigos_33]
    return processed


# =============================================================================
# FUNCIÓN AUXILIAR: FILTRAR POR MALLA (Energizada = False)
# =============================================================================
def _filtrar_cerrados_por_malla(lista_cerrados):
    if not lista_cerrados:
        return []
    try:
        descs = list(set(str(r.get('DESCONECTIVO')).strip().upper() for r in lista_cerrados if r.get('DESCONECTIVO')))
        if not descs:
            return lista_cerrados
        formatted = ", ".join([f"'{d}'" for d in descs])
        q = f"SELECT Alimentador, Energizada FROM MallaSecciones WITH (NOLOCK) WHERE Alimentador IN ({formatted})"
        mapa = {str(r.get('Alimentador')).strip().upper(): r.get('Energizada')
                for r in (execute_query('sigere', q) or [])}
        filtrada = []
        for item in lista_cerrados:
            desc = str(item.get('DESCONECTIVO')).strip().upper()
            est = mapa.get(desc)
            if not (est is False or est == 0 or
                    (isinstance(est, str) and est.upper() == 'FALSE')):
                filtrada.append(item)
        return filtrada
    except Exception as e:
        logger.error(f"_filtrar_cerrados_por_malla: {e}")
        return lista_cerrados


# =============================================================================
# FUNCIÓN AUXILIAR: FILTRAR ABIERTOS POR MALLA (Energizada = True)
# =============================================================================
def _filtrar_abiertos_por_malla(lista_abiertos):
    if not lista_abiertos:
        return []
    try:
        descs = list(set(str(r.get('DESCONECTIVO')).strip().upper() for r in lista_abiertos if r.get('DESCONECTIVO')))
        if not descs:
            return lista_abiertos
        formatted = ", ".join([f"'{d}'" for d in descs])
        q = f"SELECT Alimentador, Energizada FROM MallaSecciones WITH (NOLOCK) WHERE Alimentador IN ({formatted})"
        mapa = {str(r.get('Alimentador')).strip().upper(): r.get('Energizada')
                for r in (execute_query('sigere', q) or [])}
        filtrada = []
        for item in lista_abiertos:
            desc = str(item.get('DESCONECTIVO')).strip().upper()
            est = mapa.get(desc)
            if not (est is True or est == 1 or
                    (isinstance(est, str) and est.upper() == 'TRUE')):
                filtrada.append(item)
        return filtrada
    except Exception as e:
        logger.error(f"_filtrar_abiertos_por_malla: {e}")
        return lista_abiertos


# =============================================================================
# FUNCIÓN AUXILIAR: PROCESAR CERRADOS
# =============================================================================
def _procesar_cerrados_base(eventos_raw):
    """Procesa eventos cerrados, calcula tiempos y busca nombres/clientes."""
    cerrados_lista, desc_eventos = [], {}
    for row in eventos_raw:
        desc = row.get('Desconectivo')
        if not desc:
            continue
        desc_eventos.setdefault(desc, []).append({
            'fecha': row.get('HoraFecha'), 'accion': row.get('Accion'),
        })

    desc_para_nombres = []
    for desc, evs in desc_eventos.items():
        ultimo = evs[-1]
        if ultimo['accion'] != 2:
            continue
        fecha_cierre = ultimo['fecha']
        fecha_ap = None
        for i in range(len(evs) - 2, -1, -1):
            if evs[i]['accion'] == 1:
                fecha_ap = evs[i]['fecha']; break
        if not fecha_ap:
            continue
        dur = int((fecha_cierre - fecha_ap).total_seconds() / 60)
        serv = int((datetime.now() - fecha_cierre).total_seconds() / 60)
        color = 'bg-danger text-white' if serv >= 180 else 'bg-secondary'
        cerrados_lista.append({
            'DESCONECTIVO': desc,
            'NOMBRECIRCUITO': '(Pendiente)',
            'FECHA_A1': fecha_ap,
            'FECHA_A2': fecha_cierre,
            'TIEMPO_CALCULADO': f"{dur // 60:02d}:{dur % 60:02d}",
            'TIEMPO_SERVICIO': f"{serv // 60:02d}:{serv % 60:02d}",
            'TIEMPO_CONTINUO': '---',
            'BADGE_COLOR_SERVICIO': color,
            'MIN_SERVICIO': serv,
            'CLIENTES_AFECTADOS': 0,
        })
        desc_para_nombres.append(desc)

    if desc_para_nombres:
        mapa_nombres = _buscar_nombres_circuitos(desc_para_nombres)
        mapa_clientes = _obtener_clientes_subsistema_v2(
            [_limpiar_codigo(d) for d in desc_para_nombres]
        )
        for row in cerrados_lista:
            cod = _limpiar_codigo(row['DESCONECTIVO'])
            row['NOMBRECIRCUITO'] = mapa_nombres.get(cod, f"COD: {cod}")
            row['CLIENTES_AFECTADOS'] = mapa_clientes.get(cod, 0)
    return cerrados_lista


# =========================================================================
# FUNCIÓN AUXILIAR: Obtener Zona Afectada
# =========================================================================
def _obtener_zona_afectada(interruptor):
    if not interruptor:
        return ""
    desc = _limpiar_codigo(interruptor)
    try:
        for col in ('Circuito33', 'CircuitoP'):
            q = f"SELECT ZonaAfectada FROM dbo.ap_circuitos WITH (NOLOCK) WHERE {col} LIKE '%{desc}%'"
            zonas = [str(r.get('ZonaAfectada', '')).strip()
                     for r in (execute_query('sigere', q) or [])
                     if r.get('ZonaAfectada')]
            if zonas:
                return ", ".join(zonas)
    except Exception as e:
        logger.error(f"_obtener_zona_afectada({interruptor}): {e}")
    return ""


# =============================================================================
# FUNCIÓN: Obtener Consumo Energético Real por Circuito (CORREGIDA)
# =============================================================================
# Esta función obtiene el consumo real (kWh), facturación y pérdidas de los circuitos
# usando la misma lógica de cruzar tablas que _obtener_y_procesar_vinculados:
# 1. Mapea nuestros códigos a códigos internos de la BD
# 2. Consulta las tablas de consumo con los códigos internos
# 3. Mapea los resultados de vuelta a nuestros códigos
# =============================================================================
def _obtener_consumo_circuitos(lista_codigos, mes=None, anno=None):
    """
    Obtiene consumo real, facturación y pérdidas para una lista de circuitos.
    Usa lógica de cruzar tablas (igual que _obtener_y_procesar_vinculados).
    
    Args:
        lista_codigos: Lista de códigos de circuitos (ej: ['4230', 'H2620', '4455'])
        mes: Mes específico (1-12). Si es None, usa el mes anterior.
        anno: Año específico. Si es None, usa el año actual.
    
    Returns:
        dict: {
            codigo_limpio: {
                'consumo_kwh': float,
                'facturacion_kwh': float,
                'consumo_empresa': float,
                'perdidas_kwh': float,
                'porc_perdidas': float,
                'residencial': float,
                'estatal_mayor': float,
                'estatal_menor': float,
                'fuente': str,
                'mes': int,
                'anno': int
            }
        }
    """
    from datetime import datetime
    
    if not lista_codigos:
        return {}
    
    # Si no se especifica mes/año, usar el mes anterior
    ahora = datetime.now()
    if mes is None:
        mes = ahora.month - 1 if ahora.month > 1 else 12
        anno = ahora.year if ahora.month > 1 else ahora.year - 1
    
    mapa_consumo = {}
    
    # =========================================================================
    # PASO 1: Preparar lista de códigos limpios
    # =========================================================================
    codigos_limpios = list(set([
        re.sub(r'[^A-Za-z0-9]', '', str(c).upper()) 
        for c in lista_codigos if c
    ]))
    
    if not codigos_limpios:
        return {}
    
    # =========================================================================
    # PASO 2: MAPEO DE CÓDIGOS (Igual que _obtener_y_procesar_vinculados)
    # Buscamos los códigos internos de la BD para cada uno de nuestros códigos
    # =========================================================================
    mapa_nuestro_a_bd = {}  # {nuestro_codigo: codigo_bd}
    mapa_bd_a_nuestro = {}  # {codigo_bd: nuestro_codigo}
    
    try:
        # Generar lista de búsqueda inteligente (con variantes H, O, etc.)
        lista_busqueda = []
        for codigo in codigos_limpios:
            lista_busqueda.append(f"'{codigo}'")
            if codigo.startswith('H'):
                lista_busqueda.append(f"'{codigo[1:]}'")
            elif not codigo.startswith('H'):
                lista_busqueda.append(f"'H{codigo}'")
            # Variantes O/0
            if codigo.startswith('O') and len(codigo) > 1 and codigo[1:].isdigit():
                lista_busqueda.append(f"'{codigo[1:]}'")
                lista_busqueda.append(f"'0{codigo[1:]}'")
            elif codigo.startswith('0') and len(codigo) > 1:
                lista_busqueda.append(f"'O{codigo[1:]}'")
        
        lista_busqueda = list(set(lista_busqueda))
        search_str = ",".join(lista_busqueda)
        
        # =========================================================================
        # 2A. Buscar en DesconectivoSeccion (Mapeo Código -> Circuito)
        # =========================================================================
        query_seccion = f"""
            SELECT codigo, Circuito 
            FROM dbo.DesconectivoSeccion WITH (NOLOCK) 
            WHERE codigo IN ({search_str})
        """
        res_seccion = execute_query('sigere', query_seccion)
        
        map_desc_to_circ = {}
        codigos_circuito = set()
        
        for r in res_seccion:
            k = str(r.get('codigo', '')).strip().upper()
            v = str(r.get('Circuito', '')).strip().upper()
            if k and v:
                map_desc_to_circ[k] = v
                codigos_circuito.add(v)
        
        # =========================================================================
        # 2B. Buscar en CircuitosPrimarios y Subtransmision para obtener códigos internos
        # =========================================================================
        map_nombres_bd = {}
        if codigos_circuito:
            circ_str = ",".join([f"'{c}'" for c in codigos_circuito])
            
            # Primarios (13kV)
            query_primarios = f"""
                SELECT CodigoCircuito, NombreAntiguo, SubAlimentadora
                FROM dbo.CircuitosPrimarios WITH (NOLOCK) 
                WHERE CodigoCircuito IN ({circ_str})
            """
            res_primarios = execute_query('sigere', query_primarios)
            for r in res_primarios:
                cod_circ = str(r.get('CodigoCircuito', '')).strip().upper()
                nombre = str(r.get('NombreAntiguo', '')).strip()
                sub_alim = str(r.get('SubAlimentadora', '')).strip().upper()
                map_nombres_bd[cod_circ] = nombre
                
                # Mapear SubAlimentadora como código interno si existe
                if sub_alim:
                    map_nombres_bd[cod_circ] = nombre
                    # El SubAlimentadora puede ser el código interno en MES_Balance
                    # Lo guardamos para usarlo después
            
            # Subtransmision (33kV)
            query_sub = f"""
                SELECT CodigoCircuito, NombreCircuito
                FROM dbo.CircuitosSubtransmision WITH (NOLOCK) 
                WHERE CodigoCircuito IN ({circ_str})
            """
            res_sub = execute_query('sigere', query_sub)
            for r in res_sub:
                cod_circ = str(r.get('CodigoCircuito', '')).strip().upper()
                nombre = str(r.get('NombreCircuito', '')).strip()
                map_nombres_bd[cod_circ] = nombre
        
        # =========================================================================
        # 2C. Construir mapeo bidireccional
        # =========================================================================
        for codigo_nuestro in codigos_limpios:
            # Intento 1: Match directo
            codigo_circ = map_desc_to_circ.get(codigo_nuestro)
            
            # Intento 2: Variantes H
            if not codigo_circ and codigo_nuestro.startswith('H'):
                codigo_circ = map_desc_to_circ.get(codigo_nuestro[1:])
            elif not codigo_circ:
                codigo_circ = map_desc_to_circ.get(f"H{codigo_nuestro}")
            
            # Intento 3: Variantes O/0
            if not codigo_circ and codigo_nuestro.startswith('O'):
                codigo_circ = map_desc_to_circ.get(codigo_nuestro[1:])
                if not codigo_circ:
                    codigo_circ = map_desc_to_circ.get(f"0{codigo_nuestro[1:]}")
            elif not codigo_circ and codigo_nuestro.startswith('0'):
                codigo_circ = map_desc_to_circ.get(f"O{codigo_nuestro[1:]}")
            
            if codigo_circ:
                # El código del circuito es nuestro identificador interno
                mapa_nuestro_a_bd[codigo_nuestro] = codigo_circ
                mapa_bd_a_nuestro[codigo_circ] = codigo_nuestro
                
                # También mapear variantes
                if codigo_circ.startswith('H'):
                    mapa_bd_a_nuestro[codigo_circ[1:]] = codigo_nuestro
                else:
                    mapa_bd_a_nuestro[f"H{codigo_circ}"] = codigo_nuestro
        
        logger.info(f"🔗 Mapeo completado: {len(mapa_nuestro_a_bd)} códigos mapeados")
        
    except Exception as e:
        logger.error(f"❌ Error en mapeo de códigos: {e}")
        # Si falla el mapeo, usar los códigos originales directamente
        for codigo in codigos_limpios:
            mapa_nuestro_a_bd[codigo] = codigo
            mapa_bd_a_nuestro[codigo] = codigo
    
    # =========================================================================
    # PASO 3: FUENTE 1 - MES_BalancePor_CtoPrimario
    # Usamos los códigos mapeados para buscar en la tabla
    # =========================================================================
    codigos_bd_unicos = list(set(mapa_nuestro_a_bd.values()))
    
    try:
        codigos_sql = ",".join([f"'{c}'" for c in codigos_bd_unicos])
        query = f"""
            SELECT 
                ctoPrimario,
                mes,
                anno,
                eTotalDisponibleEnCto,
                factClientesPorCto,
                factSectorResidencial,
                factSectorEstatalMayor,
                factSectorEstatalMenor,
                consumoEmpresa,
                pCtoDistribucion,
                pPorcPCtoDistribucion
            FROM dbo.MES_BalancePor_CtoPrimario WITH (NOLOCK)
            WHERE mes = {mes} 
              AND anno = {anno}
              AND ctoPrimario IN ({codigos_sql})
        """
        resultados = execute_query('sigere', query)
        
        for row in resultados:
            codigo_bd = str(row.get('ctoPrimario', '')).strip().upper()
            
            # Buscar nuestro código original usando el mapeo inverso
            codigo_nuestro = mapa_bd_a_nuestro.get(codigo_bd)
            
            if not codigo_nuestro:
                # Intentar variantes
                if codigo_bd.startswith('H'):
                    codigo_nuestro = mapa_bd_a_nuestro.get(codigo_bd[1:])
                else:
                    codigo_nuestro = mapa_bd_a_nuestro.get(f"H{codigo_bd}")
            
            if codigo_nuestro:
                # Los valores están en MWh, convertimos a kWh (*1000)
                e_total = (row.get('eTotalDisponibleEnCto') or 0) * 1000
                fact_cto = (row.get('factClientesPorCto') or 0) * 1000
                consumo_emp = (row.get('consumoEmpresa') or 0) * 1000
                perdidas = (row.get('pCtoDistribucion') or 0) * 1000
                porc_perd = row.get('pPorcPCtoDistribucion') or 0
                residencial = (row.get('factSectorResidencial') or 0) * 1000
                estatal_mayor = (row.get('factSectorEstatalMayor') or 0) * 1000
                estatal_menor = (row.get('factSectorEstatalMenor') or 0) * 1000
                
                mapa_consumo[codigo_nuestro] = {
                    'consumo_kwh': round(e_total, 2),
                    'facturacion_kwh': round(fact_cto, 2),
                    'consumo_empresa': round(consumo_emp, 2),
                    'perdidas_kwh': round(perdidas, 2),
                    'porc_perdidas': round(porc_perd, 2),
                    'residencial': round(residencial, 2),
                    'estatal_mayor': round(estatal_mayor, 2),
                    'estatal_menor': round(estatal_menor, 2),
                    'fuente': 'MES_BalancePor_CtoPrimario',
                    'mes': mes,
                    'anno': anno
                }
        
        logger.info(f"✅ Fuente 1 (MES_BalancePor_CtoPrimario): {len(mapa_consumo)} circuitos encontrados")
    except Exception as e:
        logger.error(f"❌ Error en Fuente 1 (MES_BalancePor_CtoPrimario): {e}")
    
    # =========================================================================
    # PASO 4: FUENTE 2 - SIGECO_SIGEDI (Para los que faltan)
    # =========================================================================
    codigos_faltantes = [c for c in codigos_limpios if c not in mapa_consumo]
    
    if codigos_faltantes:
        try:
            # Obtener códigos BD de los faltantes
            codigos_bd_faltantes = list(set([
                mapa_nuestro_a_bd.get(c, c) for c in codigos_faltantes
            ]))
            codigos_sql = ",".join([f"'{c}'" for c in codigos_bd_faltantes])
            
            query = f"""
                SELECT 
                    Cto,
                    SUM(consumo) as total_consumo,
                    AVG(DemCont) as avg_demanda_contratada,
                    MAX(MaxDem) as max_demanda,
                    COUNT(*) as num_clientes
                FROM dbo.SIGECO_SIGEDI WITH (NOLOCK)
                WHERE mes = {mes} 
                  AND ano = {anno}
                  AND Cto IN ({codigos_sql})
                  AND consumo IS NOT NULL
                  AND consumo > 0
                GROUP BY Cto
            """
            resultados = execute_query('sigere', query)
            
            for row in resultados:
                codigo_bd = str(row.get('Cto', '')).strip().upper()
                
                # Buscar nuestro código original
                codigo_nuestro = mapa_bd_a_nuestro.get(codigo_bd)
                
                if not codigo_nuestro:
                    # Intentar variantes
                    if codigo_bd.startswith('H'):
                        codigo_nuestro = mapa_bd_a_nuestro.get(codigo_bd[1:])
                    else:
                        codigo_nuestro = mapa_bd_a_nuestro.get(f"H{codigo_bd}")
                
                if codigo_nuestro and codigo_nuestro in codigos_faltantes:
                    consumo = row.get('total_consumo') or 0
                    dem_cont = row.get('avg_demanda_contratada') or 0
                    max_dem = row.get('max_demanda') or 0
                    
                    mapa_consumo[codigo_nuestro] = {
                        'consumo_kwh': round(consumo, 2),
                        'facturacion_kwh': round(consumo, 2),
                        'consumo_empresa': 0,
                        'perdidas_kwh': 0,
                        'porc_perdidas': 0,
                        'residencial': 0,
                        'estatal_mayor': 0,
                        'estatal_menor': 0,
                        'demanda_contratada': round(dem_cont, 2),
                        'demanda_maxima': round(max_dem, 2),
                        'num_clientes': row.get('num_clientes') or 0,
                        'fuente': 'SIGECO_SIGEDI',
                        'mes': mes,
                        'anno': anno
                    }
            
            encontrados_fuente2 = len([c for c in codigos_faltantes if c in mapa_consumo])
            logger.info(f"✅ Fuente 2 (SIGECO_SIGEDI): {encontrados_fuente2} circuitos adicionales")
        except Exception as e:
            logger.error(f"❌ Error en Fuente 2 (SIGECO_SIGEDI): {e}")
    
    # =========================================================================
    # PASO 5: FUENTE 3 - ImpMensuales_Nulec (Para los que aún faltan)
    # Esta tabla SÍ tiene nuestros códigos directamente
    # =========================================================================
    codigos_faltantes = [c for c in codigos_limpios if c not in mapa_consumo]
    
    if codigos_faltantes:
        try:
            # ImpMensuales_Nulec usa nuestros códigos directamente
            codigos_sql = ",".join([f"'{c}'" for c in codigos_faltantes])
            query = f"""
                SELECT 
                    Codigo,
                    Fecha,
                    Total_KWH,
                    KVA,
                    KVAR,
                    PowerFactor,
                    PeakTime
                FROM dbo.ImpMensuales_Nulec WITH (NOLOCK)
                WHERE Codigo IN ({codigos_sql})
                  AND MONTH(Fecha) = {mes}
                  AND YEAR(Fecha) = {anno}
            """
            resultados = execute_query('sigere', query)
            
            for row in resultados:
                codigo_raw = str(row.get('Codigo', '')).strip().upper()
                codigo_limpio = re.sub(r'[^A-Za-z0-9]', '', codigo_raw)
                
                if codigo_limpio and codigo_limpio in codigos_faltantes:
                    total_kwh = row.get('Total_KWH') or 0
                    kva = row.get('KVA') or 0
                    fp = row.get('PowerFactor') or 0
                    
                    mapa_consumo[codigo_limpio] = {
                        'consumo_kwh': round(total_kwh, 2),
                        'facturacion_kwh': round(total_kwh, 2),
                        'consumo_empresa': 0,
                        'perdidas_kwh': 0,
                        'porc_perdidas': 0,
                        'residencial': 0,
                        'estatal_mayor': 0,
                        'estatal_menor': 0,
                        'kva': round(kva, 2),
                        'kvar': round(row.get('KVAR') or 0, 2),
                        'factor_potencia': round(fp, 2),
                        'fuente': 'ImpMensuales_Nulec',
                        'mes': mes,
                        'anno': anno
                    }
            
            encontrados_fuente3 = len([c for c in codigos_faltantes if c in mapa_consumo])
            logger.info(f"✅ Fuente 3 (ImpMensuales_Nulec): {encontrados_fuente3} circuitos adicionales")
        except Exception as e:
            logger.error(f"❌ Error en Fuente 3 (ImpMensuales_Nulec): {e}")
    
    # =========================================================================
    # PASO 6: FALLBACK - Usar get_mapa_nombres_13() para buscar en BD
    # Si aún faltan, intentar buscar por nombre del circuito
    # =========================================================================
    codigos_faltantes = [c for c in codigos_limpios if c not in mapa_consumo]
    
    if codigos_faltantes:
        try:
            # Buscar nombres de circuitos faltantes
            nombres_buscar = []
            for codigo in codigos_faltantes:
                nombre = get_mapa_nombres_13().get(codigo)
                if nombre:
                    nombres_buscar.append(f"'{nombre}'")
                # También intentar sin H
                if codigo.startswith('H'):
                    nombre = get_mapa_nombres_13().get(codigo[1:])
                    if nombre:
                        nombres_buscar.append(f"'{nombre}'")
            
            if nombres_buscar:
                nombres_sql = ",".join(list(set(nombres_buscar)))
                
                # Buscar en MES_BalancePor_CtoPrimario por nombre
                query_nombre = f"""
                    SELECT TOP 1
                        ctoPrimario,
                        eTotalDisponibleEnCto,
                        factClientesPorCto,
                        pCtoDistribucion,
                        pPorcPCtoDistribucion
                    FROM dbo.MES_BalancePor_CtoPrimario WITH (NOLOCK)
                    WHERE mes = {mes} 
                      AND anno = {anno}
                      AND ctoPrimario IN ({nombres_sql})
                """
                # Esta consulta puede no funcionar si la tabla no tiene nombres
                # Pero la dejamos como intento
                
        except Exception as e:
            logger.debug(f"Fallback por nombre no disponible: {e}")
    
    logger.info(f"📊 Total circuitos con datos de consumo: {len(mapa_consumo)}/{len(codigos_limpios)}")
    
    # =========================================================================
    # PASO 7: Para los que aún faltan, marcar como "Sin datos"
    # =========================================================================
    for codigo in codigos_limpios:
        if codigo not in mapa_consumo:
            mapa_consumo[codigo] = {
                'consumo_kwh': 0,
                'facturacion_kwh': 0,
                'consumo_empresa': 0,
                'perdidas_kwh': 0,
                'porc_perdidas': 0,
                'residencial': 0,
                'estatal_mayor': 0,
                'estatal_menor': 0,
                'fuente': 'Sin datos',
                'mes': mes,
                'anno': anno
            }
    
    return mapa_consumo


# =============================================================================
# FUNCIÓN: Obtener Histórico de Consumo de un Circuito (CORREGIDA)
# =============================================================================
def _obtener_historico_consumo(codigo_circuito, meses=12):
    """
    Obtiene el histórico de consumo de un circuito para los últimos N meses.
    Usa la misma lógica de cruzar tablas que _obtener_consumo_circuitos.
    
    Returns:
        list: [{'mes': X, 'anno': Y, 'consumo_kwh': Z, 'facturacion_kwh': W}, ...]
    """
    historico = []
    codigo_limpio = re.sub(r'[^A-Za-z0-9]', '', str(codigo_circuito).upper())
    
    # =========================================================================
    # PASO 1: Mapear nuestro código al código interno de la BD
    # =========================================================================
    codigo_bd = codigo_limpio  # Por defecto, usar el mismo
    
    try:
        # Buscar en DesconectivoSeccion
        lista_busqueda = [f"'{codigo_limpio}'"]
        if codigo_limpio.startswith('H'):
            lista_busqueda.append(f"'{codigo_limpio[1:]}'")
        elif not codigo_limpio.startswith('H'):
            lista_busqueda.append(f"'H{codigo_limpio}'")
        
        search_str = ",".join(lista_busqueda)
        
        query_seccion = f"""
            SELECT codigo, Circuito 
            FROM dbo.DesconectivoSeccion WITH (NOLOCK) 
            WHERE codigo IN ({search_str})
        """
        res_seccion = execute_query('sigere', query_seccion)
        
        if res_seccion:
            # Obtener el código del circuito mapeado
            codigo_bd = str(res_seccion[0].get('Circuito', '')).strip().upper()
            logger.debug(f"🔗 Mapeo histórico: {codigo_limpio} -> {codigo_bd}")
    
    except Exception as e:
        logger.error(f"Error en mapeo histórico: {e}")
    
    # =========================================================================
    # PASO 2: Consultar histórico usando el código mapeado
    # =========================================================================
    try:
        query = f"""
            SELECT TOP {meses}
                mes,
                anno,
                eTotalDisponibleEnCto,
                factClientesPorCto,
                consumoEmpresa,
                pCtoDistribucion,
                pPorcPCtoDistribucion
            FROM dbo.MES_BalancePor_CtoPrimario WITH (NOLOCK)
            WHERE ctoPrimario = '{codigo_bd}'
            ORDER BY anno DESC, mes DESC
        """
        resultados = execute_query('sigere', query)
        
        for row in resultados:
            historico.append({
                'mes': row.get('mes'),
                'anno': row.get('anno'),
                'consumo_kwh': round((row.get('eTotalDisponibleEnCto') or 0) * 1000, 2),
                'facturacion_kwh': round((row.get('factClientesPorCto') or 0) * 1000, 2),
                'consumo_empresa': round((row.get('consumoEmpresa') or 0) * 1000, 2),
                'perdidas_kwh': round((row.get('pCtoDistribucion') or 0) * 1000, 2),
                'porc_perdidas': round(row.get('pPorcPCtoDistribucion') or 0, 2),
            })
    except Exception as e:
        logger.error(f"Error obteniendo histórico de {codigo_circuito}: {e}")
    
    return historico





# =============================================================================
# FUNCIÓN: Buscar nombre por cualquier coincidencia
# =============================================================================
def _buscar_nombre_circuito_completo(codigo_desc):
    """
    Búsqueda exhaustiva del nombre de un circuito.
    Intenta múltiples estrategias para encontrar el nombre.
    """
    if not codigo_desc:
        return None
    
    desc_str = str(codigo_desc).strip().upper()
    desc_limpio = re.sub(r'[^A-Za-z0-9]', '', desc_str)
    
    if not desc_limpio:
        return None
    
    # 1. Buscar en mapa estático primero (más rápido)
    nombre = get_mapa_nombres_13().get(desc_limpio)
    if nombre:
        return nombre
    
    # Probar variaciones H
    if desc_limpio.startswith('H'):
        nombre = get_mapa_nombres_13().get(desc_limpio[1:])
        if nombre:
            return nombre
    else:
        nombre = get_mapa_nombres_13().get(f"H{desc_limpio}")
        if nombre:
            return nombre
    
    # 2. Buscar en 33kV
    nombre = get_mapa_nombres_33().get(desc_limpio)
    if nombre:
        return nombre
    
    # 3. Buscar en BD - DesconectivoSeccion
    try:
        lista_busqueda = [f"'{desc_limpio}'"]
        if desc_limpio.startswith('H') and len(desc_limpio) > 1:
            lista_busqueda.append(f"'{desc_limpio[1:]}'")
        else:
            lista_busqueda.append(f"'H{desc_limpio}'")
        
        # Manejo O/0
        if desc_limpio.startswith('O') and len(desc_limpio) > 1 and desc_limpio[1:].isdigit():
            lista_busqueda.append(f"'{desc_limpio[1:]}'")
            lista_busqueda.append(f"'0{desc_limpio[1:]}'")
        if desc_limpio.startswith('0') and len(desc_limpio) > 1:
            lista_busqueda.append(f"'O{desc_limpio[1:]}'")
        
        search_str = ",".join(list(set(lista_busqueda)))
        
        query_seccion = f"""
            SELECT codigo, Circuito 
            FROM dbo.DesconectivoSeccion WITH (NOLOCK) 
            WHERE codigo IN ({search_str})
        """
        res_seccion = execute_with_retry('sigere', query_seccion)
        
        if res_seccion:
            for r in res_seccion:
                k = str(r.get('codigo', '')).strip().upper()
                v = str(r.get('Circuito', '')).strip().upper()
                
                # Match directo o con variaciones
                if k == desc_limpio or k == desc_limpio[1:] if desc_limpio.startswith('H') else False:
                    if v:
                        # Buscar nombre en Primarios
                        query_prim = f"""
                            SELECT NombreAntiguo 
                            FROM dbo.CircuitosPrimarios WITH (NOLOCK) 
                            WHERE CodigoCircuito = '{v}'
                        """
                        res_prim = execute_with_retry('sigere', query_prim)
                        if res_prim and res_prim[0].get('NombreAntiguo'):
                            return res_prim[0]['NombreAntiguo']
                        
                        # Buscar en Subtransmision
                        query_sub = f"""
                            SELECT NombreCircuito 
                            FROM CircuitosSubtransmision WITH (NOLOCK) 
                            WHERE CodigoCircuito = '{v}'
                        """
                        res_sub = execute_with_retry('sigere', query_sub)
                        if res_sub and res_sub[0].get('NombreCircuito'):
                            return res_sub[0]['NombreCircuito']
                        
                        return v  # Retornar el código del circuito si no hay nombre
    
    except Exception as e:
        logger.error(f"Error en _buscar_nombre_circuito_completo: {e}")
    
    return None


#=========================================================================
# FUNCIÓN AUXILIAR: Obtener curva de déficit desde dbo.ap_curvas
# Los datos se cargan UNA VEZ AL MES, por lo que se busca por mes.
#=========================================================================
def _obtener_curva_deficit(id_circuito_p=177, fecha=None):
    """
    Obtiene la curva de déficit para un idCircuitoP y un mes dado.

    Estrategia (los datos se cargan 1 vez al mes):
      1. Busca la fila cuyo AÑO y MES coincidan con la fecha del reporte.
      2. Si no hay, busca la fila MÁS RECIENTE con fecha <= a la solicitada
         (es decir, el mes anterior más cercano).

    Retorna:
        - valores: lista de 24 floats [h0, h1, ..., h23]
        - fecha_curva: string con la fecha de la curva ('dd/mm/YYYY') o ''
    """
    COLUMNAS_H = ", ".join([f"h{i}" for i in range(24)])

    def _ejecutar_query(filtro_sql):
        query = f"""
            SELECT TOP 1
                {COLUMNAS_H},
                fecha
            FROM dbo.ap_curvas WITH (NOLOCK)
            WHERE idCircuitoP = {int(id_circuito_p)}
              {filtro_sql}
            ORDER BY fecha DESC
        """
        try:
            res = execute_query('sigere', query)
            return res[0] if res else None
        except Exception as e:
            logger.error(f"❌ Error consultando ap_curvas: {e}")
            return None

    try:
        row = None

        if fecha:
            # Normalizar fecha
            if hasattr(fecha, 'strftime'):
                anio = fecha.year
                mes = fecha.month
                fecha_str = fecha.strftime('%Y-%m-%d')
            else:
                # Si viene como string 'YYYY-MM-DD'
                try:
                    from datetime import datetime as _dt
                    f_dt = _dt.strptime(str(fecha)[:10], '%Y-%m-%d')
                    anio, mes = f_dt.year, f_dt.month
                    fecha_str = f_dt.strftime('%Y-%m-%d')
                except Exception:
                    logger.error(f"❌ Fecha inválida en _obtener_curva_deficit: {fecha}")
                    return [], ''

            # -------- Intento 1: mismo AÑO y MES --------
            row = _ejecutar_query(
                f"AND YEAR(fecha) = {anio} AND MONTH(fecha) = {mes}"
            )

            # -------- Intento 2: el registro más reciente ANTES o IGUAL --------
            if not row:
                logger.info(
                    f"ℹ️ Sin curva para {anio}-{mes:02d}. "
                    f"Buscando la más reciente <= {fecha_str}..."
                )
                row = _ejecutar_query(
                    f"AND CAST(fecha AS DATE) <= CAST('{fecha_str}' AS DATE)"
                )

        # -------- Intento 3: la más reciente sin filtro --------
        if not row:
            row = _ejecutar_query("")

        if not row:
            logger.warning(
                f"⚠️ Sin datos en ap_curvas para idCircuitoP={id_circuito_p}"
            )
            return [], ''

        # ---- Extraer valores h0..h23 ----
        valores = []
        for i in range(24):
            try:
                valores.append(round(float(row.get(f'h{i}', 0) or 0), 2))
            except Exception:
                valores.append(0.0)

        # ---- Formatear fecha ----
        fecha_raw = row.get('fecha')
        if hasattr(fecha_raw, 'strftime'):
            fecha_curva = fecha_raw.strftime('%d/%m/%Y')
        else:
            fecha_curva = str(fecha_raw or '')

        logger.info(
            f"✅ Curva déficit obtenida (idCircuitoP={id_circuito_p}, "
            f"fecha={fecha_curva}, no_ceros={sum(1 for v in valores if v > 0)})"
        )
        return valores, fecha_curva

    except Exception as e:
        logger.error(f"❌ Error obteniendo curva de déficit: {e}")
        return [], ''

#=========================================================================
# FUNCIÓN AUXILIAR: Obtener curva desde ML_DatosMedInstantaneas (CodigoMed)
#=========================================================================
def _obtener_curva_med_instantanea(codigo_med=1377, fecha=None, hora_fin=None):
    """
    Obtiene los valores horarios de ML_DatosMedInstantaneas para un CodigoMed.
    NUEVO: Si la hora 0 (00:00) no tiene dato, se rellena con el valor
           de la hora 23 (23:00) del día anterior.
    """
    valores = [None] * 24

    if not fecha:
        logger.warning("⚠️ _obtener_curva_med_instantanea llamada sin fecha")
        return valores

    # Normalizar fecha
    if hasattr(fecha, 'strftime'):
        fecha_str = fecha.strftime('%Y-%m-%d')
        fecha_dt = fecha
    else:
        try:
            from datetime import datetime as _dt
            f_dt = _dt.strptime(str(fecha)[:10], '%Y-%m-%d')
            fecha_str = f_dt.strftime('%Y-%m-%d')
            fecha_dt = f_dt.date()
        except Exception:
            logger.error(f"❌ Fecha inválida: {fecha}")
            return valores

    try:
        query = f"""
            SELECT
                DATEPART(HOUR, Fecha) AS hora,
                AVG(CAST(Valor AS FLOAT)) AS valor
            FROM ML_DatosMedInstantaneas WITH (NOLOCK)
            WHERE CodigoMed = {int(codigo_med)}
              AND CAST(Fecha AS DATE) = CAST('{fecha_str}' AS DATE)
            GROUP BY DATEPART(HOUR, Fecha)
            ORDER BY hora
        """
        res = execute_query('sigere', query) or []

        for row in res:
            try:
                hora = int(row.get('hora', -1))
                valor = row.get('valor')
                if 0 <= hora <= 23 and valor is not None:
                    valores[hora] = round(float(valor), 2)
            except Exception:
                continue

        # ============================================================
        # ★ FIX: Si la hora 0 está vacía O ES 0, usar la ÚLTIMA lectura
        #   del día anterior (la más cercana a las 23:59).
        #   Antes se usaba AVG de toda la hora 23, lo que daba un valor
        #   "promedio" que no refleja el estado real al cierre del día.
        #   Ahora se toma TOP 1 ORDER BY Fecha DESC dentro de la hora 23,
        #   que es la lectura de las 23:59 (o la última disponible).
        # ============================================================
        if valores[0] is None or valores[0] == 0:
            from datetime import timedelta
            fecha_ayer = fecha_dt - timedelta(days=1) if hasattr(fecha_dt, '__sub__') else None

            if fecha_ayer:
                fecha_ayer_str = fecha_ayer.strftime('%Y-%m-%d')
                try:
                    query_ayer = f"""
                        SELECT TOP 1 CAST(Valor AS FLOAT) AS valor
                        FROM ML_DatosMedInstantaneas WITH (NOLOCK)
                        WHERE CodigoMed = {int(codigo_med)}
                          AND CAST(Fecha AS DATE) = CAST('{fecha_ayer_str}' AS DATE)
                          AND DATEPART(HOUR, Fecha) = 23
                        ORDER BY Fecha DESC
                    """
                    res_ayer = execute_query('sigere', query_ayer) or []
                    if res_ayer and res_ayer[0].get('valor') is not None:
                        valores[0] = round(float(res_ayer[0]['valor']), 2)
                        logger.info(
                            f"✅ 00:00 rellenado con valor de ayer 23:59 "
                            f"(CodigoMed={codigo_med}, valor={valores[0]})"
                        )
                except Exception as e:
                    logger.warning(f"⚠️ No se pudo rellenar 00:00: {e}")

        # Si hora_fin está definido, borrar horas posteriores
        if hora_fin is not None:
            for i in range(int(hora_fin) + 1, 24):
                valores[i] = None

        no_nulos = sum(1 for v in valores if v is not None)
        logger.info(
            f"✅ Curva ML_DatosMedInstantaneas (CodigoMed={codigo_med}, "
            f"fecha={fecha_str}, no_nulos={no_nulos}, hora_fin={hora_fin})"
        )
        return valores

    except Exception as e:
        logger.error(f"❌ Error obteniendo curva ML: {e}")
        return [None] * 24


# =============================================================================
# FUNCIÓN: Datos para la Nota Resumen de Afectación por Déficit
# =============================================================================
def _obtener_datos_nota_deficit(fecha_reporte):
    """
    Obtiene:
      1. Datos horarios del gráfico (Apagón, Bloque Promedio, Máximo Apagable)
      2. Lista de circuitos afectados por déficit con su hora

    Args:
        fecha_reporte: date -> día del reporte (ya debe ser el día anterior)

    Returns:
        dict con:
            'grafico_data'      : list[dict] -> [{hora, apagon, bloque_promedio, maximo_apagable}]
            'circuitos'         : list[dict] -> [{no, nombre, hora, codigo}]
            'horas_afectadas'   : int
            'horas_deficit_sup' : int
            'fecha_reporte'     : date
    """
    fecha_str = fecha_reporte.strftime('%Y-%m-%d')
    fecha_dt_inicio = datetime.combine(fecha_reporte, datetime.min.time())
    fecha_dt_fin = datetime.combine(fecha_reporte, datetime.max.time())

    # =========================================================================
    # 1. DATOS DEL GRÁFICO (reconstruido desde fuentes reales)
    #    - Máximo apagable: dbo.ap_curvas (idCircuitoP=177)
    #    - Apagón: ML_DatosMedInstantaneas (CodigoMed=1377)
    #    - Bloque promedio: sin fuente conocida → queda en 0
    # =========================================================================
    grafico_data = []

    try:
        # --- 1A. Máximo apagable desde ap_curvas ---
        curva_max = [0.0] * 24
        try:
            q_max = f"""
                SELECT TOP 1
                    h0, h1, h2, h3, h4, h5, h6, h7, h8, h9, h10, h11,
                    h12, h13, h14, h15, h16, h17, h18, h19, h20, h21, h22, h23
                FROM dbo.ap_curvas WITH (NOLOCK)
                WHERE idCircuitoP = 177
                  AND YEAR(fecha) = {fecha_reporte.year}
                  AND MONTH(fecha) = {fecha_reporte.month}
                ORDER BY fecha DESC
            """
            res_max = execute_query('sigere', q_max) or []
            if res_max:
                for i in range(24):
                    v = res_max[0].get(f'h{i}')
                    curva_max[i] = round(float(v), 2) if v is not None else 0.0
        except Exception as e:
            logger.error(f"❌ Error obteniendo ap_curvas: {e}")

        # --- 1B. Apagón desde ML_DatosMedInstantaneas ---
        curva_apagon = [0.0] * 24
        try:
            q_ap = f"""
                SELECT DATEPART(HOUR, Fecha) AS hora,
                       AVG(CAST(Valor AS FLOAT)) AS valor
                FROM ML_DatosMedInstantaneas WITH (NOLOCK)
                WHERE CodigoMed = 1377
                  AND CAST(Fecha AS DATE) = CAST('{fecha_str}' AS DATE)
                GROUP BY DATEPART(HOUR, Fecha)
            """
            res_ap = execute_query('sigere', q_ap) or []
            for row in res_ap:
                h = int(row.get('hora', -1))
                v = row.get('valor')
                if 0 <= h <= 23 and v is not None:
                    curva_apagon[h] = round(float(v), 2)

            # Rellenar 00:00 con la hora 23 del día anterior si está vacío
            if curva_apagon[0] == 0.0:
                from datetime import timedelta
                fecha_ayer = fecha_reporte - timedelta(days=1)
                fecha_ayer_str = fecha_ayer.strftime('%Y-%m-%d')
                # ★ FIX: última lectura de ayer (23:59), no promedio de la hora 23
                q_ayer = f"""
                    SELECT TOP 1 CAST(Valor AS FLOAT) AS valor
                    FROM ML_DatosMedInstantaneas WITH (NOLOCK)
                    WHERE CodigoMed = 1377
                      AND CAST(Fecha AS DATE) = CAST('{fecha_ayer_str}' AS DATE)
                      AND DATEPART(HOUR, Fecha) = 23
                    ORDER BY Fecha DESC
                """
                res_ayer = execute_query('sigere', q_ayer) or []
                if res_ayer and res_ayer[0].get('valor') is not None:
                    curva_apagon[0] = round(float(res_ayer[0]['valor']), 2)
                    logger.info(f"✅ 00:00 rellenado con valor de ayer 23:00: {curva_apagon[0]}")
        except Exception as e:
            logger.error(f"❌ Error obteniendo ML_DatosMedInstantaneas: {e}")

        # --- 1C. Construir grafico_data ---
        for i in range(24):
            grafico_data.append({
                'hora': f"{i:02d}:00",
                'apagon': curva_apagon[i],
                'bloque_promedio': 0,
                'maximo_apagable': curva_max[i],
            })

        logger.info(
            f"✅ grafico_data reconstruido: "
            f"{sum(1 for h in grafico_data if h['apagon'] > 0)} horas con apagón, "
            f"{sum(1 for h in grafico_data if h['maximo_apagable'] > 0)} horas con máx apagable"
        )
    except Exception as e:
        logger.error(f"❌ Error construyendo grafico_data: {e}")
        grafico_data = []

    # =========================================================================
    # 2. CIRCUITOS AFECTADOS (desde manipulaciones - Tipo 13)
    # =========================================================================
    circuitos_afectados = []
    try:
        query_circuitos = f"""
            SELECT m.Desconectivo, m.HoraFecha, m.Accion
            FROM dbo.BloquesManip b WITH (NOLOCK)
            INNER JOIN dbo.manipulaciones m WITH (NOLOCK)
                ON b.Id_Bloque = m.Id_Bloque
            WHERE b.Tipo = 13
              AND m.Accion IN (1, 2)
              AND CAST(m.HoraFecha AS DATE) = '{fecha_str}'
              AND (m.Anulada IS NULL OR m.Anulada = 0)
              AND m.Desconectivo NOT LIKE 'MB%'
            ORDER BY m.Desconectivo, m.HoraFecha ASC
        """
        res_circ = execute_query('sigere', query_circuitos) or []

        # Agrupar por desconectivo
        por_desc = defaultdict(list)
        for row in res_circ:
            desc = re.sub(r'[^A-Za-z0-9]', '', str(row.get('Desconectivo', '')).upper())
            if desc:
                por_desc[desc].append(row)

        # Mapa de nombres estáticos
        mapa_nombres = {}
        for item in get_circuitos_13():
            cod = re.sub(r'[^A-Za-z0-9]', '', str(item.get('codigo', '')).upper())
            if cod:
                mapa_nombres[cod] = item.get('circuito', cod)
                if cod.startswith('H') and len(cod) > 1:
                    mapa_nombres[cod[1:]] = item.get('circuito', cod)

        # Por cada circuito, tomar la última apertura del día
        for desc, eventos in por_desc.items():
            ultima_apertura = None
            for ev in eventos:
                if int(ev.get('Accion', 0)) == 1:
                    hf = ev.get('HoraFecha')
                    if isinstance(hf, datetime):
                        if ultima_apertura is None or hf > ultima_apertura:
                            ultima_apertura = hf
            if ultima_apertura:
                circuitos_afectados.append({
                    'codigo': desc,
                    'nombre': mapa_nombres.get(desc, desc),
                    'hora': ultima_apertura.strftime('%H:%M'),
                    'hora_dt': ultima_apertura,
                })

        # Ordenar por hora descendente (más reciente primero, como el doc original)
        circuitos_afectados.sort(key=lambda x: x['hora_dt'], reverse=True)

        # Numerar
        for i, c in enumerate(circuitos_afectados, 1):
            c['no'] = i

    except Exception as e:
        logger.error(f"❌ Error consultando circuitos afectados por déficit: {e}")

    # =========================================================================
    # 3. CÁLCULO DE HORAS AFECTADAS
    # =========================================================================
    horas_afectadas = 0
    horas_deficit_sup = 0

    if grafico_data:
        # Horas con apagón > 0
        horas_afectadas = sum(1 for h in grafico_data if h['apagon'] > 0)
        # Horas donde Apagón > Máximo Apagable
        horas_deficit_sup = sum(
            1 for h in grafico_data
            if h['apagon'] > h['maximo_apagable']
        )
    else:
        # Fallback: usar datos de las manipulaciones
        horas_afectadas = 24 if circuitos_afectados else 0
        horas_deficit_sup = 24 if circuitos_afectados else 0

    return {
        'grafico_data': grafico_data,
        'circuitos': circuitos_afectados,
        'horas_afectadas': horas_afectadas,
        'horas_deficit_sup': horas_deficit_sup,
        'fecha_reporte': fecha_reporte,
    }


#=========================================================================
# FUNCIÓN PRINCIPAL: OBTENER DATOS CUADRO DE MANDO (MODO DIARIO/GENERAL)
#=========================================================================
def _obtener_datos_cuadro_mando(fecha_reporte_str=None, modo='diario'):
    """
    Cuadro de Mando unificado.
    - Ventana de consulta: 7 días atrás (para capturar eventos abiertos).
    - Usa _aplicar_herencia_eventos (oficial) en vez de reimplementar.
    - Usa _obtener_clientes_subsistema_v2 + fallback _obtener_mapa_clientes_ap.
    - Emparejamiento "última apertura reemplaza anterior" por bloque.
    """
    if not fecha_reporte_str:
        fecha_reporte_str = datetime.now().strftime('%Y-%m-%d')
    try:
        fecha_dt = datetime.strptime(fecha_reporte_str, '%Y-%m-%d')
    except Exception:
        fecha_dt = datetime.now()

    target_start = datetime.combine(fecha_dt.date(), datetime.min.time())
    target_end = datetime.combine(fecha_dt.date(), datetime.max.time())
    
    # Ventana de búsqueda SQL
    query_start = (fecha_dt - timedelta(days=7)).strftime('%Y-%m-%d')
    query_end = (fecha_dt + timedelta(days=2)).strftime('%Y-%m-%d')
    
    ahora = datetime.now()
    etiqueta = f"{fecha_dt.strftime('%d/%m/%Y')} ({'General - Tiempos Reales' if modo == 'general' else 'Diario'})"

    # 1. Códigos base y mapa canónico
    codigos_base = set()
    mapa_nombres_13 = {}
    for item in get_circuitos_13():
        cod = _limpiar_codigo(item.get('codigo', ''))
        if not cod:
            continue
        mapa_nombres_13[cod] = item.get('circuito', cod)
        codigos_base.add(cod)
        if cod.startswith('H') and len(cod) > 1:
            codigos_base.add(cod[1:])
        else:
            codigos_base.add(f"H{cod}")

    variable_a_canonico = {}
    for item in get_circuitos_13():
        cod = _limpiar_codigo(item.get('codigo', ''))
        if not cod:
            continue
        variable_a_canonico[cod] = cod               # forma SQLite = canónica
        if cod.startswith('H') and len(cod) > 1:
            variable_a_canonico[cod[1:]] = cod       # sin H -> con H (o viceversa)
        else:
            variable_a_canonico[f"H{cod}"] = cod     # con H -> sin H (o viceversa)
    alias_ordenados = sorted(variable_a_canonico.keys(), key=len, reverse=True)

    def _a_canonico(codigo):
        if not codigo:
            return None
        if codigo in variable_a_canonico:
            return variable_a_canonico[codigo]
        for alias in alias_ordenados:
            if len(alias) >= 3 and alias in codigo:
                return variable_a_canonico[alias]
        return None

    mapa_municipio = get_mapa_municipio()

    # 2. Clientes reales (subsistema + fallback AP)
    mapa_clientes = _obtener_clientes_subsistema_v2(list(codigos_base))
    faltantes = [c for c, v in mapa_clientes.items() if v == 0]
    if faltantes:
        ap = _obtener_mapa_clientes_ap(faltantes)
        for k, v in ap.items():
            if v > 0 and not mapa_clientes.get(k):
                mapa_clientes[k] = v

    # 3. Códigos a buscar
    codigos_a_buscar = set(codigos_base)
    for c in list(codigos_a_buscar):
        if c.startswith('H') and len(c) > 1:
            codigos_a_buscar.add(c[1:])
        else:
            codigos_a_buscar.add(f"H{c}")

    for padre, hijos in get_herencia_manual().items():
        codigos_a_buscar.add(_limpiar_codigo(padre))
        for h in hijos:
            codigos_a_buscar.add(_limpiar_codigo(h))

    for fuente, destinos in get_herencia_interna().items():
        codigos_a_buscar.add(_limpiar_codigo(fuente))
        for d in destinos:
            codigos_a_buscar.add(_limpiar_codigo(d))

    try:
        for item in get_circuitos_33():
            codigos_a_buscar.add(_limpiar_codigo(item.get('codigo', '')))
    except Exception:
        pass

    # Guard: si no hay códigos (SQLite vacío, migración, etc.) -> evitar IN ()
    if not codigos_a_buscar:
        logger.warning("⚠️ codigos_a_buscar vacío: ¿SQLite sin circuitos?")
        return (
            [],
            {
                'pob': 0, 'cli': 0, 'cp': 0, 'circ': 0, 'cant': 0,
                'cli_af': 0, 'cir_af': 0, 'cant_circuitos_total': 0,
                'tiempo_str': '00:00:00',
                'rescatados_nivel5': 0, 'no_identificados_final': 0,
                'etiqueta_fecha': etiqueta,
            },
            json.dumps([]), json.dumps([]), json.dumps([]), json.dumps([]),
        )

    # 3. Eventos (ventana amplia) --- aplicar herencia oficial
    eventos_por_desc = defaultdict(list)
    try:
        codigos_sql = ",".join([f"'{c}'" for c in codigos_a_buscar])
        # FIX SQL: Quitamos el HoraFecha <= ahora_str para que funcione con fechas futuras
        # FIX SQL: Corregimos el signo a "<" en el NOT para evitar borrar aperturas de hoy
        q = f"""
            SELECT m.Desconectivo, m.HoraFecha, m.Accion, b.Id_Bloque
            FROM dbo.BloquesManip b WITH (NOLOCK)
            INNER JOIN dbo.manipulaciones m WITH (NOLOCK)
                ON b.Id_Bloque = m.Id_Bloque
            WHERE b.Tipo = 13
              AND m.Accion IN (1, 2)
              AND CAST(m.HoraFecha AS DATE) >= '{query_start}'
              AND CAST(m.HoraFecha AS DATE) <= '{query_end}'
              AND (m.Anulada IS NULL OR m.Anulada = 0)
              AND m.Desconectivo NOT LIKE 'MB%'
              AND m.Desconectivo IN ({codigos_sql})
            ORDER BY m.Desconectivo, m.HoraFecha ASC
        """
        for row in (execute_query('sigere', q) or []):
            desc = _limpiar_codigo(row.get('Desconectivo') or '')
            hf = row.get('HoraFecha')
            if not desc or not isinstance(hf, datetime):
                continue
            ev = dict(row)
            ev['HoraFecha'] = hf
            ev['heredado_de'] = None
            eventos_por_desc[desc].append(ev)
    except Exception as e:
        logger.error(f"_obtener_datos_cuadro_mando eventos: {e}")

    eventos_por_desc = _aplicar_herencia_eventos(eventos_por_desc, include_33kv=False)

    # 4. Procesamiento por municipio/circuito
    mapa_din = defaultdict(lambda: {'count': 0, 'circuitos_dict': {}})
    codigo_a_municipio, patron_a_municipio = get_indices_busqueda()

    for desc_raw, eventos in list(eventos_por_desc.items()):
        desc_limpio = _limpiar_codigo(desc_raw)
        if not desc_limpio:
            continue
        mun = codigo_a_municipio.get(desc_limpio)
        if not mun:
            for pat, m in patron_a_municipio.items():
                if len(pat) >= 4 and pat in desc_limpio:
                    mun = m; break
        if not mun or mun not in mapa_municipio:
            continue

        # Código padre
        codigo_padre = None
        if desc_limpio in codigos_base:
            codigo_padre = desc_limpio
        else:
            for base in codigos_base:
                if len(base) >= 3 and base in desc_limpio:
                    codigo_padre = base; break
        codigo_padre = _a_canonico(codigo_padre) if codigo_padre else codigo_padre
        if not codigo_padre:
            continue

        # Agrupar por bloque, detectar duplicados, emparejar "última apertura"
        bloques = defaultdict(list)
        for ev in eventos:
            bl = ev.get('Id_Bloque')
            clave = f"{bl}__{desc_limpio}" if bl is not None else f"__sb__{desc_limpio}"
            bloques[clave].append(ev)

        # Duplicados por timestamp
        aperturas_ts = defaultdict(list)
        for clave, evs in bloques.items():
            for ev in evs:
                if int(ev.get('Accion', 0) or 0) == 1:
                    ts = ev.get('HoraFecha')
                    if ts is not None:
                        aperturas_ts[ts].append(clave)
        descartar = set()
        for ts, claves in aperturas_ts.items():
            if len(claves) < 2:
                continue
            con_c = [c for c in claves if any(
                int(e.get('Accion', 0) or 0) == 2
                and e.get('HoraFecha') and e.get('HoraFecha') > ts
                for e in bloques[c]
            )]
            sin_c = [c for c in claves if c not in con_c]
            if con_c and sin_c:
                descartar.update(sin_c)
        for k in descartar:
            bloques.pop(k, None)

        # Emparejar "última apertura"
        eventos_validos = []
        for clave, evs in bloques.items():
            evs_ord = sorted(evs, key=lambda x: x.get('HoraFecha') or datetime.min)
            ultima_ap = None
            for ev in evs_ord:
                try:
                    ac = int(ev.get('Accion', 0) or 0)
                except Exception:
                    continue
                hf = ev.get('HoraFecha')
                if not hf:
                    continue
                if ac == 1:
                    ultima_ap = ev
                elif ac == 2 and ultima_ap is not None:
                    if hf > ultima_ap['HoraFecha']:
                        eventos_validos.append((ultima_ap, ev, ultima_ap.get('heredado_de')))
                    ultima_ap = None
            if ultima_ap is not None:
                eventos_validos.append((ultima_ap, None, ultima_ap.get('heredado_de')))

        # Acumular tiempos recortados al día
        tiempo_acum = 0
        intervalos = []
        for ap, ci, hered in eventos_validos:
            t_a = ap['HoraFecha']
            t_c = ci['HoraFecha'] if ci else None
            
            if modo == 'diario':
                start_calc = max(t_a, target_start)
                # FIX 24 HORAS: Si no hay cierre, usa "ahora" (o el final del día si es otra fecha)
                if t_c:
                    end_calc = min(t_c, target_end)
                else:
                    end_calc = min(ahora, target_end) if target_start.date() == ahora.date() else target_end
            else:
                if t_a > target_end:
                    continue
                if t_c and t_c < target_start:
                    continue
                start_calc = t_a
                end_calc = t_c if t_c else min(datetime.now(), target_end)
                
            dur = max(0, (end_calc - start_calc).total_seconds())
            dur = min(dur, 86400 if modo == 'diario' else dur)
            
            if dur <= 0:
                continue
                
            tiempo_acum += dur
            intervalos.append({
                'inicio': start_calc, 'fin': end_calc,
                'raw_inicio': t_a, 'raw_fin': t_c or end_calc,
                'duracion_seg': dur, 'heredado_de': hered,
                'abierto': ci is None,
            })

        clientes = mapa_clientes.get(codigo_padre, 0)
        stats = mapa_din[mun]
        stats['count'] += 1
        cdict = stats['circuitos_dict'].setdefault(codigo_padre, {
            'codigo': codigo_padre,
            'nombre': mapa_nombres_13.get(codigo_padre, codigo_padre),
            'tiempo_acumulado': 0, 'clientes': clientes,
            'eventos_contados': 0, 'intervalos_validos': [],
        })
        cdict['tiempo_acumulado'] += tiempo_acum
        cdict['eventos_contados'] += len(intervalos)
        cdict['intervalos_validos'].extend(intervalos)
        cdict['intervalos_validos'].sort(key=lambda x: x.get('inicio') or datetime.min)

    # 5. Construir tabla final
    tabla = []
    tot_pob = tot_cli = tot_cp = tot_circ = tot_cant = 0
    tot_cli_af = tot_cir_af = 0
    tot_seg = 0

    def _unir_y_sumar(intervalos):
        """Función auxiliar para sumar tiempos sin contar solapes"""
        if not intervalos:
            return 0
        # Filtrar los que tienen inicio y fin válidos
        validos = [(i['inicio'], i['fin']) for i in intervalos if i.get('inicio') and i.get('fin')]
        if not validos:
            return 0
        validos.sort(key=lambda x: x[0])
        
        unidos = [validos[0]]
        for ini, fin in validos[1:]:
            prev_ini, prev_fin = unidos[-1]
            if ini <= prev_fin:
                unidos[-1] = (prev_ini, max(prev_fin, fin))
            else:
                unidos.append((ini, fin))
        return sum((f - i).total_seconds() for i, f in unidos)

    for mun in get_orden_municipios():
        datos = mapa_municipio[mun]['estadisticas']
        din = mapa_din.get(mun, {'count': 0, 'circuitos_dict': {}})
        tot_pob += datos['poblacion']
        tot_cp += datos['cp']
        tot_circ += datos['circ']
        tot_cant += datos['cant_circuitos']
        codigos_mun = mapa_municipio[mun]['codigos']
        cli_mun = _sumar_clientes_municipio(codigos_mun, mapa_clientes, {})
        tot_cli += cli_mun
        cto_afect = {k: v for k, v in din['circuitos_dict'].items() if v['tiempo_acumulado'] > 0}
        cli_af = sum(c['clientes'] for c in cto_afect.values())
        tot_cli_af += cli_af
        cir_af = len(cto_afect)
        tot_cir_af += cir_af
        
        # FIX SOLAPES MUNICIPIO: Sumar todos los intervalos del municipio uniéndolos
        tiempo_mun_suma = 0
        for c in cto_afect.values():
            t_circ = _unir_y_sumar(c.get('intervalos_validos', []))
            tiempo_mun_suma += t_circ
            
        tot_seg += tiempo_mun_suma
        
        prom = (tiempo_mun_suma / cir_af) if cir_af else 0

        h, m, s = int(prom // 3600), int((prom % 3600) // 60), int(prom % 60)
        if modo == 'diario' and prom > 86400:
            h, m, s = 24, 0, 0
            
        lista_det = []
        for cod_mun in codigos_mun:
            cod_ref = _a_canonico(_limpiar_codigo(cod_mun)) or _limpiar_codigo(cod_mun)
            nombre = mapa_nombres_13.get(cod_ref, cod_ref)
            calc = din['circuitos_dict'].get(cod_ref)
            
            if calc:
                intervalos = calc.get('intervalos_validos', [])
                # FIX SOLAPES CIRCUITO: Sumar uniendo solapes
                tseg = _unir_y_sumar(intervalos)
                clientes_val = calc.get('clientes', 0)
            else:
                intervalos, tseg = [], 0
                clientes_val = mapa_clientes.get(cod_ref, 0)
                
            th, tm, ts = int(tseg // 3600), int((tseg % 3600) // 60), int(tseg % 60)
            if modo == 'diario' and th > 24:
                th, tm, ts = 24, 0, 0
                
            int_fmt = []
            for i in intervalos:
                ini = i.get('inicio') or i.get('raw_inicio')
                fin = i.get('fin') or i.get('raw_fin')
                if not ini or not fin:
                    continue
                dseg = max(0, (fin - ini).total_seconds())
                ih, im = int(dseg // 3600), int((dseg % 3600) // 60)
                int_fmt.append({
                    'inicio_calc': ini, 'inicio_raw': i.get('raw_inicio', ini),
                    'fin_calc': fin, 'fin_raw': i.get('raw_fin', fin),
                    'duracion_seg': dseg,
                    'duracion_str': f"{ih}h {im}m" if ih > 0 else f"{im}m",
                    'heredado_de': i.get('heredado_de'),
                    'estado': 'Abierto' if i.get('abierto') else 'Cerrado',
                })
                
            lista_det.append({
                'codigo': cod_mun, 'nombre': nombre,
                'tiempo_seg': tseg,
                'tiempo_str': f"{th:02d}:{tm:02d}:{ts:02d}",
                'clientes': clientes_val, 'intervalos': int_fmt,
            })
            
        lista_det.sort(key=lambda x: x['tiempo_seg'], reverse=True)
        tabla.append({
            'municipio': mun,
            'poblacion': datos['poblacion'],
            'cp': datos['cp'], 'circ': datos['circ'],
            'clientes': cli_mun,
            'clientes_afectados': cli_af,
            'cantidad_circuitos': datos['cant_circuitos'],
            'circuitos_afectados': cir_af,
            'tiempo': f"{h:02d}:{m:02d}:{s:02d}",
            'tiempo_decimales': round(prom / 3600, 2) if modo == 'general' else round(min(prom / 3600, 24), 2),
            'confianza_deteccion': 'ok' if cir_af > 0 else 'sin_datos',
            'detalles_circuitos': cto_afect,
            'lista_estatica_completa': lista_det,
        })

    avg = (tot_seg / tot_cir_af) if tot_cir_af > 0 else 0
    h, m, s = int(avg // 3600), int((avg % 3600) // 60), int(avg % 60)
    if modo == 'diario' and h > 24:
        h, m, s = 24, 0, 0
        
    total_row = {
        'pob': tot_pob, 'cli': tot_cli, 'cp': tot_cp, 'circ': tot_circ,
        'cant': tot_cant, 'cli_af': tot_cli_af, 'cir_af': tot_cir_af,
        'cant_circuitos_total': tot_cant,
        'tiempo_str': f"{h:02d}:{m:02d}:{s:02d}",
        'rescatados_nivel5': 0, 'no_identificados_final': 0,
        'etiqueta_fecha': etiqueta,
    }

    return (
        tabla, total_row,
        json.dumps([r['municipio'] for r in tabla]),
        json.dumps([r['clientes_afectados'] for r in tabla]),
        json.dumps([r['tiempo_decimales'] for r in tabla]),
        json.dumps([r['circuitos_afectados'] for r in tabla]),
    )



# =========================================================================
# FUNCIÓN AUXILIAR: Obtener datos de Tiempo Continua (CtOs 13)
# =========================================================================
def _obtener_datos_tiempo_continua(fecha_seleccionada):
    """
    Calcula el "tiempo continuo" por circuito para el día seleccionado.
    MODO GENERAL: Muestra el tiempo real transcurrido desde la apertura,
    sin recortar a las 00:00 si el evento viene de días anteriores.
    """
    target_date_start = datetime.combine(fecha_seleccionada, datetime.min.time())
    target_date_end = datetime.combine(fecha_seleccionada, datetime.max.time())
    ahora = datetime.now()

    promedios_vacio = {
        'general': "0.00 horas", 'count_general': 0,
        '3h': "0.00 horas", 'count_3h': 0,
        '6h': "0.00 horas", 'count_6h': 0,
    }

    # ── 1. Mapa de códigos y nombres (13kV) ─────────────────────────────
    mapa_codigo_nombre = {}
    codigos_interes = set()

    for item in get_circuitos_13():
        cod = _limpiar_codigo(item.get('codigo', ''))
        if not cod:
            continue
        mapa_codigo_nombre[cod] = item.get('circuito', cod)
        codigos_interes.add(cod)

        if cod.startswith('H') and len(cod) > 1:
            codigos_interes.add(cod[1:])
            mapa_codigo_nombre[cod[1:]] = item.get('circuito', cod)
        else:
            codigos_interes.add(f"H{cod}")
            mapa_codigo_nombre[f"H{cod}"] = item.get('circuito', cod)

    # Agregar códigos de herencia para la consulta
    for padre, hijos in get_herencia_manual().items():
        p = _limpiar_codigo(padre)
        codigos_interes.add(p)
        for h in hijos:
            hl = _limpiar_codigo(h)
            codigos_interes.add(hl)

    for fuente, destinos in get_herencia_interna().items():
        f = _limpiar_codigo(fuente)
        codigos_interes.add(f)
        for d in destinos:
            dl = _limpiar_codigo(d)
            codigos_interes.add(dl)

    try:
        for item in get_circuitos_33():
            c33 = _limpiar_codigo(item.get('codigo', ''))
            if c33:
                codigos_interes.add(c33)
                if c33.startswith('H') and len(c33) > 1:
                    codigos_interes.add(c33[1:])
                else:
                    codigos_interes.add(f"H{c33}")
    except Exception:
        pass

    try:
        # ── 2. Consulta SQL (Ventana de 30 días) ────────────────────────
        fecha_limite = fecha_seleccionada - timedelta(days=30)
        start_date_str = fecha_limite.strftime('%Y-%m-%d')
        end_date_str = fecha_seleccionada.strftime('%Y-%m-%d')

        if not codigos_interes:
            return [], promedios_vacio

        codigos_sql = ",".join([f"'{c}'" for c in codigos_interes])

        q = f"""
            SELECT m.Desconectivo, m.HoraFecha, m.Accion, b.Id_Bloque
            FROM dbo.BloquesManip b WITH (NOLOCK)
            INNER JOIN dbo.manipulaciones m WITH (NOLOCK)
                ON b.Id_Bloque = m.Id_Bloque
            WHERE b.Tipo = 13
              AND m.Desconectivo IN ({codigos_sql})
              AND m.Accion IN (1, 2)
              AND CAST(m.HoraFecha AS DATE) >= '{start_date_str}'
              AND CAST(m.HoraFecha AS DATE) <= '{end_date_str}'
              AND (m.Anulada IS NULL OR m.Anulada = 0)
              AND m.Desconectivo NOT LIKE 'MB%'
            ORDER BY m.Desconectivo, m.HoraFecha ASC
        """
        eventos = execute_query('sigere', q) or []

        # ── 3. Agrupar y aplicar herencia ───────────────────────────────
        eventos_crudos = defaultdict(list)
        for row in eventos:
            desc = _limpiar_codigo(row.get('Desconectivo', ''))
            if desc:
                eventos_crudos[desc].append(row)

        eventos_finales = _aplicar_herencia_eventos(eventos_crudos, include_33kv=False)

        # ── 4. Procesar cada circuito ───────────────────────────────────
        resultados = []

        for desc, lista_eventos in eventos_finales.items():
            if desc not in mapa_codigo_nombre:
                continue

            nombre_circuito = mapa_codigo_nombre.get(desc, desc)

            bloques = defaultdict(list)
            for ev in lista_eventos:
                bl = ev.get('Id_Bloque')
                clave = f"{bl}__{desc}" if bl is not None else f"__sb__{desc}"
                bloques[clave].append(ev)

            eventos_validos = []
            for clave, evs_bloque in bloques.items():
                evs_ord = sorted(evs_bloque, key=lambda x: x.get('HoraFecha') or datetime.min)
                ultima_ap = None
                for ev in evs_ord:
                    try:
                        ac = int(ev.get('Accion') or 0)
                    except (TypeError, ValueError):
                        continue
                    hf = ev.get('HoraFecha')
                    if not hf:
                        continue

                    if ac == 1:
                        ultima_ap = ev
                    elif ac == 2 and ultima_ap is not None:
                        if hf > ultima_ap['HoraFecha']:
                            eventos_validos.append(
                                (ultima_ap, ev, ultima_ap.get('heredado_de'))
                            )
                        ultima_ap = None
                if ultima_ap is not None:
                    eventos_validos.append(
                        (ultima_ap, None, ultima_ap.get('heredado_de'))
                    )

            for ap, ci, hered in eventos_validos:
                t_a = ap['HoraFecha']
                t_c = ci['HoraFecha'] if ci else None

                # ── FIX: Calcular tiempo continuo REAL (sin recortar a 00:00) ──
                if t_c:
                    fin_real = t_c
                else:
                    # Si sigue abierto hoy, cuenta hasta "ahora".
                    # Si es otro día, hasta el fin de ese día.
                    fin_real = (
                        min(ahora, target_date_end)
                        if target_date_start.date() == ahora.date()
                        else target_date_end
                    )

                # Validación: si cerró antes de que empezara el día consultado,
                # no pertenece a este reporte.
                if t_c and t_c < target_date_start:
                    continue
                # Si abrió después de que terminó el día consultado,
                # no pertenece a este reporte.
                if t_a > target_date_end:
                    continue

                dur_real_seg = (fin_real - t_a).total_seconds()
                if dur_real_seg <= 0:
                    continue

                # ── Filtro de "zombies" (>7 días) ────────────────────────
                # Si sigue ABIERTO y lleva >7 días: lo marcamos pero lo
                # mantenemos en el resultado (para que se vea).
                # Si está CERRADO y duró >7 días: es histórico, se descarta.
                es_zombie = dur_real_seg > 604800
                if es_zombie and t_c is not None:
                    continue

                def fmt(seg):
                    h = int(seg // 3600)
                    m = int((seg % 3600) // 60)
                    s = int(seg % 60)
                    return f"{h:02d}:{m:02d}:{s:02d}"

                # Verificamos si el evento cruzó la medianoche
                es_cruce = (t_a.date() != fin_real.date())

                resultados.append({
                    # ── campos "nuevos" (formato original de tu función) ──
                    'desconectivo': desc,
                    'circuito': nombre_circuito,
                    'hora_abierto': t_a.strftime('%H:%M:%S'),
                    'fecha_abierto': t_a.strftime('%d/%m'),
                    'hora_cerrado': t_c.strftime('%H:%M:%S') if t_c else '---',
                    'fecha_cerrado': t_c.strftime('%d/%m') if t_c else '',
                    'tiempo_segundos': dur_real_seg,
                    'tiempo_str': fmt(dur_real_seg),
                    'tiempo_real_segundos': dur_real_seg,
                    'tiempo_real_str': fmt(dur_real_seg),
                    'origen': hered or 'Propio',
                    'es_cruce': es_cruce,
                    'abierto': t_c is None,
                    'zombie': es_zombie,
                    # ── alias de compatibilidad (vista/template viejo) ──
                    'codigo': desc,
                    'nombre': nombre_circuito,
                    'horas': round(dur_real_seg / 3600, 2),
                    'apertura': t_a.strftime('%d/%m/%Y %H:%M'),
                    'estado': 'Abierto' if t_c is None else 'Cerrado',
                })

        # ── 5. Deduplicar (Quedarse con el evento más largo por CÓDIGO) ──
        # Antes se deduplicaba por 'circuito' (nombre), lo que colapsaba
        # circuitos distintos con el mismo nombre. Ahora por 'desconectivo'.
        mejores = {}
        for r in resultados:
            key = r['desconectivo']
            actual = mejores.get(key)
            if actual is None or r['tiempo_real_segundos'] > actual['tiempo_real_segundos']:
                mejores[key] = r

        resultados_finales = sorted(
            mejores.values(),
            key=lambda x: x['tiempo_segundos'],
            reverse=True,
        )

        # ── 6. Promedios ─────────────────────────────────────────────────
        def _prom(lista):
            if not lista:
                return "0.00 horas"
            total = sum(x['tiempo_segundos'] for x in lista)
            return f"{(total / len(lista)) / 3600:.2f} horas"

        ev_3h = [r for r in resultados_finales if r['tiempo_segundos'] >= 10800]
        ev_6h = [r for r in resultados_finales if r['tiempo_segundos'] >= 21600]

        promedios = {
            'general':       _prom(resultados_finales),
            'count_general': len(resultados_finales),
            '3h':            _prom(ev_3h),
            'count_3h':      len(ev_3h),
            '6h':            _prom(ev_6h),
            'count_6h':      len(ev_6h),
        }

        return resultados_finales, promedios

    except Exception as e:
        logger.exception("❌ Error en _obtener_datos_tiempo_continua: %s", e)
        return [], promedios_vacio



# -------------------------------------------------------------------------
# Helper: arma un evento de tiempo continuo
# -------------------------------------------------------------------------
def _armar_evento_tc(desc, nombre_circuito, ev_apertura, ev_cierre,
                     target_date_start, target_date_end, ahora):
    """
    Arma un registro de tiempo continuo para un circuito.

    Pertenencia al día (igual que el Cuadro de Mando Diario):
        apertura <= fin del día  AND  (cierre is None OR cierre >= inicio del día)

    Tiempo mostrado:
        - apertura DENTRO del día  → tiempo real completo (sin tope)
        - apertura ANTES del día   → desde 00:00 del día hasta cierre/ahora
    """
    t_a = ev_apertura.get('HoraFecha')
    if not isinstance(t_a, datetime):
        return None

    t_c = ev_cierre.get('HoraFecha') if ev_cierre else None

    # Pertenencia al día
    if t_a > target_date_end:
        return None
    if t_c is not None and t_c < target_date_start:
        return None

    es_arrastre = t_a < target_date_start

    # Duración real (apertura → cierre/ahora)
    fin_real = t_c if t_c is not None else ahora
    dur_real_seg = (fin_real - t_a).total_seconds()
    if dur_real_seg <= 0:
        return None

    # Duración a mostrar
    if es_arrastre:
        fin_efectivo = min(fin_real, target_date_end)
        dur_mostrar_seg = (fin_efectivo - target_date_start).total_seconds()
    else:
        dur_mostrar_seg = dur_real_seg

    if dur_mostrar_seg <= 0:
        return None

    def fmt(seg):
        h = int(seg // 3600)
        m = int((seg % 3600) // 60)
        s = int(seg % 60)
        return f"{h:02d}:{m:02d}:{s:02d}"

    heredado = (
        ev_apertura.get('origen')
        or ev_apertura.get('heredado_de')
        or 'Propio'
    )
    es_cruce = (t_c is not None and t_a.date() != t_c.date())

    return {
        'desconectivo':        desc,
        'circuito':            nombre_circuito,
        'hora_abierto':        t_a.strftime('%H:%M:%S'),
        'fecha_abierto':       t_a.strftime('%d/%m'),
        'hora_cerrado':        t_c.strftime('%H:%M:%S') if t_c else '---',
        'fecha_cerrado':       t_c.strftime('%d/%m') if t_c else '',
        'tiempo_segundos':     dur_mostrar_seg,
        'tiempo_str':          fmt(dur_mostrar_seg),
        'tiempo_real_segundos': dur_real_seg,
        'tiempo_real_str':     fmt(dur_real_seg),
        'origen':              heredado,
        'es_cruce':            es_cruce,
        'abierto':             t_c is None,
        'es_arrastre':         es_arrastre,
    }



# =============================================================================
# HELPERS DE FECHA — REGLA ÚNICA PARA TODOS LOS INFORMES
# =============================================================================
def _calcular_fecha_reporte(fecha_seleccionada, modo='diario'):
    """
    REGLA ÚNICA:
      - modo='diario'  → reporta el DÍA ANTERIOR (día completo cerrado)
      - modo='general' → reporta el día seleccionado tal cual (tiempos reales)

    Esta es la única fuente de verdad para "qué fecha muestra un informe".
    Aplicarla en TODAS las vistas: cuadro_mando, parte_cd, parte_diario,
    tiempo_afectacion_servicio, circuitos13, tiempo_continua_13, nota_deficit.
    """
    if modo == 'general':
        return fecha_seleccionada
    return fecha_seleccionada 


def _etiqueta_fecha_reporte(fecha_seleccionada, modo='diario'):
    """
    Etiqueta legible para el header de los reportes.
    Ejemplos:
      - diario  → "04/05/2026 (Ayer — Diario)"
      - general → "05/05/2026 (General — Tiempos Reales)"
    """
    fecha_reporte = _calcular_fecha_reporte(fecha_seleccionada, modo)
    if modo == 'general':
        return f"{fecha_reporte.strftime('%d/%m/%Y')} (General — Tiempos Reales)"
    return f"{fecha_reporte.strftime('%d/%m/%Y')} (Ayer — Diario)"


    
# =============================================================================
# SECCIÓN 11 — CONTEXTOS UNIFICADOS (vistas delegan aquí)
# =============================================================================
# Nota: Estas funciones NO reciben `request`. Reciben la fecha ya parseada.
# Las vistas solo hacen:
#     fecha = _parse_fecha(request.GET.get('fecha'))
#     context = _get_xxx_context(fecha, ...)
#     return render(request, '...', context)
# =============================================================================

# ─── 11.0 Helper de formato ──────────────────────────────────────────────────
def _fmt_hm(segundos):
    """Segundos → 'H:MM' (sin cero a la izquierda)."""
    try:
        segundos = int(segundos or 0)
    except Exception:
        segundos = 0
    if segundos < 0:
        segundos = 0
    if segundos >= 86400:
        return '24:00'
    return f"{segundos // 3600}:{(segundos % 3600) // 60:02d}"


# ─── 11.1 Circuitos 13 ──────────────────────────────────────────────────────
def _get_circuitos13_context(fecha_seleccionada, modo='diario'):
    """
    Contexto del informe "Circuitos 13" (tabla HTML + Excel + correo).
    """
    target_start = datetime.combine(fecha_seleccionada, datetime.min.time())
    target_end = datetime.combine(fecha_seleccionada, datetime.max.time())

    # 1. Códigos base
    codigos_base = set()
    for item in get_circuitos_13():
        cod = _limpiar_codigo(item.get('codigo', ''))
        if not cod:
            continue
        codigos_base.add(cod)
        if cod.startswith('H') and len(cod) > 1:
            codigos_base.add(cod[1:])
        else:
            codigos_base.add(f"H{cod}")

    # 2. Clientes: subsistema + fallback AP
    mapa_clientes = _obtener_clientes_subsistema_v2(list(codigos_base))
    faltantes = [c for c, v in mapa_clientes.items() if v == 0]
    if faltantes:
        ap = _obtener_mapa_clientes_ap(faltantes)
        for k, v in ap.items():
            if v > 0 and not mapa_clientes.get(k):
                mapa_clientes[k] = v

    # 3. Eventos + herencia
    eventos = defaultdict(list)
    try:
        q = f"""
            SELECT m.Desconectivo, m.Accion, m.HoraFecha, b.Id_Bloque
            FROM dbo.BloquesManip b WITH (NOLOCK)
            INNER JOIN dbo.manipulaciones m WITH (NOLOCK)
                ON b.Id_Bloque = m.Id_Bloque
            WHERE b.Tipo = 13
              AND m.Accion IN (1, 2)
              AND CAST(m.HoraFecha AS DATE)
                  >= DATEADD(day, -7, CAST('{fecha_seleccionada}' AS DATE))
              AND CAST(m.HoraFecha AS DATE)
                  <= CAST('{fecha_seleccionada}' AS DATE)
              AND (m.Anulada IS NULL OR m.Anulada = 0)
              AND m.Desconectivo NOT LIKE 'MB%'
            ORDER BY m.Desconectivo, m.HoraFecha ASC
        """
        for row in (execute_query('sigere', q) or []):
            desc = _limpiar_codigo(row.get('Desconectivo', ''))
            if desc:
                eventos[desc].append(row)
    except Exception as e:
        logger.error("_get_circuitos13_context eventos: %s", e)

    eventos = _aplicar_herencia_eventos(eventos, include_33kv=False)

    # 4. Procesar por circuito
    estado_final = {}
    for desc, lista in eventos.items():
        padre = None
        if desc in codigos_base:
            padre = desc
        else:
            for b in codigos_base:
                if len(b) >= 3 and b in desc:
                    padre = b
                    break
        if not padre:
            continue

        # Agrupar por bloque + detectar duplicados
        bloques = defaultdict(list)
        for ev in lista:
            bl = ev.get('Id_Bloque')
            clave = f"{bl}__{desc}" if bl is not None else f"__sb__{desc}"
            bloques[clave].append(ev)

        ap_ts = defaultdict(list)
        for clave, evs in bloques.items():
            for ev in evs:
                if int(ev.get('Accion', 0) or 0) == 1:
                    ts = ev.get('HoraFecha')
                    if ts is not None:
                        ap_ts[ts].append(clave)
        descartar = set()
        for ts, claves in ap_ts.items():
            if len(claves) < 2:
                continue
            con_c = [c for c in claves if any(
                int(e.get('Accion', 0) or 0) == 2
                and e.get('HoraFecha') is not None
                and e.get('HoraFecha') > ts
                for e in bloques[c]
            )]
            sin_c = [c for c in claves if c not in con_c]
            if con_c and sin_c:
                descartar.update(sin_c)
        for k in descartar:
            bloques.pop(k, None)

        # Emparejar + recortar al día
        t_acum = 0
        abierto = False
        for clave, evs in bloques.items():
            evs_ord = sorted(evs, key=lambda x: x.get('HoraFecha') or datetime.min)
            ultima_ap = None
            for ev in evs_ord:
                try:
                    ac = int(ev.get('Accion', 0) or 0)
                except Exception:
                    ac = 0
                hf = ev.get('HoraFecha')
                if not isinstance(hf, datetime):
                    continue
                if ac == 1:
                    ultima_ap = hf
                elif ac == 2 and ultima_ap is not None:
                    if hf > ultima_ap:
                        ini = max(ultima_ap, target_start)
                        fin = min(hf, target_end)
                        if fin > ini:
                            d = (fin - ini).total_seconds()
                            t_acum += min(d, 86400)
                    ultima_ap = None
            if ultima_ap is not None:
                ini = max(ultima_ap, target_start)
                fin = target_end
                if fin > ini:
                    d = (fin - ini).total_seconds()
                    t_acum += min(d, 86400)
                    abierto = True

        if padre not in estado_final:
            estado_final[padre] = {'tiempo_seg': 0, 'abierto': False}
        estado_final[padre]['tiempo_seg'] += t_acum
        if abierto:
            estado_final[padre]['abierto'] = True

    # 5. MallaSecciones
    formatted = ",".join([f"'{c}'" for c in codigos_base]) if codigos_base else ""
    mapa_malla = {}
    if formatted:
        try:
            q = f"""
                SELECT Alimentador, Energizada
                FROM MallaSecciones WITH (NOLOCK)
                WHERE Alimentador IN ({formatted})
            """
            for row in (execute_query('sigere', q) or []):
                alim = _limpiar_codigo(row.get('Alimentador', ''))
                if alim:
                    mapa_malla[alim] = row.get('Energizada')
        except Exception as e:
            logger.error("_get_circuitos13_context malla: %s", e)

    # 6. Tabla final
    tabla = []
    for item in get_circuitos_13():
        codigo = str(item.get('codigo', '') or '').strip().upper()
        mun = _normalizar_municipio(item.get('municipio', ''))
        if not codigo:
            tabla.append({
                'no': item['no'], 'circuito': item['circuito'], 'municipio': mun,
                'codigo': '', 'clientes': 0, 'afectados': 'NO', 'tiempo': '',
                'energizada': '---', 'abierto': False,
            })
            continue

        cod = _limpiar_codigo(codigo)
        clientes = mapa_clientes.get(cod, 0)

        variantes = [cod]
        if cod.startswith('H') and len(cod) > 1:
            variantes.append(cod[1:])
        else:
            variantes.append(f"H{cod}")

        t_seg = 0
        abierto = False
        for var in variantes:
            if var in estado_final:
                t_seg += estado_final[var]['tiempo_seg']
                if estado_final[var]['abierto']:
                    abierto = True

        tiempo_final = ""
        if t_seg > 0:
            h = int(t_seg // 3600)
            m = int((t_seg % 3600) // 60)
            tiempo_final = f"{h:02d}:{m:02d}"

        afectados = "SI" if t_seg > 0 else "NO"

        energizada = "---"
        if cod in mapa_malla:
            val = mapa_malla[cod]
            if val is True or val == 1 or str(val).upper() == 'TRUE':
                energizada = "SI"
            elif val is False or val == 0 or str(val).upper() == 'FALSE':
                energizada = "NO"

        tabla.append({
            'no': item['no'],
            'circuito': item['circuito'],
            'municipio': mun,
            'codigo': item['codigo'],
            'clientes': clientes,
            'afectados': afectados,
            'tiempo': tiempo_final,
            'energizada': energizada,
            'abierto': abierto,
        })

    tabla.sort(key=lambda x: (x['afectados'] != 'SI', x['no']))
    total_af = sum(1 for r in tabla if r['afectados'] == 'SI')
    total_cli_af = sum(r['clientes'] for r in tabla if r['afectados'] == 'SI')

    return {
        'title': 'Informe Circuitos 13',
        'data': tabla,
        'total': len(tabla),
        'fecha_seleccionada': fecha_seleccionada,
        'total_afectados': total_af,
        'total_normales': len(tabla) - total_af,
        'total_clientes_afectados': total_cli_af,
    }


# ─── 11.2 Resumen Apagón ────────────────────────────────────────────────────
def _get_resumen_apagon_context():
    """
    Contexto del Resumen Apagón (estado en tiempo real de los circuitos 13kV).
    ⚠️ No recibe fecha: siempre es "ahora".
    """
    # 1. Códigos estáticos 13kV
    codigos_13 = set()
    mapa_estaticos = {}
    for item in get_circuitos_13():
        cod = _limpiar_codigo(item.get('codigo', ''))
        if not cod:
            continue
        codigos_13.add(cod)
        mapa_estaticos[cod] = {
            'nombre': item.get('circuito'),
            'municipio': _normalizar_municipio(item.get('municipio', '')),
        }
        if cod.startswith('H') and len(cod) > 1:
            mapa_estaticos[cod[1:]] = mapa_estaticos[cod]

    codigos_a_buscar = set(codigos_13)
    for padre in get_herencia_manual().keys():
        codigos_a_buscar.add(_limpiar_codigo(padre))

    # 2. Clientes
    mapa_clientes = _obtener_clientes_subsistema_v2(list(codigos_13))
    faltantes = [c for c, v in mapa_clientes.items() if v == 0]
    if faltantes:
        ap = _obtener_mapa_clientes_ap(faltantes)
        for k, v in ap.items():
            if v > 0 and not mapa_clientes.get(k):
                mapa_clientes[k] = v

    # 3. Eventos (últimos 7 días)
    eventos = defaultdict(list)
    try:
        codigos_sql = ", ".join([f"'{c}'" for c in codigos_a_buscar])
        q = f"""
            SELECT m.Desconectivo, m.HoraFecha, m.Accion
            FROM dbo.BloquesManip b WITH (NOLOCK)
            INNER JOIN dbo.manipulaciones m WITH (NOLOCK)
                ON b.Id_Bloque = m.Id_Bloque
            WHERE b.Tipo = 13
              AND m.Desconectivo IN ({codigos_sql})
              AND m.Accion IN (1, 2)
              AND m.HoraFecha >= DATEADD(day, -7, GETDATE())
              AND (m.Anulada IS NULL OR m.Anulada = 0)
            ORDER BY m.Desconectivo, m.HoraFecha ASC
        """
        for row in (execute_query('sigere', q) or []):
            desc = _limpiar_codigo(row.get('Desconectivo', ''))
            if desc:
                eventos[desc].append(row)
    except Exception as e:
        logger.error("_get_resumen_apagon_context eventos: %s", e)

    # Herencia 33→13
    for padre_raw, hijos in get_herencia_manual().items():
        p = _limpiar_codigo(padre_raw)
        if p in eventos:
            for h in hijos:
                h_l = _limpiar_codigo(h)
                if h_l in codigos_13:
                    for ev in eventos[p]:
                        c = ev.copy()
                        c['heredado_de'] = p
                        eventos[h_l].append(c)

    # 4. Construir tabla y KPIs
    ahora = datetime.now()
    tabla = []
    acum = {
        'total': 0, 'sin': 0, 'con': 0,
        'cli_sin': 0, 'cli_con': 0,
        't_sin': 0, 't_con': 0,
        'max_sin': {'seg': 0, 'row': None},
        'max_con': {'seg': 0, 'row': None},
    }

    for cod in codigos_13:
        info = mapa_estaticos.get(cod)
        if not info:
            continue
        evs = eventos.get(cod, [])
        clientes = mapa_clientes.get(cod, 0)

        fila = {
            'codigo': cod,
            'interruptor': info['nombre'],
            'municipio': info['municipio'],
            'clientes': clientes,
            'fecha_apertura': '', 'hora_apertura': '',
            'fecha_cierre': '', 'hora_cierre': '',
            'duracion_str': '00:00:00', 'duracion_segundos': 0,
            'estado': '🟡 Sin Datos', 'estado_class': 'bg-secondary',
            'clase_fila': '',
        }

        evs.sort(key=lambda x: x['HoraFecha'])
        ultima_ap = None
        for ev in reversed(evs):
            if ev.get('Accion') == 1:
                ultima_ap = ev['HoraFecha']
                break

        if ultima_ap:
            ultimo_c = None
            for ev in evs:
                if ev.get('Accion') == 2 and ev['HoraFecha'] > ultima_ap:
                    ultimo_c = ev['HoraFecha']
                    break

            fila['fecha_apertura'] = ultima_ap.strftime('%d/%m/%Y')
            fila['hora_apertura'] = ultima_ap.strftime('%H:%M:%S')

            if ultimo_c:
                seg = int((ultimo_c - ultima_ap).total_seconds())
                h, m, s = seg // 3600, (seg % 3600) // 60, seg % 60
                fila['duracion_str'] = f"{h:02d}:{m:02d}:{s:02d}"
                fila['duracion_segundos'] = seg
                fila['fecha_cierre'] = ultimo_c.strftime('%d/%m/%Y')
                fila['hora_cierre'] = ultimo_c.strftime('%H:%M:%S')
                fila['estado'] = '✅ Con Corriente'
                fila['estado_class'] = 'bg-success'

                acum['con'] += 1
                acum['cli_con'] += clientes
                acum['t_con'] += seg
                if seg > acum['max_con']['seg']:
                    acum['max_con'] = {'seg': seg, 'row': fila}
            else:
                seg = int((ahora - ultima_ap).total_seconds())
                h, m, s = seg // 3600, (seg % 3600) // 60, seg % 60
                fila['duracion_str'] = f"{h:02d}:{m:02d}:{s:02d}"
                fila['duracion_segundos'] = seg
                fila['estado'] = '⚠️ Sin Corriente'
                fila['estado_class'] = 'bg-danger'
                fila['clase_fila'] = 'table-danger'

                acum['sin'] += 1
                acum['cli_sin'] += clientes
                acum['t_sin'] += seg
                if seg > acum['max_sin']['seg']:
                    acum['max_sin'] = {'seg': seg, 'row': fila}

        tabla.append(fila)
        acum['total'] += 1

    avg_sin = (acum['t_sin'] // acum['sin']) if acum['sin'] > 0 else 0

    def fmt_hms(seg):
        h, r = divmod(seg, 3600)
        m, s = divmod(r, 60)
        return f"{h:02d}:{m:02d}:{s:02d}"

    return {
        'title': 'Resumen Apagón',
        'data': tabla,
        'fecha_actual': ahora.strftime('%d/%m/%Y %H:%M:%S'),
        'kpi': {
            'total_circuitos': acum['total'],
            'con_corriente_count': acum['con'],
            'sin_corriente_count': acum['sin'],
            'clientes_con_corriente': acum['cli_con'],
            'clientes_sin_corriente': acum['cli_sin'],
            'avg_sin_str': fmt_hms(avg_sin),
            'max_sin_row': acum['max_sin'].get('row'),
            'max_con_row': acum['max_con'].get('row'),
        },
    }


def _get_parte_cd_context(fecha_seleccionada, modo='diario'):
    """
    Contexto del Parte CD. Recibe fecha ya parseada + modo.
    """
    target_date = fecha_seleccionada
    target_start = datetime.combine(target_date, datetime.min.time())
    target_end = datetime.combine(target_date, datetime.max.time())
    etiqueta = "General - Tiempos Reales" if modo == 'general' else "Diario"
    
    ahora = datetime.now()

    def _unir_y_sumar(intervalos):
        """Función auxiliar para sumar tiempos sin contar solapes"""
        if not intervalos:
            return 0
        # Filtrar los que tienen inicio y fin válidos
        validos = [(i[0], i[1]) for i in intervalos if i[0] and i[1]]
        if not validos:
            return 0
        validos.sort(key=lambda x: x[0])
        unidos = [validos[0]]
        for ini, fin in validos[1:]:
            prev_ini, prev_fin = unidos[-1]
            if ini <= prev_fin:
                unidos[-1] = (prev_ini, max(prev_fin, fin))
            else:
                unidos.append((ini, fin))
        return sum((f - i).total_seconds() for i, f in unidos)

    # 1. Códigos estáticos 13kV
    codigos_13 = set()
    mapa_estaticos = {}
    for item in get_circuitos_13():
        cod = _limpiar_codigo(item.get('codigo', ''))
        if not cod:
            continue
        codigos_13.add(cod)
        mapa_estaticos[cod] = {
            'nombre': item.get('circuito'),
            'municipio': _normalizar_municipio(item.get('municipio', '')),
            'codigo_original': item.get('codigo'),
        }
        if cod.startswith('H') and len(cod) > 1:
            mapa_estaticos[cod[1:]] = mapa_estaticos[cod]

    # 2. Clientes (subsistema + fallback AP)
    mapa_clientes = _obtener_clientes_subsistema_v2(list(codigos_13))
    faltantes = [c for c, v in mapa_clientes.items() if v == 0]
    if faltantes:
        ap = _obtener_mapa_clientes_ap(faltantes)
        for k, v in ap.items():
            if v > 0 and not mapa_clientes.get(k):
                mapa_clientes[k] = v

    # 3. Códigos a buscar
    codigos_a_buscar = set(codigos_13)
    for c in list(codigos_a_buscar):
        if c.startswith('H') and len(c) > 1:
            codigos_a_buscar.add(c[1:])
        else:
            codigos_a_buscar.add(f"H{c}")
            
    for padre, hijos in get_herencia_manual().items():
        codigos_a_buscar.add(_limpiar_codigo(padre))
        for h in hijos:
            codigos_a_buscar.add(_limpiar_codigo(h))
            
    for fuente, destinos in get_herencia_interna().items():
        codigos_a_buscar.add(_limpiar_codigo(fuente))
        for d in destinos:
            codigos_a_buscar.add(_limpiar_codigo(d))
            
    try:
        for item in get_circuitos_33():
            codigos_a_buscar.add(_limpiar_codigo(item.get('codigo', '')))
    except Exception:
        pass

    # 4. Eventos (SQL corregido con ventana dinámica y b.Id_Bloque)
    eventos = defaultdict(list)
    query_start = (target_date - timedelta(days=7)).strftime('%Y-%m-%d')
    query_end = (target_date + timedelta(days=2)).strftime('%Y-%m-%d')

    try:
        codigos_sql = ",".join([f"'{c}'" for c in codigos_a_buscar])
        q = f"""
            SELECT m.Desconectivo, m.HoraFecha, m.Accion, b.Id_Bloque
            FROM dbo.BloquesManip b WITH (NOLOCK)
            INNER JOIN dbo.manipulaciones m WITH (NOLOCK)
                ON b.Id_Bloque = m.Id_Bloque
            WHERE b.Tipo = 13
              AND m.Desconectivo IN ({codigos_sql})
              AND m.Accion IN (1, 2)
              AND CAST(m.HoraFecha AS DATE) >= '{query_start}'
              AND CAST(m.HoraFecha AS DATE) <= '{query_end}'
              AND (m.Anulada IS NULL OR m.Anulada = 0)
            ORDER BY m.Desconectivo, m.HoraFecha ASC
        """
        for row in (execute_query('sigere', q) or []):
            desc = _limpiar_codigo(row.get('Desconectivo', ''))
            if desc:
                ev = dict(row)
                ev['heredado_de'] = None
                eventos[desc].append(ev)
    except Exception as e:
        logger.error("_get_parte_cd_context eventos: %s", e)

    # Herencia 33->13
    for padre_raw, hijos in get_herencia_manual().items():
        p = _limpiar_codigo(padre_raw)
        if p in eventos:
            for h in hijos:
                h_l = _limpiar_codigo(h)
                if h_l in codigos_13:
                    for ev in eventos[p]:
                        c = ev.copy()
                        c['heredado_de'] = p
                        eventos[h_l].append(c)

    # Herencia 13->13
    for fuente_raw, destinos in get_herencia_interna().items():
        f = _limpiar_codigo(fuente_raw)
        if f in eventos:
            for d in destinos:
                d_l = _limpiar_codigo(d)
                if d_l in codigos_13:
                    for ev in eventos[f]:
                        c = ev.copy()
                        c['heredado_de'] = f
                        eventos[d_l].append(c)

    # 5. Procesar eventos
    datos = []
    cli_sum = 0
    afectados_unicos = set()

    for cod in codigos_13:
        info = mapa_estaticos.get(cod)
        if not info:
            continue
        
        evs = eventos.get(cod, [])
        clientes = mapa_clientes.get(cod, 0)

        # Separar por Id_Bloque para no mezclar interruptores distintos
        bloques = defaultdict(list)
        for ev in evs:
            bl = ev.get('Id_Bloque')
            clave = f"{bl}__{cod}" if bl is not None else f"__sb__{cod}"
            bloques[clave].append(ev)

        eventos_validos = []
        for clave, evs_bloque in bloques.items():
            evs_ord = sorted(evs_bloque, key=lambda x: x.get('HoraFecha') or datetime.min)
            ultima_ap = None
            for ev in evs_ord:
                ac = ev.get('Accion')
                hf = ev.get('HoraFecha')
                if not hf:
                    continue
                
                if ac == 1:
                    ultima_ap = ev
                elif ac == 2 and ultima_ap is not None:
                    if hf > ultima_ap['HoraFecha']:
                        eventos_validos.append((ultima_ap, ev, ultima_ap.get('heredado_de')))
                    ultima_ap = None
            if ultima_ap is not None:
                eventos_validos.append((ultima_ap, None, ultima_ap.get('heredado_de')))

        validos = []
        for ap, ci, hered in eventos_validos:
            t_a = ap['HoraFecha']
            t_c = ci['HoraFecha'] if ci else None

            if modo == 'diario':
                ini = max(t_a, target_start)
                # Fix 24 horas: Si no hay cierre, usa 'ahora'
                fin = min(t_c, target_end) if t_c else min(ahora, target_end)
            else:
                if t_a > target_end:
                    continue
                if t_c and t_c < target_start:
                    continue
                ini = t_a
                fin = t_c if t_c else min(ahora, target_end)

            dur = max(0, (fin - ini).total_seconds())
            if modo == 'diario':
                dur = min(dur, 86400)

            # Se quitó el filtro de 180 segundos para igualar al cuadro de mando
            if dur > 0:
                validos.append({
                    'inicio': ini, 'fin': fin,
                    'raw_inicio': t_a, 'raw_fin': t_c,
                    'dur': dur,
                    'hered': hered, 'abierto': t_c is None,
                })

        if validos:
            afectados_unicos.add(cod)
            cli_sum += clientes
            zona = _obtener_zona_afectada(cod)
            info_bloque = get_mapa_bloques().get(cod)
            bloque = info_bloque['bloque'] if info_bloque else "Desconocido"

            intervalos_reales = []

            for v in validos:
                desde = v['inicio'].strftime('%d/%m/%y %H:%M')
                if v['abierto']:
                    hasta = "23:59" if modo == 'diario' else "Aún Abierto"
                else:
                    if modo == 'diario' and v['fin'] >= target_end:
                        hasta = "23:59"
                    else:
                        hasta = v['fin'].strftime('%d/%m/%y %H:%M')

                h = int(v['dur'] // 3600)
                m = int((v['dur'] % 3600) // 60)
                hm = "24:00" if (modo == 'diario' and h >= 24) else f"{h:02d}:{m:02d}"

                marca = f" (de {v['hered']})" if v['hered'] else ""
                intervalos_reales.append((v['inicio'], v['fin']))

                datos.append({
                    'circuito': info['nombre'],
                    'interruptor': info['codigo_original'],
                    'municipio': info['municipio'],
                    'bloque': bloque,
                    'desde': desde, 'hasta': hasta,
                    'h_min': hm, 'tiempo_corte': hm,
                    'poblacion_afectada': clientes,
                    'zona_afectada': zona,
                    'marca_herencia': marca,
                    'duracion_seg': int(v['dur']),
                    '_codigo': cod,
                    '_intervalos': intervalos_reales
                })

    # 6. Agrupar tiempo de corte (Agrupando por CÓDIGO)
    intervalos_por_circuito = defaultdict(list)
    for f in datos:
        intervalos_por_circuito[f['_codigo']].extend(f.get('_intervalos', []))

    tc_por_circuito = {}
    for circ_cod, ints in intervalos_por_circuito.items():
        s = _unir_y_sumar(ints)
        if modo == 'diario':
            s = min(s, 86400)
        tc_por_circuito[circ_cod] = int(s)

    vistos = set()
    for f in datos:
        circ_cod = f['_codigo']
        if circ_cod not in vistos:
            vistos.add(circ_cod)
            s = tc_por_circuito.get(circ_cod, 0)
            f['tiempo_corte'] = f"{int(s // 3600):02d}:{int((s % 3600) // 60):02d}"
        else:
            f['tiempo_corte'] = '----'

    datos.sort(key=lambda x: (x['circuito'] or '').upper())

    # 7. Circuitos apagables
    total_sistema = len(get_circuitos_13())
    apagables = total_sistema
    try:
        q = "SELECT COUNT(DISTINCT CircuitoP) AS n FROM dbo.ap_circuitos WITH (NOLOCK)"
        r = execute_query('sigere', q)
        if r and r[0].get('n') is not None:
            apagables = max(0, total_sistema - int(r[0]['n']))
    except Exception as e:
        logger.error("_get_parte_cd_context apagables: %s", e)

    # 8. Total clientes del sistema
    total_cli_sistema = 0
    try:
        q = "SELECT SUM(Clientes) AS t FROM dbo.ap_circuitos WITH (NOLOCK)"
        r = execute_query('sigere', q)
        if r and r[0].get('t') is not None:
            total_cli_sistema = int(r[0]['t'])
    except Exception as e:
        logger.error("_get_parte_cd_context clientes: %s", e)
        total_cli_sistema = sum(mapa_clientes.values())

    # 9. MW afectados
    mw, mwh = 0.0, 0.0
    detalles_consumo = []
    if afectados_unicos:
        try:
            mapa_consumo = _obtener_consumo_circuitos(list(afectados_unicos))
            total_kwh = 0
            for cod in afectados_unicos:
                d = mapa_consumo.get(_limpiar_codigo(cod), {})
                kwh = d.get('consumo_kwh', 0) or d.get('facturacion_kwh', 0)
                if kwh > 0:
                    total_kwh += kwh
                    detalles_consumo.append({
                        'codigo': cod, 'consumo_kwh': round(kwh, 2),
                        'fuente': d.get('fuente', 'Sin datos'),
                    })
            mwh = round(total_kwh / 1000, 2)
            if modo == 'diario':
                horas_ref = 24
            else:
                import calendar
                hoy = datetime.now()
                horas_ref = calendar.monthrange(hoy.year, hoy.month)[1] * 24
            mw = round(mwh / horas_ref, 2) if horas_ref > 0 else 0
        except Exception as e:
            logger.error("_get_parte_cd_context consumo: %s", e)

    # 10. Estadísticas finales (Con segundos)
    n_circ = len(tc_por_circuito)
    if tc_por_circuito:
        total_seg = sum(tc_por_circuito.values())
        prom = total_seg / n_circ
        max_seg = max(tc_por_circuito.values())
    else:
        total_seg = prom = max_seg = 0

    hp = int(prom // 3600); mp = int((prom % 3600) // 60); sp = int(prom % 60)
    if modo == 'diario' and hp >= 24:
        hp, mp, sp = 24, 0, 0
    prom_str = f"{hp:02d}:{mp:02d}:{sp:02d}"

    hm = int(max_seg // 3600); mm = int((max_seg % 3600) // 60); sm = int(max_seg % 60)
    if modo == 'diario' and hm >= 24:
        hm, mm, sm = 24, 0, 0
    max_str = f"{hm:02d}:{mm:02d}:{sm:02d}"

    return {
        'title': 'Parte CD',
        'modo': modo,
        'etiqueta_modo': etiqueta,
        'target_date': target_date,
        'fecha_seleccionada': fecha_seleccionada,
        'data': datos,
        'total_sistema_circuitos': total_sistema,
        'circuitos_apagables': apagables,
        'total_sistema_clientes': total_cli_sistema,
        'circuitos_apagados': n_circ,
        'clientes_apagados': cli_sum,
        'mw_afectados': mw,
        'mwh_afectados': mwh,
        'detalles_consumo': detalles_consumo,
        'conteo_10_20': sum(1 for s in tc_por_circuito.values() if 10 <= s / 3600 <= 20),
        'conteo_mayor_20': sum(1 for s in tc_por_circuito.values() if s / 3600 > 20),
        'tiempo_promedio': prom_str,
        'tiempo_maximo': max_str,
    }



def _get_parte_diario_context(fecha_seleccionada, user=None):
    """
    Construye y devuelve el contexto completo para el Parte Diario.
    """
    from datetime import datetime, timedelta, date

    # =====================================================================
    # 1. Interrupciones por municipio (Cuadro de Mando) - EXISTENTE
    # =====================================================================
    data_municipios, total_mun, *_ = _obtener_datos_cuadro_mando(
        fecha_seleccionada.strftime('%Y-%m-%d'), modo='diario'
    )
    municipios_afectados = [m for m in data_municipios if m['circuitos_afectados'] > 0]

    # =====================================================================
    # 2. Incidencias básicas - EXISTENTE
    # =====================================================================
    incidencias = []
    try:
        query_incidencias = f"""
            SELECT m.Desconectivo, m.HoraFecha, m.Accion, b.Tipo
            FROM dbo.BloquesManip b WITH (NOLOCK)
            INNER JOIN dbo.manipulaciones m WITH (NOLOCK) ON b.Id_Bloque = m.Id_Bloque
            WHERE m.Accion = 1 
              AND CAST(m.HoraFecha AS DATE) = '{fecha_seleccionada.strftime('%Y-%m-%d')}'
              AND (m.Anulada IS NULL OR m.Anulada = 0)
            ORDER BY m.HoraFecha DESC
        """
        res = execute_query('sigere', query_incidencias)
        for row in res:
            tipo_red = "Primario" if row.get('Tipo') == 13 else "Subtransmisión"
            incidencias.append({
                'hora': row['HoraFecha'].strftime('%H:%M') if isinstance(row['HoraFecha'], datetime) else '--:--',
                'desconectivo': row.get('Desconectivo', 'N/A'),
                'tipo_red': tipo_red,
                'causa': 'Operación / Mantenimiento',
                'afectacion': 'Registrada'
            })
    except Exception as e:
        logger.error(f"Error obteniendo incidencias para Parte Diario: {e}")

    # =====================================================================
    # 3. Energía Entregada - EXISTENTE (tu lógica actual)
    # =====================================================================
    CODIGOS_MET_MAP = {
        'P. Eolico': [104, 240],
        'PCHE Moa': [220],
        'PCHE Mayarí': [472, 471, 468],
        'PSFV Yuraguanal': [643],
        'PSFV Miramar': [739],
        'PSFV Corua': [740, 741],
        'PSFV Providencia': [748, 749],
        'PSFV Pilón': [750, 751],
        'PSFV Caridad': [755, 756],
        'PSFV Cueto': [759, 760],
        'PSFV Cocal': [758],
        'PSFV Serones II': [757],
        'PSFV Los Guiros': [829],
        'PSFV Los Cocos': [828],
        'PSFV Serones I': [827],
        'PSFV Loma del Cedro': [830],
        'Fuel Felton': [178, 179, 214],
        'Fuel Moa': [404, 368, 369, 370, 371, 372, 373, 374, 375, 376]
    }

    all_codigos = set()
    for codes in CODIGOS_MET_MAP.values():
        all_codigos.update(codes)
    codigos_str = ",".join(str(c) for c in all_codigos)
    energia_entregada = {fuente: 0.0 for fuente in CODIGOS_MET_MAP.keys()}
    
    try:
        fecha_str_rep = fecha_seleccionada.strftime('%Y-%m-%d')
        query_energia = f"""
            WITH RankedData AS (
                SELECT 
                    CodigoMet,
                    (ISNULL(EnergiaMad, 0) + ISNULL(EnergiaDia, 0) + ISNULL(EnergiaPico, 0)) as MWh,
                    ROW_NUMBER() OVER(PARTITION BY CodigoMet ORDER BY Fecha DESC) as rn
                FROM ML_DatosMet
                WHERE CodigoMet IN ({codigos_str})
                  AND CAST(Fecha AS DATE) <='{fecha_str_rep}'
            )
            SELECT CodigoMet, MWh
            FROM RankedData
            WHERE rn = 1;
        """
        res_energia = execute_query('sigere', query_energia)
        for row in res_energia:
            cod = row.get('CodigoMet')
            mwh = float(row.get('MWh', 0))
            for fuente, codigos in CODIGOS_MET_MAP.items():
                if cod in codigos:
                    energia_entregada[fuente] += mwh
                    break
    except Exception as e:
        logger.error(f"❌ Error calculando Energía Entregada: {e}")

    # Subtotales y porcentajes
    fuentes_renovables = [
        'P. Eolico', 'PCHE Moa', 'PCHE Mayarí', 'PSFV Yuraguanal', 'PSFV Miramar',
        'PSFV Corua', 'PSFV Providencia', 'PSFV Pilón', 'PSFV Caridad', 'PSFV Cueto',
        'PSFV Cocal', 'PSFV Serones II', 'PSFV Los Guiros', 'PSFV Los Cocos',
        'PSFV Serones I', 'PSFV Loma del Cedro'
    ]
    fuentes_fuel = ['Fuel Felton', 'Fuel Moa']
    subtotal_renovables = sum(energia_entregada[f] for f in fuentes_renovables)
    subtotal_fuel = sum(energia_entregada[f] for f in fuentes_fuel)
    total_gen_distribuida = subtotal_renovables + subtotal_fuel

    def calc_pct(numerador, denominador):
        return round((numerador / denominador * 100), 2) if denominador > 0 else 0.0

    # GEA y GEB
    fecha_ayer = (fecha_seleccionada - timedelta(days=1)).strftime('%Y.%m.%d')
    gea_mwh = 0.0
    geb_mwh = 0.0
    try:
        query_gea = f"""
            SELECT SUM(ISNULL(EnergiaMad, 0) + ISNULL(EnergiaDia, 0) + ISNULL(EnergiaPico, 0)) AS valor
            FROM sigere.dbo.ML_DatosMet
            WHERE codigomet IN (80, 81, 82, 83, 84, 96, 97, 98, 99, 100, 101, 102, 103, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114, 115, 116, 117, 118, 119, 120, 204, 205)
              AND CAST(Fecha AS DATE) = CAST('{fecha_ayer}' AS DATE)
        """
        res_gea = execute_query('sigere', query_gea)
        if res_gea and len(res_gea) > 0 and res_gea[0].get('valor') is not None:
            gea_mwh = float(res_gea[0]['valor'])
    except Exception as e:
        logger.error(f"❌ Error calculando GEA: {e}")

    try:
        query_geb = f"""
            SELECT SUM(ISNULL(EnergiaMad, 0) + ISNULL(EnergiaDia, 0) + ISNULL(EnergiaPico, 0)) AS valor
            FROM sigere.dbo.ML_DatosMet
            WHERE codigomet IN (446, 447, 448, 449, 450, 451, 452, 453, 454, 455, 456, 457, 458, 459, 476, 477, 478, 479, 480, 481, 482, 491, 492, 493, 494, 495, 496, 497, 498, 507, 508, 509, 510, 511, 512, 513, 514, 523, 524, 525, 526, 527, 528, 529, 530, 539, 540, 541, 542, 543, 544, 545, 546, 555, 556, 557, 558, 559, 560, 561, 562, 571, 572, 573, 574, 575, 576, 577, 578, 593, 594, 595, 596, 597, 598, 599, 610, 611, 612, 613, 614, 615, 616, 645, 653, 654, 655, 656, 657, 658, 659, 660, 661, 662, 663, 664, 665, 666, 667, 668, 669, 670, 671, 672, 673, 674, 675, 676, 677, 678, 679, 680, 681, 682, 683, 684, 685, 686, 687, 688, 689, 690, 691, 694, 695, 696, 697, 698, 699, 700, 701, 702, 703, 704, 705, 706, 707, 708, 709, 710, 711, 712, 713, 714, 715, 716, 717, 718, 719, 720, 721, 722, 723, 724)
              AND CAST(Fecha AS DATE) = CAST('{fecha_ayer}' AS DATE)
        """
        res_geb = execute_query('sigere', query_geb)
        if res_geb and len(res_geb) > 0 and res_geb[0].get('valor') is not None:
            geb_mwh = float(res_geb[0]['valor'])
    except Exception as e:
        logger.error(f"❌ Error calculando GEB: {e}")

    subtotal_gea_geb = gea_mwh + geb_mwh
    pct_gea = (gea_mwh / subtotal_gea_geb * 100) if subtotal_gea_geb > 0 else 0.0
    pct_geb = (geb_mwh / subtotal_gea_geb * 100) if subtotal_gea_geb > 0 else 0.0
    pct_subtotal = (subtotal_gea_geb / total_gen_distribuida * 100) if total_gen_distribuida > 0 else 0.0

    contexto_energia = {
        'p_eolico': energia_entregada['P. Eolico'],
        'pct_p_eolico': calc_pct(energia_entregada['P. Eolico'], subtotal_renovables),
        'pche_moa': energia_entregada['PCHE Moa'],
        'pct_pche_moa': calc_pct(energia_entregada['PCHE Moa'], subtotal_renovables),
        'pche_mayari': energia_entregada['PCHE Mayarí'],
        'pct_pche_mayari': calc_pct(energia_entregada['PCHE Mayarí'], subtotal_renovables),
        'psfv_yuraguanal': energia_entregada['PSFV Yuraguanal'],
        'pct_psfv_yuraguanal': calc_pct(energia_entregada['PSFV Yuraguanal'], subtotal_renovables),
        'psfv_miramar': energia_entregada['PSFV Miramar'],
        'pct_psfv_miramar': calc_pct(energia_entregada['PSFV Miramar'], subtotal_renovables),
        'psfv_corua': energia_entregada['PSFV Corua'],
        'pct_psfv_corua': calc_pct(energia_entregada['PSFV Corua'], subtotal_renovables),
        'psfv_providencia': energia_entregada['PSFV Providencia'],
        'pct_psfv_providencia': calc_pct(energia_entregada['PSFV Providencia'], subtotal_renovables),
        'psfv_pilon': energia_entregada['PSFV Pilón'],
        'pct_psfv_pilon': calc_pct(energia_entregada['PSFV Pilón'], subtotal_renovables),
        'psfv_caridad': energia_entregada['PSFV Caridad'],
        'pct_psfv_caridad': calc_pct(energia_entregada['PSFV Caridad'], subtotal_renovables),
        'psfv_cueto': energia_entregada['PSFV Cueto'],
        'pct_psfv_cueto': calc_pct(energia_entregada['PSFV Cueto'], subtotal_renovables),
        'psfv_cocal': energia_entregada['PSFV Cocal'],
        'pct_psfv_cocal': calc_pct(energia_entregada['PSFV Cocal'], subtotal_renovables),
        'psfv_serones_2': energia_entregada['PSFV Serones II'],
        'pct_psfv_serones_2': calc_pct(energia_entregada['PSFV Serones II'], subtotal_renovables),
        'psfv_los_guiros': energia_entregada['PSFV Los Guiros'],
        'pct_psfv_los_guiros': calc_pct(energia_entregada['PSFV Los Guiros'], subtotal_renovables),
        'psfv_los_cocos': energia_entregada['PSFV Los Cocos'],
        'pct_psfv_los_cocos': calc_pct(energia_entregada['PSFV Los Cocos'], subtotal_renovables),
        'psfv_serones_1': energia_entregada['PSFV Serones I'],
        'pct_psfv_serones_1': calc_pct(energia_entregada['PSFV Serones I'], subtotal_renovables),
        'psfv_loma_cedro': energia_entregada['PSFV Loma del Cedro'],
        'pct_psfv_loma_cedro': calc_pct(energia_entregada['PSFV Loma del Cedro'], subtotal_renovables),
        'subtotal_renovables': subtotal_renovables,
        'pct_subtotal_renovables': calc_pct(subtotal_renovables, total_gen_distribuida),
        'fuel_felton': energia_entregada['Fuel Felton'],
        'pct_fuel_felton': calc_pct(energia_entregada['Fuel Felton'], subtotal_fuel),
        'fuel_moa': energia_entregada['Fuel Moa'],
        'pct_fuel_moa': calc_pct(energia_entregada['Fuel Moa'], subtotal_fuel),
        'subtotal_fuel': subtotal_fuel,
        'pct_subtotal_fuel': calc_pct(subtotal_fuel, total_gen_distribuida),
        'total_gen_distribuida': total_gen_distribuida,
        'gea_mwh': round(gea_mwh, 2),
        'geb_mwh': round(geb_mwh, 2),
        'subtotal_gea_geb': round(subtotal_gea_geb, 2),
        'pct_gea': round(pct_gea, 2),
        'pct_geb': round(pct_geb, 2),
        'pct_subtotal': round(pct_subtotal, 2),
    }

    # =====================================================================
    # 4. Felton 1 y 2 - EXISTENTE
    # =====================================================================
    felton1_estado = "0"
    felton2_estado = "0"
    try:
        query_felton1 = """
            SELECT TOP 1 Valor FROM ML_DatosMedInstantaneas WITH (NOLOCK)
            WHERE CodigoMed = 120 AND Valor IS NOT NULL
            ORDER BY Fecha DESC
        """
        res_f1 = execute_query('sigere', query_felton1)
        if res_f1 and len(res_f1) > 0 and res_f1[0].get('Valor') is not None:
            felton1_estado = float(res_f1[0]['Valor'])

        query_felton2 = """
            SELECT TOP 1 Valor FROM ML_DatosMedInstantaneas WITH (NOLOCK)
            WHERE CodigoMed = 122 AND Valor IS NOT NULL
            ORDER BY Fecha DESC
        """
        res_f2 = execute_query('sigere', query_felton2)
        if res_f2 and len(res_f2) > 0 and res_f2[0].get('Valor') is not None:
            felton2_estado = float(res_f2[0]['Valor'])
    except Exception as e:
        logger.error(f"❌ Error obteniendo Disponibilidad Generación (Felton): {e}")

    # =====================================================================
    # 5. TIU - EXISTENTE
    # =====================================================================
    tiu_provincial, tiu_unidades = _obtener_tiu_plan(mes=fecha_seleccionada.month)

    # =====================================================================
    # 6. Incidencias en Redes - EXISTENTE
    # =====================================================================
    incidencias_transmision, incidencias_subtransmision, incidencias_primario = _obtener_incidencias_redes(fecha_seleccionada)

    # =====================================================================
    # 7. Interrupciones por Municipio - EXISTENTE
    # =====================================================================
    interrupciones_municipio, total_interrupciones = _obtener_interrupciones_municipio(fecha_seleccionada)

    # =====================================================================
    # 8. Interrupciones por Hora - EXISTENTE
    # =====================================================================
    interrupciones_hora, total_horas = _obtener_interrupciones_por_hora(fecha_seleccionada)

    # =====================================================================
    # 9. ★ NUEVO: Potencia GEA/GEB
    # =====================================================================
    potencia_gea = _obtener_potencia_disponible_gea(fecha_seleccionada)
    potencia_geb = _obtener_potencia_disponible_geb(fecha_seleccionada)
    potencia_total = potencia_gea + potencia_geb

    # =====================================================================
    # 10. ★ NUEVO: Plan y Consumo DIESEL
    # =====================================================================
    plan_diesel = 0.0  # Si tienes una tabla de plan, cámbialo aquí
    consumo_diesel_real = _obtener_consumo_diesel_real(fecha_seleccionada)

    # =====================================================================
    # 11. ★ NUEVO: Sin Níquel y Confiabilidad
    # =====================================================================
    sin_niquel = _obtener_sin_niquel(fecha_seleccionada)
    confiabilidad = '---'  # Placeholder, implementar si hay fuente

    # =====================================================================
    # 12. ★ NUEVO: Demanda Comportamiento
    # =====================================================================
    demanda_data = _obtener_demanda_comportamiento(fecha_seleccionada)

    # =====================================================================
    # 13. ★ NUEVO: KPIs GEE
    # =====================================================================
    kpis = _obtener_kpis_gee()

    # =====================================================================
    # 14. ★ NUEVO: Transformadores Dañados
    # =====================================================================
    transformadores_danados = _obtener_transformadores_danados(fecha_seleccionada)

    # =====================================================================
    # 15. ★ NUEVO: Daños a la Propiedad
    # =====================================================================
    danos_propiedad = _obtener_danos_propiedad(fecha_seleccionada)

    # =====================================================================
    # 16. ★ NUEVO: Parques Eólicos
    # =====================================================================
    parques_eolicos, porciento_disponibilidad = _obtener_parques_eolicos()

    # =====================================================================
    # 17. ★ NUEVO: Detalles de Afectaciones
    # =====================================================================
    detalles_afectaciones = _obtener_detalles_afectaciones(fecha_seleccionada)

    # =====================================================================
    # 18. ★ NUEVO: Observaciones
    # =====================================================================
    observaciones = ""

    # =====================================================================
    # CONTEXTO FINAL (EXISTENTE + NUEVO)
    # =====================================================================
    despachador = user.get_full_name() if user and user.is_authenticated else user.username if user else "Usuario"
    context = {
        'title': 'Parte Diario',
        'fecha_reporte': fecha_seleccionada,
                'despachador': despachador,
        # --- EXISTENTES ---
        'municipios': municipios_afectados,
        'total_municipios': len(municipios_afectados),
        'total_clientes_af': sum(m['clientes_afectados'] for m in municipios_afectados),
        'incidencias': incidencias,
        'total_incidencias': len(incidencias),
        'energia': contexto_energia,
        'felton1_estado': felton1_estado,
        'felton2_estado': felton2_estado,
        'tiu_provincial': tiu_provincial,
        'tiu_unidades': tiu_unidades,
        'incidencias_transmision': incidencias_transmision,
        'incidencias_subtransmision': incidencias_subtransmision,
        'incidencias_primario': incidencias_primario,
        'interrupciones_municipio': interrupciones_municipio,
        'total_interrupciones': total_interrupciones,
        'interrupciones_hora': interrupciones_hora,
        'total_horas': total_horas,
        'potencia_gea': potencia_gea,
        'potencia_geb': potencia_geb,
        'potencia_total': potencia_total,
        'plan_diesel': plan_diesel,
        'consumo_diesel_real': consumo_diesel_real,
        'sin_niquel': sin_niquel,
        'confiabilidad': confiabilidad,
        'demanda_data': demanda_data,
        'cobertura_comb': kpis['cobertura_comb'],
        'disponibilidad': kpis['disponibilidad'],
        'indice_consumo': kpis['indice_consumo'],
        'transformadores_danados': transformadores_danados,
        'danos_propiedad': danos_propiedad,
        'parques_eolicos': parques_eolicos,
        'porciento_disponibilidad': porciento_disponibilidad,
        'detalles_afectaciones': detalles_afectaciones,
        'observaciones': observaciones,
    }

    return context


#=========================================================================
# FUNCIÓN AUXILIAR: Contexto de la Nota Resumen Déficit
#=========================================================================
def _get_nota_deficit_context(request):
    """
    Construye el contexto para la Nota Resumen de Afectación por Déficit.
    El reporte SIEMPRE es del día anterior a la fecha seleccionada.
    Usa _obtener_datos_cuadro_mando como fuente de datos para garantizar
    que los tiempos coincidan exactamente con el Cuadro de Mando.
    """
    from datetime import datetime, timedelta, date

    def _rellenar_borde_inicio(valores, fecha_reporte):
        # Si el valor de las 00:00 está vacío o es 0...
        if not valores or valores[0] is None or valores[0] == 0:
            # ...buscar el valor de las 23:00 del DÍA ANTERIOR
            from datetime import timedelta
            fecha_ayer = fecha_reporte - timedelta(days=1)
            valores_ayer, _ = _obtener_curva_deficit(177, fecha_ayer)
            # ...y usarlo para rellenar las 00:00
            if valores_ayer and valores_ayer[23]:
                valores[0] = valores_ayer[23]
        return valores

    def _to_int(value, default=0):
        try:
            return int(value or default)
        except Exception:
            return default

    def _fmt_hm(segundos):
        """Convierte segundos a formato H:MM (sin cero a la izquierda)."""
        segundos = _to_int(segundos, 0)
        if segundos < 0:
            segundos = 0
        if segundos >= 86400:
            return '24:00'
        h = segundos // 3600
        m = (segundos % 3600) // 60
        return f"{h}:{m:02d}"

    def _parse_hms_a_segundos(texto):
        """Convierte 'HH:MM:SS' a segundos."""
        try:
            partes = str(texto).split(':')
            h = int(partes[0])
            m = int(partes[1]) if len(partes) > 1 else 0
            s = int(partes[2]) if len(partes) > 2 else 0
            return h * 3600 + m * 60 + s
        except Exception:
            return 0

    #=====================================================================
    # 1. Fecha seleccionada / fecha de reporte
    #=====================================================================
    fecha_str = request.GET.get('fecha') or request.POST.get('fecha')
    if fecha_str:
        try:
            fecha_seleccionada = datetime.strptime(fecha_str, '%Y-%m-%d').date()
        except ValueError:
            fecha_seleccionada = date.today()
    else:
        fecha_seleccionada = date.today()

    fecha_reporte = fecha_seleccionada - timedelta(days=1)

    #=====================================================================
    # 2. Datos base (gráfico y horas desde _obtener_datos_nota_deficit)
    #=====================================================================
    from apps.ctos_info import _obtener_datos_nota_deficit
    datos = _obtener_datos_nota_deficit(fecha_reporte)
    datos['grafico_data'] = datos.get('grafico_data') or []

    #=====================================================================
    # 3. Obtener circuitos desde el Cuadro de Mando (modo diario)
    #=====================================================================
    circuitos = []
    abiertos_al_final = False

    try:
        data_cm, total_cm, *_ = _obtener_datos_cuadro_mando(
            fecha_reporte.strftime('%Y-%m-%d'),
            modo='diario'
        )

        for row in data_cm:
            for det in row.get('lista_estatica_completa', []):
                tiempo_seg = _to_int(det.get('tiempo_seg'), 0)
                if tiempo_seg <= 0:
                    continue

                circuitos.append({
                    'codigo': det.get('codigo', ''),
                    'nombre': det.get('nombre', ''),
                    'tiempo_total_seg': tiempo_seg,
                    'tiempo_total': _fmt_hm(tiempo_seg),
                    'municipio': row.get('municipio', ''),
                })

                # Detectar abiertos al final
                for inter in det.get('intervalos', []):
                    if str(inter.get('estado', '')).strip() == 'Abierto':
                        abiertos_al_final = True

        # Ordenar descendente por tiempo y renumerar
        circuitos.sort(
            key=lambda x: (-x['tiempo_total_seg'], x['nombre'])
        )
        for i, c in enumerate(circuitos, 1):
            c['no'] = i

    except Exception as e:
        logger.error(f"Error obteniendo circuitos desde Cuadro de Mando: {e}")
        circuitos = []

    #=====================================================================
    # 4. Calcular promedio y máximo
    #=====================================================================
    if circuitos:
        total_seg = sum(c['tiempo_total_seg'] for c in circuitos)
        promedio_seg = total_seg / len(circuitos)
        max_circuito = max(circuitos, key=lambda x: x['tiempo_total_seg'])
        max_tiempo_str = max_circuito['tiempo_total']
        max_circuito_nombre = max_circuito['nombre']
    else:
        promedio_seg = 0
        max_tiempo_str = '0:00'
        max_circuito_nombre = ''

    #=====================================================================
    # 5. Horas afectadas / máximo apagable
    #=====================================================================
    if not datos.get('grafico_data'):
        datos['horas_afectadas'] = 24 if circuitos else 0
        datos['horas_deficit_sup'] = 24 if circuitos else 0

    datos['horas_afectadas'] = _to_int(datos.get('horas_afectadas'), 0)
    datos['horas_deficit_sup'] = _to_int(datos.get('horas_deficit_sup'), 0)
    datos['madrugada_no_restablecer'] = bool(
        abiertos_al_final or datos['horas_afectadas'] == 24
    )

    #=====================================================================
    # 6. Cargar valores calculados en datos
    #=====================================================================
    datos['circuitos'] = circuitos
    datos['total_circuitos'] = len(circuitos)
    datos['tiempo_promedio_str'] = _fmt_hm(promedio_seg)
    datos['tiempo_promedio_decimal'] = round(promedio_seg / 3600, 2) if promedio_seg else 0.0
    datos['max_tiempo_str'] = max_tiempo_str
    datos['max_circuito_nombre'] = max_circuito_nombre

    #=====================================================================
    # 7. Fechas en texto
    #=====================================================================
    meses = [
        'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
        'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'
    ]
    fecha_texto = (
        f"{fecha_reporte.day} de {meses[fecha_reporte.month - 1]} "
        f"de {fecha_reporte.year}"
    )
    fecha_texto_corto = (
        f"{fecha_reporte.day} de {meses[fecha_reporte.month - 1]}"
    )
    hoy = date.today()
    fecha_hoy_texto = f"{hoy.day} de {meses[hoy.month - 1]} de {hoy.year}"

    #=====================================================================
    # 8. Datos para gráfico
    #=====================================================================
    chart_labels = json.dumps([h.get('hora', '') for h in datos.get('grafico_data', [])])
    chart_apagon = json.dumps([h.get('apagon', 0) for h in datos.get('grafico_data', [])])
    chart_bloque = json.dumps([h.get('bloque_promedio', 0) for h in datos.get('grafico_data', [])])
    chart_maximo = json.dumps([h.get('maximo_apagable', 0) for h in datos.get('grafico_data', [])])

    #=====================================================================
    # 9. Curva de déficit desde dbo.ap_curvas (idCircuitoP = 177)
    #    Se filtra por la MISMA fecha del reporte (fecha_reporte),
    #    que es el día anterior al seleccionado.
    #=====================================================================
    curva_valores, curva_fecha = _obtener_curva_deficit(
        id_circuito_p=177,
        fecha=fecha_reporte
    )

    if not curva_valores:
        curva_valores = [0.0] * 24
        curva_fecha = ''

    # Rellenar la hora 00:00 con las 23:00 de ayer
    curva_valores = _rellenar_borde_inicio(curva_valores, fecha_reporte)

    #---------------------------------------------------------------------
    # Curva ap_curvas para el DÍA SELECCIONADO (para el gráfico inferior)
    #---------------------------------------------------------------------
    curva_valores_sel, curva_fecha_sel = _obtener_curva_deficit(
        id_circuito_p=177,
        fecha=fecha_seleccionada
    )

    # Aquí sí permitimos None para que la línea no se dibuje si no hay dato
    if not curva_valores_sel:
        curva_valores_sel = [None] * 24

    if not curva_valores_sel:
        curva_valores_sel = [None] * 24

    # Rellenar la hora 00:00 con las 23:00 de ayer
    curva_valores_sel = _rellenar_borde_inicio(curva_valores_sel, fecha_seleccionada)

    #=====================================================================
    # 10. Curva desde ML_DatosMedInstantaneas (CodigoMed = 1377)
    #     - Para el gráfico 1: usa la fecha del reporte (día anterior)
    #     - Para el gráfico 2: usa la fecha seleccionada, solo hasta 06:00
    #=====================================================================
    curva_med_reporte = _obtener_curva_med_instantanea(
        codigo_med=1377,
        fecha=fecha_reporte
    )

    curva_med_seleccionado = _obtener_curva_med_instantanea(
        codigo_med=1377,
        fecha=fecha_seleccionada,
        hora_fin=6
    )

    return {
        'title': 'Nota Resumen Afectación Déficit',
        'fecha_seleccionada': fecha_seleccionada,
        'fecha_reporte': fecha_reporte,
        'fecha_texto': fecha_texto,
        'fecha_texto_corto': fecha_texto_corto,
        'fecha_hoy_texto': fecha_hoy_texto,
        'datos': datos,
        'chart_labels': chart_labels,
        'chart_apagon': chart_apagon,
        'chart_bloque': chart_bloque,
        'chart_maximo': chart_maximo,
        'chart_curva': json.dumps(curva_valores),
        'curva_fecha': curva_fecha,
        'chart_curva_med_reporte': json.dumps(curva_med_reporte),
        'chart_curva_med_seleccionado': json.dumps(curva_med_seleccionado),
        'chart_curva_seleccionado': json.dumps(curva_valores_sel),
        'curva_fecha_seleccionado': curva_fecha_sel,
    }


def _get_nota_deficit_tc_context(request):
    """
    Igual que _get_nota_deficit_context pero además incluye:
        - tiempo_continuo.datos      -> lista de eventos (desc, circuito, horas, tiempo_str)
        - tiempo_continuo.promedios  -> promedios general / >=3h / >=6h
        - tiempo_continuo.resumen    -> promedio y máximo SIN tope de 24 h
    """
    context = _get_nota_deficit_context(request)

    fecha_reporte = context['fecha_reporte']
    datos_tc, promedios_tc = _obtener_datos_tiempo_continua(fecha_reporte)

    # =========================================================
    # ★ Resumen TC (SIN tope de 24 h)
    #   Se calcula a partir de tiempo_segundos de cada evento,
    #   por lo que soporta tiempos > 24 h (cruces de día).
    # =========================================================
    total_seg = 0
    max_seg = 0
    max_circuito = ''
    max_tiempo_str = '00:00:00'

    for r in datos_tc:
        seg = int(r.get('tiempo_segundos', 0) or 0)
        total_seg += seg
        if seg > max_seg:
            max_seg = seg
            max_circuito = r.get('circuito', '')
            max_tiempo_str = r.get('tiempo_str', '00:00:00')

    n = len(datos_tc)
    promedio_seg = (total_seg / n) if n > 0 else 0

    h_p = int(promedio_seg // 3600)
    m_p = int((promedio_seg % 3600) // 60)
    promedio_str = f"{h_p:02d}:{m_p:02d}"
    promedio_decimal = round(promedio_seg / 3600, 2)

    context['tiempo_continuo'] = {
        'datos': datos_tc,
        'promedios': promedios_tc,
        'total': n,
        'resumen': {
            'tiempo_promedio_str': promedio_str,
            'tiempo_promedio_decimal': promedio_decimal,
            'max_tiempo_str': max_tiempo_str,
            'max_circuito_nombre': max_circuito,
            'total_seg': total_seg,
            'max_seg': max_seg,
        },
    }
    context['title'] = 'Nota Resumen Afectación Déficit (TC)'
    return context
































































# =========================================================================
# FUNCIÓN: Identificar municipio (NIVELES 1-4)
# =========================================================================
def _identificar_municipio(desconectivo_raw):
    if not desconectivo_raw: return None, None
    CODIGO_A_MUNICIPIO, PATRON_A_MUNICIPIO = get_indices_busqueda()
    desc = re.sub(r'[^A-Za-z0-9]', '', str(desconectivo_raw).upper())
    if not desc: return None, None
    if desc in CODIGO_A_MUNICIPIO: return CODIGO_A_MUNICIPIO[desc], 'alta'
    for codigo, municipio in CODIGO_A_MUNICIPIO.items():
        if len(codigo) >= 3 and codigo in desc: return municipio, 'alta'
    for patron, municipio in PATRON_A_MUNICIPIO.items():
        if len(patron) >= 4 and patron in desc: return municipio, 'media'
    for patron, municipio in PATRON_A_MUNICIPIO.items():
        if len(patron) >= 3 and patron in desc: return municipio, 'baja'
    return None, None


#=========================================================================
# Detectar Duplicados Cuadro de Mando
#=========================================================================
def _detectar_duplicados_criticos():
    """
    Busca desconectivos que tienen registros duplicados en manipulaciones
    (por ejemplo, múltiples aperturas sin cierres coherentes en un lapso corto).
    """
    try:
        query = """
        SELECT Desconectivo, COUNT(*) AS Total_Eventos
        FROM dbo.manipulaciones WITH (NOLOCK)
        WHERE Accion = 1
          AND HoraFecha >= DATEADD(hour, -24, GETDATE())
          AND (Anulada IS NULL OR Anulada = 0)
        GROUP BY Desconectivo
        HAVING COUNT(*) > 1
        ORDER BY Total_Eventos DESC
        """

        resultados = execute_query('sigere', query) or []

        return [
            row['Desconectivo']
            for row in resultados
            if row.get('Desconectivo')
        ]

    except Exception as e:
        logger.error(f"Error detectando duplicados: {e}")
        return []
    


# =========================================================================
# FUNCIÓN AUXILIAR: Obtener Interrupciones por Rango de Hora
# Clasifica las interrupciones del día por franja horaria
# =========================================================================
def _obtener_interrupciones_por_hora(fecha_seleccionada):
    """
    Obtiene las interrupciones clasificadas por rango de hora y municipio.
    
    Rangos:
      - Madrugada: 00:00 - 05:59
      - Mañana:    06:00 - 11:59
      - Tarde:     12:00 - 17:59
      - Noche:     18:00 - 23:59
    
    Retorna:
      - interrupciones_hora: lista de dicts con datos por municipio
      - total_horas: dict con los totales provinciales
    """
    fecha_str = fecha_seleccionada.strftime('%Y.%m.%d')
    
    interrupciones_hora = []
    total_horas = {
        'madrugada': 0,
        'mania': 0,  # mañana (sin ñ para evitar problemas)
        'tarde': 0,
        'noche': 0,
        'total': 0,
    }
    
    try:
        query = f"""
        WITH InterrupcionesClasificadas AS (
            SELECT 
                E2.Nombre AS Unidad,
                CASE 
                    WHEN DATEPART(HOUR, Qp.Fechafin) BETWEEN 0 AND 5 THEN 'madrugada'
                    WHEN DATEPART(HOUR, Qp.Fechafin) BETWEEN 6 AND 11 THEN 'mania'
                    WHEN DATEPART(HOUR, Qp.Fechafin) BETWEEN 12 AND 17 THEN 'tarde'
                    WHEN DATEPART(HOUR, Qp.Fechafin) BETWEEN 18 AND 23 THEN 'noche'
                END AS RangoHora
            FROM sigere.dbo.Quejas Q WITH (NOLOCK)
            INNER JOIN sigere.dbo.QuejasProcesadas Qp WITH (NOLOCK)
                ON Q.Id_EAdministrativa = Qp.Id_EAdministrativa AND Q.NumAccion = Qp.NumAccion
            INNER JOIN sigere.dbo.EstructurasAdministrativas E1 WITH (NOLOCK)
                ON Q.Sucursal = E1.Id_EAdministrativa
            INNER JOIN sigere.dbo.EstructurasAdministrativas E2 WITH (NOLOCK)
                ON E1.Subordinada = E2.Id_EAdministrativa
            WHERE CONVERT(datetime, CONVERT(varchar(10), Qp.Fechafin, 102), 102) = CONVERT(datetime, '{fecha_str}', 102)
              AND Qp.Causa > 1
              AND Q.Caract_Principal <> 2
        )
        SELECT 
            Unidad,
            SUM(CASE WHEN RangoHora = 'madrugada' THEN 1 ELSE 0 END) AS Madrugada,
            SUM(CASE WHEN RangoHora = 'mania' THEN 1 ELSE 0 END) AS Mania,
            SUM(CASE WHEN RangoHora = 'tarde' THEN 1 ELSE 0 END) AS Tarde,
            SUM(CASE WHEN RangoHora = 'noche' THEN 1 ELSE 0 END) AS Noche,
            COUNT(*) AS Total
        FROM InterrupcionesClasificadas
        GROUP BY Unidad
        ORDER BY Unidad
        """
        
        resultados = execute_query('sigere', query)
        
        if not resultados:
            logger.warning(f"⚠️ Interrupciones por hora: sin datos para {fecha_str}")
            return interrupciones_hora, total_horas
        
        # Acumuladores para totales
        total_madrugada = 0
        total_mania = 0
        total_tarde = 0
        total_noche = 0
        total_general = 0
        
        for row in resultados:
            unidad = str(row.get('Unidad', '') or '').strip()
            madrugada = int(row.get('Madrugada', 0) or 0)
            mania = int(row.get('Mania', 0) or 0)
            tarde = int(row.get('Tarde', 0) or 0)
            noche = int(row.get('Noche', 0) or 0)
            total = int(row.get('Total', 0) or 0)
            
            interrupciones_hora.append({
                'municipio': unidad,
                'madrugada': madrugada,
                'mania': mania,
                'tarde': tarde,
                'noche': noche,
                'total': total,
            })
            
            # Acumular para totales
            total_madrugada += madrugada
            total_mania += mania
            total_tarde += tarde
            total_noche += noche
            total_general += total
        
        total_horas = {
            'madrugada': total_madrugada,
            'mania': total_mania,
            'tarde': total_tarde,
            'noche': total_noche,
            'total': total_general,
        }
        
        logger.info(f"✅ Interrupciones por hora: {len(interrupciones_hora)} municipios, total={total_general}")
    
    except Exception as e:
        logger.error(f"❌ Error ejecutando consulta de interrupciones por hora: {e}")
    
    return interrupciones_hora, total_horas


# =========================================================================
# FUNCIÓN AUXILIAR: Obtener Interrupciones por Municipio (do_InterrupcionesDia)
# Replica la lógica del SP do_InterrupcionesDia sin ejecutar el procedimiento
# =========================================================================
def _obtener_interrupciones_municipio(fecha_seleccionada):
    """
    Obtiene las interrupciones realizadas por municipio.
    Equivalente a: EXEC do_InterrupcionesDia @fecha
    Pero ejecutado como consulta directa (sin permisos de EXEC).
    
    Retorna:
      - interrupciones_municipio: lista de dicts con datos por municipio
      - total_interrupciones: dict con los totales de la provincia
    """
    fecha_str = fecha_seleccionada.strftime('%Y.%m.%d')
    
    interrupciones_municipio = []
    total_interrupciones = {
        'primario': 0,
        'secundarias': 0,
        'servicio': 0,
        'canceladas': 0,
        'tiempo_promedio': 0.0,
        'totales': 0,
        'vol_primarias': 0,
        'vol_secundarias': 0,
        'vol_servicio': 0,
    }
    
    try:
        query = f"""
        WITH Estructura AS (
            SELECT E2.Nombre AS Unidad, MONTH(Fechafin) AS Mes
            FROM sigere.dbo.Quejas Q
            INNER JOIN sigere.dbo.QuejasProcesadas Qp 
                ON Q.Id_EAdministrativa = Qp.Id_EAdministrativa AND Q.NumAccion = Qp.NumAccion
            INNER JOIN sigere.dbo.EstructurasAdministrativas E1 
                ON Q.Sucursal = E1.Id_EAdministrativa
            INNER JOIN sigere.dbo.EstructurasAdministrativas E2 
                ON E1.Subordinada = E2.Id_EAdministrativa
            WHERE CONVERT(datetime, CONVERT(varchar(10), Fechafin, 102), 102) = CONVERT(datetime, '{fecha_str}', 102)
            GROUP BY MONTH(Fechafin), E2.Nombre
        ),
        PrimActual AS (
            SELECT E2.Nombre AS Unidad, COUNT(*) AS Cant
            FROM sigere.dbo.Quejas Q
            INNER JOIN sigere.dbo.QuejasProcesadas Qp 
                ON Q.Id_EAdministrativa = Qp.Id_EAdministrativa AND Q.NumAccion = Qp.NumAccion
            INNER JOIN sigere.dbo.EstructurasAdministrativas E1 
                ON Sucursal = E1.Id_EAdministrativa
            INNER JOIN sigere.dbo.EstructurasAdministrativas E2 
                ON E1.Subordinada = E2.Id_EAdministrativa
            WHERE Voltaje = 1 AND Causa > 1
              AND CONVERT(datetime, CONVERT(varchar(10), Fechafin, 102), 102) = CONVERT(datetime, '{fecha_str}', 102)
            GROUP BY MONTH(Fechafin), E2.Nombre
        ),
        SecActual AS (
            SELECT E2.Nombre AS Unidad, COUNT(*) AS Cant
            FROM sigere.dbo.Quejas Q
            INNER JOIN sigere.dbo.QuejasProcesadas Qp 
                ON Q.Id_EAdministrativa = Qp.Id_EAdministrativa AND Q.NumAccion = Qp.NumAccion
            INNER JOIN sigere.dbo.EstructurasAdministrativas E1 
                ON Q.Sucursal = E1.Id_EAdministrativa
            INNER JOIN sigere.dbo.EstructurasAdministrativas E2 
                ON E1.Subordinada = E2.Id_EAdministrativa
            WHERE Voltaje = 2 AND Causa > 1
              AND CONVERT(datetime, CONVERT(varchar(10), Fechafin, 102), 102) = CONVERT(datetime, '{fecha_str}', 102)
            GROUP BY MONTH(Fechafin), E2.Nombre
        ),
        SerActual AS (
            SELECT E2.Nombre AS Unidad, COUNT(*) AS Cant
            FROM sigere.dbo.Quejas Q
            INNER JOIN sigere.dbo.QuejasProcesadas Qp 
                ON Q.Id_EAdministrativa = Qp.Id_EAdministrativa AND Q.NumAccion = Qp.NumAccion
            INNER JOIN sigere.dbo.EstructurasAdministrativas E1 
                ON Q.Sucursal = E1.Id_EAdministrativa
            INNER JOIN sigere.dbo.EstructurasAdministrativas E2 
                ON E1.Subordinada = E2.Id_EAdministrativa
            WHERE Voltaje = 3 AND Causa > 1
              AND CONVERT(datetime, CONVERT(varchar(10), Fechafin, 102), 102) = CONVERT(datetime, '{fecha_str}', 102)
            GROUP BY MONTH(Fechafin), E2.Nombre
        ),
        CancActual AS (
            SELECT E2.Nombre AS Unidad, COUNT(*) AS Cant
            FROM sigere.dbo.Quejas Q
            INNER JOIN sigere.dbo.EstructurasAdministrativas E1 
                ON Q.Sucursal = E1.Id_EAdministrativa
            INNER JOIN sigere.dbo.EstructurasAdministrativas E2 
                ON E1.Subordinada = E2.Id_EAdministrativa
            INNER JOIN sigere.dbo.QuejasCanceladas QC 
                ON Q.Id_EAdministrativa = QC.Id_EAdministrativa AND Q.NumAccion = QC.NumAccion
            WHERE CONVERT(datetime, CONVERT(varchar(10), Fecha, 102), 102) = CONVERT(datetime, '{fecha_str}', 102)
              AND Q.Caract_Principal <> 2
            GROUP BY MONTH(Q.Fecha), E2.Nombre
        ),
        BajoVol AS (
            SELECT E2.Nombre AS Unidad, COUNT(*) AS Cant
            FROM sigere.dbo.Quejas Q
            INNER JOIN sigere.dbo.EstructurasAdministrativas E1 
                ON Q.Sucursal = E1.Id_EAdministrativa
            INNER JOIN sigere.dbo.EstructurasAdministrativas E2 
                ON E1.Subordinada = E2.Id_EAdministrativa
            INNER JOIN sigere.dbo.QuejasBajoVoltaje QBV 
                ON Q.Id_EAdministrativa = QBV.Id_EAdministrativa AND Q.NumAccion = QBV.NumAccion
            WHERE CONVERT(datetime, CONVERT(varchar(10), Fecha, 102), 102) = CONVERT(datetime, '{fecha_str}', 102)
              AND Q.Caract_Principal <> 2
            GROUP BY MONTH(Q.Fecha), E2.Nombre
        ),
        TProm AS (
            SELECT nombre AS Unidad, (SUM(TTotalH) / 60.0 / SUM(Total) * 1.0) AS Cant
            FROM (
                SELECT ea2.nombre,
                       COUNT(q.folio) AS Total,
                       SUM(DATEDIFF(mi, 
                           CONVERT(datetime, CONVERT(varchar(10), q.Fecha, 103) + ' ' + CONVERT(varchar(30), q.Hora, 108), 103),
                           CONVERT(datetime, CONVERT(varchar(10), qp.Fechafin, 103) + ' ' + CONVERT(varchar(30), qp.Horafin, 108), 103)
                       )) AS TTotalH
                FROM sigere.dbo.quejas q
                INNER JOIN sigere.dbo.quejasprocesadas qp ON q.numaccion = qp.numaccion
                INNER JOIN sigere.dbo.estructurasadministrativas ea1 ON q.sucursal = ea1.id_eadministrativa
                INNER JOIN sigere.dbo.estructurasadministrativas ea2 ON ea1.subordinada = ea2.id_eadministrativa
                WHERE (Causa > 1 AND (Causa < 12 OR Causa > 13))
                  AND (voltaje = 2 OR voltaje = 3)
                  AND CONVERT(datetime, CONVERT(nvarchar(10), fechafin, 102), 102) = CONVERT(datetime, '{fecha_str}', 102)
                GROUP BY ea2.nombre
            ) consulta
            GROUP BY nombre
        ),
        PrimActualVol AS (
            SELECT E2.Nombre AS Unidad, COUNT(*) AS Cant
            FROM sigere.dbo.Quejas Q
            INNER JOIN sigere.dbo.QuejasProcesadas Qp 
                ON Q.Id_EAdministrativa = Qp.Id_EAdministrativa AND Q.NumAccion = Qp.NumAccion
            INNER JOIN sigere.dbo.EstructurasAdministrativas E1 
                ON Sucursal = E1.Id_EAdministrativa
            INNER JOIN sigere.dbo.EstructurasAdministrativas E2 
                ON E1.Subordinada = E2.Id_EAdministrativa
            WHERE Voltaje = 1 AND Causa = 1
              AND CONVERT(datetime, CONVERT(varchar(10), Fechafin, 102), 102) = CONVERT(datetime, '{fecha_str}', 102)
            GROUP BY MONTH(Fechafin), E2.Nombre
        ),
        SecActualVol AS (
            SELECT E2.Nombre AS Unidad, COUNT(*) AS Cant
            FROM sigere.dbo.Quejas Q
            INNER JOIN sigere.dbo.QuejasProcesadas Qp 
                ON Q.Id_EAdministrativa = Qp.Id_EAdministrativa AND Q.NumAccion = Qp.NumAccion
            INNER JOIN sigere.dbo.EstructurasAdministrativas E1 
                ON Q.Sucursal = E1.Id_EAdministrativa
            INNER JOIN sigere.dbo.EstructurasAdministrativas E2 
                ON E1.Subordinada = E2.Id_EAdministrativa
            WHERE Voltaje = 2 AND Causa = 1
              AND CONVERT(datetime, CONVERT(varchar(10), Fechafin, 102), 102) = CONVERT(datetime, '{fecha_str}', 102)
            GROUP BY MONTH(Fechafin), E2.Nombre
        ),
        SerActualVol AS (
            SELECT E2.Nombre AS Unidad, COUNT(*) AS Cant
            FROM sigere.dbo.Quejas Q
            INNER JOIN sigere.dbo.QuejasProcesadas Qp 
                ON Q.Id_EAdministrativa = Qp.Id_EAdministrativa AND Q.NumAccion = Qp.NumAccion
            INNER JOIN sigere.dbo.EstructurasAdministrativas E1 
                ON Q.Sucursal = E1.Id_EAdministrativa
            INNER JOIN sigere.dbo.EstructurasAdministrativas E2 
                ON E1.Subordinada = E2.Id_EAdministrativa
            WHERE Voltaje = 3 AND Causa = 1
              AND CONVERT(datetime, CONVERT(varchar(10), Fechafin, 102), 102) = CONVERT(datetime, '{fecha_str}', 102)
            GROUP BY MONTH(Fechafin), E2.Nombre
        )
        SELECT E.Unidad,
               ISNULL(PAc.Cant, 0) AS Prim,
               ISNULL(SAc.Cant, 0) AS Sec,
               ISNULL(SrAc.Cant, 0) AS Ser,
               ISNULL(CaAc.Cant, 0) AS SerCan,
               ISNULL(TP.Cant, 0) AS Tprom,
               (ISNULL(PAc.Cant, 0) + ISNULL(SAc.Cant, 0) + ISNULL(SrAc.Cant, 0) + ISNULL(CaAc.Cant, 0) + ISNULL(BajVol.Cant, 0)) AS CantTot,
               ISNULL(PAcVol.Cant, 0) AS PrimVol,
               ISNULL(SAcVol.Cant, 0) AS SecVol,
               ISNULL(SrAcVol.Cant, 0) AS SerVol
        FROM Estructura E
        LEFT OUTER JOIN PrimActual PAc ON E.Unidad = PAc.Unidad
        LEFT OUTER JOIN SecActual SAc ON E.Unidad = SAc.Unidad
        LEFT OUTER JOIN SerActual SrAc ON E.Unidad = SrAc.Unidad
        LEFT OUTER JOIN CancActual CaAc ON E.Unidad = CaAc.Unidad
        LEFT OUTER JOIN BajoVol BajVol ON E.Unidad = BajVol.Unidad
        LEFT OUTER JOIN TProm TP ON E.Unidad = TP.Unidad
        LEFT OUTER JOIN PrimActualVol PAcVol ON E.Unidad = PAcVol.Unidad
        LEFT OUTER JOIN SecActualVol SAcVol ON E.Unidad = SAcVol.Unidad
        LEFT OUTER JOIN SerActualVol SrAcVol ON E.Unidad = SrAcVol.Unidad
        ORDER BY E.Unidad
        """
        
        resultados = execute_query('sigere', query)
        
        if not resultados:
            logger.warning(f"⚠️ Interrupciones por municipio: sin datos para {fecha_str}")
            return interrupciones_municipio, total_interrupciones
        
        # Acumuladores para totales
        total_prim = 0
        total_sec = 0
        total_ser = 0
        total_canc = 0
        total_vol_prim = 0
        total_vol_sec = 0
        total_vol_ser = 0
        total_cant = 0
        suma_tprom = 0.0
        count_tprom = 0
        
        for row in resultados:
            unidad = str(row.get('Unidad', '') or '').strip()
            prim = int(row.get('Prim', 0) or 0)
            sec = int(row.get('Sec', 0) or 0)
            ser = int(row.get('Ser', 0) or 0)
            canc = int(row.get('SerCan', 0) or 0)
            tprom = float(row.get('Tprom', 0) or 0)
            cant_tot = int(row.get('CantTot', 0) or 0)
            vol_prim = int(row.get('PrimVol', 0) or 0)
            vol_sec = int(row.get('SecVol', 0) or 0)
            vol_ser = int(row.get('SerVol', 0) or 0)
            
            interrupciones_municipio.append({
                'municipio': unidad,
                'primario': prim,
                'secundarias': sec,
                'servicio': ser,
                'canceladas': canc,
                'tiempo_promedio': round(tprom, 2),
                'totales': cant_tot,
                'vol_primarias': vol_prim,
                'vol_secundarias': vol_sec,
                'vol_servicio': vol_ser,
            })
            
            # Acumular para totales
            total_prim += prim
            total_sec += sec
            total_ser += ser
            total_canc += canc
            total_vol_prim += vol_prim
            total_vol_sec += vol_sec
            total_vol_ser += vol_ser
            total_cant += cant_tot
            if tprom > 0:
                suma_tprom += tprom
                count_tprom += 1
        
        # Calcular promedio de tiempo provincial
        promedio_tprom = suma_tprom / count_tprom if count_tprom > 0 else 0.0
        
        total_interrupciones = {
            'primario': total_prim,
            'secundarias': total_sec,
            'servicio': total_ser,
            'canceladas': total_canc,
            'tiempo_promedio': round(promedio_tprom, 2),
            'totales': total_cant,
            'vol_primarias': total_vol_prim,
            'vol_secundarias': total_vol_sec,
            'vol_servicio': total_vol_ser,
        }
        
        logger.info(f"✅ Interrupciones por municipio: {len(interrupciones_municipio)} municipios, fecha={fecha_str}")
    
    except Exception as e:
        logger.error(f"❌ Error ejecutando consulta de interrupciones por municipio: {e}")
    
    return interrupciones_municipio, total_interrupciones


# =========================================================================
# FUNCIÓN AUXILIAR: Obtener Incidencias en las Redes (afectadia_06am)
# Conexión directa a la BD 'diario' a través del alias 'switching'
# =========================================================================
def _obtener_incidencias_redes(fecha_seleccionada):
    """
    Obtiene incidencias de la tabla 'datos' en la base de datos DIARIO.
    CORREGIDA: Se eliminó la dependencia de la función dbo.linea() que causaba error de permisos.
    """
    fecha_str = fecha_seleccionada.strftime('%Y-%m-%d')
    CONFIG_TIPOS = {
        'transmision': {
            'niveles': "'Linea 220','Linea 110','S/E 220','S/E 110'",
            'etiqueta': 'Transmisión',
        },
        'subtransmision': {
            'niveles': "'Linea 33','S/E 33','Baterías','GEA'",
            'etiqueta': 'Subtransmisión',
        },
        'primario': {
            'niveles': "'Linea 13.8','Linea 4.16'",
            'etiqueta': 'Primario',
        },
    }
    resultados = {
        'transmision': [],
        'subtransmision': [],
        'primario': [],
    }
    
    for clave, config in CONFIG_TIPOS.items():
        try:
            # CORRECCIÓN: Se usa CAST(a.[int] AS VARCHAR) directamente sin llamar a dbo.linea
            query = f"""
                SELECT 
                    CAST(a.[int] AS VARCHAR(50)) AS equipo,
                    a.señal AS relevadores,
                    CONVERT(VARCHAR(10), a.Fechai, 103) + ' ' + CONVERT(VARCHAR(8), a.Fechai, 108) AS abto,
                    CASE 
                        WHEN a.dev = 1 
                        THEN CONVERT(VARCHAR(10), a.Fechaf, 103) + ' ' + CONVERT(VARCHAR(8), a.Fechaf, 108)
                        ELSE 'Abierto'
                    END AS cerrado,
                    CAST(
                        CASE WHEN a.dev = 1 THEN DATEDIFF(MINUTE, a.Fechai, a.Fechaf)
                             ELSE DATEDIFF(MINUTE, a.Fechai, GETDATE())
                        END / 60 AS VARCHAR(10)
                    ) + ':' + 
                    RIGHT('0' + CAST(
                        CASE WHEN a.dev = 1 THEN DATEDIFF(MINUTE, a.Fechai, a.Fechaf)
                             ELSE DATEDIFF(MINUTE, a.Fechai, GETDATE())
                        END % 60 AS VARCHAR(2)
                    ), 2) AS tiempo,
                    ISNULL(a.mw, 0) AS mw,
                    ISNULL(a.[user], 0) AS clientes,
                    ISNULL(s.subcausa, '') AS subcausa,
                    ISNULL(a.nota, '') AS zonas,
                    ISNULL(a.observaciones, '') AS obs
                FROM datos a WITH (NOLOCK)
                LEFT JOIN sigere.dbo.SubCausas S WITH (NOLOCK) 
                    ON s.Id_Causa = a.Causa AND s.Id_Subcausa = a.Subcausa
                WHERE a.nivel IN ({config['niveles']})
                AND (
                    (a.dev = 0 AND CAST(a.Fechai AS DATE) <= '{fecha_str}')
                    OR
                    (a.dev = 1 AND CAST(a.Fechai AS DATE) <= '{fecha_str}' 
                     AND CAST(a.Fechaf AS DATE) >= '{fecha_str}')
                )
                ORDER BY a.Fechai DESC
            """            
            # Se conecta a la BD 'diario'
            rows = execute_query('diario', query)
            agrupados = {}
            for row in rows:
                equipo = str(row.get('equipo', '') or '').strip()
                abto = str(row.get('abto', '') or '').strip()
                cerrado = str(row.get('cerrado', '') or '').strip()
                clave_unica = (equipo, abto, cerrado)

                if clave_unica not in agrupados:
                    agrupados[clave_unica] = {
                        'linea': equipo,
                        'relevadores': str(row.get('relevadores', '') or '').strip(),
                        'abierto': abto,
                        'cerrado': cerrado,
                        'tiempo': str(row.get('tiempo', '') or '').strip(),
                        'mw_afectados': row.get('mw', 0) or 0,
                        'clientes_afectados': row.get('clientes', 0) or 0,
                        'causas': str(row.get('subcausa', '') or '').strip(),
                        'zonas': str(row.get('zonas', '') or '').strip(),
                        'explicacion': str(row.get('obs', '') or '').strip(),
                    }
                else:
                    existente = agrupados[clave_unica]
                    causa_nueva = str(row.get('subcausa', '') or '').strip()
                    if causa_nueva and causa_nueva not in existente['causas']:
                        if existente['causas']:
                            existente['causas'] = f"{causa_nueva} ({existente['causas']})"
                        else:
                            existente['causas'] = causa_nueva
                
                    relay_nuevo = str(row.get('relevadores', '') or '').strip()
                    if relay_nuevo and relay_nuevo not in existente['relevadores']:
                        if existente['relevadores']:
                            existente['relevadores'] = f"{existente['relevadores']}, {relay_nuevo}"
                        else:
                            existente['relevadores'] = relay_nuevo
                
                    obs_nueva = str(row.get('obs', '') or '').strip()
                    if obs_nueva and obs_nueva not in existente['explicacion']:
                        if existente['explicacion']:
                            existente['explicacion'] =  f"{existente['explicacion']}, {obs_nueva}"
                        else:
                            existente['explicacion'] =  obs_nueva
                resultados[clave] = list(agrupados.values())

            logger.info(f"✅ Incidencias {config['etiqueta']}: {len(resultados[clave])} registros")
        except Exception as e:
            logger.error(f"❌ Error obteniendo incidencias {config['etiqueta']}: {e}")
            resultados[clave] = []
           
    return resultados['transmision'], resultados['subtransmision'], resultados['primario']

# =========================================================================
# FUNCIÓN AUXILIAR: Obtener TIU Plan (CONSULTA DIRECTA, sin SP)
# Replica la lógica de sigere.dbo.do_TiuPlan
# =========================================================================
def _obtener_tiu_plan(mes=None):
    """
    Obtiene el TIU mensual y acumulado por unidad y a nivel provincial.
    Equivalente a: EXEC sigere.dbo.do_TiuPlan @Meses = :mes
    Pero ejecutado como consulta directa (no requiere permisos de EXEC).
    
    Retorna:
      - tiu_provincial: dict con los totales de la provincia
      - tiu_unidades: lista de dicts por cada unidad (municipio)
    """
    if mes is None:
        mes = datetime.now().month
    
    tiu_provincial = {
        'mes_plan': 0.0, 'mes_real': 0.0, 'mes_porc': 0.0,
        'acum_plan': 0.0, 'acum_real': 0.0, 'diferencia': 0.0,
        'porcentaje': 0.0,
    }
    tiu_unidades = []
    
    try:
        # Nota: se usa %% en los LIKE por consistencia con el resto del código
        query = f"""
        WITH ClientesProv AS (
            SELECT ISNULL((
                SELECT TOP 1 CantClientes
                FROM sigere.dbo.DatosEstructura WITH (NOLOCK)
                WHERE Vigente = 1
                  AND EstructuraDatos = (
                      SELECT Dato FROM sigere.dbo.Configuracion WITH (NOLOCK) WHERE Id_Dato = 1
                  )
            ), 0) AS Clientes
        ),
        Tempclientes AS (
            SELECT EA.Id_EAdministrativa AS Unidad, M.Mes, CP.Clientes
            FROM sigere.dbo.EstructurasAdministrativas EA WITH (NOLOCK)
            INNER JOIN sigere.dbo.Configuracion Conf WITH (NOLOCK) 
                ON EA.Subordinada = CAST(Conf.Dato AS smallint)
            INNER JOIN sigere.dbo.PlanGestionCalidad M WITH (NOLOCK) 
                ON EA.Subordinada = M.Id_EAdministrativa
            CROSS JOIN ClientesProv CP
            WHERE EA.Tipo = 3 AND Conf.Id_Dato = 1
            UNION
            SELECT EA.Id_EAdministrativa AS Unidad, M.Mes, CP.Clientes
            FROM sigere.dbo.EstructurasAdministrativas EA WITH (NOLOCK)
            INNER JOIN sigere.dbo.Configuracion Conf WITH (NOLOCK) 
                ON EA.Id_EAdministrativa = CAST(Conf.Dato AS smallint)
            INNER JOIN sigere.dbo.PlanGestionCalidad M WITH (NOLOCK) 
                ON EA.Id_EAdministrativa = M.Id_EAdministrativa
            CROSS JOIN ClientesProv CP
            WHERE EA.Tipo = 2 AND Conf.Id_Dato = 1
        ),
        PlanCTE AS (
            SELECT PGC.Id_EAdministrativa AS Obe,
                   PGC.Mes,
                   PGC.PlanTIU * 60 AS PlanMes,
                   SUM(PGC1.PlanTIU) AS PlanAcu
            FROM sigere.dbo.PlanGestionCalidad PGC WITH (NOLOCK)
            INNER JOIN sigere.dbo.PlanGestionCalidad PGC1 WITH (NOLOCK) 
                ON PGC.Id_EAdministrativa = PGC1.Id_EAdministrativa
            WHERE PGC1.Mes < {mes} + 1 AND PGC.Mes = {mes}
            GROUP BY PGC.Id_EAdministrativa, PGC.Mes, PGC.PlanTIU * 60
        ),
        RealMesCTE AS (
            SELECT EA.Id_EAdministrativa AS Obe,
                   SUM(DATEDIFF(mi, AL.FechaInicio, AL.FechaFin) * CAST(AL.Consumidores AS real)) 
                       / NULLIF(TC.Clientes, 0) AS Cant,
                   MAX(AL.FechaFin) AS Ultima
            FROM sigere.dbo.AfectacionesLinea AL WITH (NOLOCK)
            INNER JOIN sigere.dbo.EstructurasAdministrativas EA1 WITH (NOLOCK) 
                ON AL.Sucursal = EA1.Id_EAdministrativa
            INNER JOIN sigere.dbo.EstructurasAdministrativas EA WITH (NOLOCK) 
                ON EA1.Subordinada = EA.Id_EAdministrativa
            INNER JOIN Tempclientes TC ON EA.Id_EAdministrativa = TC.Unidad
            WHERE (AL.FallaEn <= 2 OR AL.FallaEn = 5)
              AND YEAR(AL.FechaFin) = YEAR(GETDATE())
              AND MONTH(AL.FechaFin) = {mes}
              AND TC.Mes = {mes}
              AND AL.Observaciones NOT LIKE '%%inunda%%'
              AND AL.Observaciones NOT LIKE '%%tormenta%%'
            GROUP BY EA.Id_EAdministrativa, TC.Clientes
        ),
        RealAcuBase AS (
            SELECT EA.Id_EAdministrativa AS Obe,
                   SUM(DATEDIFF(mi, AL.FechaInicio, AL.FechaFin) * CAST(AL.Consumidores AS real)) 
                       / NULLIF(TC.Clientes, 0) AS Tiu,
                   MONTH(AL.FechaFin) AS Mes
            FROM sigere.dbo.AfectacionesLinea AL WITH (NOLOCK)
            INNER JOIN sigere.dbo.EstructurasAdministrativas EA1 WITH (NOLOCK) 
                ON AL.Sucursal = EA1.Id_EAdministrativa
            INNER JOIN sigere.dbo.EstructurasAdministrativas EA WITH (NOLOCK) 
                ON EA1.Subordinada = EA.Id_EAdministrativa
            INNER JOIN Tempclientes TC 
                ON EA.Id_EAdministrativa = TC.Unidad AND MONTH(AL.FechaFin) = TC.Mes
            WHERE (AL.FallaEn <= 2 OR AL.FallaEn = 5)
              AND YEAR(AL.FechaFin) = YEAR(GETDATE())
              AND AL.Observaciones NOT LIKE '%%inunda%%'
              AND AL.Observaciones NOT LIKE '%%tormenta%%'
            GROUP BY EA.Id_EAdministrativa, TC.Clientes, MONTH(AL.FechaFin)
        ),
        RealAcuCTE AS (
            SELECT Obe, CAST(SUM(Tiu) AS real) / 60 AS Cant
            FROM RealAcuBase
            WHERE Mes < {mes} + 1
            GROUP BY Obe
        ),
        PlanProvCTE AS (
            SELECT ISNULL(SUM(CASE WHEN PGC.Mes = {mes} THEN PGC.PlanTIU * 60 END), 0) AS PlanMesP
            FROM sigere.dbo.PlanGestionCalidad PGC WITH (NOLOCK)
            INNER JOIN sigere.dbo.Configuracion Conf WITH (NOLOCK) 
                ON PGC.Id_EAdministrativa = CAST(Conf.Dato AS smallint)
            WHERE Conf.Id_Dato = 1
        ),
        PlanAcuProvCTE AS (
            SELECT ISNULL(SUM(PGC.PlanTIU), 0) AS PlanAcuP
            FROM sigere.dbo.PlanGestionCalidad PGC WITH (NOLOCK)
            INNER JOIN sigere.dbo.Configuracion Conf WITH (NOLOCK) 
                ON PGC.Id_EAdministrativa = CAST(Conf.Dato AS smallint)
            WHERE Conf.Id_Dato = 1 AND PGC.Mes < {mes} + 1
        ),
        RealMesProvCTE AS (
            SELECT ISNULL(
                CAST(SUM(DATEDIFF(mi, AL.FechaInicio, AL.FechaFin) * AL.Consumidores) AS real)
                / NULLIF((SELECT Clientes FROM ClientesProv), 0), 0) AS RealMesP
            FROM sigere.dbo.AfectacionesLinea AL WITH (NOLOCK)
            INNER JOIN sigere.dbo.EstructurasAdministrativas EA1 WITH (NOLOCK) 
                ON AL.Sucursal = EA1.Id_EAdministrativa
            INNER JOIN sigere.dbo.EstructurasAdministrativas EA WITH (NOLOCK) 
                ON EA1.Subordinada = EA.Id_EAdministrativa
            INNER JOIN sigere.dbo.Configuracion Conf WITH (NOLOCK) 
                ON EA.Subordinada = CAST(Conf.Dato AS smallint)
            INNER JOIN Tempclientes TC ON EA.Subordinada = TC.Unidad
            WHERE (AL.FallaEn < 3 OR AL.FallaEn = 5)
              AND YEAR(AL.FechaFin) = YEAR(GETDATE())
              AND MONTH(AL.FechaFin) = {mes}
              AND TC.Mes = {mes}
              AND Conf.Id_Dato = 1
              AND AL.Observaciones NOT LIKE '%%inunda%%'
              AND AL.Observaciones NOT LIKE '%%tormenta%%'
        ),
        RealAcuProvBase AS (
            SELECT CAST(SUM(CAST(DATEDIFF(mi, AL.FechaInicio, AL.FechaFin) AS bigint) * AL.Consumidores) AS real)
                       / NULLIF((SELECT Clientes FROM ClientesProv), 0) AS Tiu,
                   MONTH(AL.FechaFin) AS Mes
            FROM sigere.dbo.AfectacionesLinea AL WITH (NOLOCK)
            INNER JOIN sigere.dbo.EstructurasAdministrativas EA1 WITH (NOLOCK) 
                ON AL.Sucursal = EA1.Id_EAdministrativa
            INNER JOIN sigere.dbo.EstructurasAdministrativas EA WITH (NOLOCK) 
                ON EA1.Subordinada = EA.Id_EAdministrativa
            INNER JOIN sigere.dbo.Configuracion Conf WITH (NOLOCK) 
                ON EA.Subordinada = CAST(Conf.Dato AS smallint)
            INNER JOIN Tempclientes TC 
                ON EA.Subordinada = TC.Unidad AND MONTH(AL.FechaFin) = TC.Mes
            WHERE (AL.FallaEn < 3 OR AL.FallaEn = 5)
              AND YEAR(AL.FechaFin) = YEAR(GETDATE())
              AND Conf.Id_Dato = 1
              AND AL.Observaciones NOT LIKE '%%inunda%%'
              AND AL.Observaciones NOT LIKE '%%tormenta%%'
            GROUP BY MONTH(AL.FechaFin)
        ),
        RealAcuProvCTE AS (
            SELECT ISNULL(CAST(SUM(Tiu) AS real) / 60, 0) AS RealAcuP
            FROM RealAcuProvBase
            WHERE Mes < {mes} + 1
        )
        SELECT EA.Nombre AS Unidad,
               ISNULL(P.PlanMes, 0) AS PlanMes,
               ISNULL(R.Cant, 0) AS RealMes,
               CASE WHEN ISNULL(P.PlanMes, 0) > 0 
                    THEN ISNULL(R.Cant, 0) / P.PlanMes * 100 ELSE 0 END AS PorcMes,
               ISNULL(P.PlanAcu, 0) AS PlanAcu,
               ISNULL(Ra.Cant, 0) AS RealAcu,
               ISNULL(P.PlanAcu, 0) - ISNULL(Ra.Cant, 0) AS Diferencia,
               CASE WHEN ISNULL(P.PlanAcu, 0) > 0 
                    THEN ISNULL(Ra.Cant, 0) / P.PlanAcu * 100 ELSE 0 END AS PorcAcu,
               R.Ultima AS Ultima,
               PP.PlanMesP,
               RM.RealMesP,
               CASE WHEN PP.PlanMesP > 0 THEN RM.RealMesP / PP.PlanMesP * 100 ELSE 0 END AS PorcMesP,
               PA.PlanAcuP,
               RAP.RealAcuP,
               PA.PlanAcuP - RAP.RealAcuP AS DifP,
               CASE WHEN PA.PlanAcuP > 0 THEN RAP.RealAcuP / PA.PlanAcuP * 100 ELSE 0 END AS PorcAcuP
        FROM sigere.dbo.EstructurasAdministrativas EA WITH (NOLOCK)
        INNER JOIN PlanCTE P ON EA.Id_EAdministrativa = P.Obe
        LEFT JOIN RealMesCTE R ON EA.Id_EAdministrativa = R.Obe
        LEFT JOIN RealAcuCTE Ra ON EA.Id_EAdministrativa = Ra.Obe
        INNER JOIN sigere.dbo.Configuracion Conf WITH (NOLOCK) 
            ON EA.Subordinada = CAST(Conf.Dato AS smallint)
        CROSS JOIN PlanProvCTE PP
        CROSS JOIN PlanAcuProvCTE PA
        CROSS JOIN RealMesProvCTE RM
        CROSS JOIN RealAcuProvCTE RAP
        WHERE EA.Tipo = 3 AND Conf.Id_Dato = 1
        ORDER BY ISNULL(Ra.Cant, 0)
        """
        
        resultados = execute_query('sigere', query)
        
        if not resultados:
            logger.warning(f"⚠️ Consulta TIU no retornó datos para mes={mes}")
            return tiu_provincial, tiu_unidades
        
        provincial_cargada = False
        
        for row in resultados:
            # ---- Datos provinciales (vienen repetidos en cada fila, se toman una sola vez) ----
            if not provincial_cargada:
                tiu_provincial = {
                    'mes_plan': round(float(row.get('PlanMesP') or 0), 2),
                    'mes_real': round(float(row.get('RealMesP') or 0), 2),
                    'mes_porc': round(float(row.get('PorcMesP') or 0), 2),
                    'acum_plan': round(float(row.get('PlanAcuP') or 0), 2),
                    'acum_real': round(float(row.get('RealAcuP') or 0), 2),
                    'diferencia': round(float(row.get('DifP') or 0), 2),
                    'porcentaje': round(float(row.get('PorcAcuP') or 0), 2),
                }
                provincial_cargada = True
            
            # ---- Datos por unidad ----
            ultima = row.get('Ultima')
            tiu_unidades.append({
                'unidad': str(row.get('Unidad', '') or '').strip(),
                'mes_plan': round(float(row.get('PlanMes') or 0), 2),
                'mes_real': round(float(row.get('RealMes') or 0), 2),
                'mes_porc': round(float(row.get('PorcMes') or 0), 2),
                'acum_plan': round(float(row.get('PlanAcu') or 0), 2),
                'acum_real': round(float(row.get('RealAcu') or 0), 2),
                'diferencia': round(float(row.get('Diferencia') or 0), 2),
                'porcentaje': round(float(row.get('PorcAcu') or 0), 2),
                'ultima': ultima.strftime('%d/%m %H:%M') if ultima else '—',
            })
        
        logger.info(f"✅ TIU obtenido vía consulta directa: {len(tiu_unidades)} unidades, mes={mes}")
    
    except Exception as e:
        logger.error(f"❌ Error ejecutando consulta directa de TIU: {e}")
    
    return tiu_provincial, tiu_unidades


# =========================================================================
# FUNCIÓN AUXILIAR: Potencia disponible GEA
# =========================================================================
def _obtener_potencia_disponible_gea(fecha):
    """Devuelve la potencia disponible (MW) de GEA en la fecha dada."""
    codigos = [82, 80, 81, 83, 84, 103, 96, 97, 100, 106, 107, 204, 205,
               98, 99, 113, 111, 112, 101, 102, 105, 108, 109, 110, 117,
               118, 119, 120, 114, 115, 116]
    codigos_str = ','.join(str(c) for c in codigos)
    query = f"""
        SELECT SUM(Valor) as total_mw
        FROM ML_DatosMedInstantaneas WITH (NOLOCK)
        WHERE CodigoMed IN ({codigos_str})
          AND CAST(Fecha AS DATE) = '{fecha.strftime('%Y-%m-%d')}'
    """
    try:
        res = execute_query('sigere', query)
        return float(res[0]['total_mw']) if res and res[0].get('total_mw') else 0.0
    except Exception as e:
        logger.error(f"Error potencia GEA: {e}")
        return 0.0


# =========================================================================
# FUNCIÓN AUXILIAR: Potencia disponible GEB
# =========================================================================
def _obtener_potencia_disponible_geb(fecha):
    """Devuelve la potencia disponible (MW) de GEB en la fecha dada."""
    codigos = [476, 477, 478, 479, 480, 481, 482, 645, 446, 447, 448, 449,
               450, 451, 452, 507, 508, 509, 510, 511, 512, 513, 514, 653,
               654, 655, 656, 657, 658, 659, 660, 555, 556, 557, 558, 559,
               560, 561, 562, 661, 670, 671, 672, 673, 674, 675, 676, 571,
               572, 573, 574, 575, 576, 577, 578, 662, 663, 664, 665, 666,
               667, 668, 669, 491, 492, 493, 494, 495, 496, 497, 498, 677,
               678, 679, 680, 681, 682, 683, 684, 610, 611, 612, 613, 614,
               615, 616, 694, 695, 696, 697, 698, 699, 700, 593, 594, 595,
               596, 597, 598, 599, 685, 686, 687, 688, 689, 690, 691, 523,
               524, 525, 526, 527, 528, 529, 530, 709, 710, 711, 712, 713,
               714, 715, 716, 539, 540, 541, 542, 543, 544, 545, 546, 701,
               702, 703, 704, 705, 706, 707, 708, 452, 453, 454, 455, 456,
               457, 458, 459, 717, 718, 719, 720, 721, 722, 723, 724]
    codigos_str = ','.join(str(c) for c in codigos)
    query = f"""
        SELECT SUM(Valor) as total_mw
        FROM ML_DatosMedInstantaneas WITH (NOLOCK)
        WHERE CodigoMed IN ({codigos_str})
          AND CAST(Fecha AS DATE) = '{fecha.strftime('%Y-%m-%d')}'
    """
    try:
        res = execute_query('sigere', query)
        return float(res[0]['total_mw']) if res and res[0].get('total_mw') else 0.0
    except Exception as e:
        logger.error(f"Error potencia GEB: {e}")
        return 0.0


# =========================================================================
# FUNCIÓN AUXILIAR: Consumo DIESEL real
# =========================================================================
def _obtener_consumo_diesel_real(fecha):
    """Devuelve el consumo real diésel del día (MWh)."""
    codigos_diesel = [15, 16, 85, 86, 87, 88, 103, 96, 97, 10, 106, 107,
                      204, 205, 98, 99, 143, 139, 1, 2, 91, 82, 80, 81,
                      83, 84, 151, 269, 67, 89, 104, 240, 74, 90, 643,
                      644, 266, 37, 38, 92, 93, 111, 112, 101, 102, 133,
                      135, 137, 337, 113, 105, 108, 109, 110, 229, 242,
                      46, 48, 94, 117, 118, 119, 120, 468, 471, 472, 424,
                      420, 428, 429, 114, 115, 116, 220, 146, 147, 148,
                      149, 403]
    codigos_str = ','.join(str(c) for c in codigos_diesel)
    query = f"""
        SELECT SUM(ISNULL(EnergiaMad,0) + ISNULL(EnergiaDia,0) + ISNULL(EnergiaPico,0)) as total_mwh
        FROM ML_DatosMet WITH (NOLOCK)
        WHERE CodigoMet IN ({codigos_str})
          AND CAST(Fecha AS DATE) = '{fecha.strftime('%Y-%m-%d')}'
    """
    try:
        res = execute_query('sigere', query)
        return float(res[0]['total_mwh']) if res and res[0].get('total_mwh') else 0.0
    except Exception as e:
        logger.error(f"Error consumo diesel real: {e}")
        return 0.0


# =========================================================================
# FUNCIÓN AUXILIAR: Sin Níquel
# =========================================================================
def _obtener_sin_niquel(fecha):
    """Calcula la energía sin níquel (positivos - negativos)."""
    codigos_pos = [15, 16, 85, 86, 87, 88, 103, 96, 97, 10, 106, 107,
                   204, 205, 98, 99, 143, 139, 1, 2, 91, 82, 80, 81,
                   83, 84, 151, 269, 67, 89, 104, 240, 74, 90, 643,
                   644, 266, 37, 38, 92, 93, 111, 112, 101, 102, 133,
                   135, 137, 337, 113, 105, 108, 109, 110, 229, 242,
                   46, 48, 94, 117, 118, 119, 120, 468, 471, 472, 424,
                   420, 428, 429, 114, 115, 116, 220, 403]
    codigos_neg = [21, 22, 131, 128, 129, 347, 341, 123, 130, 68,
                   184, 239, 79, 44, 45, 125, 127, 126, 47, 49, 124]
    pos_str = ','.join(str(c) for c in codigos_pos)
    neg_str = ','.join(str(c) for c in codigos_neg)
    query = f"""
        SELECT
            (SELECT ISNULL(SUM(ISNULL(EnergiaMad,0)+ISNULL(EnergiaDia,0)+ISNULL(EnergiaPico,0)), 0)
             FROM ML_DatosMet WITH (NOLOCK)
             WHERE CodigoMet IN ({pos_str}) AND CAST(Fecha AS DATE) = '{fecha.strftime('%Y-%m-%d')}') as pos,
            (SELECT ISNULL(SUM(ISNULL(EnergiaMad,0)+ISNULL(EnergiaDia,0)+ISNULL(EnergiaPico,0)), 0)
             FROM ML_DatosMet WITH (NOLOCK)
             WHERE CodigoMet IN ({neg_str}) AND CAST(Fecha AS DATE) = '{fecha.strftime('%Y-%m-%d')}') as neg
    """
    try:
        res = execute_query('sigere', query)
        if res:
            pos = float(res[0].get('pos', 0) or 0)
            neg = float(res[0].get('neg', 0) or 0)
            return pos - neg
        return 0.0
    except Exception as e:
        logger.error(f"Error sin níquel: {e}")
        return 0.0


# =========================================================================
# FUNCIÓN AUXILIAR: Comportamiento de la Demanda
# =========================================================================
def _obtener_demanda_comportamiento(fecha):
    """
    Obtiene el comportamiento de la demanda provincial.
    Una sola query por tipo (con/sin níquel) para optimizar.
    """
    fecha_str = fecha.strftime('%Y-%m-%d')

    # Códigos demanda CON níquel
    codigos_con = [364, 368, 376, 380, 372, 905, 392, 396, 1002, 424, 416, 384, 388,
                   1211, 1206, 400, 408, 404, 428, 432, 290, 291, 292, 293, 316, 933,
                   296, 989, 1007, 297, 990, 294, 295, 1225, 1224, 438, 884, 652, 446,
                   450, 454, 458, 463, 540, 528, 468, 472, 544, 442, 1252, 1262, 1264]
    # Códigos demanda SIN níquel
    codigos_sin = [560, 568, 592, 476, 480, 512, 488, 492, 508, 548, 584, 616, 620,
                   484, 496, 536, 580, 604, 504, 500, 552, 572, 524, 576, 600, 588,
                   520, 516, 564, 596, 556]

    con_str = ','.join(str(c) for c in codigos_con)
    sin_str = ','.join(str(c) for c in codigos_sin)

    query_con = f"""
        SELECT CONVERT(VARCHAR(5), Fecha, 108) as hora, SUM(Valor) as dem
        FROM ML_DatosMedInstantaneas WITH (NOLOCK)
        WHERE CodigoMed IN ({con_str})
          AND CAST(Fecha AS DATE) = '{fecha_str}'
        GROUP BY CONVERT(VARCHAR(5), Fecha, 108)
        ORDER BY hora
    """
    query_sin = f"""
        SELECT CONVERT(VARCHAR(5), Fecha, 108) as hora, SUM(Valor/1000.0) as dem
        FROM ML_DatosMedInstantaneas WITH (NOLOCK)
        WHERE CodigoMed IN ({sin_str})
          AND CAST(Fecha AS DATE) = '{fecha_str}'
        GROUP BY CONVERT(VARCHAR(5), Fecha, 108)
        ORDER BY hora
    """

    demanda_hora = {}
    try:
        res_con = execute_query('sigere', query_con)
        for row in res_con:
            hora = str(row.get('hora', '')).strip()[:5]
            demanda_hora.setdefault(hora, {'con': 0.0, 'sin': 0.0})
            demanda_hora[hora]['con'] = float(row.get('dem', 0) or 0)
    except Exception as e:
        logger.error(f"Error demanda CON: {e}")

    try:
        res_sin = execute_query('sigere', query_sin)
        for row in res_sin:
            hora = str(row.get('hora', '')).strip()[:5]
            demanda_hora.setdefault(hora, {'con': 0.0, 'sin': 0.0})
            demanda_hora[hora]['sin'] = float(row.get('dem', 0) or 0)
    except Exception as e:
        logger.error(f"Error demanda SIN: {e}")

    # Períodos: Madrugada (0-5), Día (6-17), Pico (18-23)
    periodos = {'Mad': (0, 5), 'Dia': (6, 17), 'Pic': (18, 23)}
    max_con = {}
    max_sin = {}

    for per, (h_ini, h_fin) in periodos.items():
        max_val_con = 0.0
        max_hora_con = '--:--'
        max_val_sin = 0.0
        max_hora_sin = '--:--'
        for h in range(h_ini, h_fin + 1):
            hora_key = f'{h:02d}:00'
            datos = demanda_hora.get(hora_key, {'con': 0.0, 'sin': 0.0})
            if datos['con'] > max_val_con:
                max_val_con = datos['con']
                max_hora_con = hora_key
            if datos['sin'] > max_val_sin:
                max_val_sin = datos['sin']
                max_hora_sin = hora_key
        max_con[per] = {'mw': max_val_con, 'hora': max_hora_con}
        max_sin[per] = {'mw': max_val_sin, 'hora': max_hora_sin}

    # Pronóstico (0 por defecto, se puede implementar después)
    pronostico_con = {'Mad': 0.0, 'Dia': 0.0, 'Pic': 0.0}
    pronostico_sin = {'Mad': 0.0, 'Dia': 0.0, 'Pic': 0.0}

    # Máxima demanda coincidente (en el pico)
    pico_hora = max_con['Pic']['hora']
    pico_mw_con = max_con['Pic']['mw']
    pico_mw_sin = max_sin['Pic']['mw']

    return {
        'max_con': max_con,
        'max_sin': max_sin,
        'pronostico_con': pronostico_con,
        'pronostico_sin': pronostico_sin,
        'coincidente_con': {'mw': pico_mw_con, 'hora': pico_hora},
        'coincidente_sin': {'mw': pico_mw_sin, 'hora': pico_hora},
    }



# =========================================================================
# FUNCIÓN AUXILIAR: KPIs GEE
# =========================================================================
def _obtener_kpis_gee():
    """Intenta obtener KPIs desde la tabla 'gee' en la BD DIARIO."""
    kpis = {
        'disponibilidad': '00.00',
        'indice_consumo': '00',
        'cobertura_comb': '00.00'
    }
    try:
        query = """
        SELECT TOP 1 disponibilidad, indice, cobertura
        FROM gee WITH (NOLOCK)
        """
        # 🔴 CORRECCIÓN CLAVE: Cambiado de 'sigere' a 'diario'
        res = execute_query('diario', query) 
        
        if res and len(res) > 0:
            row = res[0]
            kpis['disponibilidad'] = f"{float(row.get('disponibilidad', 0) or 0):.2f}"
            kpis['indice_consumo'] = f"{int(float(row.get('indice', 0) or 0))}"
            kpis['cobertura_comb'] = f"{float(row.get('cobertura', 0) or 0):.2f}"
            logger.info("✅ KPIs obtenidos de tabla gee en BD diario")
    except Exception as e:
        # Si la tabla tampoco está en 'diario', simplemente devolverá los valores por defecto ('00.00')
        logger.warning(f"⚠️ No se pudieron obtener KPIs (tabla gee): {e}")
        
    return kpis

# =========================================================================
# FUNCIÓN AUXILIAR: Transformadores Dañados
# =========================================================================
def _obtener_transformadores_danados(fecha, dias_atras=7):
    """Obtiene transformadores dañados del día."""
    transformadores = []
    fecha_str = fecha.strftime('%Y-%m-%d')
    try:
        query = f"""
            SELECT bt.codigo, c.capacidad, vs.voltaje, qp.fechafin,
                   ea.nombre as municipio, bt.tiposalida, qp.trabajo as cliente_afectado
            FROM sigere.dbo.quejasprocesadas qp WITH (NOLOCK)
            INNER JOIN sigere.dbo.bancotransformadores bt WITH (NOLOCK) ON qp.instalacion = bt.codigo
            INNER JOIN sigere.dbo.transformadores t WITH (NOLOCK) ON qp.instalacion = t.codigo
            INNER JOIN sigere.dbo.capacidades c WITH (NOLOCK) ON t.id_capacidad = c.id_capacidad
            INNER JOIN sigere.dbo.voltajessistemas vs WITH (NOLOCK) ON t.id_voltajeprim = vs.id_voltajesistema
            INNER JOIN sigere.dbo.estructurasadministrativas ea WITH (NOLOCK) ON t.pertenecea = ea.id_eadministrativa
            WHERE (qp.causa = 8 AND qp.subcausa = 5)
              AND CAST(qp.fechafin AS DATE) >= DATEADD(day, -{dias_atras}, CAST('{fecha_str}' AS DATE))
              AND CAST(qp.fechafin AS DATE) <= CAST('{fecha_str}' AS DATE)
            ORDER BY qp.fechafin DESC
        """
        res = execute_query('sigere', query)
        for row in res:
            fecha_trafo = row.get('fechafin')
            transformadores.append({
                'codigo': row.get('codigo', ''),
                'capacidad': row.get('capacidad', ''),
                'voltaje': row.get('voltaje', ''),
                'fecha': fecha_trafo.strftime('%d/%m/%Y') if fecha_trafo else '',
                'municipio': row.get('municipio', ''),
                'tipo_cliente': row.get('tiposalida', ''),
                'cliente_afectado': row.get('cliente_afectado', ''),
            })
    except Exception as e:
        logger.error(f"Error transformadores dañados: {e}")
    return transformadores


# =========================================================================
# FUNCIÓN AUXILIAR: Daños a la Propiedad
# =========================================================================
def _obtener_danos_propiedad(fecha, dias_atras=7):
    """Daños a la propiedad desde Defectos."""
    danos = []
    fecha_str = fecha.strftime('%Y-%m-%d')

    try:
        query = f"""
            SELECT D.Id_Defecto, TD.Defecto as queja, D.Fecha, D.Instalacion, D.Observaciones
            FROM sigere.dbo.Defectos D WITH (NOLOCK)
            LEFT JOIN sigere.dbo.TipoDefecto TD WITH (NOLOCK) ON D.Defecto = TD.Id_Defecto
            WHERE D.Cancelado = 0
              AND CAST(D.Fecha AS DATE) >= DATEADD(day, -{dias_atras}, CAST('{fecha_str}' AS DATE))
              AND CAST(D.Fecha AS DATE) <= CAST('{fecha_str}' AS DATE)
            ORDER BY D.Fecha DESC
        """
        res = execute_query('sigere', query)
        for row in res:
            fecha_row = row.get('Fecha')
            danos.append({
                'informante': '',
                'id_defecto': row.get('Id_Defecto', ''),
                'queja': row.get('queja', ''),
                'fecha': fecha_row.strftime('%d/%m/%Y') if fecha_row else '',
                'instalacion': row.get('Instalacion', ''),
                'pueblo': '',
                'observaciones': row.get('Observaciones', ''),
            })
    except Exception as e:
        logger.error(f"Error daños propiedad: {e}")
    return danos


# =========================================================================
# FUNCIÓN AUXILIAR: Parques Eólicos
# =========================================================================
def _obtener_parques_eolicos():
    """Obtiene disponibilidad de parques eólicos."""
    parques = []
    porciento_disponibilidad = 0.0
    try:
        query = """
            SELECT CASE WHEN idcentg = 'GIBAE' THEN 'P.E Gibara 1' ELSE 'P.E Gibara 2' END as parque,
                   idunig as maquina, (fecha + hora) as fecha1,
                   CASE WHEN evento = '01' THEN 'Disponible' ELSE 'Indisponible' END as disp,
                   evento as ultimo_evento, pot as potencia, obsg as observaciones
            FROM sigere.dbo.Ultimo_Evento WITH (NOLOCK)
            WHERE idcentg IN ('GIBAE','GIB2E')
            ORDER BY idcentg, idunig
        """
        res = execute_query('sigere', query)
        total = 0
        disponibles = 0
        for row in res:
            disp = row.get('disp', 'Indisponible')
            fecha_parque = row.get('fecha1')
            parques.append({
                'parque': row.get('parque', ''),
                'maquina': row.get('maquina', ''),
                'fecha': fecha_parque.strftime('%d/%m/%Y %H:%M') if fecha_parque else '',
                'disponibilidad': disp,
                'ultimo_evento': row.get('ultimo_evento', ''),
                'potencia': row.get('potencia', 0) or 0,
                'observaciones': row.get('observaciones', ''),
            })
            total += 1
            if disp == 'Disponible':
                disponibles += 1
        porciento_disponibilidad = (disponibles / total * 100) if total > 0 else 0.0
    except Exception as e:
        logger.error(f"Error parques eólicos: {e}")
    return parques, round(porciento_disponibilidad, 2)


# =========================================================================
# DETALLES DE AFECTACIONES
# =========================================================================
def _obtener_detalles_afectaciones(fecha, dias_atras=3):
    """
    Obtiene detalles de afectaciones desde la BD 'diario'.
    CORRECCIONES:
    - Incluye eventos abiertos (dev=0) y cerrados (dev=1) del día
    - Obtiene Causa/Subcausa real con JOIN a sigere.dbo.SubCausas
    - Intenta conexión con alias 'diario' y si falla, con 'switching'
    - Calcula tiempo correcto incluso para eventos aún abiertos
    """
    fecha_str = fecha.strftime('%Y-%m-%d')
    fecha_inicio_str = (fecha-timedelta(days=dias_atras)).strftime('%Y-%m-%d')
    detalles_dict = {}
    
    query = f"""
        SELECT
            CAST(a.[int] AS VARCHAR(50)) AS instalacion,
            CASE 
                WHEN a.nivel LIKE '%13.8%' THEN '13.8'
                WHEN a.nivel LIKE '%4.16%' THEN '4.16'
                WHEN a.nivel LIKE '%33%' THEN '33'
                WHEN a.nivel LIKE '%110%' THEN '110'
                WHEN a.nivel LIKE '%220%' THEN '220'
                ELSE ISNULL(a.nivel, '')
            END AS voltaje,
            ISNULL(a.nota, '') AS zonas_afectadas,
            a.Fechai AS fecha_inicio,
            a.Fechaf AS fecha_fin,
            a.dev,
            ISNULL(s.subcausa, ISNULL(CAST(a.causa AS VARCHAR), '')) AS causa,
            ISNULL(a.[user], 0) AS total_clientes,
            ISNULL(a.observaciones, '') AS explicacion
        FROM datos a WITH (NOLOCK)
        LEFT JOIN sigere.dbo.SubCausas s WITH (NOLOCK) 
            ON s.Id_Causa = a.Causa AND s.Id_Subcausa = a.Subcausa
        WHERE (
            -- Eventos aún abiertos que empezaron en el día seleccionado
            CAST(a.Fechaf AS DATE) <= '{fecha_str}')
            AND (
                a.dev = 0
                OR CAST(a.Fechaf AS DATE) >= '{fecha_inicio_str}'
            )
        ORDER BY a.Fechai DESC
    """
    
    # Intentar con ambos alias de conexión por si acaso
    res = None
    for alias in ['diario', 'switching']:
        try:
            res = execute_query(alias, query)
            logger.info(f"✅ Detalles afectaciones: conexión exitosa con alias '{alias}'")
            break
        except Exception as e:
            logger.warning(f"⚠️ Alias '{alias}' falló para detalles afectaciones: {e}")
            continue
    
    if res is None or not res:
        return[]
    
    # Procesar resultados
    ahora = datetime.now()
    for row in res:
        inicio = row.get('fecha_inicio')
        fin = row.get('fecha_fin')
        inst = str(row.get('instalacion', '') or '').strip()
        causa_nueva = str(row.get('causa', '')or '').strip()
        clave_unica = (inst, inicio, fin)

        if clave_unica not in detalles_dict:
            horas = 0
            minutos = 0
            tiempo_str = '--:--'
            tiempo_legible = ''
            dev = row.get('dev', 0)
                    
            if inicio:
                if dev == 1 and fin:
                    # Evento CERRADO: calcular entre Fechai y Fechaf
                    delta = fin - inicio
                    total_seg = int(delta.total_seconds())
                    horas = total_seg // 3600
                    minutos = (total_seg % 3600) // 60
                    tiempo_str = f"{horas:02d}:{minutos:02d}"
                    tiempo_legible = f"{horas}h {minutos}m"
                else:
                    # Evento ABIERTO: calcular desde Fechai hasta AHORA
                    delta = ahora - inicio
                    total_seg = int(delta.total_seconds())
                    horas = total_seg // 3600
                    minutos = (total_seg % 3600) // 60
                    tiempo_str = f"{horas:02d}:{minutos:02d}"
                    tiempo_legible = f"{horas}h {minutos}m (en curso)"
        
            detalles_dict[clave_unica] = {
                'instalacion': inst,
                'voltaje': str(row.get('voltaje', '') or '').strip(),
                'zonas_afectadas': str(row.get('zonas_afectadas', '') or '').strip(),
                'fecha_inicio': inicio.strftime('%d/%m/%Y %H:%M') if inicio else '',
                'causa': causa_nueva,
                'tiempo_afectacion_hhmm': tiempo_str,
                'tiempo_afectacion': tiempo_legible,
                'total_clientes': int(row.get('total_clientes', 0) or 0),
                'explicacion': str(row.get('explicacion', '') or '').strip(),
            }
        else:
            causa_existente = detalles_dict[clave_unica]['causa']
            if causa_nueva and causa_nueva not in causa_existente:
                detalles_dict[clave_unica]['causa'] = f"{causa_nueva} ({causa_existente})"
    
    return list(detalles_dict.values())




# =============================================================================
# FUENTE ÚNICA: CIRCUITOS ABIERTOS / CERRADOS
# =============================================================================
def get_circuitos_abiertos_cerrados(dias_atras=7):
    """
    FUENTE ÚNICA para "circuitos abiertos" y "circuitos cerrados".

    Criterio ÚNICO (aplicado en todo el sistema):
      1. Eventos de los últimos `dias_atras` días.
      2. Herencia aplicada (13→13 y 33→13).
      3. Emparejamiento por bloque: última apertura sin cierre = ABIERTO,
         última apertura con cierre = CERRADO.
      4. Filtro por malla:
         - abiertos: Energizada = False (o NULL)
         - cerrados: Energizada = True

    Retorna: (abiertos, cerrados) — ambas listas ordenadas por
    tiempo descendente (MIN_CONTINUO para abiertos, MIN_SERVICIO para cerrados).

    USAR EN:
      - apagon_dashboard
      - circuitos_abiertos / circuitos_cerrados
      - get_top_abiertos_cerrados
      - reporte_comparativo_circuitos
      - reporte_comparativo_ubicacion
    """
    vinculados = _obtener_y_procesar_vinculados(
        dias_atras=dias_atras, include_33kv=True
    )

    abiertos = [r for r in vinculados if r.get('es_abierto', False)]
    cerrados = [r for r in vinculados if not r.get('es_abierto', False)]

    # Filtro por malla (fuente única de verdad)
    abiertos = _filtrar_abiertos_por_malla(abiertos)
    cerrados = _filtrar_cerrados_por_malla(cerrados)

    abiertos.sort(key=lambda x: x.get('MIN_CONTINUO', 0), reverse=True)
    cerrados.sort(key=lambda x: x.get('MIN_SERVICIO', 0), reverse=True)

    return abiertos, cerrados



# =============================================================================
# FUENTE ÚNICA: TRANSFORMADORES DAÑADOS
# =============================================================================
def get_transformadores_danados_resumen(anio=None):
    """
    FUENTE ÚNICA para "transformadores dañados" en TODOS los lugares:
      - Dashboard (tarjeta Estadísticas)
      - detalle_transf_danados_anuales
      - Parte Diario

    Fuente: WebSigere.dbo.TransfDanados_cmg (tabla canónica).

    NO se inventa el "plan anual" — si no existe una fuente, plan=None.

    Retorna dict:
        {
          'plan': int|None,
          'real': int,            # total dañados en el año
          'prob': int,            # probables (NTPendientes)
          'por_mes': {1: {'danados': N, 'recuperados': M}, ..., 12: ...},
          'fuente': str,
        }
    """
    if anio is None:
        anio = datetime.now().year

    resultado = {
        'plan': None,
        'real': 0,
        'prob': 0,
        'por_mes': {m: {'danados': 0, 'recuperados': 0} for m in range(1, 13)},
        'fuente': 'Sin datos',
    }

    # 1. Real acumulado + desglose por mes
    try:
        q = f"""
            SELECT 
                MONTH([FechaDanado]) as Mes,
                COUNT(*) as Danados
            FROM [WebSigere].[dbo].[TransfDanados_cmg]
            WHERE YEAR([FechaDanado]) = {anio}
              AND [FechaDanado] IS NOT NULL
            GROUP BY MONTH([FechaDanado])
        """
        rows = execute_query('websigere', q) or []
        for r in rows:
            mes = int(r.get('Mes') or 0)
            total = int(r.get('Danados') or 0)
            if 1 <= mes <= 12:
                resultado['por_mes'][mes]['danados'] = total
                resultado['real'] += total

        resultado['fuente'] = 'WebSigere.dbo.TransfDanados_cmg'
    except Exception as e:
        logger.warning(f"TransfDanados real: {str(e)[:120]}")
        resultado['fuente'] = f'Error: {str(e)[:80]}'

    # 2. Probables (BancosNTPendientes)
    try:
        rows = execute_query('websigere', "EXEC dbo.Webcmg_BancosNTPendientes") or []
        resultado['prob'] = sum(int(r.get('Pendientes') or 0) for r in rows)
    except Exception as e:
        logger.debug(f"BancosNTPendientes (opcional): {str(e)[:80]}")

    # 3. Plan (si existe una fuente)
    #    ⚠️ No hay fuente conocida para "plan anual". Dejar None hasta
    #    que se cree una tabla/SP específico.
    resultado['plan'] = None

    return resultado