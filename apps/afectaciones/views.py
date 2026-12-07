"""
Módulo Afectaciones - Migración de ASP Legacy a Django
CORRECCIONES v2:
- Nombres de parámetros correctos para stored procedures
- Formato de fecha YYYY.MM.DD (como en ASP original)
- Consultas SQL adaptadas a estructura real de tablas
"""
import logging
import re
import json
from datetime import datetime, timedelta, date
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse

from apps.legacy.db_connections import execute_query
from apps.core.sql_utils import sql_param, sql_numerico, sql_codigo

logger = logging.getLogger(__name__)



# =========================================================================
# FUNCIÓN AUXILIAR: Convertir fecha a formato SQL Server (YYYY.MM.DD)
# =========================================================================
def sql_like(value, max_len=100, default='%'):
    if not value:
        return default
    
    val_limpio=str(value).strip()[:max_len]
    val_limpio=val_limpio.replace('%', '').replace('_', '')

    if not val_limpio:
        return default
    
    return f"%{val_limpio}%"

# =========================================================================
# FUNCIÓN AUXILIAR: Convertir fecha a formato SQL Server (YYYY.MM.DD)
# =========================================================================
def _formato_fecha_sql(fecha):
    """Convierte un objeto date/datetime al formato YYYY.MM.DD que esperan los SPs"""
    if isinstance(fecha, datetime):
        return fecha.strftime('%Y.%m.%d')
    elif isinstance(fecha, date):
        return fecha.strftime('%Y.%m.%d')
    elif isinstance(fecha, str):
        # Intentar parsear desde formato YYYY-MM-DD
        try:
            dt = datetime.strptime(fecha, '%Y-%m-%d')
            return dt.strftime('%Y.%m.%d')
        except ValueError:
            return fecha
    return str(fecha)


# =========================================================================
# VISTA PRINCIPAL: Dashboard de Afectaciones
# =========================================================================
@login_required
def afectaciones_home(request):
    """Página principal del módulo Afectaciones"""
    context = {
        'title': 'Afectaciones Eléctricas',
        'subtitle': 'Sistema de monitoreo de afectaciones planificadas, alumbrado público y bancos'
    }
    return render(request, 'afectaciones/home.html', context)


# =========================================================================
# VISTA: Afectaciones Planificadas (CORREGIDO)
# =========================================================================
@login_required
def afectaciones_planificadas(request):
    """
    Muestra las afectaciones planificadas por rango de fechas y municipio.
    Stored Procedure: dbo.Webho_AfectacionesPlanificadas
    Parámetros: @fechaini, @fechafin, @municipio
    Formato fecha: YYYY.MM.DD
    """
    # 1. Obtener parámetros
    fecha1_str = request.GET.get('fecha1')
    fecha2_str = request.GET.get('fecha2')
    municipio = sql_param(request.GET.get('municipio', '%'), default='%', max_len=80)

    # Fechas por defecto: ayer y hoy
    hoy = date.today()
    ayer = hoy - timedelta(days=1)
    
    try:
        fecha1 = datetime.strptime(fecha1_str, '%Y-%m-%d').date() if fecha1_str else ayer
        fecha2 = datetime.strptime(fecha2_str, '%Y-%m-%d').date() if fecha2_str else hoy
    except ValueError:
        fecha1 = ayer
        fecha2 = hoy
    
    # 2. Obtener lista de municipios para el filtro
    municipios_list = []
    try:
        query_mun = "SELECT DISTINCT Municipio FROM CACAfectacionesPlan ORDER BY Municipio"
        res_mun = execute_query('sigere', query_mun)
        municipios_list = [row.get('Municipio') for row in res_mun if row.get('Municipio')]
    except Exception as e:
        logger.error(f"Error obteniendo municipios: {e}")
    
    # 3. Llamar al stored procedure (CORREGIDO: nombres de parámetros y formato de fecha)
    datos = []
    try:
        # ✅ CORRECCIÓN: Usar formato YYYY.MM.DD y nombres correctos de parámetros
        fecha1_sql = _formato_fecha_sql(fecha1)
        fecha2_sql = _formato_fecha_sql(fecha2)
        
        query = f"""
        EXEC dbo.Webho_AfectacionesPlanificadas 
            @fechaini = '{fecha1_sql}',
            @fechafin = '{fecha2_sql}',
            @municipio = '{municipio}'
        """
        datos = execute_query('sigere_report', query)
        logger.info(f"✅ Afectaciones Planificadas: {len(datos)} registros encontrados")
    except Exception as e:
        logger.error(f"❌ Error ejecutando Webho_AfectacionesPlanificadas: {e}")
        datos = []
    
    context = {
        'title': 'Afectaciones Planificadas',
        'datos': datos,
        'total': len(datos),
        'fecha1': fecha1,
        'fecha2': fecha2,
        'municipio_seleccionado': municipio,
        'municipios': municipios_list,
        'fecha1_str': fecha1.strftime('%Y-%m-%d'),
        'fecha2_str': fecha2.strftime('%Y-%m-%d'),
    }
    return render(request, 'afectaciones/planificadas.html', context)


