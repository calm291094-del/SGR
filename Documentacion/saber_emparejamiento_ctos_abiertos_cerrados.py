# diagnostico_eventos.py
"""
Script de diagnóstico para investigar el problema de Cueto y otros municipios.
Ejecutar desde la raíz del proyecto con:
    python diagnostico_eventos.py
"""

import os
import django
import sys
from collections import defaultdict

# ─── Inicializar Django ──────────────────────────────────────────────
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kalm.settings')  # ← ajusta si tu proyecto se llama distinto
django.setup()

from apps.legacy.db_connections import execute_query


# ─── Configuración ───────────────────────────────────────────────────
FECHA_INICIO = '2026-10-09'
FECHA_FIN    = '2026-10-13'

# Circuitos de Cueto + padres 33kV
CODIGOS_CUETO = ['4707', 'H1035', 'H1218', 'H2620', 'H3005']
PADRES_CUETO  = ['6242', 'O471', 'O536']


# ─── Utilidades ──────────────────────────────────────────────────────
def sep(char='─', n=100):
    print(char * n)

def titulo(texto):
    sep('═')
    print(f"  {texto}")
    sep('═')

def subtitulo(texto):
    print()
    sep('─')
    print(f"  ▶ {texto}")
    sep('─')


# ─── SECCIÓN 1: Verificar el evento real de 4707 ────────────────────
def verificar_4707_evento_real():
    titulo("1. VERIFICAR EVENTO REAL DE 4707 (11/10 17:11 → 12/10 09:08)")

    sql = f"""
    SELECT 
        b.Id_Bloque,
        m.Desconectivo,
        m.HoraFecha,
        m.Accion,
        m.Anulada
    FROM dbo.BloquesManip b WITH (NOLOCK)
    INNER JOIN dbo.manipulaciones m WITH (NOLOCK) 
        ON b.Id_Bloque = m.Id_Bloque
    WHERE (
        m.Desconectivo = '4707'
        OR m.Desconectivo LIKE '%4707%'
    )
      AND CAST(m.HoraFecha AS DATE) BETWEEN '{FECHA_INICIO}' AND '{FECHA_FIN}'
    ORDER BY m.HoraFecha
    """

    try:
        rows = execute_query('sigere', sql) or []
    except Exception as e:
        print(f"❌ Error consultando: {e}")
        return

    if not rows:
        print("⚠️ NO se encontraron eventos para '4707' en ese rango.")
        print("   El evento que mencionas NO está en la tabla `manipulaciones`")
        print("   con ese nombre de Desconectivo.")
        return

    print(f"Total de eventos encontrados: {len(rows)}\n")
    print(f"{'Id_Bloque':<12} {'Desconectivo':<15} {'HoraFecha':<22} {'Acción':<8} {'Anulada':<10}")
    sep()

    for r in rows:
        accion_txt = "Apertura" if r['Accion'] == 1 else ("Cierre" if r['Accion'] == 2 else r['Accion'])
        anulada_txt = str(r.get('Anulada', 'NULL'))
        print(f"{str(r['Id_Bloque']):<12} {str(r['Desconectivo']):<15} {str(r['HoraFecha']):<22} {accion_txt:<8} {anulada_txt:<10}")

    print()
    print("🔍 Busca aquí si aparece algo del 11/10 a las 17:11 o 12/10 09:08")


