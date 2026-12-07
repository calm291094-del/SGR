#!/usr/bin/env python
"""
============================================================================
AUDITORÍA DE DASHBOARD SIGEDE
============================================================================
Verifica TODO lo que el dashboard necesita:
  - Tablas y sus columnas
  - Stored Procedures y su estructura de retorno
  - Períodos con datos en tablas de balance
  - Columnas específicas que el código espera (y dónde viven)
  - Tiempo de respuesta de cada SP
  - Comparación código vs BD real

Uso:
    python auditoria_dashboard.py
    python auditoria_dashboard.py --seccion tablas
    python auditoria_dashboard.py --seccion sps
    python auditoria_dashboard.py --seccion columnas
    python auditoria_dashboard.py --seccion periodos
============================================================================
"""
import os
import sys
import time
import argparse
from pathlib import Path

# ─── Configurar Django ANTES de importar apps ────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kalm.settings')

try:
    from dotenv import load_dotenv
    env_file = BASE_DIR / '.env'
    if env_file.exists():
        load_dotenv(env_file)
except ImportError:
    pass

import django
django.setup()

# ─── Imports post-Django ─────────────────────────────────────────────────────
from apps.legacy.db_connections import execute_query


# =============================================================================
# HELPERS DE SALIDA
# =============================================================================
class Color:
    OK    = '\033[92m'  # verde
    WARN  = '\033[93m'  # amarillo
    FAIL  = '\033[91m'  # rojo
    INFO  = '\033[96m'  # cyan
    DIM   = '\033[90m'  # gris
    BOLD  = '\033[1m'
    RESET = '\033[0m'


def _c(txt, color):
    """Colorea si la consola lo soporta."""
    if os.name == 'nt':
        try:
            import colorama
            colorama.init()
        except ImportError:
            return txt
    return f"{color}{txt}{Color.RESET}"


def titulo(txt):
    print()
    print(_c("═" * 78, Color.INFO))
    print(_c(f"  {txt}", Color.BOLD + Color.INFO))
    print(_c("═" * 78, Color.INFO))


def subtitulo(txt):
    print()
    print(_c(f"  ▸ {txt}", Color.BOLD))
    print("  " + _c("─" * 74, Color.DIM))


def ok(txt):    print(_c(f"    ✅ {txt}", Color.OK))
def warn(txt):  print(_c(f"    ⚠️  {txt}", Color.WARN))
def fail(txt):  print(_c(f"    ❌ {txt}", Color.FAIL))
def info(txt):  print(_c(f"    ℹ️  {txt}", Color.DIM))


def tabla_simple(rows, max_rows=None, headers=None):
    """Imprime una tabla ASCII minimalista."""
    if not rows:
        info("(sin datos)")
        return

    rows = rows[:max_rows] if max_rows else rows
    cols = headers or list(rows[0].keys())
    anchos = {c: max(len(str(c)), max(min(len(str(r.get(c, ''))), 40) for r in rows)) for c in cols}

    # Header
    print("    " + " │ ".join(_c(f"{c:<{anchos[c]}}", Color.BOLD) for c in cols))
    print("    " + "─┼─".join("─" * anchos[c] for c in cols))

    for r in rows:
        vals = []
        for c in cols:
            v = str(r.get(c, ''))
            if len(v) > 40:
                v = v[:37] + '...'
            vals.append(f"{v:<{anchos[c]}}")
        print("    " + " │ ".join(vals))


# =============================================================================
# FUNCIÓN GENÉRICA: ejecutar query segura con timing
# =============================================================================
def q(db, sql, params=None, timeout_notice=5):
    """Ejecuta una query y mide tiempo. Devuelve (ok, rows, segundos)."""
    t0 = time.time()
    try:
        rows = execute_query(db, sql, params)
        return True, rows or [], time.time() - t0
    except Exception as e:
        return False, str(e)[:250], time.time() - t0


