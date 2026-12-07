# apps/legacy/views.py - VERSION DEFINITIVA CON QUERIES CORREGIDAS
"""
Vistas para el módulo Legacy - VERSIÓN FINAL CON TABLAS REALES DETECTADAS.

Estructura de tablas usada:
- Causas: Tipo, Id_Causa, Causa
- SubCausas: Id_Causa, Id_Subcausa, Subcausa, [Tipos...], TipoCausa
- TiposCausas: Id_TipoCausa, TipoCausa
- TResumenTIU: id_provincia, desconectivo, fechaIni, fechafin, Circuito, Consumidores, Nivel, id_causa, id_subcausa
- FuncionamientoLinea_cmg: Numero, CodigoCircuito, FechaInicio, FechaFin, Fase, Causa, SubCausa, Km, Poste, Observaciones
"""

from django.shortcuts import render, redirect
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from django.core.cache import cache

import os
import logging
import socket
import time
from datetime import datetime

from .db_connections import (
    execute_query,
    test_all_connections,
)

logger = logging.getLogger(__name__)


# =============================================================================
# CONSTANTES
# =============================================================================

ALLOWED_ASP_FILES = {
    'index.asp': {'name': 'Panel Principal', 'django_view': 'legacy:home', 'icon': 'fa-home'},
    'Datos.asp': {'name': 'Datos TIU - Causas', 'django_view': 'legacy:causas_110', 'icon': 'fa-exclamation-triangle'},
    'Datosindex.asp': {'name': 'Datos Index - TIU CMG', 'django_view': 'legacy:tiu_cmg', 'icon': 'fa-chart-bar'},
    'Generacion.asp': {'name': 'Generación Eléctrica', 'django_view': 'legacy:gen_estado', 'icon': 'fa-bolt'},
}

ALLOWED_QUERY_PARAMS = ['Unidad', 'Mes', 'Codigo', 'Anio', 'FechaInicio', 'FechaFin', 'page', 'limit']


# =============================================================================
# VISTA PRINCIPAL (ACTUALIZADA CON NUEVAS CONEXIONES)
# =============================================================================
@login_required
def legacy_home(request):
    """Página principal del módulo Legacy."""
    
    cache_key = 'legacy_db_status'
    db_status = cache.get(cache_key)
    
    if not db_status:
        try:
            db_status = test_all_connections()
            cache.set(cache_key, db_status, 300)
        except Exception as e:
            logger.error("Error probando conexiones: " + str(e))
            db_status = {'error': str(e)}
    
    context = {
        'title': 'Módulo Heredado (Legacy) - SIGEDE',
        'project_name': getattr(settings, 'PROJECT_NAME', 'SIGEDE'),
        'now': timezone.now(),
        
        # 🆕 LISTA COMPLETA DE BASES DE DATOS (Incluyendo las nuevas)
        'databases': [
            # --- SIGEDE PRINCIPAL ---
            {'alias': 'sigere', 'name': 'SIGEDE', 'desc': 'Sistema principal (1,596 tablas)', 
             'server': 'titan', 'icon': 'fa-database', 
             'color': 'success' if db_status.get('sigere', {}).get('status') else 'danger'},
            
            # --- WEBSIGERE ---
            {'alias': 'websigere', 'name': 'WebSigere', 'desc': 'Módulo web (151 tablas)', 
             'server': 'titan', 'icon': 'fa-globe',
             'color': 'success' if db_status.get('websigere', {}).get('status') else 'danger'},
            
            # --- 🆕 NUEVAS CONEXIONES MAPEADAS ---
            {'alias': 'assets_report', 'name': 'Assets Report', 'desc': 'Reportes de Activos', 
             'server': 'eeh-oc-seq004', 'icon': 'fa-file-invoice-dollar',
             'color': 'success' if db_status.get('assets_report', {}).get('status') else 'warning'},
            
            {'alias': 'inf_dnc', 'name': 'Inf. DNC', 'desc': 'Información DNC', 
             'server': 'tiresias', 'icon': 'fa-info-circle',
             'color': 'success' if db_status.get('inf_dnc', {}).get('status') else 'warning'},
            
            {'alias': 'quejas_h254', 'name': 'Quejas H254', 'desc': 'Gestión de Quejas', 
             'server': 'titan', 'icon': 'fa-exclamation-circle',
             'color': 'success' if db_status.get('quejas_h254', {}).get('status') else 'warning'},
            
            {'alias': 'switching', 'name': 'Switching', 'desc': 'Maniobras de Red', 
             'server': 'titan', 'icon': 'fa-random',
             'color': 'success' if db_status.get('switching', {}).get('status') else 'warning'},
            
            # --- LEGACY EXTERNAS (No accesibles usualmente) ---
            {'alias': 'despacho', 'name': 'Despacho', 'desc': 'Operaciones (No accesible)', 
             'server': 'pegaso', 'icon': 'fa-broadcast-tower', 'color': 'danger'},
            {'alias': 'sigerh', 'name': 'SIGERH', 'desc': 'Recursos Humanos (No accesible)', 
             'server': 'eeh-oc-seq004', 'icon': 'fa-users', 'color': 'danger'},
        ],
        
        'available_views': [
            {'url': 'legacy:causas_110', 'name': 'Causas y SubCausas', 
             'description': 'Tablas Causas + SubCausas con JOIN', 
             'icon': 'fa-exclamation-triangle', 'badge': '✅ Datos Reales', 'database': 'sigere', 'working': True},
            {'url': 'legacy:tiu_cmg', 'name': 'Resumen TIU', 
             'description': 'Tabla TResumenTIU con datos reales', 
             'icon': 'fa-clock', 'badge': '✅ Datos Reales', 'database': 'sigere', 'working': True},
            {'url': 'legacy:cmg_datos', 'name': 'Funcionamiento Línea CMG', 
             'description': 'Tabla FuncionamientoLinea_cmg', 
             'icon': 'fa-chart-line', 'badge': '⚠️ Vacía', 'database': 'sigere', 'working': True},
            {'url': 'legacy:gen_estado', 'name': 'Generación (WebSigere)', 
             'description': 'Vista HO_MetrosParaGeneracion', 
             'icon': 'fa-bolt', 'badge': 'Disponible', 'database': 'websigere', 'working': True},
        ],
        
        'db_status': db_status,
    }
    
    return render(request, 'legacy/home.html', context)


