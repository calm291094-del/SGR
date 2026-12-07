# =============================================================================
# IMPORTACIONES Y MAPAS AUXILIARES (Del segundo snippet)
# =============================================================================
import re
import json
import logging


from io import BytesIO
from collections import defaultdict
from datetime import datetime, timedelta
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from apps.legacy.db_connections import execute_query
from django.http import HttpResponse, JsonResponse
from django.template.response import TemplateResponse
from django.core.mail import EmailMessage, get_connection
from django.conf import settings
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from time import sleep


from apps.ctos_info import (
    get_circuitos_13, get_circuitos_33,
    get_mapa_nombres_13, get_mapa_nombres_33,
    get_codigos_circuitos_13, get_herencia_interna, get_herencia_manual,
    get_mapa_municipio, get_indices_busqueda, get_orden_municipios,
    execute_with_retry, get_mapa_bloques,
    _identificar_municipio, _sumar_clientes_municipio,
    _obtener_mapa_herencia_inversa, _buscar_en_herencia_inversa,
    _obtener_y_procesar_vinculados, _limpiar_codigo,
    _buscar_clientes_para_codigo, _obtener_mapa_clientes,
    _obtener_mapa_clientes_ap, _obtener_padre_13kv,
    _obtener_clientes_subsistema_v2, _aplicar_herencia_eventos,
    _buscar_nombres_circuitos, _verificar_integridad_datos,
    _get_info_circuito, _filtrar_cerrados_por_malla,
    _filtrar_abiertos_por_malla, _procesar_cerrados_base,
    _aplicar_herencia_eventos,
    _emparejar_eventos_para_reporte,   # ← NUEVA
    get_codigos_33kv,
)

logger = logging.getLogger(__name__)