# =========================================================================
# VISTA: Alumbrado Público (CORREGIDO)
# =========================================================================
@login_required
def alumbrado_publico(request):
    """
    Muestra el resumen de alumbrado público por municipio.
    Stored Procedures:
    - dbo.WebHO_AlumbradoPublico (@fechini, @fechfin, @tipo)
    - dbo.WebHO_AlumbradoPublicoTotal (@fechini, @fechfin, @tipo)
    """
    # 1. Parámetros
    fecha1_str = request.GET.get('fecha1')
    fecha2_str = request.GET.get('fecha2')
    tipo = sql_numerico(request.GET.get('tipo', '0'), default='0')
    
    hoy = date.today()
    primer_dia_mes = hoy.replace(day=1)
    
    try:
        fecha1 = datetime.strptime(fecha1_str, '%Y-%m-%d').date() if fecha1_str else primer_dia_mes
        fecha2 = datetime.strptime(fecha2_str, '%Y-%m-%d').date() if fecha2_str else hoy
    except ValueError:
        fecha1 = primer_dia_mes
        fecha2 = hoy
    
    # 2. Datos por municipio
    datos_municipio = []
    datos_total = {}
    
    try:
        # ✅ CORRECCIÓN: @fechfin (no @fechafin)
        fecha1_sql = _formato_fecha_sql(fecha1)
        fecha2_sql = _formato_fecha_sql(fecha2)
        
        query_lista = f"""
        EXEC dbo.WebHO_AlumbradoPublico 
            @fechini = '{fecha1_sql}',
            @fechfin = '{fecha2_sql}',
            @tipo = '{tipo}'
        """
        datos_municipio = execute_query('sigere_report', query_lista)
        logger.info(f"✅ Alumbrado Público: {len(datos_municipio)} municipios")
        
        query_total = f"""
        EXEC dbo.WebHO_AlumbradoPublicoTotal 
            @fechini = '{fecha1_sql}',
            @fechfin = '{fecha2_sql}',
            @tipo = '{tipo}'
        """
        res_total = execute_query('sigere_report', query_total)
        if res_total:
            datos_total = res_total[0]
            
    except Exception as e:
        logger.error(f"❌ Error en Alumbrado Público: {e}")
    
    context = {
        'title': 'Alumbrado Público',
        'datos': datos_municipio,
        'total': datos_total,
        'fecha1': fecha1,
        'fecha2': fecha2,
        'tipo': tipo,
        'fecha1_str': fecha1.strftime('%Y-%m-%d'),
        'fecha2_str': fecha2.strftime('%Y-%m-%d'),
    }
    return render(request, 'afectaciones/alumbrado_publico.html', context)