# ─── SECCIÓN 2: Verificar eventos de los padres 33kV de Cueto ───────
def verificar_padres_cueto():
    titulo("2. EVENTOS DE PADRES 33kV DE CUETO (6242, O471, O536)")

    sql = f"""
    SELECT 
        b.Id_Bloque,
        m.Desconectivo,
        m.HoraFecha,
        m.Accion,
        m.Anulada
    FROM dbo.BloquesManip b WITH (NOLOCK)
    INNER JOIN dbo.manipulaciones m WITH (NOLOCK) 
        ON b.Id_Bloque = m.Id_Bloque
    WHERE m.Desconectivo IN ({','.join([f"'{p}'" for p in PADRES_CUETO])})
      AND CAST(m.HoraFecha AS DATE) BETWEEN '{FECHA_INICIO}' AND '{FECHA_FIN}'
    ORDER BY m.Desconectivo, m.HoraFecha
    """

    try:
        rows = execute_query('sigere', sql) or []
    except Exception as e:
        print(f"❌ Error: {e}")
        return

    if not rows:
        print("⚠️ NO hay eventos para esos padres en el rango.")
        return

    # Agrupar por (Desconectivo, Id_Bloque)
    grupos = defaultdict(list)
    for r in rows:
        key = (r['Desconectivo'], r['Id_Bloque'])
        grupos[key].append(r)

    print(f"Total eventos: {len(rows)} en {len(grupos)} grupos\n")

    for (desc, bloque), eventos in sorted(grupos.items()):
        print(f"🔷 {desc}  (Id_Bloque={bloque})")
        for ev in eventos:
            accion_txt = "Apertura" if ev['Accion'] == 1 else "Cierre"
            anulada = "⚠️ ANULADA" if ev.get('Anulada') else ""
            print(f"     {ev['HoraFecha']}   {accion_txt:<10} {anulada}")

        # Calcular duración si hay apertura + cierre
        aperturas = [e for e in eventos if e['Accion'] == 1]
        cierres = [e for e in eventos if e['Accion'] == 2]
        if aperturas and cierres:
            t1 = aperturas[0]['HoraFecha']
            t2 = cierres[-1]['HoraFecha']
            if hasattr(t1, 'timestamp') and hasattr(t2, 'timestamp'):
                min_dur = (t2 - t1).total_seconds() / 60
                if min_dur >= 60:
                    print(f"     ⏱️  Duración del par: {int(min_dur//60)}h {int(min_dur%60)}m")
                else:
                    print(f"     ⏱️  Duración del par: {int(min_dur)}m")
        print()


# ─── SECCIÓN 3: Detectar cruces de Id_Bloque ─────────────────────────
def detectar_cruces_id_bloque():
    titulo("3. ANÁLISIS: ¿Apertura y cierre comparten Id_Bloque?")

    todos = CODIGOS_CUETO + PADRES_CUETO
    sql = f"""
    SELECT 
        b.Id_Bloque,
        m.Desconectivo,
        m.HoraFecha,
        m.Accion
    FROM dbo.BloquesManip b WITH (NOLOCK)
    INNER JOIN dbo.manipulaciones m WITH (NOLOCK) 
        ON b.Id_Bloque = m.Id_Bloque
    WHERE m.Desconectivo IN ({','.join([f"'{c}'" for c in todos])})
      AND CAST(m.HoraFecha AS DATE) BETWEEN '{FECHA_INICIO}' AND '{FECHA_FIN}'
      AND (m.Anulada IS NULL OR m.Anulada = 0)
    ORDER BY m.Desconectivo, m.HoraFecha
    """

    try:
        rows = execute_query('sigere', sql) or []
    except Exception as e:
        print(f"❌ Error: {e}")
        return

    # Agrupar por desconectivo
    por_desc = defaultdict(list)
    for r in rows:
        por_desc[r['Desconectivo']].append(r)

    for desc, eventos in sorted(por_desc.items()):
        eventos.sort(key=lambda x: x['HoraFecha'])

        # Emular el algoritmo del sistema: agrupar por Id_Bloque
        por_bloque = defaultdict(list)
        for ev in eventos:
            por_bloque[ev['Id_Bloque']].append(ev)

        print(f"\n🔶 {desc}")
        print(f"   Eventos totales: {len(eventos)}  |  Bloques distintos: {len(por_bloque)}")

        for bloque, evs in sorted(por_bloque.items()):
            evs_ord = sorted(evs, key=lambda x: x['HoraFecha'])
            aperturas = [e for e in evs_ord if e['Accion'] == 1]
            cierres = [e for e in evs_ord if e['Accion'] == 2]

            marca = ""
            if len(aperturas) > 1:
                marca = "  ⚠️ MÚLTIPLES APERTURAS"
            if len(cierres) > 1:
                marca += "  ⚠️ MÚLTIPLES CIERRES"

            print(f"      Bloque {bloque}: {len(aperturas)} apert. + {len(cierres)} cierr.{marca}")

            for ev in evs_ord:
                accion_txt = "Ap" if ev['Accion'] == 1 else "Ci"
                print(f"         [{accion_txt}] {ev['HoraFecha']}")


