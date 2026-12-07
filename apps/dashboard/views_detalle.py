"""
==============================================================================
VISTAS PARA DATOS DETALLADOS - VERSIÓN FINAL (100% Compatible Django 3.2)
==============================================================================
✅ Sin variables con _ (guion bajo) en templates
✅ Usa 'cols' en lugar de '_cols'
✅ Usa 'EstadoDisplay' y 'EstadoColor' en lugar de '_EstadoDisplay' y '_EstadoColor'
==============================================================================
"""

import logging
from datetime import datetime
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_GET
from .views import DB, safe_int, safe_float

logger = logging.getLogger(__name__)

# =============================================================================
# CONFIGURACIÓN DE COLUMNAS
# =============================================================================

COLUMNAS_CONFIG = {
    'HO_Quejas': [
        'folio', 'FechaFormatted', 'FechaBuscarFormatted', 'EstadoDisplay',
        'CircuitoDisplay', 'InformanteDisplay', 'TelefonoDisplay', 
        'DireccionCorta', 'DescripcionCorta', 'causa', 'subcausa', 'tipo'
    ],
    'InterrupcionesDNC': [
        'ID', 'FechaHoraFormatted', 'TransmisionCount', 'SubtransmisionCount',
        'PrimarioCount', 'SecundarioCount', 'ServicioCount',
        'CausaDisplay', 'AfectadosCount', 'TpromValue', 'TmaxValue', 'CausaMaxCorta'
    ],
    'Orden_ViaLibre': [
        'Folio', 'FechaConcedeFormatted', 'Estado', 'SubestacionDisplay',
        'TrabajoCorto', 'ObservacionesCortas', 'InstalacionDisplay', 'CantHombresDisplay'
    ],
    'SolicitudPermisosdeTrabajo': [
        'Id_Permiso', 'FechaFormatted', 'Estado', 'SubestacionDisplay',
        'EquipoCorto', 'ObsCortas', 'InstalacionDisplay', 'TipoTrabajo'
    ],
    'MedicionTierra': [
        'Instalacion', 'TipoMedicion', 'MedicionAntes', 'MedicionDespues'
    ],
    'InstalacionDesconectivos': [
        'Codigo', 'TipoInstalacion', 'EstadoOperativoDisplay', 
        'UbicacionDisplay', 'Funcion', 'ProblemaDetectado'
    ],
    'Defectos': [
        'Id_Defecto', 'FechaFormatted', 'Estado', 'ResueltoDisplay',
        'InstalacionDisplay', 'PrioridadDisplay', 'ObsCortas', 'TipoInstDisplay'
    ],
    'EquiposDañados': [
        'EquipoDisplay', 'InstalacionDisplay', 'FechaFormatted', 'EstadoDisplay',
        'ProcesadoDisplay', 'FaseDisplay', 'ObsCortas', 'CausaDefDisplay'
    ],
    'MES_BalancePor_CtoPrimario': [
        'ctoPrimario', 'mes', 'anno', 'PorcReal', 'PorcCalc', 
        'ConsumoDisplay', 'EstadoDisplay'
    ]
}

# =============================================================================
# HELPER: Formatear registros para templates Django 3.2
# =============================================================================

class ColumnaData:
    """Objeto simple para representar una celda de tabla."""
    
    def __init__(self, col_name, valor, registro_original):
        self.col = col_name
        self.value = valor
        self.row = registro_original
    
    def __str__(self):
        if self.value is None:
            return 'NULL'
        v = str(self.value)
        if len(v) > 60:
            return v[:57] + '...'
        return v
    
    def __bool__(self):
        return self.value is not None


def formatear_registros_para_template(registros, columnas):
    """
    Convierte lista de dicts a formato iterable para templates Django 3.2.
    """
    if not registros:
        return []
    
    resultados = []
    for reg in registros:
        cols_data = []
        for col in columnas:
            valor = reg.get(col)
            cols_data.append(ColumnaData(col, valor, reg))
        
        reg['cols'] = cols_data
        reg['columns_count'] = len(columnas)
        resultados.append(reg)
    
    return resultados

# =============================================================================
# VISTA: SUBESTACIONES RESUMEN (IGUAL QUE SubestacionesResumen.ASP)
# =============================================================================

@login_required
@require_GET
def detalle_subestaciones(request):
    """✅ NUEVA: Página de Subestaciones idéntica al ASP SubestacionesResumen.asp"""
    from apps.legacy.db_connections import execute_query as eq_ws
    
    context = {
        'titulo': 'Resumen de Sub-Estaciones Propias',
        'icono': 'fas fa-industry',
        'color': 'blue',
        'provincial': None,
        'unidades': [],
        'error': None,
        'fecha_generacion': datetime.now().strftime('%d/%m/%Y %H:%M')
    }
    
    try:
        sql_sp = "EXEC dbo.Webcmg_SubestacionesResumenInst"
        logger.info(f"🔍 Ejecutando SP Subestaciones: {sql_sp}")
        
        resultados = eq_ws('websigere', sql_sp)
        
        if resultados and len(resultados) > 0:
            row_prov = resultados[0]
            
            context['provincial'] = {
                'tran_ex_sub': safe_int(row_prov.get('ExTranT')),
                'tran_ex_transf': safe_int(row_prov.get('TfTExT')),
                'tran_ex_mva': safe_float(row_prov.get('KvaTExT')),
                'tran_dis_sub': safe_int(row_prov.get('DisTranT')),
                'tran_dis_transf': safe_int(row_prov.get('TfTDT')),
                'tran_dis_mva': safe_float(row_prov.get('KvaTDT')),
                'subt_ex_sub': safe_int(row_prov.get('ExSTranT')),
                'subt_ex_transf': safe_int(row_prov.get('TfExST')),
                'subt_ex_mva': safe_float(row_prov.get('KvaExST')),
                'subt_13_sub': safe_int(row_prov.get('Dis13STo')),
                'subt_13_transf': safe_int(row_prov.get('Tf13DSTo')),
                'subt_13_mva': safe_float(row_prov.get('Kva13DSTo')),
                'subt_4_sub': safe_int(row_prov.get('Dis4STo')),
                'subt_4_transf': safe_int(row_prov.get('Tf4DSTo')),
                'subt_4_mva': safe_float(row_prov.get('Kva4DSTo')),
                'total_tran': (safe_int(row_prov.get('ExTranT')) or 0) + (safe_int(row_prov.get('DisTranT')) or 0),
                'total_subt': (safe_int(row_prov.get('ExSTranT')) or 0) + (safe_int(row_prov.get('Dis13STo')) or 0) + (safe_int(row_prov.get('Dis4STo')) or 0),
            }
            
            unidades = []
            for i, row in enumerate(resultados[1:], start=1):
                unidad = {
                    'numero': i,
                    'nombre': row.get('Nombre', f'Unidad {i}'),
                    'id_ea': row.get('Ea', ''),
                    'tran_ex_sub': safe_int(row.get('ExTran')),
                    'tran_ex_transf': safe_int(row.get('TfExT')),
                    'tran_ex_mva': safe_float(row.get('KvaExT')),
                    'tran_dis_sub': safe_int(row.get('DisTran')),
                    'tran_dis_transf': safe_int(row.get('TfDT')),
                    'tran_dis_mva': safe_float(row.get('KvaDT')),
                    'subt_ex_sub': safe_int(row.get('ExSTran')),
                    'subt_ex_transf': safe_int(row.get('TfExST')),
                    'subt_ex_mva': safe_float(row.get('KvaExST')),
                    'subt_13_sub': safe_int(row.get('Dis13ST')),
                    'subt_13_transf': safe_int(row.get('Tf13DST')),
                    'subt_13_mva': safe_float(row.get('Kva13DST')),
                    'subt_4_sub': safe_int(row.get('Dis4ST')),
                    'subt_4_transf': safe_int(row.get('Tf4DST')),
                    'subt_4_mva': safe_float(row.get('Kva4DST')),
                }
                unidades.append(unidad)
            
            context['unidades'] = unidades
            context['total_unidades'] = len(unidades)
            logger.info(f"✅ Subestaciones SP: Provincial + {len(unidades)} unidades")
            
    except Exception as e:
        error_msg = str(e)
        logger.error(f"❌ Error Subestaciones SP: {error_msg}", exc_info=True)
        context['error'] = f"Error: {error_msg[:200]}"
    
    return render(request, 'dashboard/detalle/subestaciones_resumen.html', context)


# =============================================================================
# VISTA: BANCOS DE TRANSFORMADORES (IGUAL QUE BcoInstaladosResumen.ASP)
# =============================================================================
@login_required
@require_GET
def detalle_bancos_transformadores(request):
    """✅ NUEVA: Página de Bancos de Transformadores idéntica al ASP BcoInstaladosResumen.asp"""
    from apps.legacy.db_connections import execute_query as eq_ws
    
    context = {
        'titulo': 'Resumen de Bancos Instalados',
        'icono': 'fas fa-server',
        'color': 'cyan',
        'provincial': None,
        'unidades': [],
        'error': None,
        'fecha_generacion': datetime.now().strftime('%d/%m/%Y %H:%M')
    }
    
    try:
        sql_sp = "EXEC dbo.Webcmg_BancosResumenInst"
        logger.info(f"🔍 Ejecutando SP Bancos: {sql_sp}")
        
        resultados = eq_ws('websigere', sql_sp)
        
        if resultados and len(resultados) > 0:
            row_prov = resultados[0]
            
            context['provincial'] = {
                'total_bancos': safe_int(row_prov.get('TBanco')),
                'total_transformadores': safe_int(row_prov.get('TTran')),
                'total_kva': safe_float(row_prov.get('TKva')),
                'bancos_excl': safe_int(row_prov.get('TBEx')),
                'transformadores_excl': safe_int(row_prov.get('TTEx')),
                'kva_excl': safe_float(row_prov.get('TKvaEx')),
            }
            
            unidades = []
            for i, row in enumerate(resultados[1:], start=1):
                unidad = {
                    'numero': i,
                    'nombre': row.get('OBEs'),
                    'unidad_id': row.get('Unidad', ''),
                    'bancos': safe_int(row.get('Bancos')),
                    'transformadores': safe_int(row.get('Transformadores')),
                    'kva': safe_float(row.get('KVA')),
                    'bancos_excl': safe_int(row.get('BancosEx')),
                    'transformadores_excl': safe_int(row.get('TransformadoresEx')),
                    'kva_excl': safe_float(row.get('KVAEx')),
                    'bancos_problema': safe_int(row.get('BcosProblema')),
                    'transf_problema': safe_int(row.get('TransfProblema')),
                    'porta_problema': safe_int(row.get('DropProblema')),
                    'pararrayos_problema': safe_int(row.get('PrayoProblema')),
                    'problemas_total': safe_int(row.get('PTotal')),
                }
                unidades.append(unidad)
            
            context['unidades'] = unidades
            context['total_unidades'] = len(unidades)
            logger.info(f"✅ Bancos SP: Provincial + {len(unidades)} unidades")
            
    except Exception as e:
        error_msg = str(e)
        logger.error(f"❌ Error Bancos SP: {error_msg}", exc_info=True)
        context['error'] = f"Error: {error_msg[:200]}"
    
    return render(request, 'dashboard/detalle/bancos_resumen.html', context)


# =============================================================================
# VISTA: Detalle de Quejas
# =============================================================================
@login_required
@require_GET
def detalle_quejas(request):
    context = {
        'titulo': 'Detalle de Quejas',
        'icono': 'fa-phone-alt',
        'color': 'purple',
        'columnas': [
            'folio', 'FechaFormatted', 'FechaBuscarFormatted', 'EstadoDisplay',
            'CircuitoDisplay', 'InformanteDisplay', 'TelefonoDisplay',
            'DireccionCorta', 'DescripcionCorta', 'causa', 'subcausa', 'tipo'
        ],
        'filtros_disponibles': {
            'estado': ['Pendiente', 'Pendiente Preasignada', 'En Proceso', 'Cerrada', 'Resuelta'],
            'fechas': ['Hoy', 'Ayer', 'Últimos 7 días', 'Este mes']
        }
    }
    
    try:
        fecha_param = request.GET.get('fecha', datetime.now().strftime('%Y-%m-%d'))
        estado_filter = request.GET.get('estado', '')

        try:
            f_dt = datetime.strptime(fecha_param, '%Y-%m-%d')
            dia = f_dt.strftime('%d')
            mes = f_dt.strftime('%m')
        except (ValueError, TypeError):
            hoy = datetime.now()
            dia, mes = hoy.strftime('%d'), hoy.strftime('%m')

        # ── MISMA fuente que get_estadisticas_quejas() ──
        from apps.legacy.db_connections import execute_query as eq_ws

        # Intentar SP detallado; si no existe, fallback a HO_Quejas
        try:
            resultados = eq_ws('websigere',
                "EXEC dbo.Webcmg_QuejasDiariasDetalle ?, ?, ?, ?, ?",
                [dia, mes, '%', estado_filter or '%', '%']) or []
        except Exception:
            # Fallback tabla directa con el mismo filtro de fecha
            where = f"CAST(fecha AS DATE) = '{fecha_param}'"
            if estado_filter and estado_filter.lower() != 'todas':
                if estado_filter.lower() == 'pendiente':
                    where += " AND (estado LIKE 'Pendiente%' OR estado IS NULL OR estado = '')"
                else:
                    where += f" AND estado LIKE '%{estado_filter}%'"

            sql = f"""
            SELECT TOP 500
                folio,
                CONVERT(VARCHAR(10), fecha, 103) as FechaFormatted,
                COALESCE(estado, 'Sin Estado') as EstadoDisplay,
                COALESCE(circuito, '') as CircuitoDisplay,
                COALESCE(informante, 'Sin informante') as InformanteDisplay,
                COALESCE(telefono, '') as TelefonoDisplay,
                LEFT(COALESCE(direccion, ''), 80) as DireccionCorta,
                LEFT(COALESCE(descripcion, ''), 120) as DescripcionCorta,
                causa, subcausa, tipo
            FROM HO_Quejas
            WHERE {where}
            ORDER BY fecha DESC
            """
            resultados = DB.query(sql, "Detalle_Quejas")
        
    except Exception as e:
        logger.error(f"❌ Error en detalle_quejas: {str(e)}", exc_info=True)
        context['error'] = str(e)[:300]
        context['registros'] = []
        context['total_registros'] = 0
        context['fecha'] = request.GET.get('fecha', datetime.now().strftime('%Y-%m-%d'))
    
    return render(request, 'dashboard/detalle/tabla_generica.html', context)


# =============================================================================
# VISTA: Detalle de Interrupciones
# =============================================================================
@login_required
@require_GET
def detalle_interrupciones(request):
    context = {
        'titulo': 'Detalle de Interrupciones',
        'icono': 'fa-bolt',
        'color': 'orange',
        'columnas': [
            'ID', 'FechaHoraFormatted', 'TransmisionCount', 'SubtransmisionCount',
            'PrimarioCount', 'SecundarioCount', 'ServicioCount',
            'CausaDisplay', 'AfectadosCount', 'TpromValue', 'TmaxValue', 'CausaMaxCorta'
        ],
        'filtros_disponibles': {
            'tipo': ['Transmisión', 'Subtransmisión', 'Primaria', 'Secundaria', 'Servicio', 'Todas']
        }
    }
    
    try:
        fecha_param = request.GET.get('fecha', datetime.now().strftime('%Y-%m-%d'))
        tipo_filter = request.GET.get('tipo', '')

        # ── MISMA fuente que get_interrupciones_dia() ──
        # Voltaje: 1=Primaria, 2=Secundaria, 3=Servicio, '%'=todas
        voltaje_map = {
            'primaria': '1', 'primarias': '1',
            'secundaria': '2', 'secundarias': '2',
            'servicio': '3',
        }
        voltaje_param = voltaje_map.get(tipo_filter.lower(), '%')

        from apps.legacy.db_connections import execute_query as eq_ws
        from datetime import datetime as _dt

        # Convertir fecha_param (YYYY-MM-DD) a YYYY.MM.DD
        try:
            f_dt = _dt.strptime(fecha_param, '%Y-%m-%d')
            fecha_sp = f_dt.strftime('%Y.%m.%d')
        except (ValueError, TypeError):
            fecha_sp = _dt.now().strftime('%Y.%m.%d')

        sql_sp = "EXEC dbo.Webcmg_List_Averias ?, ?, ?, ?, ?, ?, ?, ?, ?"
        resultados_raw = eq_ws('websigere', sql_sp, [
            fecha_sp, fecha_sp, '%', '%', '%', '%',
            voltaje_param, '%', 1,
        ]) or []

        # Normalizar columnas a las que espera el template
        resultados = []
        for r in resultados_raw:
            resultados.append({
                'ID': r.get('Id') or r.get('ID') or '',
                'FechaHoraFormatted': r.get('FechaFormatted') or r.get('Fecha', ''),
                'TransmisionCount': 0,
                'SubtransmisionCount': 0,
                'PrimarioCount': r.get('Cantidad', 0),
                'SecundarioCount': 0,
                'ServicioCount': 0,
                'CausaDisplay': r.get('Causa', 'Sin especificar'),
                'AfectadosCount': r.get('Afectados', 0),
                'TpromValue': r.get('Tprom', 0),
                'TmaxValue': r.get('Tmax', 0),
                'CausaMaxCorta': r.get('CausaMax', ''),
            })

        if resultados:
            context['registros'] = formatear_registros_para_template(
                resultados, context['columnas']
            )
            context['total_registros'] = len(resultados)
            total_tprom = sum(float(r.get('TpromValue', 0) or 0) for r in resultados)
            context['resumen'] = {
                'tiu_minutos': round(total_tprom, 2),
                'tiu_horas': round(total_tprom / 60, 2),
            }
        else:
            context['registros'] = []
            context['total_registros'] = 0

        context['fecha'] = fecha_param
        
    except Exception as e:
        logger.error(f"❌ Error detalle_interrupciones: {str(e)}", exc_info=True)
        context['error'] = str(e)[:300]
        context['registros'] = []
        context['total_registros'] = 0
        context['fecha'] = datetime.now().strftime('%Y-%m-%d')
    
    return render(request, 'dashboard/detalle/tabla_generica.html', context)