# =============================================================================
# SECCIÓN 1: TABLAS QUE EL DASHBOARD NECESITA
# =============================================================================
TABLAS_REQUERIDAS = [
    # (alias, tabla, uso_en_dashboard)
    ('sigere',    'MallaSecciones',              'stats_apagon (abiertos/cerrados)'),
    ('sigere',    'manipulaciones',              'top_abiertos, stats_switching'),
    ('sigere',    'BloquesManip',                'top_abiertos, stats_switching'),
    ('sigere',    'Desconectivos',               'hero Total Desconectivos'),
    ('sigere',    'InstalacionDesconectivos',    'problemas_desconectivos'),
    ('sigere',    'Defectos',                    'problemas_desconectivos'),
    ('sigere',    'EquiposDañados',              'stats_falladas'),
    ('sigere',    'CircuitosPrimarios',          'circuitos_por_nivel'),
    ('sigere',    'CircuitosSecundarios',        'circuitos_por_nivel'),
    ('sigere',    'CircuitosSubtransmision',     'circuitos_por_nivel'),
    ('sigere',    'CircuitosAlumbrado',          'circuitos_por_nivel'),
    ('sigere',    'BancoTransformadores',        'bancos_y_equipos'),
    ('sigere',    'Transformadores',             'bancos_y_equipos'),
    ('sigere',    'MES_BalancePor_CtoPrimario',  'pérdidas'),
    ('sigere',    'Logueados',                   'visitas web'),
    ('sigere',    'ML_DatosMet',                 'demanda, factor_potencia'),
    ('sigere',    'ML_DatosMedInstantaneas',     'nota déficit'),
    ('sigere',    'Quejas',                      'informes'),
    ('sigere',    'QuejasProcesadas',            'bancos_prim'),
    ('sigere',    'TIU_DNC',                     'TIU fallback'),
    ('websigere', 'HO_Quejas',                   'quejas del día'),
    ('websigere', 'InterrupcionesDNC',           'interrupciones'),
    ('websigere', 'Orden_ViaLibre',              'vías libres'),
    ('websigere', 'SolicitudPermisosdeTrabajo',  'permisos'),
    ('websigere', 'PlanGestionCalidad',          'TIU'),
    ('websigere', 'AfectacionesLinea',           'TIU real'),
]


def seccion_tablas():
    titulo("SECCIÓN 1 · TABLAS REQUERIDAS POR EL DASHBOARD")
    print(f"  Verificando {len(TABLAS_REQUERIDAS)} tablas clave...\n")

    # Agrupar por alias para minimizar conexiones
    from collections import defaultdict
    por_alias = defaultdict(list)
    for alias, tabla, uso in TABLAS_REQUERIDAS:
        por_alias[alias].append((tabla, uso))

    faltantes = 0
    for alias, items in por_alias.items():
        subtitulo(f"BD: {alias}")
        try:
            rows = execute_query(alias, """
                SELECT TABLE_NAME
                FROM INFORMATION_SCHEMA.TABLES
                WHERE TABLE_TYPE = 'BASE TABLE'
            """)
            existentes = {r['TABLE_NAME'] for r in (rows or [])}
            info(f"{len(existentes)} tablas en la BD")
        except Exception as e:
            fail(f"No se pudo conectar: {str(e)[:150]}")
            faltantes += len(items)
            continue

        for tabla, uso in items:
            if tabla in existentes:
                ok(f"{tabla:<35} (usada en: {uso})")
            else:
                fail(f"{tabla:<35} NO EXISTE — usada en: {uso}")
                faltantes += 1

    print()
    if faltantes == 0:
        ok(f"Todas las tablas presentes")
    else:
        warn(f"{faltantes} tabla(s) faltante(s) — los módulos que las usan mostrarán 0")


# =============================================================================
# SECCIÓN 2: ESTRUCTURA DE TABLAS CRÍTICAS
# =============================================================================
TABLAS_ESTRUCTURA = [
    ('sigere',    'InstalacionDesconectivos', ['EstadoOperativo', 'ValorTierra', 'TipoInstalacion', 'Codigo']),
    ('sigere',    'ML_DatosMet',              ['PowerFactor', 'EnergiaMad', 'EnergiaDia', 'EnergiaPico']),
    ('sigere',    'QuejasProcesadas',         ['Causa', 'SubCausa', 'Instalacion', 'FechaFin']),
    ('sigere',    'Defectos',                 ['Cancelado', 'Fecha', 'Resuelto']),
    ('sigere',    'Logueados',                ['Usuario']),
    ('sigere',    'MES_BalancePor_CtoPrimario', ['anno', 'mes', 'pPorcPCtoDistribucion']),
]