# =========================================================================
# VISTA: Detalle Alumbrado Público (CORREGIDO Y ROBUSTO)
# =========================================================================
@login_required
def detalle_alumbrado_publico(request):
    """
    Detalle de alumbrado público con filtros.
    CORRECCIÓN FINAL: Manejo explícito de None y logging detallado.
    """
    unidad = sql_param(request.GET.get('Unidad', '%'), default='%', max_len=80)
    fechaini_str = request.GET.get('Fechaini', request.GET.get('fecha1', ''))
    fechafin_str = request.GET.get('Fechafin', request.GET.get('fecha2', ''))
    planreal = sql_numerico(request.GET.get('PlanReal', request.GET.get('Planreal', '0')), default='0')
    tipo = sql_numerico(request.GET.get('Tipo', '0'), default='0')
    
    # Fechas por defecto
    hoy = date.today()
    primer_dia_mes = hoy.replace(day=1)
    
    try:
        fechaini = datetime.strptime(fechaini_str, '%Y-%m-%d').date() if fechaini_str else primer_dia_mes
        fechafin = datetime.strptime(fechafin_str, '%Y-%m-%d').date() if fechafin_str else hoy
    except ValueError:
        fechaini = primer_dia_mes
        fechafin = hoy
    
    fechaini_sql = _formato_fecha_sql(fechaini)
    fechafin_sql = _formato_fecha_sql(fechafin)
    
    # Mapear planreal
    sp_planreal = '0'
    if planreal in ['1', 'realizados', 'cerrados', 'menos30']:
        sp_planreal = '1'
    elif planreal in ['0', 'pendientes', 'planificados']:
        sp_planreal = '0'
    else:
        sp_planreal = str(planreal)
    
    datos = []
    try:
        query = f"""
            EXEC dbo.webHO_DetalleAlumPub 
                @unidad = '{unidad}',
                @fechini = '{fechaini_sql}',
                @fechfin = '{fechafin_sql}',
                @planreal = '{sp_planreal}',
                @tipo = '{tipo}'
        """
        
        print(f"🔍 QUERY DETALLE: {query}")
        
        resultado = execute_query('sigere_report', query)
        
        # ✅ CORRECCIÓN CLAVE: Forzar que datos sea SIEMPRE una lista
        if resultado is None:
            print("⚠️ execute_query devolvió None")
            datos = []
        elif isinstance(resultado, list):
            datos = resultado
            print(f"✅ DETALLE ALUMBRADO: Se encontraron {len(datos)} registros.")
        else:
            print(f"⚠️ execute_query devolvió tipo inesperado: {type(resultado)}")
            datos = []

    except Exception as e:
        print(f"❌ ERROR EN DETALLE: {e}")
        logger.error(f"Error en Detalle Alumbrado Público: {e}")
        datos = []

    # ✅ Garantizar que datos nunca sea None
    if datos is None:
        datos = []

    context = {
        'unidad': unidad,
        'fechaini': fechaini.strftime('%Y-%m-%d'),
        'fechafin': fechafin.strftime('%Y-%m-%d'),
        'planreal': planreal,
        'plan_real': planreal,
        'tipo': tipo,
        'datos': datos,  # Ahora SIEMPRE es una lista
    }
    return render(request, 'afectaciones/detalle_alumbrado_publico.html', context)