# ─── SECCIÓN 4: Buscar el evento real en TODAS las tablas ────────────
def buscar_evento_global():
    titulo("4. BÚSQUEDA GLOBAL DEL EVENTO 11/10 17:11 → 12/10 09:08")

    # Buscar en manipulaciones por rango de hora exacto
    sql = f"""
    SELECT 
        b.Id_Bloque,
        m.Desconectivo,
        m.HoraFecha,
        m.Accion,
        m.Anulada,
        b.Tipo
    FROM dbo.BloquesManip b WITH (NOLOCK)
    INNER JOIN dbo.manipulaciones m WITH (NOLOCK) 
        ON b.Id_Bloque = m.Id_Bloque
    WHERE CAST(m.HoraFecha AS DATE) BETWEEN '2026-10-11' AND '2026-10-12'
      AND (
          DATEPART(HOUR, m.HoraFecha) IN (17, 9, 8, 10)
      )
      AND m.Desconectivo LIKE '%470%'
    ORDER BY m.HoraFecha
    """

    try:
        rows = execute_query('sigere', sql) or []
    except Exception as e:
        print(f"❌ Error: {e}")
        return

    if not rows:
        print("⚠️ Sin coincidencias. Probando búsqueda más amplia...\n")
        sql2 = f"""
        SELECT 
            b.Id_Bloque,
            m.Desconectivo,
            m.HoraFecha,
            m.Accion,
            m.Anulada,
            b.Tipo
        FROM dbo.BloquesManip b WITH (NOLOCK)
        INNER JOIN dbo.manipulaciones m WITH (NOLOCK) 
            ON b.Id_Bloque = m.Id_Bloque
        WHERE CAST(m.HoraFecha AS DATE) = '2026-10-11'
          AND DATEPART(HOUR, m.HoraFecha) BETWEEN 16 AND 18
        ORDER BY m.HoraFecha
        """
        rows = execute_query('sigere', sql2) or []
        print(f"Eventos el 11/10 entre 16:00 y 18:59: {len(rows)}")
        for r in rows[:30]:
            print(f"   Bloque={r['Id_Bloque']:<6} Desc={r['Desconectivo']:<15} {r['HoraFecha']} Acción={r['Accion']} Tipo={r['Tipo']}")
        return

    print(f"Coincidencias: {len(rows)}\n")
    for r in rows:
        accion_txt = "Ap" if r['Accion'] == 1 else "Ci"
        print(f"Bloque={r['Id_Bloque']:<6} [{accion_txt}] {r['HoraFecha']} Desc={r['Desconectivo']:<15} Anulada={r.get('Anulada')}")


# ─── SECCIÓN 5: Eventos completos de los hijos de Cueto ──────────────
def eventos_hijos_cueto():
    titulo("5. EVENTOS DIRECTOS DE LOS HIJOS (sin herencia)")

    sql = f"""
    SELECT 
        b.Id_Bloque,
        m.Desconectivo,
        m.HoraFecha,
        m.Accion,
        m.Anulada
    FROM dbo.BloquesManip b WITH (NOLOCK)
    INNER JOIN dbo.manipulaciones m WITH (NOLOCK) 
        ON b.Id_Bloque = m.Id_Bloque
    WHERE m.Desconectivo IN ({','.join([f"'{c}'" for c in CODIGOS_CUETO])})
      AND CAST(m.HoraFecha AS DATE) BETWEEN '{FECHA_INICIO}' AND '{FECHA_FIN}'
    ORDER BY m.Desconectivo, m.HoraFecha
    """

    try:
        rows = execute_query('sigere', sql) or []
    except Exception as e:
        print(f"❌ Error: {e}")
        return

    if not rows:
        print("⚠️ NO hay eventos PROPIOS para los hijos de Cueto.")
        print("   Todos sus eventos vienen por herencia de los padres 33kV.")
        return

    print(f"Total eventos propios: {len(rows)}\n")
    print(f"{'Desconectivo':<12} {'Bloque':<10} {'HoraFecha':<22} {'Acción':<10} {'Anulada':<10}")
    sep()

    for r in rows:
        accion_txt = "Apertura" if r['Accion'] == 1 else "Cierre"
        print(f"{str(r['Desconectivo']):<12} {str(r['Id_Bloque']):<10} {str(r['HoraFecha']):<22} {accion_txt:<10} {str(r.get('Anulada', '')):<10}")