def seccion_columnas():
    titulo("SECCIÓN 2 · COLUMNAS QUE EL CÓDIGO ESPERA (verificación real)")

    for alias, tabla, columnas_esperadas in TABLAS_ESTRUCTURA:
        subtitulo(f"{alias}.{tabla}")
        try:
            rows = execute_query(alias, f"""
                SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE
                FROM INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_NAME = '{tabla}'
                ORDER BY ORDINAL_POSITION
            """)
            if not rows:
                fail(f"La tabla {tabla} no existe en {alias}")
                continue

            existentes = {r['COLUMN_NAME']: r for r in rows}
            info(f"{len(existentes)} columnas en total")

            print(f"\n    Verificación de columnas que el código usa:")
            for col in columnas_esperadas:
                if col in existentes:
                    r = existentes[col]
                    ok(f"{col:<25} ({r['DATA_TYPE']})")
                else:
                    fail(f"{col:<25} NO EXISTE — el código que la usa fallará")
                    # Sugerir alternativas similares
                    similares = [c for c in existentes if col.lower()[:4] in c.lower()]
                    if similares:
                        info(f"   Columnas similares: {', '.join(similares[:5])}")

        except Exception as e:
            fail(f"Error: {str(e)[:200]}")


# =============================================================================
# SECCIÓN 3: STORED PROCEDURES DEL DASHBOARD
# =============================================================================
SPS_DASHBOARD = [
    # (alias, sp, params, uso)
    ('websigere', 'Webcmg_SubestacionesResumenInst', None,           'hero subestaciones'),
    ('websigere', 'Webcmg_BancosResumenInst',        None,           'hero transformadores'),
    ('websigere', 'Webcmg_TiuPlan',                  '10',           'TIU del dashboard'),
    ('websigere', 'Webcmg_FuncLineaMes',             "'10'",         'averías 110kV'),
    ('websigere', 'Web_Gen_MW_Total',                None,           'Generación MW'),
    ('websigere', 'Web_Gen_Maquinas',                None,           'Generación máquinas'),
    ('websigere', 'Web_SW_Listado_Bancos',           None,           'Switching bancos'),
    ('websigere', 'Web_SW_Listado_Desconectivos',    None,           'Switching desc.'),
    ('websigere', 'Web_SW_Listado_Malla',            None,           'Switching malla'),
    ('websigere', 'Webcmg_QuejasDiariasProv',        "26, '10', '%'", 'quejas del día'),
    ('websigere', 'Webcmg_QuejasPendienteResumen',   None,           'quejas pendientes'),
    ('websigere', 'Webcmg_OperariosTrabajando',      "'%'",          'carros guardia'),
    ('websigere', 'Webcmg_List_Averias',             "'2026.10.26','2026.10.26','%','%','%','%','2','%',1", 'interrupciones'),
    ('websigere', 'Webcmg_ViasLibresSolicitadas',    "'26/10/2026','26/10/2026','%','%','%','%'", 'vías libres'),
    ('websigere', 'Webcmg_PermisoSolicitados',       "'26/10/2026','%','%','%','%','%'", 'permisos'),
    ('websigere', 'Web_BalancePerd_Plan',            '2026, 10',     'pérdidas energéticas'),
    ('websigere', 'webHO_RealDemanda',               "'2026.10.26'", 'demanda real'),
    ('websigere', 'webHO_PronosticoDemanda',         "'2026.10.26'", 'pronóstico'),
]