# =========================================================================
# VISTA: Arreglar Bancos 00 (CORREGIDO)
# =========================================================================
@login_required
def arreglar_bancos_00(request):
    """
    Muestra quejas cerradas contra bancos con código 00.
    Stored Procedure: dbo.HO_ArreglarQuejasBancos00
    Parámetros REALES: @fol, @banco
    """
    folio = request.GET.get('folio', '')
    instalacion = request.GET.get('instalacion', '%')
    
    # Obtener lista de instalaciones
    instalaciones_list = []
    try:
        query_inst = """
        SELECT codigo 
        FROM bancotransformadores 
        WHERE CAST(SUBSTRING(codigo, 3, 5) AS INT) <> 0 
        ORDER BY codigo
        """
        res_inst = execute_query('sigere', query_inst)
        instalaciones_list = [row.get('codigo') for row in res_inst if row.get('codigo')]
    except Exception as e:
        logger.error(f"Error obteniendo instalaciones: {e}")
    
    # Ejecutar stored procedure
    datos = []
    if folio:
        try:
            # ✅ CORRECCIÓN: @fol y @banco (nombres reales del SP)
            query = f"""
            EXEC dbo.HO_ArreglarQuejasBancos00 
                @fol = '{folio}',
                @banco = '{instalacion}'
            """
            datos = execute_query('sigere_report', query)
            logger.info(f"✅ HO_ArreglarQuejasBancos00: {len(datos)} registros para folio {folio}")
        except Exception as e:
            logger.error(f"❌ Error en HO_ArreglarQuejasBancos00: {e}")
    
    context = {
        'title': 'Arreglar Quejas Bancos 00',
        'datos': datos,
        'folio': folio,
        'instalacion': instalacion,
        'instalaciones': instalaciones_list,
    }
    return render(request, 'afectaciones/arreglar_bancos.html', context)


# =========================================================================
# VISTA: Bancos de Transformadores (CORREGIDO)
# =========================================================================
@login_required
def bancos_transformadores(request):
    """
    Muestra el total de bancos de transformadores.
    CORRECCIÓN: La tabla 'bancotransformadores' tiene estructura diferente.
    Se usa la columna 'codigo' y se extrae el municipio del código.
    """
    datos = []
    try:
        # ✅ CORRECCIÓN: Consulta adaptada a la estructura real de la tabla
        # El código tiene formato: XXMMMMMYYY donde MMMMM es el número de municipio
        query = """
        SELECT 
            codigo,
            SUBSTRING(codigo, 3, 5) as codigo_municipio,
            CASE 
                WHEN CAST(SUBSTRING(codigo, 3, 5) AS INT) BETWEEN 1 AND 14 
                THEN CAST(SUBSTRING(codigo, 3, 5) AS INT)
                ELSE 0
            END as id_municipio
        FROM bancotransformadores 
        WHERE CAST(SUBSTRING(codigo, 3, 5) AS INT) <> 0
        ORDER BY codigo
        """
        bancos_raw = execute_query('sigere', query)
        
        # Mapeo de ID de municipio a nombre
        mapa_municipios = {
            1: 'Holguín', 2: 'Gibara', 3: 'Rafael Freyre', 4: 'Banes',
            5: 'Antilla', 6: 'Calixto García', 7: 'Cueto', 8: 'Mayarí',
            9: 'Frank País', 10: 'Sagua', 11: 'Moa', 12: 'Urbano Noris',
            13: 'Cacocum', 14: 'Báguano'
        }
        
        # Agrupar por municipio
        municipios_data = {}
        for row in bancos_raw:
            id_mun = row.get('id_municipio', 0)
            nombre_mun = mapa_municipios.get(id_mun, f'Desconocido ({id_mun})')
            
            if nombre_mun not in municipios_data:
                municipios_data[nombre_mun] = {
                    'municipio': nombre_mun,
                    'total_bancos': 0,
                    'codigos': []
                }
            
            municipios_data[nombre_mun]['total_bancos'] += 1
            municipios_data[nombre_mun]['codigos'].append(row.get('codigo', ''))
        
        # Convertir a lista ordenada
        datos = sorted(municipios_data.values(), key=lambda x: x['municipio'])
        
        logger.info(f"✅ Bancos Transformadores: {len(datos)} municipios, {len(bancos_raw)} bancos totales")
        
    except Exception as e:
        logger.error(f"❌ Error en Bancos Transformadores: {e}")
        datos = []
    
    # Calcular totales
    total_bancos = sum(d.get('total_bancos', 0) for d in datos)
    
    context = {
        'title': 'Bancos de Transformadores',
        'datos': datos,
        'total_bancos': total_bancos,
        'total_municipios': len(datos),
    }
    return render(request, 'afectaciones/bancos.html', context)