# =========================================================================
# NUEVO: TOP 10 CIRCUITOS ABIERTOS Y CERRADOS
# =========================================================================
@login_required
def apagon_dashboard(request):
    """
    Vista principal del módulo Apagon.
    - Detecta automáticamente si hay datos de "Hoy".
    - Si no, usa los datos del último día disponible.
    - Filtra por FechaInicio O FechaFin.
    - Cuenta Circuitos Únicos (DISTINCT).
    """
    
    # =========================================================================
    # CONSULTA MALLA SECCIONES (NUEVA LÓGICA PRINCIPAL)
    # =========================================================================
    malla_abiertos = 0  # Energizada = False
    malla_cerrados = 0  # Energizada = True
    clientes_malla_abiertos = 0  # NUEVO: Suma de clientes de los abiertos
    
    try:
        formatted_codes = ", ".join([f"'{c}'" for c in get_codigos_circuitos_13()])
        
        # -----------------------------------------------------------------
        # PASO 1: Contar abiertos y cerrados
        # -----------------------------------------------------------------
        query_malla = f"""
            SELECT Energizada, COUNT(*) as cantidad
            FROM MallaSecciones WITH (NOLOCK)
            WHERE Alimentador IN ({formatted_codes})
            GROUP BY Energizada
        """
        res_malla = execute_query('sigere', query_malla)
        
        for row in res_malla:
            val = row.get('Energizada')
            if val is False or val == 0 or (isinstance(val, str) and val.upper() == 'FALSE'):
                malla_abiertos += row.get('cantidad', 0)
            elif val is True or val == 1 or (isinstance(val, str) and val.upper() == 'TRUE'):
                malla_cerrados += row.get('cantidad', 0)

        # -----------------------------------------------------------------
        # PASO 2: Obtener los códigos de los ABIERTOS para buscar sus clientes
        # -----------------------------------------------------------------
        query_abiertos = f"""
            SELECT Alimentador
            FROM MallaSecciones WITH (NOLOCK)
            WHERE Alimentador IN ({formatted_codes})
              AND (Energizada = 0 OR Energizada = 'FALSE' OR Energizada IS NULL)
        """
        res_abiertos = execute_query('sigere', query_abiertos)
        
        # Extraer lista de códigos únicos abiertos
        codigos_abiertos = list(set([
            str(row.get('Alimentador')).strip().upper() 
            for row in res_abiertos 
            if row.get('Alimentador')
        ]))


        # -----------------------------------------------------------------
        # PASO 3 (NUEVO): Buscar clientes usando lógica de Subsistema
        # -----------------------------------------------------------------
        # Utilizamos la nueva función auxiliar que conecta:
        # Código -> DesconectivoSeccion -> Clientes_Totales_Subsistema
        
        if codigos_abiertos:
            try:
                # Llamamos a la función auxiliar creada en el Paso 1
                mapa_clientes_reales = _obtener_clientes_subsistema_v2(codigos_abiertos)
                
                # Sumamos los clientes encontrados para el total del Dashboard
                clientes_malla_abiertos = sum(mapa_clientes_reales.values())
                
                # (Opcional) Logging para ver qué tan buena es la detección
                encontrados = sum(1 for v in mapa_clientes_reales.values() if v > 0)
                logger.info(f"Dashboard Malla: {encontrados}/{len(codigos_abiertos)} códigos con clientes reales.")
                
            except Exception as e:
                logger.error(f"Error obteniendo clientes reales para Dashboard: {e}")
                clientes_malla_abiertos = 0 # Fallback a 0 si falla

    except Exception as e:
        logger.error(f"Error consultando MallaSecciones o Clientes: {e}")

    # Contexto base
    context = {
        'title': 'Monitor de Apagones y Deficiencias',
        'current_user': request.user,
        'stats_malla': {
            'abiertos': malla_abiertos,
            'cerrados': malla_cerrados,
            'clientes_abiertos': clientes_malla_abiertos,
        },
        'stats': {
            'total_municipios': len(get_orden_municipios()),  # dinámico, no hardcodeado
            'total_circuitos': 0,
            'total_interruptores': 0,
            'tiempo_promedio': 0,
            'distribucion_bloques': {},
            'top_municipios': [],
            'ultima_actualizacion': datetime.now().strftime('%H:%M:%S'),
            'total_deficit': 0
        },
        'chart_labels': json.dumps([]),
        'chart_data': json.dumps([]),
        'data_date': None,
        'is_today': False,
    }

    try:
        # =========================================================================
        # PASO 1: DETECTAR LA FECHA OBJETIVO (CORREGIDO: Manejo de Strings)
        # =========================================================================
        query_max_date = "SELECT MAX(FechaInicio) as max_fecha FROM dbo.AfectacionesLinea"
        res_max = execute_query('sigere', query_max_date)
        
        # Inicializamos con hoy por defecto
        last_db_date = datetime.now().date()
        
        if res_max and res_max[0].get('max_fecha'):
            raw_date = res_max[0]['max_fecha']
            
            # Si viene como STRING (el error que tenías), convertimos a objeto fecha
            if isinstance(raw_date, str):
                try:
                    # Intentar parsear formato estándar SQL Server (con microsegundos)
                    last_db_date = datetime.strptime(raw_date, '%Y-%m-%d %H:%M:%S.%f').date()
                except ValueError:
                    try:
                        # Si falla, intentar formato sin microsegundos
                        last_db_date = datetime.strptime(raw_date, '%Y-%m-%d %H:%M:%S').date()
                    except ValueError:
                        # Si falla todo, usar hoy
                        last_db_date = datetime.now().date()
            
            # Si ya viene como objeto DATETIME (lo ideal)
            elif isinstance(raw_date, datetime):
                last_db_date = raw_date.date()
        
        today = datetime.now().date()
        
        # Lógica de decisión
        if last_db_date >= today:
            target_date = today
            context['is_today'] = True
            context['date_label'] = "Datos en Tiempo Real"
        else:
            target_date = last_db_date
            context['is_today'] = False
            context['date_label'] = f"Datos del {target_date.strftime('%d/%m/%Y')}"
        
        context['data_date'] = target_date

        # Formatear la fecha para SQL (YYYY-MM-DD es seguro para SQL Server)
        target_date_str = target_date.strftime('%Y-%m-%d')

        # =========================================================================
        # PASO 2: DEFINIR EL FILTRO DE FECHA (Inicio O Fin)
        # =========================================================================
        date_filter = f"(CAST(FechaInicio AS DATE) = '{target_date_str}' OR CAST(FechaFin AS DATE) = '{target_date_str}')"

        # =========================================================================
        # PASO 3: GRÁFICO (SOLUCIÓN DEFINITIVA: Fecha Real para Circuitos Generales)
        # =========================================================================
        
        # 1. CORRECCIÓN CRÍTICA: USAR FECHA REAL DE HOY (No la global del dashboard)
        # -------------------------------------------------------------------------
        # El 'target_date' del dashboard depende de 'AfectacionesLinea'. Si esa tabla
        # está atrasada, el gráfico se corta. Para "Circuitos Generales" (Manipulaciones)
        # necesitamos SIEMPRE la fecha actual real del servidor.
        from datetime import timedelta # Asegúrate de tener esto importado arriba
        
        fecha_hoy_real = datetime.now().date() # <--- CLAVE: Forzamos hoy real
        fecha_inicio_rango = (fecha_hoy_real - timedelta(days=6)).strftime('%Y-%m-%d')
        fecha_fin_rango = fecha_hoy_real.strftime('%Y-%m-%d')

        # 2. CONSULTA SQL PARA CIRCUITOS GENERALES (Misma lógica que Vinculados)
        # -------------------------------------------------------------------------
        # Usamos BloquesManip y Manipulaciones (Accion 1 = Apertura)
        query_chart = f"""
            SELECT 
                CAST(m.HoraFecha AS DATE) as fecha, 
                COUNT(*) as total
            FROM dbo.BloquesManip b WITH (NOLOCK)
            INNER JOIN dbo.manipulaciones m WITH (NOLOCK) ON b.Id_Bloque = m.Id_Bloque
            WHERE b.Tipo = 13 
              AND m.Accion = 1  
              -- Filtramos usando las fechas reales calculadas arriba
              AND CAST(m.HoraFecha AS DATE) >= '{fecha_inicio_rango}'
              AND CAST(m.HoraFecha AS DATE) <= '{fecha_fin_rango}'
            GROUP BY CAST(m.HoraFecha AS DATE)
            ORDER BY fecha ASC
        """
        
        chart_data_raw = execute_query('sigere', query_chart)

        # 3. GENERAR LAS ETIQUETAS DE FECHA (Garantizado los últimos 7 días)
        # -------------------------------------------------------------------------
        fechas_grafico = []
        etiquetas_grafico = []
        datos_grafico = []
        
        # Creamos los 7 días en Python: Hoy, Ayer, -2, ... -6
        for i in range(6, -1, -1):
            fecha_calc = fecha_hoy_real - timedelta(days=i)
            fechas_grafico.append(fecha_calc)
            etiquetas_grafico.append(fecha_calc.strftime('%d/%m'))

        # 4. MAPEAR DATOS SQL A LAS FECHAS (Rellenando con 0 si faltan)
        # -------------------------------------------------------------------------
        # Convertimos el resultado de SQL en un diccionario rápido de búsqueda
        data_map = {}
        for row in chart_data_raw:
            fecha_obj = row['fecha']
            
            # Normalizamos la fecha para compararla con nuestra lista de Python
            if isinstance(fecha_obj, datetime):
                fecha_obj = fecha_obj.date()
            elif isinstance(fecha_obj, str):
                try:
                    fecha_obj = datetime.strptime(fecha_obj, '%Y-%m-%d').date()
                except ValueError:
                    continue # Ignorar formatos raros
            
            data_map[fecha_obj] = row['total']

        # 5. CONSTRUIR DATOS FINALES
        # -------------------------------------------------------------------------
        # Recorremos nuestra lista garantizada. Si hay dato en SQL, lo ponemos.
        # Si no hay dato (ej: domingo sin apagones), ponemos 0.
        for fecha in fechas_grafico:
            valor = data_map.get(fecha, 0) 
            datos_grafico.append(valor)

        # 6. ENVIAR AL TEMPLATE
        # -------------------------------------------------------------------------
        context['chart_labels'] = json.dumps(etiquetas_grafico)
        context['chart_data'] = json.dumps(datos_grafico)

        # =========================================================================
        # PASO 4: ESTADÍSTICAS
        # =========================================================================
        query_stats = f"""
            SELECT 
                COUNT(DISTINCT CodigoCircuito) as total_circuitos,
                COUNT(*) as total_interruptores,
                AVG(DATEDIFF(minute, FechaInicio, ISNULL(FechaFin, GETDATE()))) as tiempo_promedio_min
            FROM dbo.AfectacionesLinea
            WHERE {date_filter}
        """
        stats_raw = execute_query('sigere', query_stats)
        stats = stats_raw[0] if stats_raw else {}
        
        promedio_min = stats.get('tiempo_promedio_min', 0) or 0
        tiempo_promedio_horas = round(promedio_min / 60, 2) if promedio_min > 0 else 0

        # =========================================================================
        # PASO 5: DÉFICIT
        # =========================================================================
        query_deficit = f"""
            SELECT COUNT(*) as total_deficit
            FROM dbo.AfectacionesLinea
            WHERE FallaEn = 4 AND {date_filter}
        """
        deficit_raw = execute_query('sigere', query_deficit)
        total_deficit = deficit_raw[0]['total_deficit'] if deficit_raw else 0

        # =========================================================================
        # PASO 6: TOP MUNICIPIOS
        # =========================================================================
        query_top = f"""
            SELECT TOP 5 Instalacion as municipio, COUNT(*) as total
            FROM dbo.AfectacionesLinea
            WHERE {date_filter}
            GROUP BY Instalacion
            ORDER BY total DESC
        """
        top_municipios = execute_query('sigere', query_top) or []

        # =========================================================================
        # PASO 7: DISTRIBUCIÓN POR FALLAEN
        # =========================================================================
        query_dist = f"""
            SELECT FallaEn as bloque, COUNT(*) as cantidad
            FROM dbo.AfectacionesLinea
            WHERE {date_filter}
            GROUP BY FallaEn
        """
        dist_raw = execute_query('sigere', query_dist) or []
        distribucion_bloques = {row['bloque']: row['cantidad'] for row in dist_raw}

        context['stats'].update({
            'total_circuitos': stats.get('total_circuitos', 0),
            'total_interruptores': stats.get('total_interruptores', 0),
            'tiempo_promedio': tiempo_promedio_horas,
            'distribucion_bloques': distribucion_bloques,
            'top_municipios': top_municipios,
            'total_deficit': total_deficit
        })


        # =========================================================================
        # NUEVO: TOP 10 CIRCUITOS ABIERTOS Y CERRADOS
        # =========================================================================
        
        # --- OBTENER DATOS VINCULADOS BASE ---
        try:
            vinculados_raw = _obtener_y_procesar_vinculados(dias_atras=7)
        except Exception as e:
            logger.error(f"Error obteniendo vinculados base: {e}")
            vinculados_raw = [] # Fallback para evitar error en pantalla

        # --- LÓGICA PARA TOP 10 ABIERTOS (ORIGINAL FUNCIONAL) ---
        # Filtrar: Donde FECHA_A2 es None (Están abiertos)
        abiertos_lista = [row for row in vinculados_raw if row['FECHA_A2'] is None]
        
        # Ordenar: Por MIN_CONTINUO descendente (Los que llevan más tiempo apagados)
        abiertos_lista.sort(key=lambda x: x['MIN_CONTINUO'], reverse=True)
        
        # Tomar los primeros 10
        top_abiertos = abiertos_lista[:10]

        # --- LÓGICA PARA TOP 10 CERRADOS (NUEVA, 3 DÍAS Y ROJO) ---
        top_cerrados = [] # Inicializamos vacío por seguridad
        
        try:
            # 1. TRAER EVENTOS DE LOS ÚLTIMOS 3 DÍAS
            query_eventos_cerrados = """
                SELECT 
                    m.Desconectivo,
                    m.HoraFecha,
                    m.Accion
                FROM dbo.BloquesManip b WITH (NOLOCK)
                INNER JOIN dbo.manipulaciones m WITH (NOLOCK) ON b.Id_Bloque = m.Id_Bloque
                WHERE b.Tipo = 13 
                  AND m.Accion IN (1, 2)
                  AND CAST(m.HoraFecha AS DATE) >= DATEADD(day, -3, GETDATE())
                  AND (m.Anulada IS NULL OR m.Anulada = 0)
                  AND m.Desconectivo NOT LIKE 'MB%%'
                ORDER BY m.Desconectivo, m.HoraFecha ASC
            """
            
            eventos_raw = execute_query('sigere', query_eventos_cerrados)
            
            # 2. PROCESAR Y DETERMINAR ESTADO FINAL
            desc_eventos = {}
            for row in eventos_raw:
                desc = row.get('Desconectivo')
                if not desc: continue
                accion = row.get('Accion')
                fecha = row.get('HoraFecha')
                if desc not in desc_eventos:
                    desc_eventos[desc] = []
                desc_eventos[desc].append({'fecha': fecha, 'accion': accion})

                # =========================================================================
                # APLICAR HERENCIA ANTES DE CALCULAR TIEMPOS
                # =========================================================================
            desc_eventos = _aplicar_herencia_eventos(desc_eventos)

            cerrados_lista = []
            lista_desc_para_nombres = []
            
            for desc, lista_eventos in desc_eventos.items():
                ultimo_evento = lista_eventos[-1]
                
                # Solo cerrados (Último evento es A2)
                if ultimo_evento['accion'] == 2:
                    fecha_cierre = ultimo_evento['fecha']
                    fecha_apertura = None
                    
                    # Buscar apertura hacia atrás
                    for i in range(len(lista_eventos) - 2, -1, -1):
                        if lista_eventos[i]['accion'] == 1:
                            fecha_apertura = lista_eventos[i]['fecha']
                            break
                    
                    if fecha_apertura:
                        duracion_delta = fecha_cierre - fecha_apertura
                        servicio_delta = datetime.now() - fecha_cierre
                        duracion_min = int(duracion_delta.total_seconds() / 60)
                        servicio_min = int(servicio_delta.total_seconds() / 60)
                        
                        # Lógica de Color (Rojo si > 3h)
                        color_servicio = 'bg-danger text-white' if servicio_min >= 180 else 'bg-secondary'
                        
                        cerrados_lista.append({
                            'DESCONECTIVO': desc,
                            'NOMBRECIRCUITO': '(Pendiente)', # Se rellena abajo
                            'FECHA_A1': fecha_apertura,
                            'FECHA_A2': fecha_cierre,
                            'TIEMPO_CALCULADO': f"{duracion_min // 60:02d}:{duracion_min % 60:02d}",
                            'TIEMPO_SERVICIO': f"{servicio_min // 60:02d}:{servicio_min % 60:02d}",
                            'TIEMPO_CONTINUO': '---',
                            'BADGE_COLOR_SERVICIO': color_servicio, # Clave para el HTML
                            'MIN_SERVICIO': servicio_min
                        })
                        lista_desc_para_nombres.append(desc)

            # 3. BÚSQUEDA DE NOMBRES (Para corregir "Pendiente")
            if lista_desc_para_nombres:
                try:
                    lista_busqueda = []
                    for d in lista_desc_para_nombres:
                        d_str = str(d).strip()
                        lista_busqueda.append(f"'{d_str}'")
                        if d_str.upper().startswith('H'):
                            lista_busqueda.append(f"'{d_str[1:]}'")
                    
                    search_str = ",".join(list(set(lista_busqueda)))
                    
                    query_seccion = f"""
                        SELECT codigo, Circuito FROM dbo.DesconectivoSeccion WITH (NOLOCK)
                        WHERE codigo IN ({search_str})
                    """
                    res_seccion = execute_query('sigere', query_seccion)
                    
                    map_desc_to_circ = {}
                    codigos_circuito = set()
                    for r in res_seccion:
                        k = str(r.get('codigo')).strip().upper()
                        v = str(r.get('Circuito')).strip()
                        if k and v:
                            map_desc_to_circ[k] = v
                            codigos_circuito.add(v)
                    
                    map_nombres = {}
                    if codigos_circuito:
                        circ_str = ",".join([f"'{c}'" for c in codigos_circuito])
                        
                        # Primarios
                        query_primarios = f"""
                            SELECT CodigoCircuito, NombreAntiguo FROM dbo.CircuitosPrimarios WITH (NOLOCK)
                            WHERE CodigoCircuito IN ({circ_str})
                        """
                        res_primarios = execute_query('sigere', query_primarios)
                        for r in res_primarios:
                            map_nombres[str(r.get('CodigoCircuito')).strip().upper()] = str(r.get('NombreAntiguo')).strip()
                            
                        # Subtransmision
                        query_sub = f"""
                            SELECT CodigoCircuito, NombreCircuito FROM CircuitosSubtransmision WITH (NOLOCK)
                            WHERE CodigoCircuito IN ({circ_str})
                        """
                        res_sub = execute_query('sigere', query_sub)
                        for r in res_sub:
                            map_nombres[str(r.get('CodigoCircuito')).strip().upper()] = str(r.get('NombreCircuito')).strip()

                    # =====================================================================
                    # ASIGNAR (AQUÍ ESTÁ EL CAMBIO IMPORTANTE PARA O536 Y 4455)
                    # =====================================================================
                    for row in cerrados_lista:
                        desc = str(row['DESCONECTIVO']).strip().upper()
                        codigo_circ = None

                        # LÓGICA ROBUSTA COPIADA DE LA FUNCIÓN AUXILIAR
                        # 1. Intento directo
                        codigo_circ = map_desc_to_circ.get(desc)
                        
                        # 2. Intento quitando 'O' inicial si parece número (O536 -> 536)
                        if not codigo_circ and desc.startswith('O') and desc[1:].isdigit():
                            codigo_circ = map_desc_to_circ.get(desc[1:])
                        
                        # 3. Intento quitando 'H' inicial
                        if not codigo_circ and desc.startswith('H'):
                            codigo_circ = map_desc_to_circ.get(desc[1:])

                        # 4. Intento si empieza con '0' (probando con 'O')
                        if not codigo_circ and desc.startswith('0') and len(desc) > 1:
                            codigo_circ = map_desc_to_circ.get(f"O{desc[1:]}")

                        if codigo_circ:
                            nombre = map_nombres.get(codigo_circ.strip().upper())
                            row['NOMBRECIRCUITO'] = nombre if nombre else f"COD: {codigo_circ}"
                        else:
                            row['NOMBRECIRCUITO'] = f"DESC: {desc}"
                            
                except Exception as e:
                    logger.error(f"Error nombres dashboard cerrados: {e}")

            # 4. ORDENAR Y TOP 10
            cerrados_lista.sort(key=lambda x: x['MIN_SERVICIO'], reverse=True)

            # =====================================================================
            # FILTRO: Ocultar si Energizada es False en MallaSecciones
            # =====================================================================
            cerrados_lista = _filtrar_cerrados_por_malla(cerrados_lista)

            top_cerrados = cerrados_lista[:10]

        except Exception as e:
            logger.error(f"Error calculando top cerrados: {e}")
            top_cerrados = [] # Si falla, lista vacía para que la página no se rompa


        # =========================================================================
        # NUEVO: ESTADÍSTICAS GENERALES DE VINCULADOS
        # =========================================================================
        vinculados_raw = []
        # Aseguramos tener los datos de los últimos 7 días
        if 'vinculados_raw' not in locals():
            vinculados_raw = _obtener_y_procesar_vinculados(dias_atras=7)

        # 1. Total de Registros
        total_vinculados = len(vinculados_raw)

        # 2. Identificar ABIERTOS
        abiertos_list = [r for r in vinculados_raw if r['FECHA_A2'] is None]
        
        # -------------------------------------------------------------------------
        # NUEVO: CÁLCULO DE CLIENTES TOTALES AFECTADOS EN CIRCUITOS ABIERTOS
        # -------------------------------------------------------------------------
        # Sumamos la columna 'CLIENTES_AFECTADOS' de todos los circuitos que 
        # actualmente están abiertos (FECHA_A2 es None).
        total_clientes_abiertos = 0
        if abiertos_list:
            # Usamos .get('CLIENTES_AFECTADOS', 0) por seguridad, si por alguna razón
            # viene None o no existe, suma 0 en lugar de dar error.
            total_clientes_abiertos = sum(row.get('CLIENTES_AFECTADOS', 0) for row in abiertos_list)
        
        # -------------------------------------------------------------------------
        # CAMBIO CLAVE AQUÍ: Cálculo de Únicos
        # -------------------------------------------------------------------------
        
        # A. Obtener TODOS los Desconectivos únicos que aparecieron en los últimos 7 días
        todos_desc_unicos = set()
        for row in vinculados_raw:
            if row.get('DESCONECTIVO'):
                todos_desc_unicos.add(row['DESCONECTIVO'])

        # B. Obtener los Desconectivos únicos que están ABIERTOS actualmente
        abiertos_desc_unicos = set()
        for row in abiertos_list:
            if row.get('DESCONECTIVO'):
                abiertos_desc_unicos.add(row['DESCONECTIVO'])

        # C. Calcular CERRADOS
        cerrados_desc_unicos = todos_desc_unicos - abiertos_desc_unicos
        total_cerrados_unicos = len(cerrados_desc_unicos)

        # 3. Calcular Promedio de tiempo de los ABIERTOS
        promedio_abiertos_horas = 0
        if abiertos_list:
            total_minutos_abiertos = sum(r['MIN_CONTINUO'] for r in abiertos_list)
            promedio_abiertos_horas = round(total_minutos_abiertos / len(abiertos_list) / 60, 2)

        # Guardamos en el contexto
        context['stats_vinculados'] = {
            'total': total_vinculados,
            'abiertos': len(abiertos_list), 
            'cerrados': total_cerrados_unicos,
            'promedio_abiertos': promedio_abiertos_horas,
            # <--- AGREGAMOS ESTA NUEVA LÍNEA
            'total_clientes_abiertos': total_clientes_abiertos 
        }
        context['top_abiertos'] = top_abiertos
        context['top_cerrados'] = top_cerrados

    except Exception as e:
        logger.error(f"Error en Apagon Dashboard: {e}")
        context['error_message'] = (
            f"<div class='alert alert-danger'>"
            f"<strong>Error de Base de Datos:</strong> {str(e)}"
            f"</div>"
        )

    return render(request, 'apagon/index.html', context)