def seccion_sps():
    titulo("SECCIÓN 3 · STORED PROCEDURES · Estructura + tiempos")
    print("  ⏱️  Tiempo real de respuesta (si tarda >20s, el dashboard se cuelga)\n")

    from datetime import datetime
    hoy = datetime.now()

    for alias, sp, params, uso in SPS_DASHBOARD:
        # Reemplazar fechas dinámicas
        if params:
            params = params.replace('2026.10.26', hoy.strftime('%Y.%m.%d'))
            params = params.replace('26/10/2026', hoy.strftime('%d/%m/%Y'))

        sql = f"EXEC dbo.{sp} {params}" if params else f"EXEC dbo.{sp}"
        subtitulo(f"{sp}   →   {uso}")
        info(f"SQL: {sql[:100]}")

        ok_flag, rows, secs = q(alias, sql)

        if not ok_flag:
            fail(f"ERROR en {secs:.2f}s: {rows}")
            continue

        if not rows:
            warn(f"0 filas en {secs:.2f}s — el dashboard mostrará 0")
            continue

        # Advertencia de lentitud
        if secs > 20:
            fail(f"{len(rows)} filas en {secs:.2f}s  🔥 DEMASIADO LENTO")
        elif secs > 5:
            warn(f"{len(rows)} filas en {secs:.2f}s  ⚠️ lento")
        else:
            ok(f"{len(rows)} filas en {secs:.2f}s")

        # Mostrar columnas
        print(f"\n    Columnas: {list(rows[0].keys())}")
        print(f"    Primera fila:")
        for k, v in rows[0].items():
            print(f"      {k:<30} = {v!r}")


# =============================================================================
# SECCIÓN 4: PERÍODOS CON DATOS (para saber qué año/mes consultar)
# =============================================================================
def seccion_periodos():
    titulo("SECCIÓN 4 · PERÍODOS CON DATOS (para no consultar meses vacíos)")

    subtitulo("MES_BalancePor_CtoPrimario — pérdidas energéticas")
    ok_flag, rows, _ = q('sigere', """
        SELECT TOP 12
            anno, mes, COUNT(*) AS registros,
            MAX(pPorcPCtoDistribucion) AS max_perdida
        FROM dbo.MES_BalancePor_CtoPrimario WITH (NOLOCK)
        WHERE pPorcPCtoDistribucion IS NOT NULL
        GROUP BY anno, mes
        ORDER BY anno DESC, mes DESC
    """)
    if ok_flag and rows:
        tabla_simple(rows)
        ult = rows[0]
        warn(f"El dashboard consulta {datetime_now_year()}, {datetime_now_month()} "
             f"pero el último dato es {ult['anno']}, {ult['mes']}")
        print()
        info(f"FIX: en get_datos_anio_actual usar el período {ult['anno']}/{ult['mes']}")
    elif ok_flag:
        fail("La tabla NO tiene datos de pérdidas cargados")
    else:
        fail(f"Error: {rows}")

    subtitulo("TIU_DNC — fallback de TIU")
    ok_flag, rows, _ = q('sigere', """
        SELECT TOP 6 anno, mes, COUNT(*) AS registros
        FROM dbo.TIU_DNC WITH (NOLOCK)
        GROUP BY anno, mes
        ORDER BY anno DESC, mes DESC
    """)
    if ok_flag and rows:
        tabla_simple(rows)
    elif ok_flag:
        warn("TIU_DNC está vacía")
    else:
        fail(f"Error: {rows}")

    subtitulo("AfectacionesLinea — usada por TIU")
    ok_flag, rows, _ = q('sigere', """
        SELECT TOP 3
            YEAR(FechaFin) AS anio, MONTH(FechaFin) AS mes, COUNT(*) AS registros
        FROM dbo.AfectacionesLinea WITH (NOLOCK)
        WHERE FechaFin IS NOT NULL
        GROUP BY YEAR(FechaFin), MONTH(FechaFin)
        ORDER BY anio DESC, mes DESC
    """)
    if ok_flag and rows:
        tabla_simple(rows)
    elif ok_flag:
        warn("AfectacionesLinea sin datos")
    else:
        fail(f"Error: {rows}")