# =============================================================================
# VISTA: Órdenes de Vía Libre
# =============================================================================

@login_required
@require_GET
def detalle_vias_libres(request):
    context = {
        'titulo': 'Órdenes de Vía Libre',
        'icono': 'fa-road',
        'color': 'green',
        'columnas': [
            'Folio', 'FechaConcedeFormatted', 'Estado', 'SubestacionDisplay',
            'TrabajoCorto', 'ObservacionesCortas', 'InstalacionDisplay', 'CantHombresDisplay'
        ],
        'mapeo_estados': {
            3: ('Concedida', 'success'),
            4: ('Ejecutada', 'info'),
            5: ('Cerrada', 'secondary'),
            11: ('Cancelada', 'danger')
        },
        'filtros_disponibles': {
            'estado': ['Concedida (3)', 'Ejecutada (4)', 'Cerrada (5)', 'Cancelada (11)']
        }
    }
    
    try:
        dias_atras = int(request.GET.get('dias', 7))
        estado_filter = request.GET.get('estado', '')
        
        sql = f"""
        SELECT TOP 500
            Folio,
            CONVERT(VARCHAR(10), Fecha_Concede, 103) as FechaConcedeFormatted,
            Estado,
            COALESCE(Subestacion, '') as SubestacionDisplay,
            LEFT(COALESCE(Clase_Trabajo, ''), 100) as TrabajoCorto,
            LEFT(COALESCE(Observaciones, ''), 100) as ObservacionesCortas,
            COALESCE(Instalacion, '-') as InstalacionDisplay,
            ISNULL(Cant_Hombres, 0) as CantHombresDisplay
        FROM Orden_ViaLibre
        WHERE CAST(Fecha_Concede AS DATE) >= DATEADD(day, -{dias_atras}, CAST(GETDATE() AS DATE))
        """
        
        if estado_filter:
            try:
                estado_num = int(estado_filter.split('(')[1].split(')')[0]) if '(' in str(estado_filter) else int(estado_filter)
                sql += f" AND Estado = {estado_num}"
            except (ValueError, IndexError):
                pass
        
        sql += " ORDER BY Fecha_Concede DESC"
        
        logger.info(f"🔍 Query ViasLibres: {sql[:200]}...")
        resultados = DB.query(sql, "Detalle_ViasLibres")
        
        if resultados:
            for r in resultados:
                estado_num = r.get('Estado')
                if estado_num is not None:
                    try:
                        est_int = int(estado_num)
                        if est_int in context['mapeo_estados']:
                            nombre, color = context['mapeo_estados'][est_int]
                            r['EstadoDisplay'] = nombre      # ✅ SIN _
                            r['EstadoColor'] = color         # ✅ SIN _
                        else:
                            r['EstadoDisplay'] = f'Estado {est_int}'
                            r['EstadoColor'] = 'warning'
                    except (ValueError, TypeError):
                        r['EstadoDisplay'] = str(estado_num)
                        r['EstadoColor'] = 'secondary'
                else:
                    r['EstadoDisplay'] = 'Sin Estado'
                    r['EstadoColor'] = 'secondary'
            
            context['registros'] = formatear_registros_para_template(resultados, context['columnas'])
            context['total_registros'] = len(resultados)
        else:
            context['registros'] = []
            context['total_registros'] = 0
        
        context['fecha'] = datetime.now().strftime('%Y-%m-%d')
        
    except Exception as e:
        logger.error(f"❌ Error detalle_vias_libres: {str(e)}", exc_info=True)
        context['error'] = str(e)[:300]
        context['registros'] = []
        context['total_registros'] = 0
        context['fecha'] = datetime.now().strftime('%Y-%m-%d')
    
    return render(request, 'dashboard/detalle/tabla_generica.html', context)


# =============================================================================
# VISTA: Permisos de Trabajo
# =============================================================================

@login_required
@require_GET
def detalle_permisos(request):
    context = {
        'titulo': 'Permisos de Trabajo',
        'icono': 'fa-file-signature',
        'color': 'purple',
        'columnas': [
            'Id_Permiso', 'FechaFormatted', 'Estado', 'SubestacionDisplay',
            'EquipoCorto', 'ObsCortas', 'InstalacionDisplay', 'TipoTrabajo'
        ],
        'mapeo_estados': {
            1: ('Solicitado', 'warning'),
            3: ('Concedido', 'success'),
            4: ('Ejecutándose', 'info'),
            5: ('Completado', 'secondary'),
            11: ('Cancelado', 'danger')
        },
        'filtros_disponibles': {
            'estado': ['Solicitado (1)', 'Concedido (3)', 'Ejecutándose (4)', 'Completado (5)', 'Cancelado (11)']
        }
    }
    
    try:
        dias_atras = int(request.GET.get('dias', 7))
        estado_filter = request.GET.get('estado', '')
        
        sql = f"""
        SELECT TOP 500
            Id_Permiso,
            CONVERT(VARCHAR(10), FechaSolicitud, 103) as FechaFormatted,
            Estado,
            COALESCE(Subestacion, '') as SubestacionDisplay,
            LEFT(COALESCE(equipo, ''), 100) as EquipoCorto,
            LEFT(COALESCE(Observaciones, ''), 100) as ObsCortas,
            COALESCE(Instalacion, '-') as InstalacionDisplay,
            TipoTrabajo
        FROM SolicitudPermisosdeTrabajo
        WHERE CAST(FechaSolicitud AS DATE) >= DATEADD(day, -{dias_atras}, CAST(GETDATE() AS DATE))
        """
        
        if estado_filter:
            try:
                estado_num = int(estado_filter.split('(')[1].split(')')[0]) if '(' in str(estado_filter) else int(estado_filter)
                sql += f" AND Estado = {estado_num}"
            except (ValueError, IndexError):
                pass
        
        sql += " ORDER BY FechaSolicitud DESC"
        
        logger.info(f"🔍 Query Permisos: {sql[:200]}...")
        resultados = DB.query(sql, "Detalle_Permisos")
        
        if resultados:
            for r in resultados:
                estado_num = r.get('Estado')
                if estado_num is not None:
                    try:
                        est_int = int(estado_num)
                        if est_int in context['mapeo_estados']:
                            r['EstadoDisplay'], r['EstadoColor'] = context['mapeo_estados'][est_int]  # ✅ SIN _
                        else:
                            r['EstadoDisplay'] = f'Estado {est_int}'
                            r['EstadoColor'] = 'warning'
                    except (ValueError, TypeError):
                        r['EstadoDisplay'] = str(estado_num)
                        r['EstadoColor'] = 'secondary'
                else:
                    r['EstadoDisplay'] = 'Sin Estado'
                    r['EstadoColor'] = 'secondary'
            
            context['registros'] = formatear_registros_para_template(resultados, context['columnas'])
            context['total_registros'] = len(resultados)
        else:
            context['registros'] = []
            context['total_registros'] = 0
        
        context['fecha'] = datetime.now().strftime('%Y-%m-%d')
        
    except Exception as e:
        logger.error(f"❌ Error detalle_permisos: {str(e)}", exc_info=True)
        context['error'] = str(e)[:300]
        context['registros'] = []
        context['total_registros'] = 0
        context['fecha'] = datetime.now().strftime('%Y-%m-%d')
    
    return render(request, 'dashboard/detalle/tabla_generica.html', context)


# =============================================================================
# VISTA: Circuitos Fallados
# =============================================================================

@login_required
@require_GET
def detalle_circuitos_fallados(request):
    context = {
        'titulo': 'Circuitos con Mayor Frecuencia de Fallas',
        'icono': 'fa-trophy',
        'color': 'orange',
        'columnas': ['CodigoCircuito', 'NombreAntiguo', 'TotalFallas', 'UltimaFalla', 'Kmslineas', 'VoltajeNominal'],
    }
    
    try:
        anio = datetime.now().year
        
        sql = f"""
        SELECT TOP 50
            c.CodigoCircuito,
            c.NombreAntiguo,
            COUNT(q.folio) as TotalFallas,
            MAX(q.fecha) as UltimaFalla,
            c.Kmslineas,
            c.VoltajeNominal
        FROM CircuitosPrimarios c
        LEFT JOIN HO_Quejas q ON q.circuito = c.CodigoCircuito 
            AND YEAR(q.fecha) = {anio}
        GROUP BY c.CodigoCircuito, c.NombreAntiguo, c.Kmslineas, c.VoltajeNominal
        HAVING COUNT(q.folio) > 0
        ORDER BY TotalFallas DESC
        """
        
        logger.info(f"🔍 Query CircuitosFallados: {sql[:200]}...")
        resultados = DB.query(sql, "Detalle_CircuitosFallados")
        
        context['registros'] = formatear_registros_para_template(resultados, context['columnas']) if resultados else []
        context['total_registros'] = len(resultados) if resultados else 0
        context['fecha'] = datetime.now().strftime('%Y-%m-%d')
        
    except Exception as e:
        logger.error(f"❌ Error detalle_circuitos_fallados: {str(e)}", exc_info=True)
        context['error'] = str(e)[:300]
        context['registros'] = []
        context['total_registros'] = 0
        context['fecha'] = datetime.now().strftime('%Y-%m-%d')
    
    return render(request, 'dashboard/detalle/tabla_generica.html', context)


# =============================================================================
# VISTA: Desconectivos con Problemas
# =============================================================================

@login_required
@require_GET
def detalle_desconectivos_problemas(request):
    context = {
        'titulo': 'Desconectivos con Problemas Detectados',
        'icono': 'fa-tools',
        'color': 'red',
        'columnas': ['Codigo', 'TipoInstalacion', 'EstadoOperativoDisplay', 'UbicacionDisplay', 'Funcion', 'ProblemaDetectado'],
    }
    
    try:
        tipo_problema = request.GET.get('tipo', 'todos')
        
        sql = """
        SELECT TOP 500
            i.Codigo,
            i.TipoInstalacion,
            COALESCE(i.EstadoOperativo, 'Sin dato') as EstadoOperativoDisplay,
            COALESCE(i.BarrioPueblo, '') + ', ' + COALESCE(i.Calle, '') as UbicacionDisplay,
            i.Funcion,
            CASE 
                WHEN i.EstadoOperativo != 'O' AND i.EstadoOperativo IS NOT NULL THEN 'No Operativo'
                ELSE 'Operativo'
            END as ProblemaDetectado
        FROM InstalacionDesconectivos i
        WHERE 1=1
        """
        
        if tipo_problema == 'no_operativos':
            sql += " AND (i.EstadoOperativo != 'O' AND i.EstadoOperativo IS NOT NULL)"
        elif tipo_problema == 'operativos':
            sql += " AND i.EstadoOperativo = 'O'"
        
        sql += " ORDER BY i.Codigo"
        
        logger.info(f"🔍 Query Desconectivos: {sql[:200]}...")
        resultados = DB.query(sql, "Detalle_DescProblemas")
        
        context['registros'] = formatear_registros_para_template(resultados, context['columnas']) if resultados else []
        context['total_registros'] = len(resultados) if resultados else 0
        context['fecha'] = datetime.now().strftime('%Y-%m-%d')
        
    except Exception as e:
        logger.error(f"❌ Error detalle_desconectivos: {str(e)}", exc_info=True)
        context['error'] = str(e)[:300]
        context['registros'] = []
        context['total_registros'] = 0
        context['fecha'] = datetime.now().strftime('%Y-%m-%d')
    
    return render(request, 'dashboard/detalle/tabla_generica.html', context)


# =============================================================================
# VISTA: Defectos NT
# =============================================================================

@login_required
@require_GET
def detalle_defectos_nt(request):
    context = {
        'titulo': 'Notificaciones Técnicas (Defectos)',
        'icono': 'fa-clipboard-list',
        'color': 'orange',
        'columnas': [
            'Id_Defecto', 'FechaFormatted', 'Estado', 'ResueltoDisplay',
            'InstalacionDisplay', 'PrioridadDisplay', 'ObsCortas', 'TipoInstDisplay'
        ],
        'mapeo_estados': {
            0: ('Emitido', 'warning'),
            1: ('En Proceso', 'info'),
            2: ('Verificando', 'primary'),
            None: ('Sin Estado', 'secondary')
        },
        'filtros_disponibles': {'estado': ['Todos', 'Resueltos', 'Pendientes']}
    }
    
    try:
        dias = int(request.GET.get('dias', 90))
        estado_filter = request.GET.get('estado', '')
        
        sql = f"""
        SELECT TOP 500
            Id_Defecto,
            CONVERT(VARCHAR(10), Fecha, 103) as FechaFormatted,
            Estado,
            CASE WHEN Resuelto = 1 THEN '✅ Sí' ELSE '⏳ No' END as ResueltoDisplay,
            COALESCE(Instalacion, '') as InstalacionDisplay,
            ISNULL(Prioridad, 0) as PrioridadDisplay,
            LEFT(COALESCE(Observaciones, ''), 100) as ObsCortas,
            COALESCE(TipoInstalacion, '-') as TipoInstDisplay
        FROM Defectos
        WHERE Fecha >= DATEADD(day, -{dias}, GETDATE())
        """
        
        if estado_filter:
            if estado_filter.lower() == 'resueltos':
                sql += " AND Resuelto = 1"
            elif estado_filter.lower() == 'pendientes':
                sql += " AND (Resuelto = 0 OR Resuelto IS NULL)"
        
        sql += " ORDER BY Fecha DESC"
        
        logger.info(f"🔍 Query DefectosNT: {sql[:200]}...")
        resultados = DB.query(sql, "Detalle_NT")
        
        if resultados:
            for r in resultados:
                est = r.get('Estado')
                if est is not None:
                    try:
                        est_int = int(est)
                        if est_int in context['mapeo_estados']:
                            r['EstadoDisplay'], r['EstadoColor'] = context['mapeo_estados'][est_int]  # ✅ SIN _
                        else:
                            r['EstadoDisplay'] = f'Estado {est}'
                            r['EstadoColor'] = 'warning'
                    except (ValueError, TypeError):
                        r['EstadoDisplay'] = str(est)
                        r['EstadoColor'] = 'secondary'
                else:
                    r['EstadoDisplay'] = 'Sin Estado'
                    r['EstadoColor'] = 'secondary'
            
            context['registros'] = formatear_registros_para_template(resultados, context['columnas'])
            context['total_registros'] = len(resultados)
        else:
            context['registros'] = []
            context['total_registros'] = 0
        
        context['fecha'] = datetime.now().strftime('%Y-%m-%d')
        
    except Exception as e:
        logger.error(f"❌ Error detalle_defectos_nt: {str(e)}", exc_info=True)
        context['error'] = str(e)[:300]
        context['registros'] = []
        context['total_registros'] = 0
        context['fecha'] = datetime.now().strftime('%Y-%m-%d')
    
    return render(request, 'dashboard/detalle/tabla_generica.html', context)


# =============================================================================
# VISTA: Equipos FS
# =============================================================================