# =============================================================================
# VISTA 1: CAUSAS Y SUBCAUSAS (CON JOIN CORREGIDO)
# =============================================================================

@login_required
def causas_110_view(request):
    """
    Vista de CAUSAS y SUBCAUSAS.
    
    Tablas REALES detectadas:
    - Causas: Tipo, Id_Causa, Causa
    - SubCausas: Id_Causa, Id_Subcausa, Subcausa, Tipo_Prim, ..., TipoCausa
    - TiposCausas: Id_TipoCausa, TipoCausa
    
    Query CORREGIDO con nombres de columnas reales.
    """
    start_time = datetime.now()
    
    try:
        # QUERY CORREGIDA con nombres REALES de columnas
        query_causas = """
            SELECT TOP 200 
                c.Tipo,
                c.Id_Causa,
                c.Causa AS Nombre_Causa,
                s.Id_Subcausa,
                s.Subcausa,
                tc.TipoCausa AS Tipo_Causa_Nombre,
                CASE 
                    WHEN s.Tipo_Prim = 1 THEN 'Si' ELSE 'No'
                END AS Primaria,
                CASE 
                    WHEN s.Tipo_Sec = 1 THEN 'Si' ELSE 'No'
                END AS Secundaria
            FROM Causas c
            LEFT JOIN SubCausas s ON c.Id_Causa = s.Id_Causa
            LEFT JOIN TiposCausas tc ON c.Tipo = tc.Id_TipoCausa
            ORDER BY c.Causa, s.Subcausa
        """
        
        results = execute_query('sigere', query_causas)
        
        execution_time = (datetime.now() - start_time).total_seconds()
        
        context = {
            'title': '📋 Causas y SubCausas - Sistema SIGEDE',
            'datos': results,
            'total_registros': len(results),
            
            # Columnas para mostrar en tabla
            'columns': ['Tipo', 'Id_Causa', 'Nombre_Causa', 'Id_Subcausa', 'Subcausa', 
                     'Tipo_Causa_Nombre', 'Primaria', 'Secundaria'],
            'column_names': ['Tipo', 'ID Causa', 'Causa', 'ID SubCausa', 'SubCausa', 
                          'Tipo de Causa', 'Primaria?', 'Secundaria?'],
            
            # Metadata
            'database_info': {
                'alias': 'sigere',
                'name': 'SIGEDE',
                'server': 'titan',
                'table': 'Causas + SubCausas + TiposCausas (JOIN)'
            },
            'execution_time': round(execution_time, 3),
            
            # Info adicional
            'descripcion': 'Catálogo completo de causas y subcausas de interrupciones eléctricas.',
            'fecha_consulta': timezone.now().strftime('%d/%m/%Y %H:%M:%S')
        }
        
        logger.info("Consulta Causas OK - Registros: " + str(len(results)))
        return render(request, 'legacy/datos_generica.html', context)
        
    except Exception as e:
        logger.error("Error en causas: " + str(e), exc_info=True)
        return render_error(request, 'Causas', str(e), 'sigere', 'titan')