# =============================================================================
# SECCIÓN 5: BÚSQUEDA DE COLUMNAS EN TODA LA BD
# =============================================================================
def seccion_buscar_columnas():
    titulo("SECCIÓN 5 · ¿EN QUÉ TABLAS VIVEN LAS COLUMNAS QUE EL CÓDIGO NECESITA?")

    columnas_a_buscar = [
        'PowerFactor', 'ValorTierra', 'ResistenciaTierra', 'Causa', 'SubCausa',
        'Resuelto', 'Cancelado', 'Usuario', 'EnergiaMad', 'EnergiaDia',
    ]

    for alias in ['sigere', 'websigere']:
        subtitulo(f"BD: {alias}")
        try:
            rows = execute_query(alias, """
                SELECT COLUMN_NAME, TABLE_NAME, DATA_TYPE
                FROM INFORMATION_SCHEMA.COLUMNS
                WHERE COLUMN_NAME IN ('PowerFactor', 'ValorTierra', 'ResistenciaTierra',
                    'Causa', 'SubCausa', 'Resuelto', 'Cancelado',
                    'Usuario', 'EnergiaMad', 'EnergiaDia', 'EnergiaPico')
                ORDER BY COLUMN_NAME, TABLE_NAME
            """)

            if not rows:
                info("Ninguna de las columnas buscadas existe en esta BD")
                continue

            # Agrupar por columna
            from collections import defaultdict
            por_col = defaultdict(list)
            for r in rows:
                por_col[r['COLUMN_NAME']].append(r['TABLE_NAME'])

            for col in columnas_a_buscar:
                tablas = por_col.get(col, [])
                if tablas:
                    ok(f"{col:<20} → {', '.join(tablas[:4])}" +
                       (f" (+{len(tablas)-4} más)" if len(tablas) > 4 else ""))
                else:
                    fail(f"{col:<20} → NO EXISTE en esta BD")

        except Exception as e:
            fail(f"Error: {str(e)[:150]}")


# =============================================================================
# SECCIÓN 6: BANCOS CON FALLAS (para llenar bancos_prim)
# =============================================================================
def seccion_bancos_fallas():
    titulo("SECCIÓN 6 · BANCOS CON FALLAS (para llenar bancos_prim)")

    subtitulo("Prueba 1: QuejasProcesadas con Causa=8/SubCausa=5")
    ok_flag, rows, _ = q('sigere', """
        SELECT TOP 5
            Instalacion AS codigo,
            COUNT(*) AS fallas
        FROM dbo.QuejasProcesadas WITH (NOLOCK)
        WHERE YEAR(FechaFin) = YEAR(GETDATE())
          AND MONTH(FechaFin) = MONTH(GETDATE())
          AND Causa = 8
          AND SubCausa = 5
          AND Instalacion IS NOT NULL
        GROUP BY Instalacion
        ORDER BY fallas DESC
    """)
    if ok_flag and rows:
        ok(f"{len(rows)} bancos con Causa=8/SubCausa=5")
        tabla_simple(rows)
    elif ok_flag:
        warn("0 resultados con Causa=8/SubCausa=5")
        info("Probando otras combinaciones...")

        # Fallback: buscar cualquier Causa que parezca de fallas
        ok_flag2, rows2, _ = q('sigere', """
            SELECT TOP 5
                Causa, SubCausa, COUNT(*) AS total
            FROM dbo.QuejasProcesadas WITH (NOLOCK)
            WHERE YEAR(FechaFin) = YEAR(GETDATE())
            GROUP BY Causa, SubCausa
            ORDER BY total DESC
        """)
        if ok_flag2 and rows2:
            info("Top combinaciones Causa/SubCausa del mes:")
            tabla_simple(rows2)
    else:
        fail(f"Error: {str(rows)[:150]}")