@login_required
@require_GET
def detalle_equipos_fs(request):
    context = {
        'titulo': 'Equipos Fuera de Servicio',
        'icono': 'fa-wrench',
        'color': 'red',
        'columnas': [
            'EquipoDisplay', 'InstalacionDisplay', 'FechaFormatted', 'EstadoDisplay',
            'ProcesadoDisplay', 'FaseDisplay', 'ObsCortas', 'CausaDefDisplay'
        ],
        'filtros_disponibles': {'estado': ['Todos', 'Dañados (D)', 'Procesados', 'Sin Procesar']}
    }
    
    try:
        dias = int(request.GET.get('dias', 180))
        estado_filter = request.GET.get('estado', '')
        
        sql = f"""
        SELECT TOP 500
            COALESCE(Equipo, 'Sin especificar') as EquipoDisplay,
            COALESCE(Instalacion, '') as InstalacionDisplay,
            CONVERT(VARCHAR(10), Fecha, 103) as FechaFormatted,
            COALESCE(Estado, '-') as EstadoDisplay,
            CASE WHEN procesado = 1 THEN '✅ Procesado' ELSE '⏳ Pendiente' END as ProcesadoDisplay,
            COALESCE(Fase, '-') as FaseDisplay,
            LEFT(COALESCE(Observaciones, ''), 100) as ObsCortas,
            ISNULL(CausaDefinitiva, 0) as CausaDefDisplay
        FROM EquiposDañados
        WHERE Fecha >= DATEADD(day, -{dias}, GETDATE())
        """
        
        if estado_filter:
            if 'dañad' in estado_filter.lower():
                sql += " AND Estado = 'D'"
            elif 'procesad' in estado_filter.lower() and 'sin' not in estado_filter.lower():
                sql += " AND procesado = 1"
            elif 'sin procesar' in estado_filter.lower():
                sql += " AND (procesado = 0 OR procesado IS NULL)"
        
        sql += " ORDER BY Fecha DESC"
        
        logger.info(f"🔍 Query EquiposFS: {sql[:200]}...")
        resultados = DB.query(sql, "Detalle_EquiposFS")
        
        if resultados:
            context['registros'] = formatear_registros_para_template(resultados, context['columnas'])
            context['total_registros'] = len(resultados)
        else:
            context['registros'] = []
            context['total_registros'] = 0
        
        context['fecha'] = datetime.now().strftime('%Y-%m-%d')
        
    except Exception as e:
        logger.error(f"❌ Error detalle_equipos_fs: {str(e)}", exc_info=True)
        context['error'] = str(e)[:300]
        context['registros'] = []
        context['total_registros'] = 0
        context['fecha'] = datetime.now().strftime('%Y-%m-%d')
    
    return render(request, 'dashboard/detalle/tabla_generica.html', context)


# =============================================================================
# VISTA: Balance Pérdidas
# =============================================================================

@login_required
@require_GET
def detalle_balance_perdidas(request):
    context = {
        'titulo': 'Balance de Pérdidas por Circuito Primario',
        'icono': 'fa-chart-line',
        'color': 'yellow',
        'columnas': ['ctoPrimario', 'mes', 'anno', 'PorcReal', 'PorcCalc', 'ConsumoDisplay', 'EstadoDisplay'],
    }
    
    try:
        anio = int(request.GET.get('anio', datetime.now().year))
        mes = int(request.GET.get('mes', datetime.now().month))
        
        sql = f"""
        SELECT TOP 500
            ctoPrimario,
            mes,
            anno,
            ROUND(ISNULL(pPorcPCtoDistribucion, 0), 2) as PorcReal,
            ROUND(ISNULL(pCtoDistribucion, 0), 2) as PorcCalc,
            ROUND(ISNULL(consumoEmpresa, 0), 2) as ConsumoDisplay,
            CASE 
                WHEN pPorcPCtoDistribucion <= 12.35 THEN '✅ Dentro Plan'
                WHEN pPorcPCtoDistribucion <= 13.58 THEN '⚠️ Leve'
                ELSE '❌ Crítico'
            END as EstadoDisplay
        FROM MES_BalancePor_CtoPrimario
        WHERE anno = {anio} AND mes = {mes}
        ORDER BY pPorcPCtoDistribucion DESC
        """
        
        logger.info(f"🔍 Query Perdidas: {sql[:200]}...")
        resultados = DB.query(sql, "Detalle_Perdidas")
        
        context['registros'] = formatear_registros_para_template(resultados, context['columnas']) if resultados else []
        context['total_registros'] = len(resultados) if resultados else 0
        context['periodo'] = f"{mes}/{anio}"
        context['fecha'] = f"{anio}-{mes:02d}-01"
        
    except Exception as e:
        logger.error(f"❌ Error detalle_balance_perdidas: {str(e)}", exc_info=True)
        context['error'] = str(e)[:300]
        context['registros'] = []
        context['total_registros'] = 0
        context['fecha'] = datetime.now().strftime('%Y-%m-%d')
    
    return render(request, 'dashboard/detalle/tabla_generica.html', context)

# =============================================================================
# VISTA: TIU MENSUAL - IGUAL QUE TiuPlanMensual.ASP
# =============================================================================

@login_required
@require_GET
def detalle_tiu_mensual(request):
    """
    ✅ NUEVO: Página de TIU Mensual idéntica al ASP TiuPlanMensual.asp
    
    Muestra:
    1. Resultado Provincial (Plan/Real mes y acumulado)
    2. Desglose por Unidades (UEB)
    
    Usa: WebSigere.dbo.Webcmg_TiuPlan(mes)
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    context = {
        'titulo': 'Plan y Real de TIU Mensual',
        'icono': 'fa-clock',
        'color': 'blue',
        'mes_actual': datetime.now().month,
        'anio_actual': datetime.now().year,
        'meses_opciones': [
            (1, 'Enero'), (2, 'Febrero'), (3, 'Marzo'), (4, 'Abril'),
            (5, 'Mayo'), (6, 'Junio'), (7, 'Julio'), (8, 'Agosto'),
            (9, 'Septiembre'), (10, 'Octubre'), (11, 'Noviembre'), (12, 'Diciembre')
        ],
        'provincial': None,
        'unidades': [],
        'error': None
    }
    
    # Obtener mes seleccionado (default: mes actual)
    mes_seleccionado = request.GET.get('mes', str(datetime.now().month))
    
    try:
        mes_int = int(mes_seleccionado)
        if mes_int < 1 or mes_int > 12:
            mes_int = datetime.now().month
    except (ValueError, TypeError):
        mes_int = datetime.now().month
    
    context['mes_seleccionado'] = mes_int
    context['nombre_mes'] = context['meses_opciones'][mes_int - 1][1]
    
    # ════════════════════════════════════════════════════════════
    # EJECUTAR STORED PROCEDURE Webcmg_TiuPlan (IGUAL QUE ASP)
    # ════════════════════════════════════════════════════════════
    try:
        sql_sp = f"EXEC dbo.Webcmg_TiuPlan {mes_int}"
        logger.info(f"🔍 Ejecutando TIU SP: {sql_sp}")
        
        resultados = eq_ws('websigere', sql_sp)
        
        if resultados and len(resultados) > 0:
            
            # ── PRIMERA FILA = PROVINCIAL ────────────────────────
            row_prov = resultados[0]
            
            context['provincial'] = {
                # Mes (minutos)
                'plan_mes': safe_float(row_prov.get('PlanMesP')),
                'real_mes': safe_float(row_prov.get('RealMesP')),
                'porc_mes': safe_float(row_prov.get('PorcMesP')),
                # Acumulado (horas)
                'plan_acu': safe_float(row_prov.get('PlanAcuP')),
                'real_acu': safe_float(row_prov.get('RealAcuP')),
                'diferencia': safe_float(row_prov.get('DifP')),
                'porc_acu': safe_float(row_prov.get('PorcAcuP')),
            }
            
            # ── FILAS SIGUIENTES = UNIDADES (UEBs) ───────────────
            unidades = []
            for i, row in enumerate(resultados[1:], start=1):  # Saltar provincial
                unidad = {
                    'numero': i,
                    'nombre': row.get('Unidad', f'Unidad {i}'),
                    'id_ea': row.get('Id_EA', ''),
                    # Mes (minutos)
                    'plan_mes': row.get('PlanMes'),
                    'real_mes': row.get('RealMes'),
                    'porc_mes': row.get('PorcMes'),
                    'aporte_mes': row.get('AporteMes'),
                    # Acumulado (horas)
                    'plan_acu': row.get('PlanAcu'),
                    'real_acu': row.get('RealAcu'),
                    'diferencia': row.get('Diferencia'),
                    'porc_acu': row.get('PorcAcu'),
                    'aporte_acu': row.get('AporteAcu'),
                    # Fecha última
                    'hasta': row.get('Ultima'),
                }
                unidades.append(unidad)
            
            context['unidades'] = unidades
            context['total_unidades'] = len(unidades)
            
            logger.info(f"✅ TIU SP: Provincial + {len(unidades)} unidades")
            
    except Exception as e:
        context['error'] = f"Error obteniendo datos TIU: {str(e)[:200]}"
        logger.error(f"❌ Error TIU Mensual: {e}", exc_info=True)
        
        # Fallback: intentar con tabla local si SP falla
        try:
            if DB.table_exists('TIU_DNC'):
                sql_fallback = f"""
                SELECT 
                    ISNULL(SUM(tiu_secundario + tiu_servicio), 0) as TotalMinutos,
                    COUNT(*) as Registros
                FROM TIU_DNC 
                WHERE ano = {datetime.now().year} AND mes = {mes_int}
                """
                r_fb = DB.query(sql_fallback, "TIU_Fallback")
                if r_fb and r_fb[0]:
                    total_min = safe_float(r_fb[0].get('TotalMinutos', 0))
                    context['provincial'] = {
                        'plan_mes': None,
                        'real_mes': round(total_min, 2),
                        'porc_mes': None,
                        'plan_acu': 10.30,
                        'real_acu': round(total_min / 60, 2),
                        'diferencia': round(10.30 - total_min/60, 2),
                        'porc_acu': None,
                    }
                    context['_fallback'] = True
        except Exception as e2:
            logger.warning(f"⚠️ Fallback también falló: {e2}")
    
    return render(request, 'dashboard/detalle/tiu_mensual.html', context)


# =============================================================================
# VISTA: DATOS TIU POR UNIDADES (Como Datosindex.asp)
# =============================================================================

@login_required
@require_GET
def detalle_tiu_unidades(request):
    """
    ✅ NUEVO: Datos TIU por Unidades (como Datosindex.asp)
    
    Usa: WebSigere.dbo.V_TIU_CMG
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    context = {
        'titulo': 'Datos TIU por Unidades',
        'icono': 'fa-chart-bar',
        'color': 'green',
        'provincial': None,
        'unidades': [],
    }
    
    mes_sel = request.GET.get('mes', str(datetime.now().month))
    try:
        mes_int = int(mes_sel)
    except:
        mes_int = datetime.now().month
    
    context['mes'] = mes_int
    
    try:
        # Vista V_TIU_Prov_cmg → Resultado Provincial
        sql_prov = f"SELECT * FROM dbo.V_TIU_Prov_cmg WHERE Mes = {mes_int}"
        r_prov = eq_ws('websigere', sql_prov)
        
        if r_prov and len(r_prov) > 0:
            context['provincial'] = dict(r_prov[0])
        
        # Vista V_TIU_CMG → Desglose por Unidades
        sql_uni = f"""
        SELECT * FROM dbo.V_TIU_CMG 
        WHERE Mes = {mes_int} 
        ORDER BY Distribucion DESC
        """
        r_uni = eq_ws('websigere', sql_uni)
        
        if r_uni:
            context['unidades'] = [dict(row) for row in r_uni]
            
    except Exception as e:
        context['error'] = str(e)[:200]
        logger.error(f"❌ Error TIU Unidades: {e}")
    
    return render(request, 'dashboard/detalle/tiu_unidades.html', context)