# =============================================================================
# VISTA: API DE MUNICIPIOS (Para arreglar el error 404)
# =============================================================================
@login_required
def api_municipios_oficiales(request):
    """
    Retorna una lista de municipios para el dashboard.
    Como el template JS espera una lista para contar los elementos,
    devolvemos una lista de diccionarios (aunque sea dummy data).
    """
    municipios_holguin = [
        {"id": 1, "nombre": "Holguín"},
        {"id": 2, "nombre": "Gibara"},
        {"id": 3, "nombre": "Banes"},
        {"id": 4, "nombre": "Antilla"},
        {"id": 5, "nombre": "Mayarí"},
        {"id": 6, "nombre": "Sagua de Tánamo"},
        {"id": 7, "nombre": "Moa"},
        {"id": 8, "nombre": "Baracoa"},
        {"id": 9, "nombre": "Cueto"},
        {"id": 10, "nombre": "Frank País"},
        {"id": 11, "nombre": "Jardines"},
        {"id": 12, "nombre": "Calixto García"},
        {"id": 13, "nombre": "Urbano Noris"},
        {"id": 14, "nombre": "Cacocum"},
    ]
    
    return JsonResponse(municipios_holguin, safe=False)


# =============================================================================
# VISTA: TABLA APAGON (Del paso anterior)
# =============================================================================

@login_required
def ver_tabla_apagon(request):
    """
    Vista: Tabla completa de Afectaciones de Línea.
    CORRECCIÓN: Envía 'data' directamente al template (no solo JSON).
    """
    try:
        query = """
        SELECT TOP 4000
            Instalacion, FechaInicio, FechaFin, FallaEn, Fallada,
            CodigoCircuito, Causa, Consumidores, Observaciones, Fase
        FROM dbo.AfectacionesLinea WITH (NOLOCK)
        ORDER BY FechaInicio DESC
        """
        data = execute_query('sigere', query)
        logger.info(f"✅ Tabla apagon: {len(data)} registros cargados")
    except Exception as e:
        logger.error(f"❌ Error cargando tabla apagon: {e}")
        data = []
    
    context = {
        'title': 'Listado Completo de Afectaciones',
        'data': data,                    # ✅ CORREGIDO: Envía 'data' directo
        'data_json': json.dumps(data, default=str),  # ✅ Mantiene JSON para DataTables
        'total': len(data)
    }
    return render(request, 'apagon/tabla.html', context)



# =============================================================================
# VISTAS GENÉRICAS DINÁMICAS (Para Bloques y Manipulaciones)
# =============================================================================
@login_required
def ver_tabla_generica(request, table_name, title):
    """
    Vista genérica que muestra cualquier tabla legada con columnas dinámicas.
    """
    try:
        # Traemos los últimos 1000 registros para no sobrecargar
        query = f"SELECT TOP 1000 * FROM {table_name} ORDER BY 1 DESC"
        data = execute_query('sigere', query)
        
        # Detectar columnas dinámicamente desde la primera fila de datos
        columns = []
        if data:
            columns = list(data[0].keys())
            
    except Exception as e:
        logger.error(f"Error cargando tabla {table_name}: {e}")
        data = []
        columns = []
    
    context = {
        'title': title,
        'data': data,
        'columns': columns,
        'total': len(data),
        'table_name': table_name
    }
    return render(request, 'apagon/tabla_generica.html', context)

@login_required
def ver_bloques(request):
    """
    Vista específica para Bloques de Manipulación.
    FILTRADO: Solo muestra registros donde Tipo = 13.
    """
    try:
        # Consulta SQL con el filtro específico
        # Traemos los últimos 1000 registros que cumplan la condición
        query = "SELECT TOP 1000 * FROM dbo.BloquesManip WHERE Tipo = 13 ORDER BY Fecha DESC"
        
        data = execute_query('sigere', query)
        
        # Detectar columnas dinámicamente (igual que en la genérica)
        columns = []
        if data:
            columns = list(data[0].keys())
            
    except Exception as e:
        logger.error(f"Error cargando Bloques (Tipo 13): {e}")
        data = []
        columns = []
    
    context = {
        'title': '🧱 Gestión de Bloques (Tipo 13)', # Título actualizado
        'data': data,
        'columns': columns,
        'total': len(data),
        'table_name': 'dbo.BloquesManip (Filtro: Tipo = 13)' # Indicador en el pie de página
    }
    
    # Reutilizamos la misma plantilla genérica, que se adaptará a los datos filtrados
    return render(request, 'apagon/tabla_generica.html', context)

@login_required
def ver_manipulaciones(request):
    """Vista específica para Manipulaciones."""
    return ver_tabla_generica(request, 'dbo.manipulaciones', '⚙️ Registro de Manipulaciones')


# =============================================================================
# VISTA: BLOQUES VINCULADOS (ACTUALIZADA PARA USAR FUNCIÓN AUXILIAR)
# =============================================================================
@login_required
def ver_bloques_vinculados(request):
    """
    Vista Vinculada.
    - Reutiliza la lógica de cálculo y búsqueda de nombres de la función auxiliar.
    - Aplica el ordenamiento específico: Abiertos primero, luego Cerrados.
    """
    try:
        # 1. Llamamos a la función auxiliar que ya:
        #    - Hace la consulta SQL.
        #    - Calcula los tiempos.
        #    - **BUSCA LOS NOMBRES DE LOS CIRCUITOS**.
        data = _obtener_y_procesar_vinculados(dias_atras=7)

        # 2. Aplicamos el ordenamiento específico requerido para esta vista:
        #    Primero Abiertos (FECHA_A2 es None), luego Cerrados.
        #    Dentro de cada grupo, ordenar por fecha A1 descendente (más reciente arriba).
        data.sort(key=lambda x: (
            x['FECHA_A2'] is not None,  # False (Abierto) va antes que True (Cerrado)
            -x['FECHA_A1'].timestamp() if x['FECHA_A1'] else 0
        ))

    except Exception as e:
        logger.error(f"Error en vista vinculada: {e}")
        data = []

    context = {
        'title': '🔗 Circuitos Generales',
        'data': data,
        'total': len(data),
        'filter_date': 'Últimos 7 días'
    }
    
    return render(request, 'apagon/tabla_vinculada.html', context)



# =============================================================================
# VISTA 1: CIRCUITOS ABIERTOS — FUENTE ÚNICA
# =============================================================================
@login_required
def circuitos_abiertos(request):
    """Circuitos abiertos (fuente única: get_circuitos_abiertos_cerrados)."""
    from apps.ctos_info import get_circuitos_abiertos_cerrados

    try:
        abiertos, _ = get_circuitos_abiertos_cerrados(dias_atras=7)
    except Exception as e:
        logger.error(f"Error circuitos abiertos: {e}")
        abiertos = []

    context = {
        'title': '🔴 Circuitos Abiertos',
        'data': abiertos,
        'total': len(abiertos),
        'filter_date': 'Últimos 7 días — fuente única (vinculados + malla)',
    }
    return render(request, 'apagon/tabla_vinculada.html', context)