# =============================================================================
# SECCIÓN 7: TIEMPO DE RESPUESTA DE QUERIES CRÍTICAS
# =============================================================================
def seccion_queries():
    titulo("SECCIÓN 7 · TIEMPO DE QUERIES DIRECTAS DEL DASHBOARD")

    queries = [
        ('sigere', 'stats_apagon: malla total',
         "SELECT COUNT(*) AS total FROM dbo.MallaSecciones WITH (NOLOCK)"),
        ('sigere', 'stats_apagon: abiertos',
         "SELECT COUNT(*) AS abiertos FROM dbo.MallaSecciones WITH (NOLOCK) WHERE Energizada = 0 OR Energizada = 'FALSE'"),
        ('sigere', 'top_abiertos: últimas aperturas (7d)',
         """SELECT COUNT(*) AS total FROM dbo.manipulaciones WITH (NOLOCK)
            WHERE Accion = 1 AND HoraFecha >= DATEADD(day, -7, GETDATE())"""),
        ('sigere', 'top_cerrados: cierres (3d)',
         """SELECT COUNT(*) AS total FROM dbo.manipulaciones WITH (NOLOCK)
            WHERE Accion = 2 AND HoraFecha >= DATEADD(day, -3, GETDATE())"""),
        ('sigere', 'desconectivos total',
         "SELECT COUNT(*) AS total FROM dbo.Desconectivos WITH (NOLOCK)"),
        ('sigere', 'instalacion_desconectivos total',
         "SELECT COUNT(*) AS total FROM dbo.InstalacionDesconectivos WITH (NOLOCK)"),
        ('sigere', 'defectos activos',
         "SELECT COUNT(*) AS total FROM dbo.Defectos WITH (NOLOCK) WHERE Cancelado = 0"),
    ]

    for alias, label, sql in queries:
        t0 = time.time()
        try:
            rows = execute_query(alias, sql)
            secs = time.time() - t0
            v = rows[0] if rows else {}
            val = list(v.values())[0] if v else 'N/A'
            if secs > 5:
                warn(f"{label:<45} {val!r:<10} {secs:.2f}s ⚠️ lento")
            else:
                ok(f"{label:<45} {val!r:<10} {secs:.2f}s")
        except Exception as e:
            secs = time.time() - t0
            fail(f"{label:<45} ERROR {secs:.2f}s — {str(e)[:80]}")


# =============================================================================
# UTILS
# =============================================================================
def datetime_now_year():
    from datetime import datetime
    return datetime.now().year

def datetime_now_month():
    from datetime import datetime
    return datetime.now().month


# =============================================================================
# MAIN
# =============================================================================
SECCIONES = {
    'tablas':    seccion_tablas,
    'columnas':  seccion_columnas,
    'sps':       seccion_sps,
    'periodos':  seccion_periodos,
    'buscar':    seccion_buscar_columnas,
    'bancos':    seccion_bancos_fallas,
    'queries':   seccion_queries,
}


def main():
    parser = argparse.ArgumentParser(description='Auditoría del Dashboard SIGEDE')
    parser.add_argument('--seccion', choices=list(SECCIONES.keys()) + ['todas'],
                        default='todas', help='Sección a ejecutar')
    args = parser.parse_args()

    print()
    print(_c("╔" + "═" * 76 + "╗", Color.INFO))
    print(_c("║" + "  AUDITORÍA DEL DASHBOARD SIGEDE".center(76) + "║", Color.BOLD + Color.INFO))
    print(_c("╚" + "═" * 76 + "╝", Color.INFO))
    print(f"  BASE_DIR : {BASE_DIR}")
    print(f"  Python   : {sys.version.split()[0]}")

    if args.seccion == 'todas':
        secciones = list(SECCIONES.values())
    else:
        secciones = [SECCIONES[args.seccion]]

    inicio = time.time()
    errores = 0
    for func in secciones:
        try:
            func()
        except Exception as e:
            errores += 1
            fail(f"Sección falló: {str(e)[:200]}")
            import traceback
            traceback.print_exc()

    print()
    print(_c("═" * 78, Color.INFO))
    print(_c(f"  COMPLETADO en {time.time()-inicio:.1f}s", Color.BOLD))
    if errores:
        print(_c(f"  {errores} sección(es) con error", Color.WARN))
    else:
        print(_c("  Todas las secciones OK", Color.OK))
    print(_c("═" * 78, Color.INFO))
    print()


if __name__ == '__main__':
    main()