# ─── SECCIÓN 6: Comparar el comportamiento del algoritmo ────────────
def simular_algoritmo():
    titulo("6. SIMULACIÓN: ¿Cómo empareja eventos el sistema actual?")

    print("Traigo TODOS los eventos (padres + hijos) y simulo el emparejamiento")
    print("para Cueto. Esto te dirá exactamente qué par se está generando.\n")

    todos = list(set(CODIGOS_CUETO + PADRES_CUETO))
    sql = f"""
    SELECT 
        b.Id_Bloque,
        m.Desconectivo,
        m.HoraFecha,
        m.Accion
    FROM dbo.BloquesManip b WITH (NOLOCK)
    INNER JOIN dbo.manipulaciones m WITH (NOLOCK) 
        ON b.Id_Bloque = m.Id_Bloque
    WHERE m.Desconectivo IN ({','.join([f"'{c}'" for c in todos])})
      AND CAST(m.HoraFecha AS DATE) BETWEEN '{FECHA_INICIO}' AND '{FECHA_FIN}'
      AND (m.Anulada IS NULL OR m.Anulada = 0)
    ORDER BY m.Desconectivo, m.HoraFecha
    """

    try:
        rows = execute_query('sigere', sql) or []
    except Exception as e:
        print(f"❌ Error: {e}")
        return

    # Simular herencia: copiar eventos de cada padre a sus hijos
    herencia_manual = {
        '6242': ['H1035', 'H1218', 'H3005'],
        'O471': ['H2620'],
        'O536': ['4707', 'H1035', 'H1218', 'H2620', 'H3005'],
    }

    eventos_por_desc = defaultdict(list)
    for r in rows:
        eventos_por_desc[r['Desconectivo']].append(dict(r, heredado_de=None))

    # Aplicar herencia (padres → hijos)
    for padre, hijos in herencia_manual.items():
        if padre in eventos_por_desc:
            for hijo in hijos:
                for ev in eventos_por_desc[padre]:
                    copia = dict(ev)
                    copia['heredado_de'] = padre
                    eventos_por_desc[hijo].append(copia)

    # Para cada hijo de Cueto: aplicar el algoritmo de emparejamiento
    print("=" * 100)
    for hijo in CODIGOS_CUETO:
        print(f"\n🔷 {hijo}")
        evs = sorted(eventos_por_desc.get(hijo, []), key=lambda x: x['HoraFecha'])

        # Agrupar por (Id_Bloque) → así lo hace el fix nuevo
        por_bloque = defaultdict(list)
        for ev in evs:
            por_bloque[ev['Id_Bloque']].append(ev)

        for bloque, evs_bloque in sorted(por_bloque.items()):
            evs_ord = sorted(evs_bloque, key=lambda x: x['HoraFecha'])

            # Algoritmo nuevo: última apertura dentro del bloque
            ultima_ap = None
            pares = []
            for ev in evs_ord:
                if ev['Accion'] == 1:
                    ultima_ap = ev
                elif ev['Accion'] == 2 and ultima_ap:
                    pares.append((ultima_ap, ev))
                    ultima_ap = None
            if ultima_ap:
                pares.append((ultima_ap, None))

            for ap, ci in pares:
                if ci:
                    t1, t2 = ap['HoraFecha'], ci['HoraFecha']
                    dur = (t2 - t1).total_seconds() / 60
                    origen = f" (heredado de {ap['heredado_de']})" if ap.get('heredado_de') else ""
                    print(f"   Bloque {bloque}: {t1} → {t2}  ({int(dur//60)}h {int(dur%60)}m){origen}")
                else:
                    origen = f" (heredado de {ap['heredado_de']})" if ap.get('heredado_de') else ""
                    print(f"   Bloque {bloque}: {ap['HoraFecha']} → ABIERTO{origen}")


# ─── MAIN ────────────────────────────────────────────────────────────
def main():
    print()
    titulo("🔍 DIAGNÓSTICO COMPLETO DE EVENTOS - SIGERE")
    print(f"  Rango: {FECHA_INICIO} a {FECHA_FIN}")
    print(f"  Circuitos Cueto: {', '.join(CODIGOS_CUETO)}")
    print(f"  Padres 33kV:     {', '.join(PADRES_CUETO)}")

    try:
        verificar_4707_evento_real()
        verificar_padres_cueto()
        detectar_cruces_id_bloque()
        buscar_evento_global()
        eventos_hijos_cueto()
        simular_algoritmo()

        print()
        titulo("✅ DIAGNÓSTICO COMPLETO")
        print("\nEnvía toda esta salida para analizarla.\n")

    except Exception as e:
        import traceback
        print(f"\n❌ ERROR FATAL: {e}")
        traceback.print_exc()


if __name__ == '__main__':
    main()