# =============================================================================
# VISTA 2: CIRCUITOS CERRADOS — FUENTE ÚNICA
# =============================================================================
@login_required
def circuitos_cerrados(request):
    """Circuitos cerrados (fuente única: get_circuitos_abiertos_cerrados)."""
    from apps.ctos_info import get_circuitos_abiertos_cerrados

    try:
        _, cerrados = get_circuitos_abiertos_cerrados(dias_atras=3)
    except Exception as e:
        logger.error(f"Error circuitos cerrados: {e}")
        cerrados = []

    context = {
        'title': '🟢 Circuitos Cerrados',
        'data': cerrados,
        'total': len(cerrados),
        'filter_date': 'Últimos 3 días — fuente única (vinculados + malla)',
    }
    return render(request, 'apagon/tabla_vinculada.html', context)


# =============================================================================
# VISTA: REPORTE COMPARATIVO (Abiertos vs Cerrados)
# =============================================================================
@login_required
def reporte_comparativo_circuitos(request):
    """
    Reporte Comparativo Abiertos vs Cerrados.
    Usa FUENTE ÚNICA `get_circuitos_abiertos_cerrados()`.
    """
    from apps.ctos_info import get_circuitos_abiertos_cerrados
    import json

    def _calc_stats(lista, key_time):
        if not lista:
            return {
                'total_clientes': 0, 'cantidad': 0,
                'tiempo_promedio_str': '00:00', 'tiempo_maximo_str': '00:00',
                'tiempo_acumulado_hrs': 0, 'top_circuito': '---',
                'chart_data': json.dumps([]), 'chart_labels': json.dumps([]),
            }

        total_clientes = sum(r.get('CLIENTES_AFECTADOS', 0) or 0 for r in lista)
        cantidad = len(lista)
        tiempos = [r.get(key_time, 0) or 0 for r in lista]
        total_minutos = sum(tiempos)

        avg_min = total_minutos / cantidad if cantidad else 0
        max_min = max(tiempos) if tiempos else 0
        # Formato para soportar mas de 24 horas
        avg_str = f"{int(avg_min // 60):02d}:{int(avg_min % 60):02d}"
        max_str = f"{int(max_min // 60):02d}:{int(max_min % 60):02d}"

        top = sorted(lista, key=lambda x: x.get(key_time, 0) or 0, reverse=True)[:15]
        
        return {
            'total_clientes': total_clientes,
            'cantidad': cantidad,
            'tiempo_promedio_str': avg_str,
            'tiempo_maximo_str': max_str,
            'tiempo_acumulado_hrs': round(total_minutos / 60, 1),
            'top_circuito': top[0].get('NOMBRECIRCUITO', '---') if top else '---',
            'chart_data': json.dumps([r.get(key_time, 0) or 0 for r in top]),
            'chart_labels': json.dumps([r.get('NOMBRECIRCUITO', '?') for r in top]),
        }

    try:
        abiertos_lista, cerrados_lista = get_circuitos_abiertos_cerrados(dias_atras=7)
        # Solo cerrados recientes (≤ 3 días de servicio)
        cerrados_lista = [
            r for r in cerrados_lista
            if 0 <= r.get('MIN_SERVICIO', 0) <= 3 * 24 * 60
        ]
    except Exception as e:
        logger.error(f"Error comparativo: {e}")
        abiertos_lista, cerrados_lista = [], []

    stats_abiertos = _calc_stats(abiertos_lista, 'MIN_CONTINUO')
    stats_cerrados = _calc_stats(cerrados_lista, 'MIN_SERVICIO')

    context = {
        'title': '📊 Reporte Comparativo: Abiertos vs Cerrados',
        'abiertos': abiertos_lista,
        'cerrados': cerrados_lista,
        'stats_abiertos': stats_abiertos,
        'stats_cerrados': stats_cerrados,
        'total_abiertos': len(abiertos_lista),
        'total_cerrados': len(cerrados_lista),
        'filter_date': 'Abiertos: últimos 7 días | Cerrados: últimos 3 días',
    }
    return TemplateResponse(request, 'apagon/reporte_comparativo.html', context)




# =============================================================================
# VISTA: CIRCUITOS POR BLOQUES (CORREGIDO SEGURIDAD DE TIPOS)
# =============================================================================
@login_required
def ctos_por_bloques(request):
    """
    Circuitos por Bloques (1 y 2).
    FUENTE ÚNICA: lectura desde `BloqueAsignacion` en SQLite.
    Si se modifica un bloque en el admin, esta vista se actualiza sola.
    """
    from datetime import timedelta
    from apps.legacy.models import BloqueAsignacion

    # ─────────────────────────────────────────────────────────────
    # 1. LEER BLOQUES DESDE LA BD (en lugar de listas estáticas)
    # ─────────────────────────────────────────────────────────────
    qs_b1 = BloqueAsignacion.objects.filter(bloque=1).order_by('nombre_original')
    qs_b2 = BloqueAsignacion.objects.filter(bloque=2).order_by('nombre_original')

    static_b1 = [
        [b.nombre_original, b.codigo, f"Bloque {b.bloque}"]
        for b in qs_b1
        if not str(b.codigo or '').upper().startswith('MB')
    ]
    static_b2 = [
        [b.nombre_original, b.codigo, f"Bloque {b.bloque}"]
        for b in qs_b2
        if not str(b.codigo or '').upper().startswith('MB')
    ]

    logger.info(
        f"📦 Bloques desde SQLite: {len(static_b1)} circuitos B1, "
        f"{len(static_b2)} circuitos B2"
    )

    # -------------------------------------------------------------------------
    # 2. OBTENER DATOS DINÁMICOS (Circuitos Generales)
    # -------------------------------------------------------------------------
    query_eventos = """
        SELECT 
            m.Desconectivo,
            m.HoraFecha,
            m.Accion
        FROM dbo.BloquesManip b WITH (NOLOCK)
        INNER JOIN dbo.manipulaciones m WITH (NOLOCK) ON b.Id_Bloque = m.Id_Bloque
        WHERE b.Tipo = 13 
          AND m.Accion IN (1, 2)
          AND CAST(m.HoraFecha AS DATE) >= DATEADD(day, -14, GETDATE())
          AND (m.Anulada IS NULL OR m.Anulada = 0)
        ORDER BY m.Desconectivo, m.HoraFecha ASC
    """
    
    eventos_raw = execute_query('sigere', query_eventos)
    
    # -------------------------------------------------------------------------
    # 3. PROCESAR DATOS: MAPA DE ESTADO ACTUAL POR DESC
    # -------------------------------------------------------------------------
    eventos_por_desc = {}
    lista_desc_unica = []

    for row in eventos_raw:
        desc = row.get('Desconectivo')
        if not desc: continue
        
        accion = row.get('Accion')
        fecha = row.get('HoraFecha')
        
        if desc not in eventos_por_desc:
            eventos_por_desc[desc] = []
            lista_desc_unica.append(desc)
            
        eventos_por_desc[desc].append({
            'fecha': fecha,
            'accion': accion
        })
        
        # Ordenar cronológicamente por cada desc para asegurar lógica correcta
        for desc in eventos_por_desc:
            eventos_por_desc[desc].sort(key=lambda x: x['fecha'])

    # -------------------------------------------------------------------------
    # 4. FUNCIÓN AUXILIAR PARA OBTENER ESTADO DE UN DESC
    # -------------------------------------------------------------------------
    def obtener_estado_desconectivo(lista_eventos):
        if not lista_eventos:
            return None 
            
        ultimo = lista_eventos[-1]
        
        fecha_a1 = None
        fecha_a2 = None
        
        if ultimo['accion'] == 2:
            # Si está cerrado, buscamos la apertura anterior hacia atrás
            for i in range(len(lista_eventos) - 2, -1, -1):
                if lista_eventos[i]['accion'] == 1:
                    fecha_a1 = lista_eventos[i]['fecha']
                    break
            fecha_a2 = ultimo['fecha']
        elif ultimo['accion'] == 1:
            # Si está abierto, este es la apertura
            fecha_a1 = ultimo['fecha']
            fecha_a2 = None
        
        return {
            'fecha_a1': fecha_a1,
            'fecha_a2': fecha_a2,
            'ultimo_accion': ultimo['accion']
        }

    # -------------------------------------------------------------------------
    # 5. MEZCLAR DATOS ESTÁTICOS CON DINÁMICOS
    # -------------------------------------------------------------------------
    
    # Diccionario rápido para buscar datos dinámicos
    estado_map = {}
    for desc in lista_desc_unica:
        estado_map[desc] = obtener_estado_desconectivo(eventos_por_desc[desc])

    # Lista para buscar nombres (optimización)
    desc_buscar_nombres = list(estado_map.keys())

    # Búsqueda de Nombres de Circuitos (Reutilizando lógica de reporte comparativo)
    if desc_buscar_nombres:
        try:
            lista_busqueda = []
            for d in desc_buscar_nombres:
                d_str = str(d).strip()
                lista_busqueda.append(f"'{d_str}'")
                if d_str.upper().startswith('H'):
                    lista_busqueda.append(f"'{d_str[1:]}'")
            search_str = ",".join(list(set(lista_busqueda)))
            
            query_seccion = f"""
                SELECT codigo, Circuito FROM dbo.DesconectivoSeccion WITH (NOLOCK)
                WHERE codigo IN ({search_str})
            """
            res_seccion = execute_query('sigere', query_seccion)
            
            map_desc_to_circ = {}
            codigos_circuito = set()
            for r in res_seccion:
                k = str(r.get('codigo')).strip().upper()
                v = str(r.get('Circuito')).strip()
                if k and v:
                    map_desc_to_circ[k] = v
                    codigos_circuito.add(v)
            
            map_nombres = {}
            if codigos_circuito:
                circ_str = ",".join([f"'{c}'" for c in codigos_circuito])
                
                query_primarios = f"""
                    SELECT CodigoCircuito, NombreAntiguo FROM dbo.CircuitosPrimarios WITH (NOLOCK)
                    WHERE CodigoCircuito IN ({circ_str})
                """
                res_primarios = execute_query('sigere', query_primarios)
                for r in res_primarios:
                    map_nombres[str(r.get('CodigoCircuito')).strip().upper()] = str(r.get('NombreAntiguo')).strip()
                    
                query_sub = f"""
                    SELECT CodigoCircuito, NombreCircuito FROM CircuitosSubtransmision WITH (NOLOCK)
                    WHERE CodigoCircuito IN ({circ_str})
                """
                res_sub = execute_query('sigere', query_sub)
                for r in res_sub:
                    map_nombres[str(r.get('CodigoCircuito')).strip().upper()] = str(r.get('NombreCircuito')).strip()
            
            # Asignar nombres al mapa de estado
            for desc, estado in estado_map.items():
                codigo_circ = map_desc_to_circ.get(desc) or map_desc_to_circ.get(desc[1:]) if desc.startswith('H') else None
                if codigo_circ:
                    nombre = map_nombres.get(codigo_circ.strip().upper())
                    estado['nombre_circuito'] = nombre if nombre else f"COD: {codigo_circ}"
                else:
                    estado['nombre_circuito'] = f"DESC: {desc}"
                    
        except Exception as e:
            logger.error(f"Error nombres en ctos_por_bloques: {e}")

    # -------------------------------------------------------------------------
    # 6. CONSTRUIR TABLAS FINALES
    # -------------------------------------------------------------------------
    now = datetime.now() # Usar variable local para evitar referencias al método

    def construir_tabla_datos(lista_estatica, clientes_map):
        tabla_final = []
        
        for row_estatica in lista_estatica:
            nombre_cto, desc_str, bloque = row_estatica
            
            # Buscar estado dinámico
            estado = estado_map.get(desc_str)
            
            # Valores por defecto si no hay datos dinámicos
            nombre_circuito = estado['nombre_circuito'] if estado and 'nombre_circuito' in estado else nombre_cto
            fecha_a1 = "---"
            fecha_a2 = ""
            fecha_a2_str = "---"
            tiempo_calc = "---"
            tiempo_serv = "---"
            tiempo_cont = "---"
            # Buscamos la cantidad de clientes en el mapa que pasamos, si no está devuelve 0
            clientes = clientes_map.get(desc_str, 0)
            
            color_estado = "bg-secondary"

            if estado:
                # --- VALIDAR TIPOS DE DATOS ANTES DE CALCULAR ---
                fecha_a1_obj = estado.get('fecha_a1')
                fecha_a2_obj = estado.get('fecha_a2')

                # --- LÓGICA DE TIEMPO CALCULADO (Duración: A2 - A1) ---
                # Solo si tenemos ambas fechas válidas
                if fecha_a1_obj and fecha_a2_obj:
                    if isinstance(fecha_a1_obj, datetime) and isinstance(fecha_a2_obj, datetime):
                        dur_delta = fecha_a2_obj - fecha_a1_obj
                        
                        # FORMA SEGURA DE CALCULAR MINUTOS (CORRECCIÓN DEL ERROR)
                        # 1. Obtener segundos como entero
                        segundos_calc = dur_delta.total_seconds()
                        # 2. Dividir por 60
                        minutos_calc = int(segundos_calc / 60)
                        
                        tiempo_calc = f"{minutos_calc // 60:02d}:{minutos_calc % 60:02d}"
                        color_estado = "bg-secondary"
                    else:
                        tiempo_calc = "---"

                # --- LÓGICA DE TIEMPO SERVICIO (Now - A2) ---
                if fecha_a2_obj and isinstance(fecha_a2_obj, datetime):
                    serv_delta = now - fecha_a2_obj
                    
                    # FORMA SEGURA DE CALCULAR MINUTOS (CORRECCIÓN DEL ERROR)
                    segundos_serv = serv_delta.total_seconds()
                    minutos_serv = int(segundos_serv / 60)
                    tiempo_serv = f"{minutos_serv // 60:02d}:{minutos_serv % 60:02d}" # Formato HH:MM
                    
                # --- LÓGICA DE TIEMPO CONTINUO (Now - A1) ---
                if fecha_a1_obj and not fecha_a2_obj:
                    cont_delta = now - fecha_a1_obj
                    
                    # FORMA SEGURA DE CALCULAR MINUTOS (CORRECCIÓN DEL ERROR)
                    segundos_cont = cont_delta.total_seconds()
                    minutos_cont = int(segundos_cont / 60)
                    tiempo_cont = f"{minutos_cont // 60: 02d}:{minutos_cont % 60:02d}"
                    color_estado = "bg-danger" # Rojo si está abierto

            tabla_final.append({
                'circuito': nombre_cto,
                'desconectivo': desc_str,
                'bloque': bloque,
                'nombre_real': estado['nombre_circuito'] if estado and 'nombre_circuito' in estado else nombre_cto,
                'fecha_a1': fecha_a1_obj.strftime('%d/%m %H:%M') if fecha_a1_obj else fecha_a1,
                'fecha_a2': fecha_a2_obj.strftime('%d/%m %H:%M') if fecha_a2_obj else fecha_a2_str,
                'tiempo': tiempo_calc,
                'tiempo_servicio': tiempo_serv,
                'tiempo_continuo': tiempo_cont,
                'clientes': clientes,
                'color_estado': color_estado 
            })
            
        return tabla_final

    # FILTRO: Excluir los que empiezan con MB de las listas estáticas
    # (El índice 1 de la lista estática es el Desconectivo)
    static_b1_filtrada = [x for x in static_b1 if not str(x[1]).upper().startswith('MB')]
    static_b2_filtrada = [x for x in static_b2 if not str(x[1]).upper().startswith('MB')]


    # =========================================================================
    # NUEVO: BÚSQUEDA DE CLIENTES PARA CIRCUITOS POR BLOQUES
    # =========================================================================
    try:
        # Creamos una lista única con todos los DESC de ambos bloques para evitar consultas repetidas
        lista_desc_busqueda = [x[1] for x in static_b1_filtrada] + [x[1] for x in static_b2_filtrada]
        lista_desc_unica = list(set([str(d).strip().upper() for d in lista_desc_busqueda if d]))

        mapa_clientes_bloques = {}
        
        # Recorremos cada desconectivo para buscar sus clientes en ap_circuitos
        for desc in lista_desc_unica:
            search_terms = []
            # Generamos variantes (con y sin H)
            if desc.startswith('H'):
                search_terms.append(desc)
                search_terms.append(desc[1:])
            else:
                search_terms.append(desc)
                search_terms.append(f"H{desc}")

            # FASE 1: Buscar coincidencia directa en CircuitoP
            condiciones_p = " OR ".join([f"CircuitoP LIKE '%{term}%'" for term in search_terms])
            query_p = f"""
                SELECT TOP 1 Clientes
                FROM dbo.ap_circuitos WITH (NOLOCK)
                WHERE {condiciones_p}
            """
            res_p = execute_query('sigere', query_p)
            clientes_totales = 0
            
            if res_p and res_p[0].get('Clientes') is not None:
                clientes_totales = res_p[0]['Clientes']
            else:
                # FASE 2: Si no hay directo, sumar los encontrados en Circuito33 (desagregado)
                condiciones_33 = " OR ".join([f"Circuito33 LIKE '%{term}%'" for term in search_terms])
                query_33 = f"""
                    SELECT SUM(Clientes) as suma_clientes
                    FROM dbo.ap_circuitos WITH (NOLOCK)
                    WHERE {condiciones_33}
                """
                res_33 = execute_query('sigere', query_33)
                if res_33 and res_33[0].get('suma_clientes') is not None:
                    clientes_totales = res_33[0]['suma_clientes']

            # Guardamos en el mapa usando el DESC limpio como clave
            mapa_clientes_bloques[desc] = clientes_totales

    except Exception as e:
        logger.error(f"Error buscando clientes en bloques: {e}")
        mapa_clientes_bloques = {} # Si falla, dejamos el mapa vacío para que no rompa la página


    # Usamos las listas FILTRADAS para construir la tabla
    data_b1 = construir_tabla_datos(static_b1_filtrada, mapa_clientes_bloques)
    data_b2 = construir_tabla_datos(static_b2_filtrada, mapa_clientes_bloques)

    context = {
        'title': '🔌 Circuitos por Bloques (Bloque 1 y Bloque 2)',
        'data_b1': data_b1,
        'data_b2': data_b2,
        'total_b1': len(data_b1),
        'total_b2': len(data_b2)
    }

    return render(request, 'apagon/ctos_por_bloques.html', context)