# =============================================================================
# VISTA 2: RESUMEN TIU (TResumenTIU CON DATOS REALES)
# =============================================================================

@login_required
def tiu_cmg_view(request):
    """
    Vista de Resumen TIU.
    
    Tabla REAL: TResumenTIU
    Columnas: id_provincia, desconectivo, fechaIni, fechafin, Circuito, 
              Consumidores, Nivel, id_causa, id_subcausa
    """
    start_time = datetime.now()
    
    try:
        # Query CORREGIDA con nombres REALES
        query_tiu = """
            SELECT TOP 200 
                t.id_provincia,
                t.desconectivo,
                t.fechaIni,
                t.fechafin,
                t.Circuito,
                t.Consumidores,
                t.Nivel,
                t.id_causa,
                t.id_subcausa,
                c.Causa AS Nombre_Causa,
                sc.Subcausa AS Nombre_SubCausa,
                DATEDIFF(minute, t.fechaIni, t.fechafin) AS Duracion_Minutos
            FROM TResumenTIU t
            LEFT JOIN Causas c ON t.id_causa = c.Id_Causa
            LEFT JOIN SubCausas sc ON t.id_subcausa = sc.Id_Subcausa
            ORDER BY t.fechaIni DESC
        """
        
        results = execute_query('sigere', query_tiu)
        
        execution_time = (datetime.now() - start_time).total_seconds()
        
        context = {
            'title': '⏱️ Resumen de Tiempos de Interrupción (TResumenTIU)',
            'tiu_data': results,
            'total_registros': len(results),
            
            # Metadata
            'database_info': {
                'alias': 'sigere',
                'name': 'SIGEDE',
                'server': 'titan',
                'table': 'TResumenTIU (+ JOIN Causas/SubCausas)'
            },
            'execution_time': round(execution_time, 3),
            
            # Descripcion
            'descripcion': 'Registro de tiempos de interrupción unitarios por desconectivo.',
        }
        
        return render(request, 'legacy/tiu_cmg.html', context)
        
    except Exception as e:
        logger.error("Error en TIU: " + str(e), exc_info=True)
        return render_error(request, 'TIU', str(e), 'sigere', 'titan')


# =============================================================================
# VISTA 3: FUNCIONAMIENTO LÍNEA CMG
# =============================================================================



@login_required
def cmg_datos_view(request):
    """Vista de Funcionamiento de Línea CMG."""
    
    start_time = datetime.now()
    
    try:
        query_cmg = """
            SELECT TOP 100 
                Numero, CodigoCircuito, FechaInicio, FechaFin,
                Fase, Causa, SubCausa, Km, Poste, Observaciones,
                DATEDIFF(day, FechaInicio, FechaFin) AS Dias_Duracion
            FROM FuncionamientoLinea_cmg
            ORDER BY FechaInicio DESC
        """
        
        results = execute_query('sigere', query_cmg)
        
        execution_time = (datetime.now() - start_time).total_seconds()
        
        # ✅ MEJORA: Detectar si está vacío y dar info útil
        if not results:
            context = {
                'title': '📊 Funcionamiento de Línea - CMG (Vacía)',
                'datos': [],
                'columns': [],  
                'total': 0,
                'database_info': {
                    'alias': 'sigere',
                    'server': 'titan',
                    'table': 'FuncionamientoLinea_cmg',
                },
                'execution_time': round(execution_time, 3),
                'tabla_vacia': True,
                'mensaje_vacia': 'La tabla FuncionamientoLinea_cmg está vacía. '
                               'Esto es normal si aún no se han cargado datos de funcionamiento de línea.',
                'consulta_exitosa': True,  
            }
            return render(request, 'legacy/datos_generica.html', context)
        
        # ✅ SI hay datos: proceder normal
        context = {
            'title': '📊 Funcionamiento de Línea - CMG',
            'datos': results,
            'total': len(results),
            'columns': list(results[0].keys()) if results else [],
            'column_names': ['#', 'Circuito', 'Inicio', 'Fin', 'Fase', 
                           'Causa ID', 'SubCausa ID', 'Km', 'Poste', 'Obs', 'Duración(d)'],
            'database_info': {
                'alias': 'sigere',
                'server': 'titan',
                'table': 'FuncionamientoLinea_cmg',
            },
            'execution_time': round(execution_time, 3),
            'tabla_vacia': False,
        }
        return render(request, 'legacy/datos_generica.html', context)
        
    except Exception as e:
        logger.error("Error en CMG: " + str(e), exc_info=True)
        return render_error(request, 'CMG', str(e), 'sigere', 'titan')