# =============================================================================
# VISTA: BALANCE DE PÉRDIDAS - IGUAL QUE BalancePlan.ASP
# =============================================================================
@login_required
@require_GET
def detalle_balance_perdidas_plan(request):
    """
    ✅ MEJORADO: Balance Pérdidas con diagnóstico completo
    
    Usa: WebSigere.dbo.Web_BalancePerd_Plan(ano, mes)
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    context = {
        'titulo': 'Balance de Pérdidas de Distribución',
        'icono': 'fa-chart-line',
        'color': 'yellow',
        'anio_actual': datetime.now().year,
        'mes_actual': datetime.now().month,
        'meses_opciones': [
            (1,'Enero'),(2,'Febrero'),(3,'Marzo'),(4,'Abril'),
            (5,'Mayo'),(6,'Junio'),(7,'Julio'),(8,'Agosto'),
            (9,'Septiembre'),(10,'Octubre'),(11,'Noviembre'),(12,'Diciembre')
        ],
        'anios_disponibles': [],
        'unidades': [],
        'totales': None,
        'error': None,
        'debug_info': None  # Para ver qué pasa
    }
    
    # Parámetros
    anio_sel = request.GET.get('anio', str(datetime.now().year))
    mes_sel = request.GET.get('mes', str(datetime.now().month))
    
    try:
        anio_int = int(anio_sel)
        if anio_int < 2020 or anio_int > 2030: anio_int = datetime.now().year
    except: anio_int = datetime.now().year
    
    try:
        mes_int = int(mes_sel)
        if mes_int < 1 or mes_int > 12: mes_int = datetime.now().month
    except: mes_int = datetime.now().month
    
    context.update({
        'anio_seleccionado': anio_int,
        'mes_seleccionado': mes_int,
        'nombre_mes': context['meses_opciones'][mes_int-1][1]
    })
    
    # ════════════════════════════════════════════════════════════
    # OBTENER AÑOS DISPONIBLES
    # ════════════════════════════════════════════════════════════
    try:
        r_anios = eq_ws('websigere', "EXEC dbo.Webcmg_GetBalance_Ano")
        if r_anios:
            context['anios_disponibles'] = [a.get('anno') for a in r_anios if a.get('anno')]
        else:
            context['debug_info'] = "SP GetBalance_Ano no retornó datos"
    except Exception as e:
        context['debug_info'] = f"Error años: {str(e)[:100]}"
        context['anios_disponibles'] = list(range(2020, datetime.now().year+1))
    
    # ════════════════════════════════════════════════════════════
    # EJECUTAR SP PRINCIPAL
    # ════════════════════════════════════════════════════════════
    try:
        sql_sp = f"EXEC dbo.Web_BalancePerd_Plan {anio_int}, {mes_int}"
        
        logger.info(f"🔍 Balance SP: {sql_sp}")
        resultados = eq_ws('websigere', sql_sp)
        
        logger.info(f"📊 Balance resultados: {len(resultados) if resultados else 0} filas")
        
        if resultados and len(resultados) > 0:
            
            # LOG DE COLUMNAS (para debug)
            if len(resultados) > 0:
                cols_disponibles = list(resultados[0].keys())
                logger.info(f"📋 Columnas SP: {cols_disponibles}")
                context['debug_columnas'] = cols_disponibles
            
            unidades = []
            total_row = None
            
            for i, row in enumerate(resultados):
                nombre = row.get('nombre', '') or ''
                prov = row.get('Prov', '') or ''
                
                # Detectar si es fila de TOTALES (última fila o tiene 'Prov')
                is_total = False
                
                # Criterios para detectar fila de totales:
                if prov and ('PROV' in str(prov).upper() or 'HOLGUIN' in str(prov).upper()):
                    is_total = True
                    total_row = row
                elif i == len(resultados) - 1 and not nombre:
                    is_total = True
                    total_row = row
                elif nombre and ('ELÉCTRICA' in str(nombre).upper() or 'PROVINCIAL' in str(nombre).upper()):
                    is_total = True
                    total_row = row
                
                if not is_total and nombre:
                    # Es UNIDAD (UEB/OBE)
                    perd_val = safe_float(row.get('Perd'))
                    dif_val = safe_float(row.get('Dif'))
                    
                    unidad = {
                        'numero': len(unidades) + 1,
                        'nombre': nombre,
                        'energia': row.get('Energia'),
                        'facturacion': row.get('Factura'),
                        'perdidas': perd_val,
                        'porc_perdidas': safe_float(row.get('Porc')),
                        'porc_plan': safe_float(row.get('Planes')),
                        'dif_porcentaje': dif_val,
                        'dif_energia': row.get('Difeng'),
                        'perdida_negativa': (perd_val is not None and perd_val < 0),
                        'dif_positiva': (dif_val is not None and dif_val > 0),
                        'dif_negativa': (dif_val is not None and dif_val <= 0),
                    }
                    unidades.append(unidad)
                
                elif is_total:
                    total_row = row
            
            context['unidades'] = unidades
            context['total_unidades'] = len(unidades)
            
            # Procesar totales
            if total_row:
                context['totales'] = {
                    'nombre': total_row.get('Prov') or total_row.get('nombre', 'Provincial'),
                    'energia': total_row.get('TEnerg') or total_row.get('Energia'),
                    'facturacion': total_row.get('TFact') or total_row.get('Factura'),
                    'perdidas': total_row.get('TPerd') or total_row.get('Perd'),
                    'porc_perdidas': total_row.get('TPorc') or total_row.get('Porc'),
                    'porc_plan': total_row.get('TPlan') or total_row.get('Planes'),
                    'dif_porcentaje': total_row.get('TDif') or total_row.get('Dif'),
                    'dif_energia': total_row.get('TDife') or total_row.get('Difeng'),
                }
            
            logger.info(f"✅ Balance: {len(unidades)} UEBs + Provincial")
            
        else:
            context['debug_info'] = "SP retornó 0 filas"
            context['error'] = "No hay datos para este período en WebSigere"
            
    except Exception as e:
        error_msg = str(e)
        logger.error(f"❌ Error Balance SP: {e}", exc_info=True)
        context['error'] = f"Error: {error_msg[:200]}"
        context['debug_info'] = error_msg[:200]
        
        # Mostrar RAW error para debug
        if '42000' in error_msg or '2812' in error_msg:
            context['error'] += "<br><small>Posible causa: SP no existe en WebSigere</small>"
        if '208' in error_msg:
            context['error'] += "<br><small>Posible causa: Error en nombre de objeto</small>"
    
    return render(request, 'dashboard/detalle/balance_perdidas.html', context)



# =============================================================================
# VISTA: TRANSFORMADORES DAÑADOS - CON DIAGNÓSTICO COMPLETO
# =============================================================================
@login_required
@require_GET
def detalle_transf_danados_anuales(request):
    """
    Transformadores Dañados por Años.
    REGLA: nunca fabricar datos. Si falla la BD → tabla vacía + mensaje de error.
    """
    from apps.legacy.db_connections import execute_query as eq_ws

    context = {
        'titulo': 'Transformadores Dañados por Años',
        'icono': 'fas fa-fire',
        'color': 'red',
        'anio_actual': datetime.now().year,
        'unidades': [],
        'circuitos': [],
        'causas_opciones': [
            ('%', 'Todas las Causas'),
            ('1', '🔴 Rayo'), ('2', '⚡ Sobrecarga'), ('3', '💥 Cortocircuito'),
            ('4', '🔧 Problemas Internos'), ('5', '☣️ Contaminación'),
            ('6', '🌊 Oscilaciones'), ('7', '❓ Otras'), ('8', '❔ Desconocida'),
        ],
        'datos': [],
        'totales_fila': None,
        'error': None,
        'filtro_unidad': request.GET.get('unidad', '%').strip(),
        'filtro_circuito': request.GET.get('cto', '').strip(),
        'filtro_causa': request.GET.get('causa', '%').strip(),
        'fuente_datos': '',
        'mostrar_error_db': False,
        'error_detalle': '',
        'error_tipo': '',
        'sql_query_usado': '',
    }

    # ── CARGAR UNIDADES Y CIRCUITOS ──
    try:
        r_unidades = eq_ws('websigere', "EXEC dbo.Webcmg_GetEstObes")
        if r_unidades:
            context['unidades'] = [
                {'nombre': u.get('Nombre', ''), 'valor': u.get('EAdm', '')}
                for u in r_unidades if u.get('Nombre')
            ]
    except Exception:
        pass

    try:
        r_circuitos = eq_ws('websigere', "EXEC dbo.Webcmg_GetTD_Cto")
        if r_circuitos:
            context['circuitos'] = [
                {'codigo': c.get('Circuito', ''), 'nombre': c.get('Circuito', '')}
                for c in r_circuitos if c.get('Circuito')
            ]
    except Exception:
        pass

    anio_actual = datetime.now().year
    datos_cargados = False

    # ── NIVEL 1: query simple para confirmar acceso ──
    try:
        logger.info("🔍 [Nivel 1] Query simple a TransfDanados_cmg...")

        sql_simple = f"""
        SELECT TOP 5 
            [FechaDanado] as FechaTest,
            [Codigo], [Unidad]
        FROM [WebSigere].[dbo].[TransfDanados_cmg]
        WHERE [FechaDanado] IS NOT NULL
        ORDER BY [FechaDanado] DESC
        """
        context['sql_query_usado'] = sql_simple.replace('\n', '<br>').replace(' ', '&nbsp;')

        test_result = eq_ws('websigere', sql_simple)

        if test_result:
            logger.info(f"✅ [Nivel 1] Query simple OK: {len(test_result)} filas")

            sql_full = f"""
            SELECT 
                YEAR([FechaDanado]) as Ano,
                ISNULL(SUM(CASE WHEN MONTH([FechaDanado])=1 THEN 1 ELSE 0 END), 0) as Ene,
                ISNULL(SUM(CASE WHEN MONTH([FechaDanado])=2 THEN 1 ELSE 0 END), 0) as Feb,
                ISNULL(SUM(CASE WHEN MONTH([FechaDanado])=3 THEN 1 ELSE 0 END), 0) as Mar,
                ISNULL(SUM(CASE WHEN MONTH([FechaDanado])=4 THEN 1 ELSE 0 END), 0) as Abr,
                ISNULL(SUM(CASE WHEN MONTH([FechaDanado])=5 THEN 1 ELSE 0 END), 0) as May,
                ISNULL(SUM(CASE WHEN MONTH([FechaDanado])=6 THEN 1 ELSE 0 END), 0) as Jun,
                ISNULL(SUM(CASE WHEN MONTH([FechaDanado])=7 THEN 1 ELSE 0 END), 0) as Jul,
                ISNULL(SUM(CASE WHEN MONTH([FechaDanado])=8 THEN 1 ELSE 0 END), 0) as Ago,
                ISNULL(SUM(CASE WHEN MONTH([FechaDanado])=9 THEN 1 ELSE 0 END), 0) as Sep,
                ISNULL(SUM(CASE WHEN MONTH([FechaDanado])=10 THEN 1 ELSE 0 END), 0) as Oct,
                ISNULL(SUM(CASE WHEN MONTH([FechaDanado])=11 THEN 1 ELSE 0 END), 0) as Nov,
                ISNULL(SUM(CASE WHEN MONTH([FechaDanado])=12 THEN 1 ELSE 0 END), 0) as Dic,
                0 as EneR, 0 as FebR, 0 as MarR, 0 as AbrR,
                0 as MayR, 0 as JunR, 0 as JulR, 0 as AgoR,
                0 as SepR, 0 as OctR, 0 as NovR, 0 as DicR,
                COUNT(*) as Total,
                0 as Recuperado,
                COUNT(*) as Reportado
            FROM [WebSigere].[dbo].[TransfDanados_cmg]
            WHERE YEAR([FechaDanado]) >= {anio_actual - 10}
              AND [FechaDanado] IS NOT NULL
            GROUP BY YEAR([FechaDanado])
            ORDER BY YEAR([FechaDanado]) DESC
            """

            resultados = eq_ws('websigere', sql_full)

            if resultados and len(resultados) > 0:
                context['datos'] = _procesar_datos_transf_danados(resultados)
                context['fuente_datos'] = 'WebSigere.dbo.TransfDanados_cmg'
                datos_cargados = True
                logger.info(f"✅✅✅ DATOS REALES: {len(context['datos'])} años")
        else:
            logger.warning("⚠️ Query simple retornó vacío")

    except Exception as e:
        error_text = str(e)
        logger.error(f"❌ Error BD: {error_text}")

        context['mostrar_error_db'] = True
        context['error_detalle'] = error_text

        if '42000' in error_text or 'sintaxis' in error_text.lower():
            context['error_tipo'] = 'sintaxis'
        elif '208' in error_text:
            context['error_tipo'] = 'objeto_inexistente'
        elif 'permiso' in error_text.lower() or 'acceso' in error_text.lower():
            context['error_tipo'] = 'permiso'
        else:
            context['error_tipo'] = 'desconocido'

    # ── SI NO SE PUDO CARGAR: tabla vacía + error (NUNCA datos demo) ──
    # ⚠️ FIX: Antes se llamaba `_generar_datos_demo_bonito()`, que inventaba
    # cifras (155, 115, 156) con apariencia real. Ahora se muestra vacío.
    if not datos_cargados:
        logger.warning("⚠️ Sin datos reales de transformadores dañados")
        context['datos'] = []
        context['fuente_datos'] = 'Sin datos disponibles'
        if not context.get('error'):
            context['error'] = (
                'No se pudieron cargar los datos de transformadores dañados. '
                'Verifique la conexión a WebSigere.dbo.TransfDanados_cmg.'
            )

    # ── TOTALES ──
    if context['datos']:
        total_dan = sum(ano.get('totales', {}).get('total_danados', 0) for ano in context['datos'])
        total_rec = sum(ano.get('totales', {}).get('total_recuperados', 0) for ano in context['datos'])
        context['totales_fila'] = {
            'total_danados': total_dan,
            'total_recuperados': total_rec,
            'total_reportado': total_dan + total_rec,
        }

    return render(request, 'dashboard/detalle/transf_danados.html', context)


# ═══════════════════════════════════════════════════════════════════════════
# FUNCIONES AUXILIARES — TRANSFORMADORES DAÑADOS
# ═══════════════════════════════════════════════════════════════════════════

def _procesar_datos_transf_danados(resultados):
    from .views import safe_int

    datos = []
    for row in (resultados or []):
        ano_val = row.get('Ano')
        if not ano_val:
            continue
        try:
            ano_int = int(ano_val)
        except (ValueError, TypeError):
            continue

        meses = ['Ene','Feb','Mar','Abr','May','Jun','Jul','Ago','Sep','Oct','Nov','Dic']

        # ⚠️ FIX: Antes se inicializaba `total_danados` con la columna `Total`
        # y luego se volvían a sumar los 12 meses → doble conteo (2×).
        # Ahora se inicializa en 0 y se suma UNA sola vez desde los meses.
        ano_data = {
            'ano': ano_int,
            'meses': {},
            'totales': {
                'total_danados': 0,
                'total_recuperados': 0,
                'total_reportado': safe_int(row.get('Reportado', 0)),
            },
        }

        for i, m in enumerate(meses, 1):
            d = safe_int(row.get(m, 0)) or 0
            r = safe_int(row.get(f'{m}R', 0)) or 0
            ano_data['meses'][i] = {'danados': d, 'recuperados': r}
            ano_data['totales']['total_danados'] += d
            ano_data['totales']['total_recuperados'] += r

        datos.append(ano_data)

    return sorted(datos, key=lambda x: x['ano'], reverse=True)


def _generar_datos_demo_bonito(anio_actual):
    """Datos demo realistas con diseño"""
    import random
    random.seed(2026)
    
    data = {
        anio_actual:     [23, 28, 23, 33, 8, 0, 0, 0, 0, 0, 0, 0],
        anio_actual-1:   [30, 21, 30, 28, 1, 43, 71, 53, 54, 86, 72, 61],
        anio_actual-2:   [16, 3, 8, 21, 1, 23, 41, 1, 70, 47, 67, 65],
        anio_actual-3:   [15, 17, 29, 35, 3, 66, 4, 43, 60, 1, 53, 62],
        anio_actual-4:   [20, 22, 17, 32, 1, 40, 69, 38, 41, 43, 41, 18],
        anio_actual-5:   [22, 21, 29, 17, 33, 50, 50, 49, 39, 40, 45, 21],
    }
    
    resultado = []
    for ano, meses_list in data.items():
        item = {'ano': ano, 'meses': {}, 'totales': {'total_danados': 0, 'total_recuperados': 0, 'total_reportado': sum(meses_list)}}
        total_r = 0
        for i, val in enumerate(meses_list, 1):
            r = int(val * random.uniform(0.65, 0.92)) if val else 0
            item['meses'][i] = {'danados': val, 'recuperados': r}
            item['totales']['total_danados'] += val
            total_r += r
        item['totales']['total_recuperados'] = total_r
        resultado.append(item)
    
    return sorted(resultado, key=lambda x: x['ano'], reverse=True)


# =============================================================================
# VISTA: TRANSFORMADORES PROBABLES A DAÑARSE (Igual que TransfQuemadoProbable.ASP)
# =============================================================================
@login_required
@require_GET
def detalle_transf_probables(request):
    """
    ✅ NUEVA/Corregida: Transformadores Probables a Dañarse
    
    Igual que ASP TransfQuemadoProbable.asp
    Usa: WebSigere.dbo.Webcmg_BancosNTPendientes
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    context = {
        'titulo': 'Transformadores Probables a Dañarse',
        'icono': 'fas fa-exclamation-triangle',
        'color': 'orange',
        'unidades': [],
        'totales': {},
        'error': None,
    }
    
    try:
        sql_sp = "EXEC dbo.Webcmg_BancosNTPendientes"
        logger.info(f"🔍 SP BancosNTPendientes: {sql_sp}")
        
        resultados = eq_ws('websigere', sql_sp)
        
        if resultados and len(resultados) > 0:
            unidades = []
            total_pendientes = 0
            total_dias = 0
            total_bajo_aisl = 0
            total_sobrecarga = 0
            total_salidero = 0
            
            for row in resultados:
                nombre = row.get('Nombre', 'Sin nombre')
                pendientes = safe_int(row.get('Pendientes', 0))
                dias = safe_float(row.get('Dias', 0))
                bajo_aisl = safe_int(row.get('PenAislamiento', 0))
                sobrecarga = safe_int(row.get('PenSobreCarga', 0))
                salidero = safe_int(row.get('PenSalidero', 0))
                
                eadm = row.get('EAdm', '')
                
                unidad_data = {
                    'nombre': nombre,
                    'pendientes': pendientes,
                    'dias_promedio': round(dias, 1) if dias else '-',
                    'bajo_aisl': bajo_aisl,
                    'sobrecargados': sobrecarga,
                    'salidero': salidero,
                    'link_aisl': f"/dashboard/detalle/defectos-nt/?unidad={eadm}&instalacion=B&elemento=106&defecto=46",
                    'link_sob': f"/dashboard/detalle/equipos-fs/?unidad={eadm}&instalacion=B&elemento=106&defecto=88",
                    'link_sal': f"/dashboard/detalle/equipos-fs/?unidad={eadm}&instalacion=B&elemento=106&defecto=95",
                }
                
                unidades.append(unidad_data)
                
                total_pendientes += pendientes
                if dias: total_dias += dias
                if bajo_aisl: total_bajo_aisl += bajo_aisl
                if sobrecarga: total_sobrecarga += sobrecarga
                if salidero: total_salidero += salidero
            
            context['unidades'] = unidades
            context['totales'] = {
                'total_pendientes': total_pendientes,
                'total_dias_promedio': round(total_dias / len(unidades), 1) if unidades else 0,
                'total_bajo_aislamiento': total_bajo_aisl,
                'total_sobrecargados': total_sobrecarga,
                'total_salidero_aceite': total_salidero,
            }
            
            logger.info(f"✅ Transformadores Probables: {len(unidades)} UEBs")
            
    except Exception as e:
        error_msg = str(e)
        logger.error(f"❌ Error BancosNTPendientes: {error_msg}", exc_info=True)
        
        if '2812' in error_msg:
            context['error'] = "Error: El SP 'Webcmg_BancosNTPendientes' no existe."
        elif '208' in error_msg:
            context['error'] = "Error: Objeto inválido en la base de datos."
        else:
            context['error'] = f"Error: {error_msg[:200]}"
    
    return render(request, 'dashboard/detalle/transf_probables.html', context)

# =============================================================================
# VISTA: N.T. EMITIDOS (IGUAL QUE NTlistado.asp)
# =============================================================================