# =============================================================================
# VISTA: REPORTE COMPARATIVO UBICACIÓN (Ciudad vs Fuera) - CORREGIDO Y LIMPIO
# =============================================================================
@login_required
def reporte_comparativo_ubicacion(request):
    """
    Reporte comparativo Ciudad vs Fuera.
    CORRECCIONES:
    1. No deduplicar (ya lo hace _obtener_y_procesar_vinculados)
    2. Filtrar tiempos negativos
    3. Usar clasificación correcta basada en es_abierto
    4. Ordenamiento correcto
    """
    # -------------------------------------------------------------------------
    # FUNCIÓN INTERNA AUXILIAR PARA ESTADÍSTICAS
    # -------------------------------------------------------------------------
    def _calc_stats_ubicacion(lista, key_tiempo):
        if not lista:
            return {'total_clientes': 0, 'cantidad': 0, 'tiempo_promedio_str': '00:00', 
                    'top_circuito': '---', 'chart_data': [], 'chart_labels': []}
        
        total_cli = sum(r.get('CLIENTES_AFECTADOS', 0) for r in lista)
        cant = len(lista)
        tiempos = [r.get(key_tiempo, 0) for r in lista if r.get(key_tiempo, 0) >= 0]
        
        if cant > 0 and tiempos:
            avg_min = sum(tiempos) / len(tiempos)
        else:
            avg_min = 0
            
        prom_str = f"{int(avg_min // 60):02d}:{int(avg_min % 60):02d}"
        
        # Ordenar localmente para sacar el Top
        top = sorted(lista, key=lambda x: x.get(key_tiempo, 0), reverse=True)[:10]
        
        return {
            'total_clientes': total_cli,
            'cantidad': cant,
            'tiempo_promedio_str': prom_str,
            'top_circuito': top[0]['NOMBRECIRCUITO'] if top else '---',
            'chart_data': [r.get(key_tiempo, 0) for r in top],
            'chart_labels': [r['NOMBRECIRCUITO'][:10] + '..' for r in top]
        }

    # -------------------------------------------------------------------------
    # 0. DEFINICIÓN DE CIUDAD (Filtro de Ubicación)
    # -------------------------------------------------------------------------
    FILTRO_CIUDAD_CODIGOS = {
        '4230',  '4235',  '4240',  'H980',  
        'H2005', 'H2010', 'H2015', 'H2020', 
        'H2025', 'H2030', 'H3720', 'H3770', 
        'H3845', 'H3840', 'H3775', 'H3725',
        'H1755'
    }
    set_ciudad = set(FILTRO_CIUDAD_CODIGOS)

    # -------------------------------------------------------------------------
    # 1. OBTENCIÓN DE DATOS (SIN DEDUPLICACIÓN ADICIONAL)
    # -------------------------------------------------------------------------
    try:
        vinculados_raw = _obtener_y_procesar_vinculados(dias_atras=7)
    except Exception as e:
        logger.error(f"Error datos base reporte ubicación: {e}")
        vinculados_raw = []

    # --- FIX: Excluir códigos basura ---
    vinculados_raw = [
        r for r in vinculados_raw 
        if '6355' not in str(r.get('DESCONECTIVO', '')) 
        and not str(r.get('DESCONECTIVO', '')).upper().startswith('BB')
    ]

    # -------------------------------------------------------------------------
    # 2. CLASIFICACIÓN CORRECTA ABIERTOS vs CERRADOS
    # -------------------------------------------------------------------------
    # Usar el campo 'es_abierto' que ya viene calculado correctamente
    lista_abiertos_total = [r for r in vinculados_raw if r.get('es_abierto', False)]
    lista_cerrados_total = [r for r in vinculados_raw if not r.get('es_abierto', False)]

    # -------------------------------------------------------------------------
    # 3. FILTRO DE RANGO (Últimos 3 días de servicio) - SIN TIEMPOS NEGATIVOS
    # -------------------------------------------------------------------------
    lista_cerrados_total = [
        row for row in lista_cerrados_total 
        if row.get('MIN_SERVICIO', 0) >= 0 and row.get('MIN_SERVICIO', 0) <= (3 * 24 * 60)
    ]

    # -------------------------------------------------------------------------
    # 4. ORDENAMIENTO MAESTRO (ANTES DE DIVIDIR)
    # -------------------------------------------------------------------------
    def get_sort_master(item):
        m = item.get('MIN_SERVICIO', 0)
        if m < 0:
            m = 0
        return m

    lista_cerrados_total = sorted(lista_cerrados_total, key=get_sort_master, reverse=True)

    def get_sort_open(item):
        m = item.get('MIN_CONTINUO', 0)
        if m < 0:
            m = 0
        return m

    lista_abiertos_total = sorted(lista_abiertos_total, key=get_sort_open, reverse=True)

    # -------------------------------------------------------------------------
    # 5. SEPARACIÓN POR UBICACIÓN (Ciudad vs Fuera)
    # -------------------------------------------------------------------------
    def separar_por_ubicacion(lista_origen):
        ciudad = []
        fuera = []
        for row in lista_origen:
            desc_limpio = re.sub(r'[^A-Za-z0-9]', '', str(row.get('DESCONECTIVO', '')).upper())
            if desc_limpio in set_ciudad:
                ciudad.append(row)
            else:
                fuera.append(row)
        return ciudad, fuera

    cerrados_ciudad_raw, cerrados_fuera_raw = separar_por_ubicacion(lista_cerrados_total)
    abiertos_ciudad_raw, abiertos_fuera_raw = separar_por_ubicacion(lista_abiertos_total)

    # -------------------------------------------------------------------------
    # 6. ORDENAMIENTO FINAL POR UBICACIÓN
    # -------------------------------------------------------------------------
    # Ordenar cada sublista por su tiempo correspondiente
    cerrados_ciudad = sorted(cerrados_ciudad_raw, key=lambda x: x.get('MIN_SERVICIO', 0), reverse=True)
    cerrados_fuera = sorted(cerrados_fuera_raw, key=lambda x: x.get('MIN_SERVICIO', 0), reverse=True)
    abiertos_ciudad = sorted(abiertos_ciudad_raw, key=lambda x: x.get('MIN_CONTINUO', 0), reverse=True)
    abiertos_fuera = sorted(abiertos_fuera_raw, key=lambda x: x.get('MIN_CONTINUO', 0), reverse=True)

    # -------------------------------------------------------------------------
    # 7. CÁLCULO DE ESTADÍSTICAS
    # -------------------------------------------------------------------------
    stats_ac = _calc_stats_ubicacion(abiertos_ciudad, 'MIN_CONTINUO')
    stats_af = _calc_stats_ubicacion(abiertos_fuera, 'MIN_CONTINUO')
    stats_cc = _calc_stats_ubicacion(cerrados_ciudad, 'MIN_SERVICIO')
    stats_cf = _calc_stats_ubicacion(cerrados_fuera, 'MIN_SERVICIO')

    # -------------------------------------------------------------------------
    # 8. CONTEXTO
    # -------------------------------------------------------------------------
    import json
    context = {
        'title': '📍 Reporte Ubicación: Análisis Comparativo Ciudad vs Provincia',
        
        'abiertos_ciudad': abiertos_ciudad,
        'abiertos_fuera': abiertos_fuera,
        'cerrados_ciudad': cerrados_ciudad,
        'cerrados_fuera': cerrados_fuera,
        
        'total_abiertos_ciudad': len(abiertos_ciudad),
        'total_abiertos_fuera': len(abiertos_fuera),
        'total_cerrados_ciudad': len(cerrados_ciudad),
        'total_cerrados_fuera': len(cerrados_fuera),
        
        'stats_ac': stats_ac,
        'stats_af': stats_af,
        'stats_cc': stats_cc,
        'stats_cf': stats_cf,
        
        'chart_labels_abiertos': json.dumps(stats_ac['chart_labels'] + stats_af['chart_labels']),
        'chart_data_abiertos': json.dumps(stats_ac['chart_data'] + stats_af['chart_data']),
        'chart_labels_cerrados': json.dumps(stats_cc['chart_labels'] + stats_cf['chart_labels']),
        'chart_data_cerrados': json.dumps(stats_cc['chart_data'] + stats_cf['chart_data']),
    } 

    return TemplateResponse(request, 'apagon/reporte_comparativo_ubicacion.html', context)