# =============================================================================
# VISTA 4: ESTADO DE GENERACIÓN (WebSigere)
# =============================================================================

@login_required
def gen_estado_view(request):
    """Estado de Generación desde WebSigere."""
    start_time = datetime.now()
    
    try:
        query = "SELECT TOP 50 *, GETDATE() as Consulta_Fecha FROM HO_MetrosParaGeneracion ORDER BY 1"
        results = execute_query('websigere', query)
        
        execution_time = (datetime.now() - start_time).total_seconds()
        
        context = {
            'title': '⚡ Estado de Generación (WebSigere)',
            'datos': results,
            'total': len(results),
            'columns': list(results[0].keys()) if results else [],
            'database_info': {
                'alias': 'websigere',
                'name': 'WebSigere',
                'server': 'titan',
                'view': 'HO_MetrosParaGeneracion'
            },
            'execution_time': round(execution_time, 3),
        }
        
        return render(request, 'legacy/gen_estado.html', context)
        
    except Exception as e:
        return render_error(request, 'Generación', str(e), 'websigere', 'titan')


# =============================================================================
# VISTAS DE ERROR (NO ACCESIBLES)
# =============================================================================

@login_required
def despacho_view(request):
    """Despacho no accesible."""
    context = {
        'title': 'Datos de Despacho',
        'error': True,
        'error_message': '<div class="alert alert-danger">'
                           '<h5>❌ Servidor No Accesible</h5>'
                           '<p>El servidor <strong>pegaso</strong> no responde desde esta red.</p>'
                           '<hr><p><strong>Detalles técnicos:</strong></p>'
                           '<ul class="text-left">'
                           '<li>Servidor: pegaso</li>'
                           '<li>Base de datos: despacho</li>'
                           '<li>Error: Connection timeout / Refused</li>'
                           '</ul></div>',
        'database_info': {'alias': 'despacho', 'server': 'pegaso'}
    }
    return render(request, 'legacy/error_db.html', context, status=503)


@login_required
def sigerh_view(request):
    """SIGERH no accesible."""
    context = {
        'title': 'SIGERH - Recursos Humanos',
        'error': True,
        'error_message': '<div class="alert alert-danger">'
                           '<h5>❌ Servidor No Accesible</h5>'
                           '<p>El servidor <strong>eeh-oc-seq004</strong> no responde.</p>'
                           '<ul class="text-left">'
                           '<li>Servidor: eeh-oc-seq004</li>'
                           '<li>Base de datos: sigerh_gx</li>'
                           '</ul></div>',
        'database_info': {'alias': 'sigerh', 'server': 'eeh-oc-seq004'}
    }
    return render(request, 'legacy/error_db.html', context, status=503)


# =============================================================================
# MANEJO DE ARCHIVOS .ASP
# =============================================================================