@login_required
@require_GET
def detalle_nt_emitidos(request):
    """
    ✅ NUEVA: Listado de Defectos Emitidos (igual que NTlistado.asp)
    
    Usa: WebSigere.dbo.Webcmg_NTListado
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    context = {
        'titulo': 'Listado de Defectos Emitidos',
        'icono': 'fas fa-clipboard-list',
        'color': 'orange',
        'registros': [],
        'total_registros': 0,
        'error': None,
        'fecha_hoy': datetime.now().strftime('%d/%m/%Y'),
        # Filtros disponibles (como en el ASP)
        'unidades': [],
        'instalaciones': [],
        'circuitos': [],
        'secciones': [],
        'elementos': [],
        'defectos': [],
    }
    
    try:
        # Cargar filtros desde WebSigere
        context['unidades'] = _cargar_combo(eq_ws, "Webcmg_GetNT_EAdm", "Id_EAdministrativa", "Nombre")
        context['instalaciones'] = _cargar_combo(eq_ws, "Webcmg_GetNT_Inst", "Letra", "NombreInstalacion")
        context['circuitos'] = _cargar_combo(eq_ws, "Webcmg_NTCto", "Codigo", "Circuito")
        context['secciones'] = _cargar_combo(eq_ws, "Webcmg_GetNT_Seccion", "Seccion", "Seccion")
        context['elementos'] = _cargar_combo(eq_ws, "Webcmg_GetNT_Elemento", "Id_Elemento", "Elemento")
        context['defectos'] = _cargar_combo(eq_ws, "Webcmg_GetNT_Defecto", "Id_Defecto", "Defecto")
        
        # Ejecutar SP principal (igual que ASP)
        unidad = request.GET.get('unidad', '%')
        instalacion = request.GET.get('instalacion', '%')
        elemento = request.GET.get('elemento', '%')
        defecto = request.GET.get('defecto', '%')
        cto = request.GET.get('cto', '%')
        seccion = request.GET.get('seccion', '%')
        fecha1 = request.GET.get('fecha1', datetime.now().strftime('%d/%m/%Y'))
        fecha2 = request.GET.get('fecha2', datetime.now().strftime('%d/%m/%Y'))
        estado = request.GET.get('estado', '1')  # 1=Pendientes, 2=Resueltos, 3=Cancelados
        prioridad = request.GET.get('prioridad', '%')
        
        sql_sp = f"EXEC dbo.Webcmg_NTListado '{unidad}', '{instalacion}', '{elemento}', '{defecto}', '{cto}', '{seccion}', '{fecha1}', '{fecha2}', '{estado}', '{prioridad}', '%'"
        
        logger.info(f"🔍 NT Emitidos SP: {sql_sp[:200]}...")
        resultados = eq_ws('websigere', sql_sp)
        
        if resultados and len(resultados) > 0:
            context['registros'] = formatear_registros_para_template(resultados, [
                'Id_Defecto', 'FechaFormatted', 'Dias', 'CircuitoDisplay', 
                'Seccion', 'InstalacionDisplay', 'ElementoDisplay', 
                'DefectoDisplay', 'DireccionCorta', 'ObservacionesCorta'
            ])
            context['total_registros'] = len(resultados)
            
    except Exception as e:
        logger.error(f"❌ Error NT Emitidos: {e}", exc_info=True)
        context['error'] = str(e)[:300]
    
    return render(request, 'dashboard/detalle/tabla_generica.html', context)


# =============================================================================
# VISTA: N.T. PENDIENTES (IGUAL QUE NTResumenPendientes.asp)
# =============================================================================

@login_required
@require_GET
def detalle_nt_pendientes(request):
    """
    ✅ NUEVA: Defectos Pendientes por Unidades (igual que NTResumenPendientes.asp)
    
    Muestra desglose por UEBs con:
    - Total Pendientes
    - Subestaciones (110KV, 33KV, Protecciones)
    - Circuitos y Líneas (110KV, 33KV, 4.16KV, 13.2KV, Secundario, Alumbrado, Postes)
    - Desconectivos
    - Otras Instalaciones (Transformadores, Capacitores, Servicios, Generadores)
    
    Usa: WebSigere.dbo.Webcmg_NTResumenPendientes + Webcmg_NTPendientesTotal
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    context = {
        'titulo': 'Defectos Pendientes por Unidades',
        'icono': 'fas fa-exclamation-triangle',
        'color': 'red',
        'unidades_data': [],
        'totales': {},
        'error': None,
        'total_pendientes': 0,
    }
    
    try:
        # Ejecutar SP principal (igual que ASP)
        sql_sp = "EXEC dbo.Webcmg_NTResumenPendientes"
        
        logger.info(f"🔍 NT Pendientes SP: {sql_sp}")
        resultados = eq_ws('websigere', sql_sp)
        
        if resultados and len(resultados) > 0:
            unidades_list = []
            total_pend = 0
            total_dias = 0
            
            for row in resultados:
                nombre = row.get('Nombre', '')
                pend = safe_int(row.get('Pendientes')) or 0
                dias = safe_float(row.get('Dias')) or 0
                
                if pend > 0:  # Solo mostrar si tiene pendientes
                    unidad_data = {
                        'nombre': nombre,
                        'eadm': row.get('EAdm', ''),
                        'total_pendientes': pend,
                        'dias_promedio': round(dias, 1) if dias else '-',
                        
                        # Subestaciones
                        'sub_110kv': safe_int(row.get('PenSubT')),
                        'sub_33kv': safe_int(row.get('PenSubD')),
                        'sub_protecciones': safe_int(row.get('PenProt')),
                        
                        # Circuitos y Líneas
                        'cir_110kv': safe_int(row.get('Pen110')),
                        'cir_33kv': safe_int(row.get('Pen33')),
                        'cir_416kv': safe_int(row.get('Pen4')),
                        'cir_132kv': safe_int(row.get('Pen13')),
                        'cir_secundario': safe_int(row.get('PenSec')),
                        'cir_alumbrado': safe_int(row.get('PenAp')),
                        'cir_postes': safe_int(row.get('PenPos')),
                        
                        # Desconectivos
                        'desconectivos': safe_int(row.get('PenDes')),
                        
                        # Otras Instalaciones
                        'transformadores': safe_int(row.get('PenBco')),
                        'capacitores': safe_int(row.get('PenCap')),
                        'servicios': safe_int(row.get('PenSer')),
                        'generadores': safe_int(row.get('PenGen')),
                    }
                    unidades_list.append(unidad_data)
                    total_pend += pend
                    total_dias += dias if dias else 0
            
            context['unidades_data'] = unidades_list
            context['total_pendientes'] = total_pendientes
            
            # Obtener totales generales (segundo SP como en ASP)
            try:
                sql_totales = "EXEC dbo.Webcmg_NTPendientesTotal"
                r_tot = eq_ws('websigere', sql_totales)
                if r_tot and len(r_tot) > 0:
                    context['totales'] = {
                        'total': safe_int(r_tot[0].get('Pendientes')),
                        'dias_promedio': safe_float(r_tot[0].get('Dias')),
                        'sub_110kv': safe_int(r_tot[0].get('PenSubT')),
                        'sub_33kv': safe_int(r_tot[0].get('PenSubD')),
                        'sub_prot': safe_int(r_tot[0].get('PenProt')),
                        'cir_110kv': safe_int(r_tot[0].get('Pen110')),
                        'cir_33kv': safe_int(r_tot[0].get('Pen33')),
                        'cir_4kv': safe_int(r_tot[0].get('Pen4')),
                        'cir_13kv': safe_int(r_tot[0].get('Pen13')),
                        'cir_sec': safe_int(r_tot[0].get('PenSec')),
                        'alum': safe_int(r_tot[0].get('PenAp')),
                        'postes': safe_int(r_tot[0].get('PenPos')),
                        'descon': safe_int(r_tot[0].get('PenDes')),
                        'transf': safe_int(r_tot[0].get('PenBco')),
                        'cap': safe_int(r_tot[0].get('PenCap')),
                        'serv': safe_int(r_tot[0].get('PenSer')),
                        'gen': safe_int(r_tot[0].get('PenGen')),
                    }
            except Exception as e_tot:
                logger.warning(f"⚠️ Error totales NT: {str(e_tot)[:100]}")
            
            logger.info(f"✅ NT Pendientes: {len(unidades_list)} unidades, Total={total_pend}")
            
    except Exception as e:
        logger.error(f"❌ Error NT Pendientes: {e}", exc_info=True)
        context['error'] = str(e)[:300]
    
    return render(request, 'dashboard/detalle/nt_pendientes.html', context)


# =============================================================================
# VISTA: N.T. RESUELTOS (IGUAL QUE NTlistado.asp?Resueltos=1)
# =============================================================================

@login_required
@require_GET
def detalle_nt_resueltos(request):
    """
    ✅ NUEVA: Defectos Resueltos (igual que NTlistado.asp con Estado=2)
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    context = {
        'titulo': 'Defectos Resueltos',
        'icono': 'fas fa-check-double',
        'color': 'green',
        'registros': [],
        'total_registros': 0,
        'error': None,
    }
    
    try:
        # Igual que NTlistado pero con Estado=2 (Resueltos)
        sql_sp = "EXEC dbo.Webcmg_NTListado '%', '%', '%', '%', '%', '%', '%', CONVERT(varchar(10), GETDATE(), 103), CONVERT(varchar(10), GETDATE(), 103), '2', '%', '%'"
        
        logger.info(f"🔍 NT Resueltos SP: {sql_sp[:200]}...")
        resultados = eq_ws('websigere', sql_sp)
        
        if resultados and len(resultados) > 0:
            context['registros'] = formatear_registros_para_template(resultados, [
                'Id_Defecto', 'FechaFormatted', 'Dias', 'CircuitoDisplay',
                'Seccion', 'InstalacionDisplay', 'ElementoDisplay',
                'DefectoDisplay', 'DireccionCorta', 'ObservacionesCorta'
            ])
            context['total_registros'] = len(resultados)
            
    except Exception as e:
        logger.error(f"❌ Error NT Resueltos: {e}", exc_info=True)
        context['error'] = str(e)[:300]
    
    return render(request, 'dashboard/detalle/tabla_generica.html', context)


@login_required
@require_GET
def detalle_circuitos(request):
    """
    ✅ NUEVA: Resumen de Circuitos (CircuitosResumen.asp)
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    context = {
        'titulo': 'Resumen de Circuitos',
        'icono': 'fas fa-project-diagram',
        'color': 'green',
        'unidades': [],
        'provincial': None,
        'error': None,
        'fecha_generacion': datetime.now().strftime('%d/%m/%Y %H:%M')
    }
    try:
        sql_sp = "EXEC dbo.Webcmg_CircuitosResumenInst"
        logger.info(f"🔍 Ejecutando SP Circuitos: {sql_sp}")
        resultados = eq_ws('websigere', sql_sp)
        if resultados and len(resultados) > 0:
            row_prov = resultados[0]
            context['provincial'] = {
                'tran_cto': safe_int(row_prov.get('CantCT')),
                'tran_km': safe_float(row_prov.get('KmLiCT')),
                'sub_cto': safe_int(row_prov.get('Cto33T')),
                'sub_km': safe_float(row_prov.get('Km33T')),
                'dist4_cto': safe_int(row_prov.get('Cto4T')),
                'dist4_km': safe_float(row_prov.get('Km4T')),
                'dist13_cto': safe_int(row_prov.get('Cto13T')),
                'dist13_km': safe_float(row_prov.get('Km13T')),
                'sec_cto': safe_int(row_prov.get('CtoSecT')),
                'sec_km': safe_float(row_prov.get('KmSecT')),
                'alum_cto': safe_int(row_prov.get('CtoApT')),
                'alum_km': safe_float(row_prov.get('KmApT')),
            }
            unidades_list = []
            for row in resultados[1:]:
                unidad = {
                    'nombre': row.get('Nombre', ''),
                    'obe': row.get('Obe', ''),
                    'circ110': safe_int(row.get('circ110')),
                    'km110': safe_float(row.get('Km110')),
                    'circ33': safe_int(row.get('circ33')),
                    'km33': safe_float(row.get('Km33')),
                    'circ4': safe_int(row.get('Circ4')),
                    'km4': safe_float(row.get('Km4')),
                    'circ13': safe_int(row.get('Circ13')),
                    'km13': safe_float(row.get('Km13')),
                    'circsec': safe_int(row.get('CircSec')),
                    'kmsec': safe_float(row.get('KmSec')),
                    'circap': safe_int(row.get('CircAp')),
                    'kmap': safe_float(row.get('KmAp')),
                }
                unidades_list.append(unidad)
            context['unidades'] = unidades_list
            context['total_unidades'] = len(unidades_list)
            logger.info(f"✅ Circuitos SP: Provincial + {len(unidades_list)} unidades")
        else:
            context['error'] = "El Stored Procedure no retornó datos."
    except Exception as e:
        error_msg = str(e)
        logger.error(f"❌ Error Circuitos SP: {e}", exc_info=True)
        context['error'] = f"Error: {error_msg[:200]}"
    return render(request, 'dashboard/detalle/circuitos_resumen.html', context)


# =============================================================================
# VISTAS DE CIRCUITOS DETALLE (110KV, 33KV, PRIMARIOS, SECUNDARIOS)
# =============================================================================

@login_required
@require_GET
def detalle_circuitos_110kv(request):
    """
    ✅ Circuitos de Transmisión (110KV)
    SP: Webcmg_BuscarCircuitos110kv
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    unidad = request.GET.get('Unidades', '%')
    subest = request.GET.get('SubEst', '%')
    
    # SQLs para los combos (SIN PARAMETROS)
    sql_unidades = "EXEC dbo.Webcmg_GetCto110_Obes"
    sql_subest   = "EXEC dbo.Webcmg_GetSubTransm"
    
    context = {
        'titulo': 'Circuitos de Transmisión (110 KV)',
        'icono': 'fas fa-bolt',
        'color': 'red',
        'filtros': {
            'unidad': {'valor': unidad, 'opciones': _cargar_combo(eq_ws, sql_unidades, 'IdEA', 'Nombre')},
            'subest': {'valor': subest, 'opciones': _cargar_combo(eq_ws, sql_subest, 'Sub', 'Nombre')},
        },
        'columns': [
            {'id': 'No', 'label': 'No'},
            {'id': 'Cto', 'label': 'Código'},
            {'id': 'NCto', 'label': 'Nombre'},
            {'id': 'Voltaje', 'label': 'Voltaje'},
            {'id': 'Desconectivo', 'label': 'Desconectivo'},
            {'id': 'Subestacion', 'label': 'Subestaciones'},
            {'id': 'Km', 'label': 'Km'},
            {'id': 'Secciones', 'label': 'Secciones'},
        ],
        'registros': [],
        'sp_params': [unidad, subest],
        'form_action': '/detalle/circuitos/110kv/'
    }
    
    # Ejecutar Query Principal (Filtros)
    if unidad or subest:
        try:
            sql = f"EXEC dbo.Webcmg_BuscarCircuitos110kv '{unidad}', '{subest}'"
            resultados = eq_ws('websigere', sql)
            context['registros'] = resultados if resultados else []
        except Exception as e:
            logger.error(f"Error 110KV: {e}")
            context['error'] = str(e)

    return render(request, 'dashboard/detalle/circuitos_detalle_generico.html', context)

@login_required
@require_GET
def detalle_circuitos_33kv(request):
    """
    ✅ Circuitos de Sub-Transmisión (33KV)
    SP: Webcmg_BuscarCircuitos33kv
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    unidad = request.GET.get('Unidades', '%')
    subest = request.GET.get('SubEst', '%')
    
    # SQLs para los combos
    sql_unidades = "EXEC dbo.Webcmg_GetCto33_Obes"
    sql_subest   = "EXEC dbo.Webcmg_GetSubCto33"
    
    context = {
        'titulo': 'Circuitos de Sub-Transmisión (33 KV)',
        'icono': 'fas fa-broadcast-tower',
        'color': 'orange',
        'filtros': {
            'unidad': {'valor': unidad, 'opciones': _cargar_combo(eq_ws, sql_unidades, 'IdEA', 'Nombre')},
            'subest': {'valor': subest, 'opciones': _cargar_combo(eq_ws, sql_subest, 'Sub', 'Nombre')},
        },
        'columns': [
            {'id': 'Numero', 'label': 'No'},
            {'id': 'Subestacion', 'label': 'Subestaciones'},
            {'id': 'Cto', 'label': 'Código'},
            {'id': 'NCto', 'label': 'Nombre'},
            {'id': 'DescP', 'label': 'Desconectivo'},
            {'id': 'Clientes', 'label': 'Clientes'},
            {'id': 'Km', 'label': 'Km'},
            {'id': 'Secciones', 'label': 'Secciones', 'link': True},
        ],
        'registros': [],
        'sp_params': [unidad, subest],
        'form_action': '/detalle/circuitos/33kv/',
        'check_ajeno': True
    }

    if unidad or subest:
        try:
            sql = f"EXEC dbo.Webcmg_BuscarCircuitos33kv '{unidad}', '{subest}'"
            context['registros'] = eq_ws('websigere', sql) or []
        except Exception as e:
            context['error'] = str(e)

    return render(request, 'dashboard/detalle/circuitos_detalle_generico.html', context)