def _obtener_contexto_de_vista(request, view_func):
    """
    Llama a una vista que devuelve TemplateResponse y extrae su contexto.
    """
    response = view_func(request)
    context = getattr(response, 'context_data', None)

    if context is None:
        logger.warning(
            'La vista no devolvió context_data. '
            'Asegúrate de usar TemplateResponse en vez de render.'
        )
        return {}

    return context





def _generar_excel_reporte_comparativo(context):
    """
    Genera el Excel del Reporte Comparativo Abiertos vs Cerrados.
    Retorna: (bytes_del_excel, nombre_archivo)
    """
    wb = Workbook()
    ws = wb.active
    ws.title = 'Reporte Comparativo'

    # =========================================================================
    # Estilos
    # =========================================================================
    header_font = Font(bold=True, color='FFFFFF')
    header_fill = PatternFill(
        start_color='2E5395',
        end_color='2E5395',
        fill_type='solid'
    )
    section_fill = PatternFill(
        start_color='1F3864',
        end_color='1F3864',
        fill_type='solid'
    )
    subtitle_fill = PatternFill(
        start_color='D9E2F3',
        end_color='D9E2F3',
        fill_type='solid'
    )
    total_fill = PatternFill(
        start_color='E7F1FF',
        end_color='E7F1FF',
        fill_type='solid'
    )

    header_alignment = Alignment(
        horizontal='center',
        vertical='center',
        wrap_text=True
    )
    cell_alignment = Alignment(
        horizontal='center',
        vertical='center',
        wrap_text=True
    )
    left_alignment = Alignment(
        horizontal='left',
        vertical='center',
        wrap_text=True
    )

    thin_side = Side(style='thin')
    border = Border(
        left=thin_side,
        right=thin_side,
        top=thin_side,
        bottom=thin_side
    )

    row_num = 1
    max_cols = 5

    # =========================================================================
    # Funciones auxiliares
    # =========================================================================
    def write_title(text, cols=None, fill=None, font=None):
        nonlocal row_num

        cols = cols or max_cols
        fill = fill or section_fill
        font = font or Font(bold=True, color='FFFFFF', size=12)

        ws.merge_cells(
            start_row=row_num,
            start_column=1,
            end_row=row_num,
            end_column=cols
        )

        cell = ws.cell(row=row_num, column=1, value=text)
        cell.font = font
        cell.fill = fill
        cell.alignment = Alignment(horizontal='center', vertical='center')

        row_num += 1

    def write_blank():
        nonlocal row_num
        row_num += 1

    def write_headers(headers):
        nonlocal row_num

        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=row_num, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = border

        row_num += 1

    def write_row(values, bold=False, fill=None, left_first=True):
        nonlocal row_num

        for col, value in enumerate(values, 1):
            cell = ws.cell(row=row_num, column=col)

            if value is None:
                cell.value = ''
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                cell.value = value
            elif hasattr(value, 'strftime'):
                try:
                    cell.value = value.strftime('%d/%m/%Y %H:%M')
                except Exception:
                    cell.value = str(value)
            else:
                cell.value = str(value)

            cell.border = border

            if col == 1 and left_first:
                cell.alignment = left_alignment
            else:
                cell.alignment = cell_alignment

            if bold:
                cell.font = Font(bold=True)

            if fill:
                cell.fill = fill

        row_num += 1

    def write_empty_row(cols, text):
        nonlocal row_num

        ws.merge_cells(
            start_row=row_num,
            start_column=1,
            end_row=row_num,
            end_column=cols
        )

        cell = ws.cell(row=row_num, column=1, value=text)
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = border

        row_num += 1

    def write_table(headers, rows, empty_text='Sin datos', left_first=True):
        write_headers(headers)

        if rows:
            for row in rows:
                write_row(row, left_first=left_first)
        else:
            write_empty_row(len(headers), empty_text)

        write_blank()

    def fecha_str(value):
        if not value:
            return ''

        try:
            return value.strftime('%d/%m/%Y %H:%M')
        except Exception:
            return str(value)

    # =========================================================================
    # Datos desde contexto
    # =========================================================================
    stats_abiertos = context.get('stats_abiertos') or {}
    stats_cerrados = context.get('stats_cerrados') or {}

    abiertos = context.get('abiertos') or []
    cerrados = context.get('cerrados') or []

    # =========================================================================
    # Cabecera
    # =========================================================================
    write_title(
        '📊 REPORTE COMPARATIVO DE CIRCUITOS',
        max_cols,
        section_fill,
        Font(bold=True, size=14, color='FFFFFF')
    )

    write_title(
        f"Generado: {datetime.now().strftime('%d/%m/%Y %H:%M')} | "
        f"{context.get('filter_date', '')}",
        max_cols,
        subtitle_fill,
        Font(bold=True, size=11, color='1F3864')
    )

    write_blank()

    # =========================================================================
    # Resumen
    # =========================================================================
    write_title('Resumen general')

    write_table(
        ['Indicador', 'Abiertos', 'Cerrados'],
        [
            [
                'Cantidad de circuitos',
                context.get('total_abiertos', 0) or 0,
                context.get('total_cerrados', 0) or 0,
            ],
            [
                'Clientes afectados / restaurados',
                stats_abiertos.get('total_clientes', 0) or 0,
                stats_cerrados.get('total_clientes', 0) or 0,
            ],
            [
                'Tiempo promedio',
                stats_abiertos.get('tiempo_promedio_str', '00:00') or '00:00',
                stats_cerrados.get('tiempo_promedio_str', '00:00') or '00:00',
            ],
            [
                'Horas acumuladas',
                stats_abiertos.get('tiempo_acumulado_hrs', 0) or 0,
                stats_cerrados.get('tiempo_acumulado_hrs', 0) or 0,
            ],
        ],
        empty_text='Sin indicadores.',
        left_first=True
    )

    # =========================================================================
    # Circuitos abiertos
    # =========================================================================
    write_title('🔴 Circuitos Abiertos')

    filas_abiertos = []
    for row in abiertos:
        filas_abiertos.append([
            row.get('DESCONECTIVO', '') or '',
            row.get('NOMBRECIRCUITO', '') or '',
            fecha_str(row.get('FECHA_A1')),
            row.get('TIEMPO_CONTINUO', '') or '',
            row.get('CLIENTES_AFECTADOS', 0) or 0,
        ])

    write_table(
        ['Código', 'Circuito', 'Inicio', 'Tiempo Continuo', 'Clientes Afectados'],
        filas_abiertos,
        empty_text='Sin circuitos abiertos.'
    )

    # =========================================================================
    # Circuitos cerrados
    # =========================================================================
    write_title('🟢 Circuitos Cerrados')

    filas_cerrados = []
    for row in cerrados:
        filas_cerrados.append([
            row.get('DESCONECTIVO', '') or '',
            row.get('NOMBRECIRCUITO', '') or '',
            fecha_str(row.get('FECHA_A2')),
            row.get('TIEMPO_SERVICIO', '') or '',
            row.get('CLIENTES_AFECTADOS', 0) or 0,
        ])

    write_table(
        ['Código', 'Circuito', 'Cierre', 'Tiempo c/ Servicio', 'Clientes'],
        filas_cerrados,
        empty_text='Sin circuitos cerrados.'
    )

    # =========================================================================
    # Ajustes de columnas
    # =========================================================================
    ws.column_dimensions['A'].width = 18
    ws.column_dimensions['B'].width = 40
    ws.column_dimensions['C'].width = 20
    ws.column_dimensions['D'].width = 18
    ws.column_dimensions['E'].width = 20

    # =========================================================================
    # Guardar en memoria
    # =========================================================================
    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    filename = f"Reporte_Comparativo_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"

    return buffer.getvalue(), filename