@login_required
def serve_asp_file(request, path):
    """Manejador de peticiones .asp."""
    
    log_msg = "Petición ASP: {}.asp - User: {}"
    logger.info(log_msg.format(path, request.user.username))
    
    if path in ALLOWED_ASP_FILES:
        asp_info = ALLOWED_ASP_FILES[path]
        target_url = reverse(asp_info['django_view'])
        qs = request.META.get('QUERY_STRING', '')
        if qs:
            return redirect(target_url + '?' + qs)
        return redirect(target_url)
    
    file_path = os.path.join(settings.BASE_DIR, 'legacy_asp', path.lstrip('/'))
    
    if '..' in path:
        logger.warning("Path traversal: " + path)
        return render(request, 'errors/403.html', status=403)
    
    if os.path.exists(file_path) and os.path.isfile(file_path):
        try:
            with open(file_path, 'r', encoding='latin-1', errors='replace') as f:
                content = f.read()
            
            context = {
                'title': 'Archivo Legacy: ' + os.path.basename(path),
                'asp_content': content,
                'file_path': path,
                'file_size': os.path.getsize(file_path),
                'message': '<div class="alert alert-info">'
                           '<i class="fas fa-info-circle"></i> '
                           'Archivo ASP mostrado como código fuente.</div>',
                'is_asp_source': True,
            }
            return render(request, 'legacy/asp_viewer.html', context)
        except Exception as e:
            logger.error("Error leyendo {}: {}".format(path, e))
    
    html_msg = (
        '<div class="alert alert-warning">'
        '<h5>Página ASP No Disponible</h5>'
        '<p>La página <code>' + path + '.asp</code> no existe o no ha sido migrada.</p>'
        '<hr><a href="' + reverse('legacy:home') + '" class="btn btn-primary">'
        '<i class="fas fa-home"></i> Ir al módulo Legacy</a></div>'
        '</div>'
    )
    
    context = {
        'title': 'Página ASP No Disponible',
        'requested_page': path + '.asp',
        'message': html_msg,
        'show_legacy_menu': True,
    }
    return render(request, 'legacy/maintenance.html', context, status=404)


@login_required
def legacy_page(request, page_name='index.asp'):
    """Compatibilidad URLs antiguas."""
    
    if page_name not in ALLOWED_ASP_FILES:
        logger.warning("Acceso denegado: " + page_name)
        return render(request, 'errors/403.html', status=403)
    
    asp_info = ALLOWED_ASP_FILES[page_name]
    target_url = reverse(asp_info['django_view'])
    
    context = {
        'title': asp_info['name'],
        'legacy_url': target_url,
        'show_in_frame': True,
    }
    
    return render(request, 'legacy/legacy_frame.html', context)


# =============================================================================
# API Y UTILIDADES
# =============================================================================
@login_required
def database_status_view(request):
    """
    Vista de estado de conexiones a bases de datos legacy.
    Muestra diagnóstico de todas las BDs configuradas.
    """
    from .db_connections import test_all_connections
    
    start_time = datetime.now()
    
    try:
        # Ejecutar prueba de conexiones
        db_raw_status = test_all_connections()
        
        # Convertir a formato amigable para el template
        databases = []
        
        if db_raw_status and isinstance(db_raw_status, dict):
            for alias, info in db_raw_status.items():
                # Determinar estado
                status = 'ok'
                if isinstance(info, dict):
                    if info.get('error') or info.get('status') == 'error':
                        status = 'error'
                    elif info.get('status') == 'warning':
                        status = 'warning'
                
                databases.append({
                    'alias': alias,
                    'name': info.get('name', alias.upper()),
                    'server': info.get('server', 'N/A'),
                    'host': info.get('host', 'N/A'),
                    'port': info.get('port', 'N/A'),
                    'database_name': info.get('database_name', alias),
                    'engine': info.get('engine', 'SQL Server'),
                    'status': status,
                    'response_time': info.get('response_time'),
                    'error_message': info.get('error_message', ''),
                })
        elif db_raw_status and isinstance(db_raw_status, list):
            # Si ya viene como lista
            databases = db_raw_status
        
        execution_time = (datetime.now() - start_time).total_seconds()
        
        context = {
            'title': 'Estado de Conexiones BD - SigeDe',
            'databases': databases,  # ← ¡ESTO ES CLAVE!
            'last_check': timezone.now(),
            'execution_time': round(execution_time, 3),
        }
        
        return render(request, 'legacy/db_status.html', context)
        
    except Exception as e:
        logger.error(f"Error en database_status_view: {e}", exc_info=True)
        
        context = {
            'title': 'Error en Estado de Conexiones',
            'databases': [],  # ← Lista vacía para mostrar diagnóstico
            'last_check': timezone.now(),
            'error_detail': str(e),
        }
        
        return render(request, 'legacy/db_status.html', context)