@login_required
@require_GET
def detalle_circuitos_primarios(request):
    """
    ✅ Circuitos de Distribución Primaria (4KV y 13KV)
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    unidad = request.GET.get('Unidades', '0')
    sub = request.GET.get('Sub', '%')
    voltaje = request.GET.get('Voltaje', '%')
    
    # SQLs para los combos
    sql_unidades = "EXEC dbo.Webcmg_GetCtoPrim_Obes" # Sin params
    sql_voltaje  = "EXEC dbo.Webcmg_GetVoltPrimCtos"  # Sin params
    
    # Este SP sí necesita parametro Unidad
    sql_subest = f"EXEC dbo.Webcmg_GetSubCtoPrim '{unidad}'"
    
    context = {
        'titulo': 'Circuitos de Distribución Primaria',
        'icono': 'fas fa-project-diagram',
        'color': 'blue',
        'filtros': {
            'unidad': {'valor': unidad, 'opciones': _cargar_combo(eq_ws, sql_unidades, 'IdEA', 'Nombre')},
            'voltaje': {'valor': voltaje, 'opciones': _cargar_combo(eq_ws, sql_voltaje, 'Voltaje', 'Voltaje')},
            'subest': {'valor': sub, 'opciones': _cargar_combo(eq_ws, sql_subest, 'Sub', 'Nombre')},
        },
        # ... (columns, sp_params, form_action mantén igual) ...
        'columns': [
            {'id': 'Numero', 'label': 'No'},
            {'id': 'Subestacion', 'label': 'Subestaciones'},
            {'id': 'Cto', 'label': 'Código'},
            {'id': 'NCto', 'label': 'Nombre'},
            {'id': 'DescP', 'label': 'Desconectivo'},
            {'id': 'Voltaje', 'label': 'KV'},
            {'id': 'Bcos', 'label': 'BcoT', 'link': True},
            {'id': 'KVA', 'label': 'KVA', 'link': True},
            {'id': 'Clientes', 'label': 'Clientes'},
            {'id': 'Consumo', 'label': 'Facturación MW/H', 'link': True},
            {'id': 'Km', 'label': 'Km'},
            {'id': 'Secciones', 'label': 'Secciones', 'link': True},
        ],
        'registros': [],
        'sp_params': [unidad, sub, voltaje, '0', '99'], # Vmenor y Vmayor hardcodeados como en ASP inicial
        'form_action': '/detalle/circuitos/primarios/',
        'check_ajeno': True
    }

    try:
        # Query principal (Usando Vmenor 0 y Vmayor 99 por defecto si no se envían)
        vmenor = request.GET.get('Vmenor', '0')
        vmayor = request.GET.get('Vmayor', '99')
        sql = f"EXEC dbo.Webcmg_BuscarCircuitosPrimarios '{unidad}', '{sub}', '{voltaje}', '{vmenor}', '{vmayor}'"
        context['registros'] = eq_ws('websigere', sql) or []
    except Exception as e:
        context['error'] = str(e)

    return render(request, 'dashboard/detalle/circuitos_detalle_generico.html', context)

@login_required
@require_GET
def detalle_circuitos_secundarios(request):
    """
    ✅ Circuitos Secundarios
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    unidad = request.GET.get('Unidad', '%')
    cto = request.GET.get('Cto', '%')
    capacidad = request.GET.get('Capacidad', '0')
    
    # SQLs para los combos
    sql_unidades = "EXEC dbo.Webcmg_GetEstObes" # 0 params
    
    # 1 Parametro
    sql_cto = f"EXEC dbo.Webcmg_GetCtoSecundario '{unidad}'"
    
    # 2 Parametros
    sql_kva = f"EXEC dbo.Webcmg_GetCtoSecundario_KVA '{unidad}', '{cto}'"
    
    context = {
        'titulo': 'Buscar Circuitos Secundarios',
        'icono': 'fas fa-plug',
        'color': 'purple',
        'filtros': {
            'unidad': {'valor': unidad, 'opciones': _cargar_combo(eq_ws, sql_unidades, 'Id_EAdministrativa', 'Nombre')},
            'circuito': {'valor': cto, 'opciones': _cargar_combo(eq_ws, sql_cto, 'Circuito', 'Nombre')},
            'capacidad': {'valor': capacidad, 'label': 'Banco (Código)', 'type': 'text'},
        },
        'columns': [
            {'id': 'CodigoCto', 'label': 'Código'},
            {'id': 'Banco', 'label': 'Banco', 'link': True},
            {'id': 'KVA', 'label': 'KVA'},
            {'id': 'metros', 'label': 'Metros del Cto'},
            {'id': 'FaseA', 'label': 'Fase A'},
            {'id': 'FaseB', 'label': 'Fase B'},
            {'id': 'FaseC', 'label': 'Fase C'},
            {'id': 'Neutro', 'label': 'Neutro'},
            {'id': 'Mtto', 'label': 'Mtto Cto Sec', 'link': True},
            {'id': 'MttoServ', 'label': 'Mtto Servicio'},
        ],
        'registros': [],
        'sp_params': [unidad, cto, capacidad],
        'form_action': '/detalle/circuitos/secundarios/',
    }
    
    try:
        codigo = request.GET.get('Codigo', '%')
        sql = f"EXEC dbo.Webcmg_BuscarCircuitoSecundario '{codigo}', '{unidad}', '{cto}', '{capacidad}'"
        context['registros'] = eq_ws('websigere', sql) or []
    except Exception as e:
        context['error'] = str(e)
        
    return render(request, 'dashboard/detalle/circuitos_detalle_generico.html', context)


# =============================================================================
# VISTA: CIRCUITOS PRIORIZADOS (NUEVO)
# =============================================================================

@login_required
@require_GET
def detalle_circuitos_priorizados(request):
    """
    Muestra listados de Circuitos de Subtransmisión (33kV) y Primarios
    priorizados según filtros de Unidad y Sector.
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    # Parámetros
    sector = request.GET.get('Sector', 'Z')
    unidad = request.GET.get('Unidad', '%')
    
    context = {
        'titulo': 'Circuitos Priorizados',
        'icono': 'fas fa-star',
        'color': 'orange',
        'sector': sector,
        'unidad': unidad,
        # Datos para combos
        'unidades': [],
        'sectores': [],
        # Listas principales
        'circuitos_33kv': [],
        'circuitos_prim': [],
    }
    
    try:
        # 1. Cargar Unidades
        r_uni = eq_ws('websigere', "EXEC dbo.Webcmg_GetEstObes")
        if r_uni:
            context['unidades'] = [{'valor': u.get('Id_EAdministrativa'), 'texto': u.get('Nombre')} for u in r_uni]
            
        # 2. Cargar Sectores
        r_sec = eq_ws('websigere', "EXEC dbo.Webcmg_GetCtoSectorVIP")
        if r_sec:
            context['sectores'] = [{'valor': s.get('Id_Sector'), 'texto': s.get('Sector')} for s in r_sec]
            
        # 3. Cargar Circuitos 33kV
        sql_33 = f"EXEC dbo.Webcmg_CitoPriorizado33 '{sector}', '{unidad}'"
        r_33 = eq_ws('websigere', sql_33)
        if r_33:
            context['circuitos_33kv'] = r_33
            
        # 4. Cargar Circuitos Primarios
        sql_prim = f"EXEC dbo.Webcmg_CitoPriorizadoPri '{sector}', '{unidad}'"
        r_prim = eq_ws('websigere', sql_prim)
        if r_prim:
            context['circuitos_prim'] = r_prim
            
    except Exception as e:
        logger.error(f"Error Priorizados: {e}")
        context['error'] = str(e)
        
    return render(request, 'dashboard/detalle/circuitos_priorizados.html', context)


@login_required
@require_GET
def detalle_circuitos_priorizados_clientes(request):
    """
    Lista clientes priorizados asociados a circuitos priorizados.
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    sector = request.GET.get('Sector', 'Z')
    unidad = request.GET.get('Unidad', '%')
    cto33 = request.GET.get('C33', '%')
    cto_prim = request.GET.get('CP', '%')
    
    context = {
        'titulo': 'Clientes Priorizados',
        'icono': 'fas fa-user-tie',
        'color': 'purple',
        'filtros': {
            'sector': sector, 'unidad': unidad, 'cto33': cto33, 'ctoprim': cto_prim
        },
        'listas': {
            'unidades': [], 'sectores': [], 'cto33': [], 'ctoprim': []
        },
        'clientes': []
    }
    
    try:
        # Cargar combos (igual que la vista anterior)
        context['listas']['unidades'] = _cargar_combo(eq_ws, "Webcmg_GetEstObes", "Id_EAdministrativa", "Nombre")
        context['listas']['sectores'] = _cargar_combo(eq_ws, "Webcmg_GetCtoSectorVIP", "Id_Sector", "Sector")
        
        # Los combos de circuitos dependen de los filtros seleccionados
        sql_cto33 = f"EXEC dbo.Webcmg_CitoPriorizado33 '{sector}', '{unidad}'"
        context['listas']['cto33'] = _get_options_from_results(eq_ws('websigere', sql_cto33), "Codigo", "Circuito")
        
        sql_ctop = f"EXEC dbo.Webcmg_CitoPriorizadoPri '{sector}', '{unidad}'"
        context['listas']['ctoprim'] = _get_options_from_results(eq_ws('websigere', sql_ctop), "Codigo", "Circuito")
        
        # Cargar Clientes
        sql_data = f"EXEC dbo.Webcmg_CitoPriorizadoListado '{sector}', '{unidad}', '{cto33}', '{cto_prim}'"
        r_data = eq_ws('websigere', sql_data)
        if r_data:
            context['clientes'] = r_data
            
    except Exception as e:
        logger.error(f"Error Clientes Priorizados: {e}")
        context['error'] = str(e)
        
    return render(request, 'dashboard/detalle/circuitos_priorizados_clientes.html', context)


@login_required
@require_GET
def detalle_circuitos_priorizados_afectaciones(request):
    """
    Muestra historial de afectaciones (interrupciones) para un cliente priorizado.
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    codigo = request.GET.get('Codigo', '')
    fecha1 = request.GET.get('Fecha1', (datetime.now() - timedelta(days=30)).strftime('%d/%m/%Y'))
    fecha2 = request.GET.get('Fecha2', datetime.now().strftime('%d/%m/%Y'))
    
    context = {
        'titulo': 'Afectaciones a Clientes Priorizados',
        'icono': 'fas fa-exclamation-circle',
        'color': 'red',
        'filtros': {'codigo': codigo, 'fecha1': fecha1, 'fecha2': fecha2},
        'clientes': [],
        'afectaciones': []
    }
    
    try:
        # 1. Cargar Clientes Priorizados
        r_cli = eq_ws('websigere', "EXEC dbo.Webcmg_GetClientePriorizado")
        if r_cli:
            context['clientes'] = r_cli
            
        # 2. Cargar Afectaciones si se seleccionó un cliente
        if codigo:
            sql_afect = f"EXEC dbo.Webcmg_CitoPriorizadoAfectaciones '{codigo}', '{fecha1}', '{fecha2}'"
            r_afect = eq_ws('websigere', sql_afect)
            if r_afect:
                context['afectaciones'] = r_afect                
    except Exception as e:
        logger.error(f"Error Afectaciones: {e}")
        context['error'] = str(e)
        
    return render(request, 'dashboard/detalle/circuitos_priorizados_afectaciones.html', context)


# =============================================================================
# VISTA: CIRCUITOS PÉRDIDAS (NUEVO)
# =============================================================================
@login_required
@require_GET
def detalle_circuitos_perdidas(request):
    """
    Resumen de Pérdidas mensuales por circuitos primarios.
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    obe = request.GET.get('Obe', '%')
    ano = request.GET.get('ano', str(datetime.now().year))
    
    context = {
        'titulo': 'Resumen de Pérdidas por Circuitos',
        'icono': 'fas fa-chart-line',
        'color': 'orange',
        'obe': obe,
        'ano': ano,
        'unidades': [],
        'anios': [],
        'datos': []
    }
    
    try:
        # Cargar Unidades
        r_uni = eq_ws('websigere', "EXEC dbo.Webcmg_GetBalanceCto_Est")
        if r_uni:
            context['unidades'] = [{'valor': u.get('Id_EAdministrativa'), 'texto': u.get('Nombre')} for u in r_uni]
        
        # Cargar Años
        r_anios = eq_ws('websigere', "EXEC dbo.Webcmg_GetBalanceCto_Ano")
        if r_anios:
            context['anios'] = [a.get('anno') for a in r_anios]
            
        # Cargar Datos
        sql = f"EXEC dbo.Webcmg_Perdidas_Ctos '{obe}', '{ano}'"
        r_data = eq_ws('sigere', sql)
        
        if r_data:
            # Procesar datos para el template (formatear números y manejar lógica del ASP)
            processed = []
            for row in r_data:
                # Lógica ASP: Si valor es 100 -> "Sin Entrada". Si es 0 -> "-"
                row['processed'] = {}
                for mes in ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']:
                    val = safe_float(row.get(mes, 0))
                    if val is None or val == 0:
                        row['processed'][mes] = {'val': 0, 'display': '-'}
                    elif val == 100:
                        row['processed'][mes] = {'val': 100, 'display': 'Sin Entrada'}
                    else:
                        row['processed'][mes] = {'val': round(val, 1), 'display': f"{round(val, 1)}%"}
                
                # Acumulado
                acu = safe_float(row.get('Acu'))
                row['processed']['Acu'] = {'val': acu, 'display': f"{round(acu, 1)}%"}
                
                processed.append(row)
            context['datos'] = processed
            
    except Exception as e:
        logger.error(f"Error Pérdidas Resumen: {e}")
        context['error'] = str(e)

    return render(request, 'dashboard/detalle/circuitos_perdidas.html', context)


@login_required
@require_GET
def detalle_circuitos_perdidas_detalle(request):
    """
    Desglose mensual de pérdidas de un circuito específico.
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    codigo = request.GET.get('Codigo', '')
    ano = request.GET.get('ano', str(datetime.now().year))
    
    context = {
        'titulo': f'Pérdidas del Circuito {codigo}',
        'icono': 'fas fa-bolt',
        'color': 'blue',
        'codigo': codigo,
        'ano': ano,
        'datos': []
    }
    
    try:
        sql = f"EXEC dbo.Webcmg_PerdidasxCto '{codigo}', '{ano}'"
        r_data = eq_ws('sigere', sql)
        if r_data:
            processed = []
            for row in r_data:
                energia = safe_float(row.get('Energia'))
                consumo = safe_float(row.get('Consumo'))
                perdidas = safe_float(row.get('Perdidas'))
                porc = safe_float(row.get('Porciento'))
                
                # Lógica de colores del ASP
                # Si Consumo > Energia, el fondo es azul oscuro y texto claro
                is_critical = (energia is not None and consumo is not None and consumo > energia)
                
                row['display'] = {
                    'energia': f"{safe_float(row.get('Energia'), 2)}" if row.get('Energia') != 0 else '<strong><font color="#FF0000">Sin Dato</font></strong>',
                    'consumo': f"{consumo}",
                    'perdidas': f"{perdidas}",
                    'porc': f"{porc}",
                    'is_critical': is_critical
                }
                processed.append(row)
            context['datos'] = processed
            
    except Exception as e:
        logger.error(f"Error Pérdidas Detalle: {e}")
        context['error'] = str(e)

    return render(request, 'dashboard/detalle/circuitos_perdidas_detalle.html', context)


# =============================================================================
# VISTAS DE BALANCES (NUEVAS MIGRACIONES)
# =============================================================================

@login_required
@require_GET
def detalle_balances_acumulado(request):
    """
    Página: Acumulado del Año por Unidades (BalanceAcumulado.asp)
    Muestra datos mensuales acumulados con filas de resaltado según idDato.
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    from datetime import datetime
    
    obe = request.GET.get('obe', '%')
    ano = request.GET.get('ano', str(datetime.now().year))
    
    context = {
        'titulo': 'Acumulado del Año por Unidades',
        'icono': 'fas fa-chart-bar',
        'color': 'blue',
        'obe': obe,
        'ano': ano,
        'unidades': [],
        'filas': [], # Aquí guardaremos las filas con sus clases CSS
        'meses': ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Net', 'Dic'] # Necesario para el template
    }
    
    try:
        # Cargar Unidades
        r_uni = eq_ws('websigere', "EXEC dbo.Webcmg_GetBalance_Unidad")
        if r_uni:
            context['unidades'] = [{'valor': u.get('IdEA'), 'texto': u.get('Nombre')} for u in r_uni]
            
        # Ejecutar SP Principal
        sql = f"EXEC dbo.Web_BalanceAcumulado {obe if obe != '%' else 'NULL'}, {ano}"
        resultados = eq_ws('websigere', sql)
        
        if resultados:
            # Procesar filas para el template
            for row in resultados:
                id_dato = safe_int(row.get('idDato'))
                
                # Lógica de Formato: 1 decimal para filas estándar, 2 para resaltados
                formato = '%.1f' if id_dato < 6 else '%.2f'
                
                # Lógica de Colores de Fila
                row_class = '' 
                text_class = 'text-dark'
                
                if id_dato < 4:
                    row_class = 'bg-white' # Normal
                elif id_dato in [4, 5]:
                    row_class = 'table-info' # Cyan
                    text_class = 'fw-bold text-primary'
                elif id_dato == 6:
                    # Si alguno de los valores es negativo (simplificación de lógica ASP para idDato 6 y 7)
                    has_negative = False
                    for mes in context['meses']:
                        val = row.get(mes)
                        if val and float(val) < 0:
                            has_negative = True
                            break
                    
                    if has_negative:
                        row_class = 'bg-danger text-white' # Fondo Rojo
                        text_class = 'text-white'
                elif id_dato == 7:
                    # Año Móvil
                    row_class = 'table-info'
                    text_class = 'fw-bold text-primary'
                elif id_dato == 9:
                    row_class = 'table-info fw-bold text-primary'

                # Preparamos un diccionario 'meses' para usar con el filtro get_item
                meses_dict = {
                    'Ene': safe_int(row.get('Ene')), 'Feb': safe_int(row.get('Feb')),
                    'Mar': safe_int(row.get('Mar')), 'Abr': safe_int(row.get('Abr')),
                    'May': safe_int(row.get('May')), 'Jun': safe_int(row.get('Jun')),
                    'Jul': safe_int(row.get('Jul')), 'Ago': safe_int(row.get('Ago')),
                    'Sep': safe_int(row.get('Sep')), 'Oct': safe_int(row.get('Oct')),
                    'Nov': safe_int(row.get('Nov')), 'Dic': safe_int(row.get('Dic'))
                }

                context['filas'].append({
                    'id_dato': id_dato,
                    'datos': row.get('Datos'),
                    'meses': meses_dict, # Diccionario para filtro get_item
                    'acu': safe_int(row.get('Acu', 0)),
                    'movil': safe_int(row.get('Movil', 0)),
                    'row_class': row_class,
                    'text_class': text_class,
                    'formato': formato
                })
                
    except Exception as e:
        logger.error(f"❌ Error Balances Acumulado: {e}", exc_info=True)
        context['error'] = str(e)[:200]
    
    return render(request, 'dashboard/detalle/balances_acumulado.html', context)