def _generar_excel_reporte_comparativo_ubicacion(context):
    """
    Genera el Excel del Reporte Comparativo Ciudad vs Fuera de Ciudad.
    Retorna: (bytes_del_excel, nombre_archivo)
    """
    wb = Workbook()
    ws = wb.active
    ws.title = 'Ciudad vs Fuera'

    # =========================================================================
    # Estilos
    # =========================================================================
    header_font = Font(bold=True, color='FFFFFF')
    header_fill = PatternFill(
        start_color='2E5395',
        end_color='2E5395',
        fill_type='solid'
    )
    section_fill = PatternFill(
        start_color='1F3864',
        end_color='1F3864',
        fill_type='solid'
    )
    subtitle_fill = PatternFill(
        start_color='D9E2F3',
        end_color='D9E2F3',
        fill_type='solid'
    )
    total_fill = PatternFill(
        start_color='E7F1FF',
        end_color='E7F1FF',
        fill_type='solid'
    )

    header_alignment = Alignment(
        horizontal='center',
        vertical='center',
        wrap_text=True
    )
    cell_alignment = Alignment(
        horizontal='center',
        vertical='center',
        wrap_text=True
    )
    left_alignment = Alignment(
        horizontal='left',
        vertical='center',
        wrap_text=True
    )

    thin_side = Side(style='thin')
    border = Border(
        left=thin_side,
        right=thin_side,
        top=thin_side,
        bottom=thin_side
    )

    row_num = 1
    max_cols = 5

    # =========================================================================
    # Funciones auxiliares
    # =========================================================================
    def write_title(text, cols=None, fill=None, font=None):
        nonlocal row_num

        cols = cols or max_cols
        fill = fill or section_fill
        font = font or Font(bold=True, color='FFFFFF', size=12)

        ws.merge_cells(
            start_row=row_num,
            start_column=1,
            end_row=row_num,
            end_column=cols
        )

        cell = ws.cell(row=row_num, column=1, value=text)
        cell.font = font
        cell.fill = fill
        cell.alignment = Alignment(horizontal='center', vertical='center')

        row_num += 1

    def write_blank():
        nonlocal row_num
        row_num += 1

    def write_headers(headers):
        nonlocal row_num

        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=row_num, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = border

        row_num += 1

    def write_row(values, bold=False, fill=None, left_first=True):
        nonlocal row_num

        for col, value in enumerate(values, 1):
            cell = ws.cell(row=row_num, column=col)

            if value is None:
                cell.value = ''
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                cell.value = value
            elif hasattr(value, 'strftime'):
                try:
                    cell.value = value.strftime('%d/%m/%Y %H:%M')
                except Exception:
                    cell.value = str(value)
            else:
                cell.value = str(value)

            cell.border = border

            if col == 1 and left_first:
                cell.alignment = left_alignment
            else:
                cell.alignment = cell_alignment

            if bold:
                cell.font = Font(bold=True)

            if fill:
                cell.fill = fill

        row_num += 1

    def write_empty_row(cols, text):
        nonlocal row_num

        ws.merge_cells(
            start_row=row_num,
            start_column=1,
            end_row=row_num,
            end_column=cols
        )

        cell = ws.cell(row=row_num, column=1, value=text)
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = border

        row_num += 1

    def write_table(headers, rows, empty_text='Sin datos', left_first=True):
        write_headers(headers)

        if rows:
            for row in rows:
                write_row(row, left_first=left_first)
        else:
            write_empty_row(len(headers), empty_text)

        write_blank()

    def fecha_str(value):
        if not value:
            return ''

        try:
            return value.strftime('%d/%m/%Y %H:%M')
        except Exception:
            return str(value)

    # =========================================================================
    # Datos desde contexto
    # =========================================================================
    stats_ac = context.get('stats_ac') or {}
    stats_af = context.get('stats_af') or {}
    stats_cc = context.get('stats_cc') or {}
    stats_cf = context.get('stats_cf') or {}

    abiertos_ciudad = context.get('abiertos_ciudad') or []
    abiertos_fuera = context.get('abiertos_fuera') or []
    cerrados_ciudad = context.get('cerrados_ciudad') or []
    cerrados_fuera = context.get('cerrados_fuera') or []

    # =========================================================================
    # Cabecera
    # =========================================================================
    write_title(
        '📍 REPORTE UBICACIÓN: CIUDAD VS FUERA DE CIUDAD',
        max_cols,
        section_fill,
        Font(bold=True, size=14, color='FFFFFF')
    )

    write_title(
        f"Generado: {datetime.now().strftime('%d/%m/%Y %H:%M')}",
        max_cols,
        subtitle_fill,
        Font(bold=True, size=11, color='1F3864')
    )

    write_blank()

    # =========================================================================
    # Resumen
    # =========================================================================
    write_title('Resumen general')

    write_table(
        ['Concepto', 'Ciudad', 'Fuera de Ciudad'],
        [
            [
                'Circuitos abiertos',
                context.get('total_abiertos_ciudad', 0) or 0,
                context.get('total_abiertos_fuera', 0) or 0,
            ],
            [
                'Circuitos cerrados',
                context.get('total_cerrados_ciudad', 0) or 0,
                context.get('total_cerrados_fuera', 0) or 0,
            ],
            [
                'Clientes afectados por abiertos',
                stats_ac.get('total_clientes', 0) or 0,
                stats_af.get('total_clientes', 0) or 0,
            ],
            [
                'Clientes en cerrados',
                stats_cc.get('total_clientes', 0) or 0,
                stats_cf.get('total_clientes', 0) or 0,
            ],
            [
                'Tiempo promedio abiertos',
                stats_ac.get('tiempo_promedio_str', '00:00') or '00:00',
                stats_af.get('tiempo_promedio_str', '00:00') or '00:00',
            ],
            [
                'Tiempo promedio cerrados',
                stats_cc.get('tiempo_promedio_str', '00:00') or '00:00',
                stats_cf.get('tiempo_promedio_str', '00:00') or '00:00',
            ],
        ],
        empty_text='Sin indicadores.',
        left_first=True
    )

    # =========================================================================
    # Abiertos Ciudad
    # =========================================================================
    write_title('🔴 Abiertos - Ciudad')

    filas_abiertos_ciudad = []
    for row in abiertos_ciudad:
        filas_abiertos_ciudad.append([
            row.get('DESCONECTIVO', '') or '',
            row.get('NOMBRECIRCUITO', '') or '',
            fecha_str(row.get('FECHA_A1')),
            row.get('TIEMPO_CONTINUO', '') or '',
            row.get('CLIENTES_AFECTADOS', 0) or 0,
        ])

    write_table(
        ['Código', 'Circuito', 'Inicio', 'Tiempo Continuo', 'Clientes'],
        filas_abiertos_ciudad,
        empty_text='Sin circuitos abiertos en Ciudad.'
    )

    # =========================================================================
    # Abiertos Fuera
    # =========================================================================
    write_title('🔴 Abiertos - Fuera de Ciudad')

    filas_abiertos_fuera = []
    for row in abiertos_fuera:
        filas_abiertos_fuera.append([
            row.get('DESCONECTIVO', '') or '',
            row.get('NOMBRECIRCUITO', '') or '',
            fecha_str(row.get('FECHA_A1')),
            row.get('TIEMPO_CONTINUO', '') or '',
            row.get('CLIENTES_AFECTADOS', 0) or 0,
        ])

    write_table(
        ['Código', 'Circuito', 'Inicio', 'Tiempo Continuo', 'Clientes'],
        filas_abiertos_fuera,
        empty_text='Sin circuitos abiertos Fuera de Ciudad.'
    )

    # =========================================================================
    # Cerrados Ciudad
    # =========================================================================
    write_title('🟢 Cerrados - Ciudad')

    filas_cerrados_ciudad = []
    for row in cerrados_ciudad:
        filas_cerrados_ciudad.append([
            row.get('DESCONECTIVO', '') or '',
            row.get('NOMBRECIRCUITO', '') or '',
            fecha_str(row.get('FECHA_A2')),
            row.get('TIEMPO_SERVICIO', '') or '',
            row.get('CLIENTES_AFECTADOS', 0) or 0,
        ])

    write_table(
        ['Código', 'Circuito', 'Cierre', 'Tiempo c/ Servicio', 'Clientes'],
        filas_cerrados_ciudad,
        empty_text='Sin circuitos cerrados en Ciudad.'
    )

    # =========================================================================
    # Cerrados Fuera
    # =========================================================================
    write_title('🟢 Cerrados - Fuera de Ciudad')

    filas_cerrados_fuera = []
    for row in cerrados_fuera:
        filas_cerrados_fuera.append([
            row.get('DESCONECTIVO', '') or '',
            row.get('NOMBRECIRCUITO', '') or '',
            fecha_str(row.get('FECHA_A2')),
            row.get('TIEMPO_SERVICIO', '') or '',
            row.get('CLIENTES_AFECTADOS', 0) or 0,
        ])

    write_table(
        ['Código', 'Circuito', 'Cierre', 'Tiempo c/ Servicio', 'Clientes'],
        filas_cerrados_fuera,
        empty_text='Sin circuitos cerrados Fuera de Ciudad.'
    )

    # =========================================================================
    # Ajustes de columnas
    # =========================================================================
    ws.column_dimensions['A'].width = 18
    ws.column_dimensions['B'].width = 40
    ws.column_dimensions['C'].width = 20
    ws.column_dimensions['D'].width = 18
    ws.column_dimensions['E'].width = 20

    # =========================================================================
    # Guardar en memoria
    # =========================================================================
    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    filename = f"Reporte_Ubicacion_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"

    return buffer.getvalue(), filename







@login_required
def exportar_reporte_comparativo_excel(request):
    """
    Exporta el Reporte Comparativo Abiertos vs Cerrados a Excel.
    """
    context = _obtener_contexto_de_vista(
        request,
        reporte_comparativo_circuitos
    )

    excel_data, filename = _generar_excel_reporte_comparativo(context)

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    response.write(excel_data)

    return response


@login_required
def exportar_reporte_comparativo_ubicacion_excel(request):
    """
    Exporta el Reporte Comparativo Ciudad vs Fuera a Excel.
    """
    context = _obtener_contexto_de_vista(
        request,
        reporte_comparativo_ubicacion
    )

    excel_data, filename = _generar_excel_reporte_comparativo_ubicacion(context)

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    response.write(excel_data)

    return response