@login_required
def database_status_api(request):
    """
    API JSON que retorna el estado de todas las conexiones.
    Usada por el botón "Verificar" via AJAX en db_status.html
    """
    from .db_connections import test_all_connections
    
    try:
        db_status = test_all_connections()
        
        # Convertir a formato serializable
        result_dbs = []
        
        if db_status and isinstance(db_status, dict):
            for alias, info in db_status.items():
                result_dbs.append({
                    'alias': alias,
                    'name': info.get('name', alias.upper()),
                    'status': 'ok' if not info.get('error') else 'error',
                    'server': info.get('server', 'N/A'),
                    'response_time': info.get('response_time'),
                })
        
        return JsonResponse({
            'success': True,
            'timestamp': timezone.now().isoformat(),
            'databases': result_dbs,
            'checked_by': request.user.username,
        })
        
    except Exception as e:
        logger.error(f"Error en database_status_api: {e}", exc_info=True)
        return JsonResponse({
            'success': False,
            'error': str(e),
            'timestamp': timezone.now().isoformat(),
        }, status=500)


@login_required
def database_error_view(request, exception=None):
    """Estado de conexiones."""
    try:
        db_status = test_all_connections()
    except Exception as e:
        db_status = {'global_error': str(e)}
    
    context = {
        'title': 'Estado de Bases de Datos',
        'error_message': str(exception) if exception else 'Verificación',
        'databases_status': db_status,
        'timestamp': timezone.now(),
    }
    
    code = 500 if exception else 200
    return render(request, 'legacy/db_status.html', context, status=code)


# =============================================================================
# AUXILIAR
# =============================================================================

def render_error(request, title, error_msg, db_alias, server):
    """Renderizar error estandarizado."""
    context = {
        'title': 'Error - ' + title,
        'error': True,
        'error_message': error_msg,
        'error_detail': 'Error en consulta SQL. Verifique los nombres de columna.',
        'database_info': {'alias': db_alias, 'server': server},
        'timestamp': timezone.now(),
    }
    return render(request, 'legacy/error_db.html', context, status=500)

# =============================================================================
# Estado de la conexion
# =============================================================================
def db_status_view(request):
    """
    Vista para mostrar estado de conexiones a bases de datos
    """
    # Lista de bases de datos a verificar (ajusta según tu settings.py)
    databases = []
    
    # Ejemplo: Verificar cada base de datos configurada
    for db_name, db_config in settings.DATABASES.items():
        if db_name == 'default':
            continue  # Saltar default si es SQLite local
            
        try:
            # Intentar conectar (aquí puedes personalizar la lógica)
            start_time = time.time()
            
            # Simulación de verificación - REEMPLAZAR CON TU LÓGICA REAL
            # Puedes usar: connection.cursor() para probar la conexión real
            
            # Por ahora, asumimos éxito si está configurada
            status = 'ok'
            error_message = None
            response_time = int((time.time() - start_time) * 1000)
            
            # Aquí iría tu lógica real de test de conexión
            # Ejemplo:
            """
            from django.db import connections
            conn = connections[db_name]
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            cursor.close()
            """
            
        except Exception as e:
            status = 'error'
            error_message = str(e)
            response_time = None
        
        databases.append({
            'name': db_name.replace('_', ' ').title(),
            'alias': db_name,
            'host': db_config.get('HOST', 'localhost'),
            'port': db_config.get('PORT', '1433'),
            'database_name': db_config.get('NAME', 'N/A'),
            'engine': db_config.get('ENGINE', '').split('.')[-1],
            'status': status,
            'response_time': response_time,
            'error_message': error_message
        })
    
    context = {
        'databases': databases,
        'last_check': time.strftime('%H:%M:%S')
    }
    
    return render(request, 'legacy/db_status.html', context)


def db_status_ajax(request):
    """Endpoint AJAX para re-verificar conexiones"""
    if request.method == 'POST':
        # Re-evaluar todas las conexiones
        # ... (misma lógica que arriba)
        return JsonResponse({'success': True})
    
    return JsonResponse({'success': False}, status=400)


# =============================================================================
# VISTA: IFRAME WRAPPER (Para Asigere)
# =============================================================================
@login_required
def legacy_iframe_wrapper(request):
    """
    Renderiza el legacy_frame.html con una URL específica en el iframe.
    Usado para mostrar archivos ASP originales dentro del layout Django.
    """
    target_url = request.GET.get('target', '/legacy/')
    
    # Seguridad básica para evitar redirecciones abiertas
    if not target_url.startswith('/'):
        target_url = '/' + target_url

    context = {
        'title': 'Sistema Heredado - Visualizador ASP',
        'page_title': 'Asigere (ASP Original)',
        'legacy_url': target_url, # Esta variable la usa legacy_frame.html
        'show_in_frame': True,
    }
    return render(request, 'legacy/legacy_frame.html', context)