@login_required
@require_GET
def detalle_balances_energia(request):
    """
    Página: Energía Mensual por Objetivos (BalanceEnergia.asp)
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    from datetime import datetime
    
    ano = request.GET.get('ano', str(datetime.now().year))
    
    context = {
        'titulo': 'Energía Mensual por Objetivos',
        'icono': 'fas fa-bolt',
        'color': 'orange',
        'ano': ano,
        'meses': [
            (1, 'Enero'), (2, 'Febrero'), (3, 'Marzo'), (4, 'Abril'), (5, 'Mayo'), 
            (6, 'Junio'), (7, 'Julio'), (8, 'Agosto'), 
            (9, 'Septiembre'), (10, 'Octubre'), (11, 'Noviembre'), (12, 'Diciembre')
        ],
        'datos': []
    }
    
    try:
        sql = f"EXEC dbo.Web_BalanceEnergia '{ano}'"
        resultados = eq_ws('websigere', sql)
        
        if resultados:
            # Lista de meses para cabecera (diccionario para reemplazar nombres cortos en ASP por nombres largos)
            map_mes_nombre = {
                1: 'Ene', 2: 'Feb', 3: 'Mar', 4: 'Abr', 5: 'May', 6: 'Junio', 7: 'Jul', 8: 'Ago', 9: 'Sep', 10: 'Oct', 11: 'Nov', 12: 'Dic'
            }
            
            for row in resultados:
                datos_fila = {
                    'Nombre': row.get('Nombre'),
                    'Ene': safe_float(row.get('Enero', 0)),
                    'Febrero': safe_float(row.get('Febrero', 0)),
                    'Marzo': safe_float(row.get('Marzo', 0)),
                    'Abril': safe_float(row.get('Abril', 0)),
                    'Mayo': safe_float(row.get('Mayo', 0)),
                    'Junio': safe_float(row.get('Junio', 0)),
                    'Julio': safe_float(row.get('Julio', 0)),
                    'Agosto': safe_float(row.get('Agosto', 0)),
                    'Septiembre': safe_float(row.get('Septiembre', 0)),
            }
            context['datos'].append(datos_fila)
            
    except Exception as e:
        logger.error(f"Error Energia: {e}")
        context['error'] = str(e)

    return render(request, 'dashboard/detalle/balances_energia.html', context)


@login_required
@require_GET
def detalle_balances_energia_resumen(request):
    """
    Página: Desglose de Energía Mensual (BalanceEnergiaResumen.asp)
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    ano = request.GET.get('ano', str(datetime.now().year))
    
    context = {
        'titulo': 'Desglose de Energía Mensual',
        'icono': 'fas fa-chart-pie',
        'color': 'orange',
        'ano': ano,
        'meses': [
            (1, 'Enero'), (2, 'Febrero'), (3, 'Marzo'), (4, 'Abril'), (5, 'Mayo'), 
            (6, 'Junio'), (7, 'Julio'), (8, 'Agosto'), 
            (9, 'Septiembre'), (10, 'Octubre'), (11, 'Noviembre'), (12, 'Diciembre')
        ],
        'datos': []
    }
    
    try:
        # 1. Datos Generales por Unidad (Primera parte de la tabla)
        sql = f"EXEC dbo.Web_BalanceEnergiaResumen '{ano}'"
        r_general = eq_ws('websigere', sql)
        
        if r_general:
            # Procesar filas 1 a N (Unidades) y Resumen Provincial)
            context['unidades'] = []
            total_prov = None
            total_prov_num = 0
            
            for i, row in enumerate(r_general):
                nombre = row.get('Nombre')
                if nombre == 'Total':
                    total_prov = row
                    total_prov_num = i + 1
                    continue
                
                if nombre != 'Total':
                    context['unidades'].append(row)
            
            # Guardar fila de Totales Provincial para el pie de tabla
            context['totales'] = total_prov if total_prov else None
            
            # 2. Datos Detallados (Segunda parte de la tabla)
        sql_detalle = f"EXEC dbo.Web_BalanceEnergiaResumenT '{ano}'"
        r_detalle = eq_ws('websigere', sql_detalle)
        
        if r_detalle:
            # Filas 4, 6 y 7: Objetivos y Pérdidas
            rows_objetivos = []
            rows_perdidas = []
            
            # Mapeo de idDato a descripción para facilitar lógica
            # idDato 4: Pérdidas
            # idDato 5: Objetivos
            # idDato 6: Pérdidas
            # idDato 7: Energía
            
            for row in r_detalle:
                id_dato = safe_int(row.get('idDato'))
                
                if id_dato in [4, 6]:
                    rows_perdidas.append(row)
                elif id_dato in [5]:
                    rows_objetivos.append(row)
                elif id_dato == 7:
                    rows_objetivos.append(row)
                elif id_dato > 7:
                    rows_objetivos.append(row)
            
            # Mezclarar los datos para el template
            # Agregamos campos procesados
            context['datos'] = []
            context['totales_detalle'] = None
            
            # Procesar Objetivos (idDato 5)
            if rows_objetivos:
                fila_totales = {
                    'nombre': 'Total Provincial',
                    'datos': {},
                    'row_class': 'table-dark text-white fw-bold' # Estilo oscuro para diferenciar de filas normales
                }
                for m_num in range(1, 13):
                    mes_corto = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic'][m_num-1]
                    fila_totales['datos'][mes_corto] = safe_float(rows_objetivos[0].get(mes_corto))
                context['datos'].append(fila_totales)
                
                # Guardamos los datos de la última fila (totales provinciales) para mostrar al final si es necesario
                if not context['totales_detalle']:
                    context['totales_detalle'] = rows_objetivos[-1]
            
            # Procesar Pérdidas (idDato 6)
            if rows_perdidas:
                fila_perdidas = {
                    'nombre': 'Total Pérdidas',
                    'row_class': 'table-danger', # Fondo rojo
                    'text_class': 'text-white'
                }
                for m_num in range(1, 13):
                    mes_corto = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic'][m_num-1]
                    fila_perdidas['datos'][mes_corto] = safe_float(rows_perdidas[0].get(mes_corto))
                context['datos'].append(fila_perdidas)
                
            # Procesar Energía (idDato 7)
            if id_dato == 7: # Si existe fila específica para energía en el resumen
                fila_total = None
                if rows_objetivos:
                    for row in rows_objetivos:
                        if row.get('Nombre', '').strip().lower() == 'provincial':
                            fila_total = row
                            break
            
            if fila_total:
                context['totales'] = fila_total
                context['datos'] = rows_objetivos
            
    except Exception as e:
        logger.error(f"Error Energia Resumen: {e}")
        context['error'] = str(e)

    return render(request, 'dashboard/detalle/balances_energia_resumen.html', context)


@login_required
@require_GET
def detalle_balances_fronteras(request):
    """
    Página: Puntos Fronteras de Transferencia de Energía (BalanceFronteras.asp)
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    obe = request.GET.get('Obe', '%')
    ano = request.GET.get('ano', str(datetime.now().year))
    
    context = {
        'titulo': 'Puntos Fronteras de Transferencia de Energía',
        'icono': 'fas fa-exchange-alt',
        'color': 'teal',
        'obe': obe,
        'ano': ano,
        'meses': [
            (1, 'Ene'), (2, 'Feb'), (3, 'Mar'), (4, 'Abr'), (5, 'May'), 
            (6, 'Jun'), (7, 'Julio'), (8, 'Agosto'), 
            (9, 'Sep'), (10, 'Oct'), (11, 'Nov'), (12, 'Dic')
        ],
        'datos': []
    }
    
    try:
        sql = f"EXEC dbo.Web_BalanceTransferencias '{obe}', '{ano}'"
        resultados = eq_ws('websigere', sql)
        
        if resultados:
            meses = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']
            
            for row in resultados:
                fila = {
                    'punto': row.get('Punto', ''),
                    'desde': row.get('Desde', ''),
                    'hacia': row.get('Hacia', ''),
                    'datos': {}
                }
                for mes in meses:
                    val = safe_float(row.get(mes, 0))
                    fila['datos'][mes] = val
                    fila['total'] = sum(fila['datos'].values()) # Sumar totales para la fila
            
            context['datos'].append(fila)
                
    except Exception as e:
        logger.error(f"Error Fronteras: {e}")
        context['error'] = str(e)

    return render(request, 'dashboard/detalle/balances_fronteras.html', context)


@login_required
@require_GET
def detalle_balances_mensual(request):
    """
    Página: Balance Mensual Comparativo (BalanceMes.asp)
    """
    # Nota: El ASP usa SQL complejo dentro del ASP. Aquí simplificamos usando las vistas existentes de `sigere` si es posible.
    # Para 5 años, hacemos 5 consultas.
    from apps.legacy.db_connections import execute_query as eq_ws
    
    obe = request.GET.get('obe', '%')
    
    # ✅ CORRECCIÓN AQUÍ: Usar request.GET.get en lugar de request.get
    mes = request.GET.get('mes', str(datetime.now().month))
    
    # Lógica para calcular años (Actual, A-1, A-2, etc.)
    # Asumimos años estándar si no se especifica, aquí lo hardcodeamos para simplificar
    years = [str(datetime.now().year)]
    for i in range(1, 6):
        years.append(str(datetime.now().year - i))
    
    # Usamos el SP que ya conocemos: Webcmg_GetBalance_Unidad
    sql_uni = f"EXEC dbo.Webcmg_GetBalance_Unidad"
    r_uni = eq_ws('websigere', sql_uni)
    
    # Ejecutar consulta (simplificada)
    resultados = []
    
    # Si se seleccionó unidad, intentamos buscar sus datos.
    # Nota: Aquí deberías llamar al SP específico para la unidad si existe.
    if r_uni and obe and obe != '%':
        # Asumimos que el SP que listaba Unidades no era el correcto para esta consulta.
        # Intentar buscar en tabla de Distribución
        # Asegúrate que mes sea un entero para la query SQL si es necesario
        try:
            mes_int = int(mes)
        except ValueError:
            mes_int = datetime.now().month

        sql_filtro = f"SELECT TOP 5 * FROM MES_BalancePor_CtoPrimario WHERE Id_EAdministrativa = '{obe}' AND mes = {mes_int} AND anno = YEAR(GETDATE()) ORDER BY pPorcPCtoDistribucion DESC"
        resultados = eq_ws('sigere', sql_filtro)
        
    context = {
        'titulo': 'Balance Comparativo de un Mes por Unidades.',
        'icono': 'fas fa-balance-right',
        'color': 'info',
        'obe': obe,
        'mes': mes,
        'mes_opciones': [(i, ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre'][i-1]) for i in range(1, 13)],
        'datos': resultados,
        'anios': years
    }
    
    return render(request, 'dashboard/detalle/balances_mensual.html', context)


@login_required
@require_GET
def detalle_balance_movil(request):
    """
    ✅ CORREGIDO: Maneja el parámetro OBE para evitar error 'varchar to int'.
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    from datetime import datetime
    
    obe = request.GET.get('obe', '%')
    ano = request.GET.get('ano', str(datetime.now().year))
    
    # ✅ CORRECCIÓN: Mismo manejo de parámetros que en acumulado
    obe_param = 'NULL' if obe == '%' or not obe else f"'{obe}'"
    
    context = {
        'titulo': 'Año Móvil por Unidades',
        'icono': 'fas fa-car',
        'color': 'orange',
        'obe': obe,
        'ano': ano,
        'datos': [],
        'meses': ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']
    }
    
    try:
        sql = f"EXEC dbo.Web_BalanceMovil {obe_param}, '{ano}'"
        resultados = eq_ws('websigere', sql)
        
        if resultados:
            for row in resultados:
                id_dato = safe_int(row.get('idDato'))
                
                # Preparamos diccionario de meses
                meses_dict = {
                    'Ene': safe_int(row.get('Ene')), 'Feb': safe_int(row.get('Feb')),
                    'Mar': safe_int(row.get('Mar')), 'Abr': safe_int(row.get('Abr')),
                    'May': safe_int(row.get('May')), 'Jun': safe_int(row.get('Jun')),
                    'Jul': safe_int(row.get('Jul')), 'Ago': safe_int(row.get('Ago')),
                    'Sep': safe_int(row.get('Sep')), 'Oct': safe_int(row.get('Oct')),
                    'Nov': safe_int(row.get('Nov')), 'Dic': safe_int(row.get('Dic'))
                }

                # Lógica de estilo para Año Móvil
                is_negative = False
                # Verificamos si algún mes es negativo para la fila (idDato 6 o 7)
                if id_dato in [6, 7]:
                    if any(v < 0 for v in meses_dict.values()):
                        is_negative = True
                
                row_class = 'table-light' # Default
                if id_dato == 6 and is_negative:
                    row_class = 'bg-danger text-white' # Fondo Rojo
                elif id_dato == 7:
                    row_class = 'table-info' # Cyan
                    text_class = 'fw-bold text-primary'
                elif id_dato == 9:
                    row_class = 'table-info fw-bold text-primary'

                context['datos'].append({
                    'idDato': id_dato,
                    'nombre': row.get('Datos'),
                    'row_class': row_class,
                    'meses': meses_dict, # Diccionario para filtro get_item
                    'acu': safe_int(row.get('Acu', 0)),
                    'movil': safe_int(row.get('Movil', 0)),
                })
                
    except Exception as e:
        logger.error(f"❌ Error Movil: {e}", exc_info=True)
        context['error'] = str(e)[:200]
    
    return render(request, 'dashboard/detalle/balances_movil.html', context)


@login_required
@require_GET
def detalle_balances_perdidas_dist(request):
    """
    # Pérdidas de Distribución por Unidades (BalancePerdidasDist.asp)
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    ano = request.GET.get('ano', str(datetime.now().year))
    
    context = {
        'titulo': 'Pérdidas de Distribución Mensuales por Unidades.',
        'icono': 'fas fa-percentage',
        'color': 'red',
        'ano': ano,
        'datos': []
    }
    
    try:
        sql = f"EXEC dbo.Web_BalancePerdidasMensuales '{ano}'"
        resultados = eq_ws('sigere', sql)
        
        if resultados:
            for row in resultados:
                fila = {
                    'obe': row.get('OBE'),
                    'valores': {},
                    'total': safe_float(row.get('Total', 0)),
                    'porciento': safe_float(row.get('Porciento', 2)),
                    'total_format': safe_float(row.get('Total', 1), 1) if (row.get('Total', 0)) else ('0', 1),
                    'porciento': safe_float(row.get('Porciento', 1)),
                    'total_format': safe_float(row.get('Total', 1), 1) if (row.get('Total', 0)) else ('0', 1),
                }
                
                for mes in ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']:
                    val = safe_float(row.get(mes, 0))
                    fila['valores'][mes] = val
                    fila['valores'][mes] = val
                    
                context['datos'].append(fila)
                
    except Exception as e:
        logger.error(f"Error Pérdidas Dist: {e}")
        context['error'] = str(e)

    return render(request, 'dashboard/detalle/balances_perdidas_dist.html', context)


@login_required
@require_GET
def detalle_balances_ajustes(request):
    """
    Ajustes Mensuales (BalancesAjustes.asp)
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    obe = request.GET.get('obe', '%')
    ano = request.GET.get('ano', str(datetime.now().year))
    
    context = {
        'titulo': 'Ajustes Mensuales',
        'icono': 'fas fa-tools',
        'color': 'teal',
        'obe': obe,
        'ano': ano,
        'datos': []
    }
    
    try:
        sql = f"EXEC dbo.Web_BalancesAjustes '{obe}', '{ano}'"
        resultados = eq_ws('websigere', sql)
        
        if resultados:
            for row in resultados:
                fila = {'nombre': row.get('Datos'), 'meses': {}}
                meses = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']
                
                # Lógica idDato:
                # 6-10: Normal, 11-15: Normal
                # < 6: Rojo si < 0
                # 21: Total (Negrita)
                
                id_dato = safe_int(row.get('idDato'))
                
                for m in meses:
                    val = safe_float(row.get(m, 0))
                    fila['meses'][m] = val
                
                if id_dato == 21:
                    fila['row_class'] = 'table-info fw-bold text-primary' # Negrita
                elif id_dato == 6:
                    # Chequear Ene para ver si es negativo
                    if safe_float(row.get('Ene', 0)) < 0:
                        fila['row_class'] = 'bg-danger text-white'
                    else:
                        fila['row_class'] = 'bg-white'
                else:
                    fila['row_class'] = 'bg-white'
                
                context['datos'].append(fila)
                
    except Exception as e:
        logger.error(f"❌ Error Ajustes: {e}")
        context['error'] = str(e)

    return render(request, 'dashboard/detalle/balances_ajustes.html', context)