@login_required
def enviar_reporte_comparativo_email(request):
    """
    Envía el Reporte Comparativo por correo con Excel adjunto.
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)

    try:
        data = json.loads(request.body or '{}')

        email_user = data.get('email_user', '').strip()
        email_password = data.get('email_password', '').strip()
        destinatarios_raw = data.get('destinatarios', '')

        # Validar credenciales, igual que en Cuadro de Mando
        if not email_user or not email_password:
            return JsonResponse(
                {'error': 'Usuario y contraseña son obligatorios'},
                status=400
            )

        # Procesar destinatarios
        if isinstance(destinatarios_raw, str):
            destinatarios = [
                d.strip()
                for d in destinatarios_raw.split(',')
                if d.strip()
            ]
        elif isinstance(destinatarios_raw, list):
            destinatarios = [
                str(d).strip()
                for d in destinatarios_raw
                if str(d).strip()
            ]
        else:
            destinatarios = []

        if not destinatarios:
            if request.user.email:
                destinatarios = [request.user.email]
            else:
                return JsonResponse(
                    {'error': 'No hay destinatarios. Ingresa al menos uno.'},
                    status=400
                )

        # Obtener contexto del reporte
        context = _obtener_contexto_de_vista(
            request,
            reporte_comparativo_circuitos
        )

        # Generar Excel
        excel_data, excel_filename = _generar_excel_reporte_comparativo(context)

        stats_abiertos = context.get('stats_abiertos') or {}
        stats_cerrados = context.get('stats_cerrados') or {}

        total_abiertos = context.get('total_abiertos', 0) or 0
        total_cerrados = context.get('total_cerrados', 0) or 0

        subject = f"📊 Reporte Comparativo - {datetime.now().strftime('%d/%m/%Y %H:%M')}"

        html_content = f"""
        <html>
        <body style="font-family: Arial, sans-serif; color: #111;">
            <h2 style="margin-bottom: 5px;">📊 Reporte Comparativo de Circuitos</h2>

            <p>
                <strong>Fecha de generación:</strong>
                {datetime.now().strftime('%d/%m/%Y %H:%M')}
            </p>

            <p>
                <strong>Abiertos:</strong> {total_abiertos} |
                <strong>Cerrados:</strong> {total_cerrados}
            </p>

            <p>
                <strong>Clientes afectados:</strong>
                {stats_abiertos.get('total_clientes', 0) or 0}
            </p>

            <p>
                <strong>Clientes restaurados:</strong>
                {stats_cerrados.get('total_clientes', 0) or 0}
            </p>

            <p>Se adjunta el informe completo en formato Excel.</p>

            <p style="color: #666; font-size: 12px;">
                SIGERE - UNE Holguín | Generado automáticamente
            </p>
        </body>
        </html>
        """

        # 1. Le pasamos el usuario y contraseña que escribió en el modal
        connection = get_connection(
            backend='django.core.mail.backends.smtp.EmailBackend',
            host=settings.EMAIL_HOST,       # Mantenemos el servidor 
            port=settings.EMAIL_PORT,       # Mantenemos el puerto
            username=email_user,            # 👈 USUARIO DEL MODAL
            password=email_password,        # 👈 CONTRASEÑA DEL MODAL
            use_tls=settings.EMAIL_USE_TLS, # Mantenemos la seguridad
            fail_silently=False,
        )
        # 2. El remitente ahora es el correo del usuario, no el genérico
        email = EmailMessage(
            subject=subject,
            body=html_content,
            from_email=email_user,  # 👈 CORREO DEL USUARIO (¡Muy importante!)
            to=destinatarios,
            connection=connection
        )

        email.content_subtype = 'html'

        email.attach(
            excel_filename,
            excel_data,
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )

        email.send()

        return JsonResponse({
            'success': True,
            'message': f'Correo enviado correctamente a {", ".join(destinatarios)}'
        })

    except json.JSONDecodeError:
        return JsonResponse({'error': 'Datos JSON inválidos'}, status=400)

    except Exception as e:
        logger.exception('Error enviando Reporte Comparativo por correo')
        return JsonResponse(
            {'error': f'Error al enviar el correo: {str(e)}'},
            status=500
        )


@login_required
def enviar_reporte_comparativo_ubicacion_email(request):
    """
    Envía el Reporte Comparativo Ciudad vs Fuera por correo con Excel adjunto.
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)

    try:
        data = json.loads(request.body or '{}')

        email_user = data.get('email_user', '').strip()
        email_password = data.get('email_password', '').strip()
        destinatarios_raw = data.get('destinatarios', '')

        if not email_user or not email_password:
            return JsonResponse(
                {'error': 'Usuario y contraseña son obligatorios'},
                status=400
            )

        if isinstance(destinatarios_raw, str):
            destinatarios = [
                d.strip()
                for d in destinatarios_raw.split(',')
                if d.strip()
            ]
        elif isinstance(destinatarios_raw, list):
            destinatarios = [
                str(d).strip()
                for d in destinatarios_raw
                if str(d).strip()
            ]
        else:
            destinatarios = []

        if not destinatarios:
            if request.user.email:
                destinatarios = [request.user.email]
            else:
                return JsonResponse(
                    {'error': 'No hay destinatarios. Ingresa al menos uno.'},
                    status=400
                )

        context = _obtener_contexto_de_vista(
            request,
            reporte_comparativo_ubicacion
        )

        excel_data, excel_filename = _generar_excel_reporte_comparativo_ubicacion(context)

        stats_ac = context.get('stats_ac') or {}
        stats_af = context.get('stats_af') or {}
        stats_cc = context.get('stats_cc') or {}
        stats_cf = context.get('stats_cf') or {}

        subject = f"📍 Reporte Ubicación Ciudad vs Fuera - {datetime.now().strftime('%d/%m/%Y %H:%M')}"

        html_content = f"""
        <html>
        <body style="font-family: Arial, sans-serif; color: #111;">
            <h2 style="margin-bottom: 5px;">📍 Reporte Ubicación: Ciudad vs Fuera de Ciudad</h2>

            <p>
                <strong>Fecha de generación:</strong>
                {datetime.now().strftime('%d/%m/%Y %H:%M')}
            </p>

            <p>
                <strong>Abiertos Ciudad:</strong>
                {context.get('total_abiertos_ciudad', 0) or 0}
            </p>

            <p>
                <strong>Abiertos Fuera:</strong>
                {context.get('total_abiertos_fuera', 0) or 0}
            </p>

            <p>
                <strong>Cerrados Ciudad:</strong>
                {context.get('total_cerrados_ciudad', 0) or 0}
            </p>

            <p>
                <strong>Cerrados Fuera:</strong>
                {context.get('total_cerrados_fuera', 0) or 0}
            </p>

            <p>
                <strong>Clientes afectados Ciudad:</strong>
                {stats_ac.get('total_clientes', 0) or 0}
            </p>

            <p>
                <strong>Clientes afectados Fuera:</strong>
                {stats_af.get('total_clientes', 0) or 0}
            </p>

            <p>Se adjunta el informe completo en formato Excel.</p>

            <p style="color: #666; font-size: 12px;">
                SIGERE - UNE Holguín | Generado automáticamente
            </p>
        </body>
        </html>
        """

        # 1. Le pasamos el usuario y contraseña que escribió en el modal
        connection = get_connection(
            backend='django.core.mail.backends.smtp.EmailBackend',
            host=settings.EMAIL_HOST,       # Mantenemos el servidor 
            port=settings.EMAIL_PORT,       # Mantenemos el puerto
            username=email_user,            # 👈 USUARIO DEL MODAL
            password=email_password,        # 👈 CONTRASEÑA DEL MODAL
            use_tls=settings.EMAIL_USE_TLS, # Mantenemos la seguridad
            fail_silently=False,
        )
        # 2. El remitente ahora es el correo del usuario, no el genérico
        email = EmailMessage(
            subject=subject,
            body=html_content,
            from_email=email_user,  # 👈 CORREO DEL USUARIO (¡Muy importante!)
            to=destinatarios,
            connection=connection
        )

        email.content_subtype = 'html'

        email.attach(
            excel_filename,
            excel_data,
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )

        email.send()

        return JsonResponse({
            'success': True,
            'message': f'Correo enviado correctamente a {", ".join(destinatarios)}'
        })

    except json.JSONDecodeError:
        return JsonResponse({'error': 'Datos JSON inválidos'}, status=400)

    except Exception as e:
        logger.exception('Error enviando Reporte Ubicación por correo')
        return JsonResponse(
            {'error': f'Error al enviar el correo: {str(e)}'},
            status=500
        )






import subprocess
from django.http import JsonResponse
from django.views.decorators.http import require_POST

# Lista de IPs o nombres de equipos en tu red a los que notificar.
# (En un entorno corporativo, a veces los nombres de equipo funcionan mejor que las IPs)
EQUIPOS_A_NOTIFICAR = [
    '127.0.0.1',
    # Agrega aquí las IPs o nombres de equipo que necesites
]

@login_required
@require_POST
def enviar_mensaje_a_pcs(request):
    """
    Recibe un mensaje por POST y lo envía a las PCs configuradas usando 'msg.exe'.
    """
    try:
        data = json.loads(request.body)
        mensaje = data.get('mensaje', '').strip()

        if not mensaje:
            return JsonResponse({'error': 'El mensaje no puede estar vacío'}, status=400)

        # Sanitizar el mensaje para evitar problemas con la línea de comandos.
        # Reemplazamos comillas dobles para que no rompan el comando.
        mensaje_seguro = mensaje.replace('"', '\\"')

        resultados = []
        for equipo in EQUIPOS_A_NOTIFICAR:
            try:
                # Comando: msg * /SERVER:<IP_O_NOMBRE> "Mensaje"
                # '*' significa "todos los usuarios de esa sesión"
                comando = [
                    'msg', '*',
                    f'/SERVER:{equipo}',
                    mensaje_seguro
                ]
                
                # Ejecutamos el comando
                proceso = subprocess.run(
                    comando,
                    capture_output=True,
                    text=True,
                    timeout=15,  # 15 segundos máximo
                    shell=False  # No usar shell=True por seguridad
                )

                if proceso.returncode == 0:
                    resultados.append({'equipo': equipo, 'status': 'OK'})
                else:
                    # Errores comunes: equipo no encontrado, sin permisos, etc.
                    logger.error(f"Fallo al enviar a {equipo}: {proceso.stderr}")
                    resultados.append({
                        'equipo': equipo,
                        'status': 'Error',
                        'detalle': proceso.stderr.strip()
                    })

            except subprocess.TimeoutExpired:
                resultados.append({'equipo': equipo, 'status': 'Timeout'})
                logger.error(f"Timeout al enviar a {equipo}")
            except FileNotFoundError:
                # Esto pasa si 'msg' no está en el PATH del servidor.
                return JsonResponse({
                    'success': False,
                    'error': 'El comando "msg" no se encontró en el servidor.'
                }, status=500)

        return JsonResponse({'success': True, 'resultados': resultados})

    except json.JSONDecodeError:
        return JsonResponse({'error': 'JSON inválido'}, status=400)
    except Exception as e:
        logger.exception("Error en enviar_mensaje_a_pcs")
        return JsonResponse({'error': f'Error inesperado: {str(e)}'}, status=500)