# =========================================================================
# VISTA: Transformadores Dañados (CORREGIDO)
# =========================================================================
@login_required
def transformadores_danados(request):
    """
    Muestra el listado de transformadores dañados.
    CORRECCIÓN: La tabla 'transformadores_danados' no existe.
    Se busca en 'bancotransformadores' filtrando por códigos especiales,
    o se muestra mensaje informativo.
    """
    municipio = sql_like(request.GET.get('municipio', '%'), max_len=80, default='%')
    
    # Mapeo de municipios
    mapa_municipios = {
        'Holguín': 1, 'Gibara': 2, 'Rafael Freyre': 3, 'Banes': 4,
        'Antilla': 5, 'Calixto García': 6, 'Cueto': 7, 'Mayarí': 8,
        'Frank País': 9, 'Sagua': 10, 'Moa': 11, 'Urbano Noris': 12,
        'Cacocum': 13, 'Báguano': 14
    }
    
    municipios_list = list(mapa_municipios.keys())
    datos = []
    
    try:
        # ✅ CORRECCIÓN: Buscar en bancotransformadores con filtros específicos
        # Los transformadores dañados suelen tener códigos con patrones especiales
        # (por ejemplo, que terminan en 00 o tienen ciertos prefijos)
        if municipio and municipio != '%':
            id_mun = mapa_municipios.get(municipio, 0)
            query = f"""
            SELECT 
                codigo,
                SUBSTRING(codigo, 3, 5) as codigo_municipio,
                '{municipio}' as municipio
            FROM bancotransformadores 
            WHERE CAST(SUBSTRING(codigo, 3, 5) AS INT) = {id_mun}
            AND (codigo LIKE '%00' OR codigo LIKE '%99')
            ORDER BY codigo
            """
        else:
            query = """
            SELECT 
                codigo,
                SUBSTRING(codigo, 3, 5) as codigo_municipio,
                'Todos' as municipio
            FROM bancotransformadores 
            WHERE (codigo LIKE '%00' OR codigo LIKE '%99')
            ORDER BY codigo
            """
        
        datos = execute_query('sigere', query)
        logger.info(f"Transformadores especiales encontrados: {len(datos)}")
        
    except Exception as e:
        logger.error(f"Error en Transformadores Dañados: {e}")
        datos = []
    
    context = {
        'title': 'Transformadores Dañados / Especiales',
        'datos': datos,
        'municipio': municipio,
        'municipios': municipios_list,
        'total': len(datos),
        'nota': 'Listado de bancos con códigos especiales (terminados en 00 o 99). Si necesitas una tabla específica de transformadores dañados, consulta con el administrador de BD.'
    }
    return render(request, 'afectaciones/transformadores_danados.html', context)


# =========================================================================
# API: Obtener datos para gráficos (CORREGIDO)
# =========================================================================
@login_required
def api_afectaciones_resumen(request):
    """
    API endpoint para obtener resumen de afectaciones planificadas del mes actual.
    """
    try:
        hoy = date.today()
        primer_dia = hoy.replace(day=1)
        
        fecha1_sql = _formato_fecha_sql(primer_dia)
        fecha2_sql = _formato_fecha_sql(hoy)
        
        query = f"""
        EXEC dbo.Webho_AfectacionesPlanificadas 
            @fechaini = '{fecha1_sql}',
            @fechafin = '{fecha2_sql}',
            @municipio = '%'
        """
        datos = execute_query('sigere_report', query)
        
        # Agrupar por municipio
        resumen = {}
        for row in datos:
            mun = row.get('Municipio', 'Desconocido')
            if mun not in resumen:
                resumen[mun] = 0
            resumen[mun] += 1
        
        return JsonResponse({
            'success': True,
            'labels': list(resumen.keys()),
            'data': list(resumen.values()),
            'total': len(datos)
        })
    except Exception as e:
        logger.error(f"Error en API resumen: {e}")
        return JsonResponse({'success': False, 'error': str(e)})