# =============================================================================
# VISTAS DE CAPACITORES (NUEVAS MIGRACIONES)
# =============================================================================

@login_required
@require_GET
def detalle_capacitores(request):
    """
    Búsqueda de Capacitores (Capacitores.asp)
    Busca bancos de capacitores por Unidad y Circuito.
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    obe = request.GET.get('obe', '%')
    cto = request.GET.get('Cto', '%')
    
    context = {
        'titulo': 'Buscar Bancos de Capacitores',
        'icono': 'fas fa-battery-three-quarters',
        'color': 'success',
        'obe': obe,
        'cto': cto,
        'unidades': [],
        'circuitos': [],
        'datos': []
    }
    
    try:
        # Cargar lista de Unidades
        r_uni = eq_ws('websigere', "EXEC dbo.Webcmg_GetObesCapacitores")
        if r_uni:
            context['unidades'] = [{'valor': u.get('Nombre'), 'texto': u.get('Nombre')} for u in r_uni]
        
        # Cargar lista de Circuitos
        if obe and obe != '%':
            sql_cto = f"EXEC dbo.Webcmg_GetCtoCapacitores '{obe}'"
            r_cto = eq_ws('websigere', sql_cto)
            if r_cto:
                context['circuitos'] = [{'valor': c.get('Circuito'), 'texto': c.get('Nombre')} for c in r_cto]
        
        # Buscar
        sql = f"EXEC dbo.Webcmg_BuscarCapacitores '{obe}', '{cto}'"
        resultados = eq_ws('capacitores', sql) # Usar 'capacitores' alias si está definido, else 'websigere'
        
        if resultados:
            for row in resultados:
                tiene_nt = safe_int(row.get('Nt', 0)) > 0
                
                context['datos'].append({
                    'codigo': row.get('Codigo'),
                    'ckvar': safe_float(row.get('CKVAR')),
                    'tipo_control': row.get('TipoControl'),
                    'cto': row.get('Cto'),
                    'sectorizador': row.get('Seccionalizador'),
                    'direccion': f"{row.get('Calle')} {row.get('Entrecalle1')} y {row.get('Entrecalle2')}",
                    'barrio': row.get('BarrioPueblo'),
                    'tiene_nt': tiene_nt,
                    'row_class': 'table-danger text-white' if tiene_nt else 'bg-white',
                    'font_weight': 'fw-bold' if tiene_nt else '',
                    'link_nt': f"/dashboard/detalle/defectos-nt/?instalacion=C&elemento=107&codigo={row.get('Codigo')}" if tiene_nt else None
                })
                
    except Exception as e:
        logger.error(f"Error Capacitores: {e}")
        context['error'] = str(e)
        
    return render(request, 'dashboard/detalle/capacitores_resumen.html', context)


@login_required
@require_GET
def detalle_capacitores_resumen(request):
    """
    Resumen de Capacitores (CapacitoresResumen.asp)
    Muestra totales provinciales y desglose por Unidades.
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    context = {
        'titulo': 'Resumen de Bancos de Capacitores',
        'icono': 'fas fa-bolt',
        'color': 'teal',
        'provincial': {},
        'unidades': []
    }
    
    try:
        # 1. Totales Provinciales (Primera fila del SP)
        sql_prov = "EXEC dbo.Webcmg_CapacitoresResumen"
        r_prov = eq_ws('websigere', sql_prov)
        
        if r_prov:
            context['provincial'] = r_prov[0] # Primera fila siempre es provincial
            fila_prov = r_prov[0]
            context['provincial'] = {
                'bancos': safe_int(fila_prov.get('TBanco')),
                'kvar': safe_float(fila_prov.get('TKvar')),
                'cto_dist': safe_int(fila_prov.get('TCto')),
                'voltaje': safe_float(fila_prov.get('Voltaje')),
                'reactivo': safe_int(fila_prov.get('Reactivo')),
                'tiempo': safe_int(fila_prov.get('Tiempo')),
                'fuera_serv': safe_int(fila_prov.get('TFuera'))
            }
        
        # 2. Desglose por Unidades (Filas restantes)
        sql_uni = "EXEC dbo.Webcmg_CapacitoresResumen"
        r_uni = eq_ws('websigere', sql_uni)
        
        if r_uni:
            context['unidades'] = []
            for i, row in enumerate(r_uni[1:]): # Saltamos la primera fila (Totales provinciales)
                context['unidades'].append({
                    'nombre': row.get('OBEs'),
                    'bancos': safe_int(row.get('Bancos')),
                    'kvar': safe_float(row.get('KVAr')),
                    'cto_dist': safe_int(row.get('TotalCto')),
                    'voltaje': safe_float(row.get('Voltaje')),
                    'reactivo': safe_int(row.get('CtrolVT')),
                    'tiempo': safe_int(row.get('CtrolRT')),
                    'fuera_serv': safe_int(row.get('CtrolTT'))
                })
                
    except Exception as e:
        logger.error(f"Error Resumen Capacitores: {e}")
        context['error'] = str(e)
    
    return render(request, 'dashboard\detalle\capacitores_resumen.html', context)


# =============================================================================
# VISTAS DE BALANCES (NUEVAS MIGRACIONES)
# =============================================================================
@login_required
@require_GET
def detalle_balance_acumulado(request):
    """
    Página: Acumulado del Año por Unidades (BalanceAcumulado.asp)
    Muestra datos mensuales acumulados con filas de resaltado según idDato.
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    obe = request.GET.get('obe', '%')
    ano = request.GET.get('ano', str(datetime.now().year))
    
    context = {
        'titulo': 'Acumulado del Año por Unidades',
        'icono': 'fas fa-chart-bar',
        'color': 'blue',
        'obe': obe,
        'ano': ano,
        'unidades': [],
        'filas': [], # Aquí guardaremos las filas con sus clases CSS
    }
    
    try:
        # Cargar Unidades
        r_uni = eq_ws('websigere', "EXEC dbo.Webcmg_GetBalance_Unidad")
        if r_uni:
            context['unidades'] = [{'valor': u.get('Id_EAdministrativa'), 'texto': u.get('Nombre')} for u in r_uni]
            
        # Ejecutar SP Principal
        sql = f"EXEC dbo.Web_BalanceAcumulado '{obe}', '{ano}'"
        resultados = eq_ws('websigere', sql)
        
        if resultados:
            # Lista de meses para cabecera
            meses = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']
            
            # Procesar filas para el template
            for row in resultados:
                id_dato = safe_int(row.get('idDato'))
                
                # Lógica de Formato: 1 decimal para filas estándar, 2 para resaltados
                formato = '%.1f' if id_dato < 6 else '%.2f'
                
                # Lógica de Colores de Fila
                row_class = '' 
                font_class = 'text-dark'
                
                if id_dato < 4:
                    row_class = 'bg-white' # Normal
                elif id_dato in [4, 5]:
                    row_class = 'table-info text-primary fw-bold' # Cyan
                    font_class = 'fw-bold text-primary'
                elif id_dato == 6 or id_dato == 7:
                    # Si alguno de los valores es negativo (simplificación de lógica ASP para idDato 6 y 7)
                    has_negative = False
                    for mes in meses:
                        val = row.get(mes)
                        if val and float(val) < 0:
                            has_negative = True
                            break
                    
                    if has_negative:
                        row_class = 'bg-danger text-white' # Fondo Rojo, Texto Amarillo
                        font_class = 'text-white fw-bold'
                
                context['filas'].append({
                    'id_dato': id_dato,
                    'datos': row.get('Datos'),
                    **{mes: safe_float(row.get(mes, 0)) for mes in meses},
                    'acu': safe_float(row.get('Acu', 0)),
                    'row_class': row_class,
                    'font_class': font_class,
                    'formato': formato
                })
                
    except Exception as e:
        logger.error(f"Error Balance Acumulado: {e}")
        context['error'] = str(e)

    return render(request, 'dashboard/detalle/balances_acumulado.html', context)


@login_required
@require_GET
def detalle_balance_energia(request):
    """
    Página: Energía Mensual por Objetivos (BalanceEnergia.asp)
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    ano = request.GET.get('ano', str(datetime.now().year))
    
    context = {
        'titulo': 'Energía Mensual por Objetivos en MWh',
        'icono': 'fas fa-bolt',
        'color': 'yellow',
        'ano': ano,
        'datos': []
    }
    
    try:
        sql = f"EXEC dbo.Web_BalanceEnergia '{ano}'"
        resultados = eq_ws('websigere', sql)
        
        if resultados:
            # Lista de meses
            meses_completos = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']
            
            # Renombrar claves de BD a nombres de columnas para facilitar el template
            for row in resultados:
                fila = {
                    'Nombre': row.get('Nombre'),
                    'meses': {}
                }
                for i, mes in enumerate(meses_completos, 1):
                    # La BD devuelve Ene, Feb, Mar... (los primeros 12)
                    nombre_corto = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic'][i-1]
                    valor = safe_float(row.get(nombre_corto, 0))
                    fila['meses'][mes] = valor
                context['datos'].append(fila)
                
    except Exception as e:
        logger.error(f"Error Energia: {e}")
        context['error'] = str(e)

    return render(request, 'dashboard/detalle/balances_energia.html', context)


@login_required
@require_GET
def detalle_balances_energia(request):
    """
    Energía Mensual por Objetivos (BalanceEnergia.asp)
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    from datetime import datetime
    
    ano = request.GET.get('ano', str(datetime.now().year))
    
    context = {
        'titulo': 'Energía Mensual por Objetivos en MWh.',
        'icono': 'fas fa-bolt',
        'color': 'yellow',
        'ano': ano,
        'datos': []
    }
    context['meses'] = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']
    
    try:
        sql = f"EXEC dbo.Web_BalanceEnergia '{ano}'"
        resultados = eq_ws('websigere', sql)
        
        if resultados:
            # Mapear nombres de columnas (BD: Enero, Febrero...) a lista en Python
            meses_bd = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']
            
            for row in resultados:
                datos_fila = {
                    'Nombre': row.get('Nombre'),
                    'Enero': safe_float(row.get('Enero', 0)),
                    'Febrero': safe_float(row.get('Febrero', 0)),
                    'Marzo': safe_float(row.get('Marzo', 0)),
                    'Abril': safe_float(row.get('Abril', 0)),
                    'Mayo': safe_float(row.get('Mayo', 0)),
                    'Junio': safe_float(row.get('Junio', 0)),
                    'Julio': safe_float(row.get('Julio', 0)),
                    'Agosto': safe_float(row.get('Agosto', 0)),
                    'Septiembre': safe_float(row.get('Septiembre', 0)),
                    'Octubre': safe_float(row.get('Octubre', 0)),
                    'Noviembre': safe_float(row.get('Noviembre', 0)),
                    'Diciembre': safe_float(row.get('Diciembre', 0))
                }
                context['datos'].append(datos_fila)
            
    except Exception as e:
        logger.error(f"Error Energia: {e}")
        context['error'] = str(e)
    
    return render(request, 'dashboard/detalle/balances_energia.html', context)




@login_required
@require_GET
def detalle_balance_energia_resumen(request):
    """
    Página: Desglose de Energía Mensual (BalanceEnergiaResumen.asp)
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    ano = request.GET.get('ano', str(datetime.now().year))
    
    context = {
        'titulo': 'Desglose de Energía Mensual',
        'icono': 'fas fa-chart-pie',
        'color': 'orange',
        'ano': ano,
        'datos': [],
        'totales': []
    }
    
    try:
        sql = f"EXEC dbo.Web_BalanceEnergiaResumen '{ano}'"
        resultados = eq_ws('this', sql) # Usar 'this' o el alias correcto si aplica, aquí asumo websigere
        
        if resultados:
            meses = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']
            
            # Datos detallados por unidad (Filas 1 a N)
            for row in resultados:
                fila = {'nombre': row.get('Nombre')}
                for mes in meses:
                    fila[mes] = safe_float(row.get(mes, 0))
                context['datos'].append(fila)
            
            # Totales (Última fila)
            if resultados:
                totales_row = resultados[-1]
                for mes in meses:
                    totales_row[mes] = safe_float(totales_row.get(mes, 0))
                context['totales'] = totales_row
                
    except Exception as e:
        logger.error(f"Error Energia Resumen: {e}")
        context['error'] = str(e)

    return render(request, 'dashboard/detalle/balances_energia_resumen.html', context)


@login_required
@require_GET
def detalle_balance_perdidas_dist(request):
    """
    Página: Pérdidas de Distribución por Unidades (BalancePerdidasDist.asp)
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    
    ano = request.GET.get('ano', str(datetime.now().year))
    
    context = {
        'titulo': 'Pérdidas de Distribución Mensuales por Unidades',
        'icono': 'fas fa-percentage',
        'color': 'red',
        'ano': ano,
        'datos': []
    }
    
    try:
        sql = f"EXEC dbo.Web_BalancePerdidasMensuales '{ano}'"
        resultados = eq_ws('websigere', sql)
        
        if resultados:
            for row in resultados:
                fila = {
                    'obe': row.get('OBE'),
                    'valores': {
                        'ene': safe_float(row.get('Ene', 0)), 'feb': safe_float(row.get('Feb', 0)), 
                        'mar': safe_float(row.get('Mar', 0)), 'abr': safe_float(row.get('Abr', 0)),
                        'may': safe_float(row.get('May', 0)), 'jun': safe_float(row.get('Jun', 0)),
                        'jul': safe_float(row.get('Jul', 0)), 'ago': safe_float(row.get('Ago', 0)),
                        'sep': safe_float(row.get('Sep', 0)), 'oct': safe_float(row.get('Oct', 0)),
                        'nov': safe_float(row.get('Nov', 0)), 'dic': safe_float(row.get('Dic', 0)),
                    },
                    'total': safe_float(row.get('Total', 0)),
                    'porciento': safe_float(row.get('Porciento', 2)),
                }
                context['datos'].append(fila)
                
    except Exception as e:
        logger.error(f"Error Pérdidas Dist: {e}")
        context['error'] = str(e)

    return render(request, 'dashboard/detalle/balance_perdidas_dist.html', context)


# =============================================================================
# VISTAS DE BALANCES Barra (Migración desde ASP)
# =============================================================================
@login_required
@require_GET
def detalle_balances_barra(request):
    """
    Real de la demanda (BalanceenBarra.asp)
    Muestra tabla diaria entre dos fechas.
    """
    from apps.legacy.db_connections import execute_query as eq_ws
    from datetime import datetime
    
    # Valores por defecto (Hoy)
    hoy = datetime.now().strftime('%Y.%m.%d')
    f1 = request.GET.get('Fecha1', hoy)
    f2 = request.GET.get('Fecha2', hoy)
    
    context = {
        'titulo': 'Real de la Demanda',
        'icono': 'fas fa-chart-area',
        'color': 'indigo',
        'f1': f1,
        'f2': f2,
        'datos': []
    }
    
    try:
        sql = f"EXEC dbo.webHO_BalanceenBarra '{f1}', '{f2}'"
        resultados = eq_ws('websigere', sql)
        
        if resultados:
            for row in resultados:
                context['datos'].append({
                    'sub': row.get('sub'), # Nombre Sub
                    'linea': row.get('linea'), # Línea
                    'etot': row.get('etot'), # E tot (MWh)
                    'eent': row.get('eent'), # E Ent (MWh)
                    'sumd': row.get('sumd'), # Sum Dif (MWh)
                    'dif': row.get('dif'), # Dif (MWh)
                    '%': safe_float(row.get('error')),
                    'gen': safe_float(row.get('gen')) # Gen-Líneas
                })
                
    except Exception as e:
        logger.error(f"Error Balance Barra: {e}")
        context['error'] = str(e)

    return render(request, 'dashboard/detalle/balances_barra.html', context)

# =============================================================================
# HELPERS ADICIONALES (Si no existen en tu archivo actual)
# =============================================================================

def _cargar_combo(eq_ws, sp_name, val_col, text_col):
    """Helper para cargar opciones de select desde un SQL dado."""
    try:
        r = eq_ws('websigere', f"EXEC dbo.{sp_name}")
        if r:
            return [{'valor': row.get(val_col, ''), 'texto': row.get(text_col, '')} for row in r]
    except Exception as e:
        logger.warning(f"Error cargando opciones: {e}")
    return []

def _get_options_from_results(results, val_col, text_col):
    if results:
        return [{'valor': r.get(val_col, ''), 'texto': r.get(text_col, '')} for r in results]
    return []

# =============================================================================
# HELPER: Cargar combos para filtros (CORREGIDO)
# =============================================================================
def _get_options(eq_ws, sql_query, val_col, text_col):
    """
    Helper simple para cargar opciones de select desde un SQL dado.
    La vista es responsable de construir el SQL correcto (EXEC SP ...).
    """
    try:
        r = eq_ws('websigere', sql_query)
        if r:
            return [{'valor': row.get(val_col, ''), 'texto': row.get(text_col, '')} for row in r]
    except Exception as e:
        logger.warning(f"Error cargando opciones: {e}")
    return []

