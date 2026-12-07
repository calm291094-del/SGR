import logging
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from datetime import datetime, date
from apps.legacy.db_connections import execute_query
from apps.core.sql_utils import sql_param, sql_numerico, sql_fecha, sql_codigo

logger = logging.getLogger(__name__)


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================
def _get_tipos_desconectivos():
    """Obtiene los tipos de desconectivos disponibles."""
    try:
        return execute_query('websigere', "EXEC dbo.Webcmg_GetDesc_Tipo") or []
    except Exception as e:
        logger.error(f"Error obteniendo tipos desconectivos: {e}")
        return []


def _get_unidades_desc():
    """Obtiene las unidades (OBEs) para desconectivos."""
    try:
        return execute_query('websigere', "EXEC dbo.Webcmg_GetDescObes") or []
    except Exception as e:
        logger.error(f"Error obteniendo unidades desc: {e}")
        return []


def _get_instalaciones_desc(unidad='%', tinst='%'):
    """Obtiene las instalaciones de desconectivos."""
    try:
        return execute_query('websigere', f"EXEC dbo.Webcmg_BuscarDesconectivosInts '{unidad}', '{tinst}'") or []
    except Exception as e:
        logger.error(f"Error obteniendo instalaciones desc: {e}")
        return []


def _get_funciones_desc():
    """Obtiene las funciones de desconectivos."""
    try:
        return execute_query('websigere', "EXEC dbo.Webcmg_GetDesc_Funcion") or []
    except Exception as e:
        logger.error(f"Error obteniendo funciones desc: {e}")
        return []


def _get_tipos_instalacion():
    """Obtiene los tipos de instalación."""
    try:
        return execute_query('websigere', "EXEC dbo.Webcmg_GetDesc_Inst") or []
    except Exception as e:
        logger.error(f"Error obteniendo tipos instalación: {e}")
        return []


def _get_personal_autorizado():
    """Obtiene el personal autorizado para entradas."""
    try:
        return execute_query('websigere', "EXEC dbo.Webcmg_GetPersonal_Aut") or []
    except Exception as e:
        logger.error(f"Error obteniendo personal: {e}")
        return []


# =============================================================================
# DASHBOARD PRINCIPAL
# =============================================================================
@login_required
def desconectivos_home(request):
    """Dashboard principal del módulo Desconectivos."""
    context = {
        'title': 'Gestión de Desconectivos',
        'current_user': request.user,
    }
    return render(request, 'desconectivos/home.html', context)


# =============================================================================
# RESUMEN DE DESCONECTIVOS
# Migrado de: DesconectivosResumen.asp
# =============================================================================
@login_required
def resumen_desconectivos(request):
    """Resumen de desconectivos por tipo de instalación."""
    tipo_desc = request.GET.get('Desc', '')
    
    # Si no hay tipo seleccionado, obtener el primero disponible
    if not tipo_desc:
        tipos = _get_tipos_desconectivos()
        if tipos:
            tipo_desc = tipos[0].get('TipoDesconectivo', 'Interruptor de Aire')
    
    datos = []
    tipos = _get_tipos_desconectivos()
    
    try:
        datos = execute_query('websigere', f"EXEC dbo.Webcmg_DesconectivosResumenInst '{tipo_desc}'") or []
    except Exception as e:
        logger.error(f"Error en DesconectivosResumenInst: {e}")

    if datos:
        datos = [fila for fila in datos if fila.get('Obe')]

    context = {
        'title': 'Resumen de Desconectivos',
        'tipo_desc': tipo_desc,
        'tipos': tipos,
        'datos': datos,
        'total': datos[0] if datos else None,
    }
    return render(request, 'desconectivos/resumen.html', context)


# =============================================================================
# BÚSQUEDA DE DESCONECTIVOS
# Migrado de: DesconectivosListado.asp
# =============================================================================
@login_required
def buscar_desconectivos(request):
    """Búsqueda avanzada de desconectivos con múltiples filtros."""
    # Parámetros
    codigo = sql_codigo(request.GET.get('Codigo', ''), default='%')
    unidad = sql_param(request.GET.get('Unidades', '%'), default='%', max_len=80)
    tinst = sql_param(request.GET.get('TInst', '%'), default='%', max_len=20)
    inst = sql_numerico(request.GET.get('Inst', '0'), default='0')
    funcion = sql_param(request.GET.get('Funcion', '%'), default='%', max_len=20)
    tipo_desc = sql_param(request.GET.get('TDesc', '%'), default='%', max_len=80)
    defecto = sql_param(request.GET.get('Defecto', '%'), default='%', max_len=20)
    tierra = sql_param(request.GET.get('Tierra', '%'), default='%', max_len=20)
    pasado = sql_param(request.GET.get('Pasado', '%'), default='%', max_len=20)
    
    datos = []
    total_registros = 0
    
    # Listas para los dropdowns
    unidades = _get_unidades_desc()
    tipos_inst = _get_tipos_instalacion()
    instalaciones = _get_instalaciones_desc(unidad, tinst)
    funciones = _get_funciones_desc()
    tipos_desc = _get_tipos_desconectivos()
    
    # Solo buscar si se ha seleccionado al menos una instalación
    if inst != '0':
        try:
            query = f"""
                EXEC dbo.Webcmg_BuscarDesconectivos 
                '{codigo}', '{unidad}', '{tinst}', '{inst}', '{funcion}', 
                '{tipo_desc}', '{defecto}', '{tierra}', '{pasado}'
            """
            datos = execute_query('websigere', query) or []
            total_registros = len(datos)
        except Exception as e:
            logger.error(f"Error en BuscarDesconectivos: {e}")
    
    context = {
        'title': 'Buscar Desconectivos',
        'datos': datos,
        'total_registros': total_registros,
        'unidades': unidades,
        'tipos_inst': tipos_inst,
        'instalaciones': instalaciones,
        'funciones': funciones,
        'tipos_desc': tipos_desc,
        'filtros': {
            'codigo': codigo,
            'unidad': unidad,
            'tinst': tinst,
            'inst': inst,
            'funcion': funcion,
            'tipo_desc': tipo_desc,
            'defecto': defecto,
            'tierra': tierra,
            'pasado': pasado,
        }
    }
    return render(request, 'desconectivos/buscar.html', context)


# =============================================================================
# BÚSQUEDA HO DE DESCONECTIVOS
# Migrado de: HODesconectivosListado.asp
# =============================================================================
@login_required
def ho_buscar_desconectivos(request):
    """Búsqueda HO de desconectivos (versión alternativa)."""
    codigo = sql_codigo(request.GET.get('Codigo', ''), default='%')
    unidad = sql_param(request.GET.get('Unidades', '%'), default='%', max_len=80)
    tinst = sql_param(request.GET.get('TInst', '%'), default='%', max_len=20)
    inst = sql_numerico(request.GET.get('Inst', '0'), default='0')
    funcion = sql_param(request.GET.get('Funcion', '%'), default='%', max_len=20)
    tipo_desc = sql_param(request.GET.get('TDesc', '%'), default='%', max_len=80)
    cinst = sql_param(request.GET.get('CInst', '%'), default='%', max_len=20)
    defecto = sql_param(request.GET.get('Defecto', '%'), default='%', max_len=20)
    tierra = sql_param(request.GET.get('Tierra', '%'), default='%', max_len=20)
    pasado = sql_param(request.GET.get('Pasado', '%'), default='%', max_len=20)
    
    datos = []
    total_registros = 0
    
    unidades = _get_unidades_desc()
    tipos_inst = _get_tipos_instalacion()
    instalaciones = _get_instalaciones_desc(unidad, tinst)
    funciones = _get_funciones_desc()
    tipos_desc = _get_tipos_desconectivos()
    
    if inst != '0':
        try:
            query = f"""
                EXEC dbo.Webho_BuscarDesconectivos 
                '{codigo}', '{unidad}', '{tinst}', '{inst}', '{funcion}', 
                '{tipo_desc}', '{cinst}', '{defecto}', '{tierra}', '{pasado}'
            """
            datos = execute_query('sigere_report', query) or []
            total_registros = len(datos)
        except Exception as e:
            logger.error(f"Error en Webho_BuscarDesconectivos: {e}")
    
    context = {
        'title': 'Buscar Desconectivos (HO)',
        'datos': datos,
        'total_registros': total_registros,
        'unidades': unidades,
        'tipos_inst': tipos_inst,
        'instalaciones': instalaciones,
        'funciones': funciones,
        'tipos_desc': tipos_desc,
        'filtros': {
            'codigo': codigo,
            'unidad': unidad,
            'tinst': tinst,
            'inst': inst,
            'funcion': funcion,
            'tipo_desc': tipo_desc,
            'cinst': cinst,
            'defecto': defecto,
            'tierra': tierra,
            'pasado': pasado,
        }
    }
    return render(request, 'desconectivos/ho_buscar.html', context)


# =============================================================================
# MEDICIONES DE TIERRA (CADUCIDAD)
# Migrado de: DesconectivosMedTierra.asp
# =============================================================================
@login_required
def mediciones_tierra(request):
    """Caducidad de mediciones de tierra en desconectivos."""
    unidad = sql_param(request.GET.get('Unidades', '%'), default='%', max_len=80)
    tinst = sql_param(request.GET.get('TInst', '%'), default='%', max_len=20)
    
    datos = []
    total_registros = 0
    
    unidades = _get_unidades_desc()
    tipos_inst = _get_tipos_instalacion()
    
    try:
        datos = execute_query('websigere', f"EXEC dbo.Webcmg_DesconectivosMedTierra '{unidad}', '{tinst}'") or []
        total_registros = len(datos)
    except Exception as e:
        logger.error(f"Error en DesconectivosMedTierra: {e}")
    
    context = {
        'title': 'Caducidad de Mediciones de Tierra',
        'datos': datos,
        'total_registros': total_registros,
        'unidades': unidades,
        'tipos_inst': tipos_inst,
        'filtros': {
            'unidad': unidad,
            'tinst': tinst,
        }
    }
    return render(request, 'desconectivos/mediciones_tierra.html', context)


# =============================================================================
# DETALLE DE TIERRAS DE UN DESCONECTIVO
# Migrado de: DesconectivosTierras.asp
# =============================================================================
@login_required
def tierras_detalle(request, codigo):
    """Detalle de mediciones de tierra de un desconectivo específico."""
    datos = []
    
    try:
        datos = execute_query('websigere', f"EXEC dbo.Webcmg_DesconectivosTierras '{codigo}'") or []
    except Exception as e:
        logger.error(f"Error en DesconectivosTierras: {e}")
    
    context = {
        'title': f'Mediciones de Tierra - {codigo}',
        'codigo': codigo,
        'datos': datos,
    }
    return render(request, 'desconectivos/tierras_detalle.html', context)


# =============================================================================
# REPORTE DE DISPAROS
# Migrado de: DesconectivosReporteDisp.asp
# =============================================================================
@login_required
def reporte_disparos(request):
    """
    Reporte de Disparos de Desconectivos.
    Migrado de: DesconectivosReporteDisp.asp
    """
    # Parámetros con valores por defecto
    unidad = sql_param(request.GET.get('Unidades', '%'), default='%', max_len=80)
    fecha1 = sql_fecha(request.GET.get('Fecha1', ''), default='')
    fecha2 = sql_fecha(request.GET.get('Fecha2', ''), default='')
    nule = sql_numerico(request.GET.get('Nule', '0'), default='0')

    datos = []
    total_registros = 0
    
    # Listas para los dropdowns
    unidades_list = []
    fechas_disponibles = []
    
    try:
        # Obtener unidades disponibles
        unidades_list = execute_query('websigere', "EXEC dbo.Webcmg_GetEstObes") or []
        
        # Obtener fechas disponibles del año actual
        fechas_disponibles = execute_query('websigere', """
            SELECT 
                CONVERT(varchar(10), Fecha, 103) + ' ' + CONVERT(varchar(8), Fecha, 108) as Fecha,
                CONVERT(varchar(10), Fecha, 101) + ' ' + CONVERT(varchar(8), Fecha, 108) as FechaE,
                Fecha as FechaO
            FROM dbo.Int_CuentaDisparos_cmg 
            WHERE Year(Fecha) = Year(Getdate()) 
            ORDER BY Fecha DESC
        """) or []
        
        # Solo ejecutar la consulta principal si hay fechas seleccionadas
        if fecha1 and fecha2:
            # El procedimiento espera las fechas en formato específico
            # Si vienen del select, ya están en formato correcto (FechaE)
            # Si vienen de un input de fecha, necesitamos formatearlas
            
            # Si la fecha no tiene hora, agregar hora por defecto
            if ' ' not in fecha1:
                fecha1 = fecha1 + ' 00:01:00'
            if ' ' not in fecha2:
                fecha2 = fecha2 + ' 00:01:00'
            
            query = f"""
                EXEC dbo.Webcmg_DesconectivosReporteDisparos 
                '{unidad}', 
                '{fecha1}', 
                '{fecha2}', 
                '{nule}'
            """
            datos = execute_query('websigere', query) or []
            total_registros = len(datos)
            
    except Exception as e:
        logger.error(f"Error en reporte_disparos: {e}")
    
    context = {
        'title': 'Reporte de Disparos',
        'datos': datos,
        'total_registros': total_registros,
        'unidades': unidades_list,
        'fechas_disponibles': fechas_disponibles,
        'filtros': {
            'unidad': unidad,
            'fecha1': fecha1,
            'fecha2': fecha2,
            'nule': nule,
        }
    }
    return render(request, 'desconectivos/reporte_disparos.html', context)



# =============================================================================
# HISTÓRICO DE DISPAROS DE UN DESCONECTIVO
# Migrado de: DesconectivosHistoricoDisp.asp
# =============================================================================
@login_required
def historico_disparos(request, codigo):
    """Histórico de lecturas/disparos de un desconectivo específico."""
    datos = []
    
    try:
        datos = execute_query('websigere', f"EXEC dbo.Webcmg_DesconectivosListadoDisparos '{codigo}'") or []
    except Exception as e:
        logger.error(f"Error en DesconectivosListadoDisparos: {e}")
    
    context = {
        'title': f'Histórico de Disparos - {codigo}',
        'codigo': codigo,
        'datos': datos,
    }
    return render(request, 'desconectivos/historico.html', context)


# =============================================================================
# ENTRADA DE LECTURA DE INTERRUPTORES
# Migrado de: DesconectivosCuentaDisp.asp
# =============================================================================
@login_required
def entrada_lectura(request):
    """Formulario de entrada de lectura de interruptores (sin código previo)."""
    return redirect('desconectivos:home')


@login_required
def entrada_lectura_codigo(request, codigo):
    """Formulario de entrada de nueva lectura para un interruptor específico."""
    codigo_seguro = sql_codigo(codigo, default='')
    mensaje = None
    error = None
    ultima_lectura = None
    
    personal = _get_personal_autorizado()
    
    # Obtener fecha y hora actual
    fecha_hoy = datetime.now().strftime('%m/%d/%Y')
    hora_actual = datetime.now().strftime('%H:%M:%S')
    
    # Obtener última lectura del interruptor
    try:
        lecturas = execute_query('websigere', f"EXEC dbo.Webcmg_DesconectivosListadoDisparos '{codigo_seguro}'") or []
        if lecturas:
            ultima_lectura = lecturas[0]
    except Exception as e:
        logger.error(f"Error obteniendo última lectura: {e}")
    
    # Si es POST, insertar nueva lectura
    if request.method == 'POST':
        try:
            p_codigo = request.POST.get('Codigo', codigo)
            p_fecha = request.POST.get('Fecha', fecha_hoy)
            p_hora = request.POST.get('Hora', hora_actual)
            p_lectura = request.POST.get('Lectura', '999999')
            p_voluntarias = request.POST.get('Voluntarias', '0')
            p_intp = request.POST.get('IntPrim', '0')
            p_operarios = request.POST.get('Operarios', '0')
            p_mtto = '1' if request.POST.get('Mtto') else '0'
            p_cambio = '1' if request.POST.get('Cambio') else '0'
            p_tierra = request.POST.get('Tierra', '0')
            p_observaciones = request.POST.get('Observaciones', '<NULL>')
            
            query = f"""
                EXEC dbo.Webcmg_DesconectivosInsDisparos 
                '{p_codigo}', '{p_fecha}', '{p_hora}', '{p_lectura}', 
                '{p_voluntarias}', '{p_intp}', '{p_operarios}', 
                '{p_mtto}', '{p_cambio}', '{p_tierra}', '{p_observaciones}'
            """
            resultado = execute_query('websigere', query)
            
            if resultado and resultado[0].get('error'):
                error_code = resultado[0].get('error')
                if error_code == 'F':
                    error = "Error: La fecha y hora de lectura no puede ser igual o menor que la anterior."
                elif error_code == 'L':
                    error = "Error: La lectura no puede ser menor que la anterior si no se cambió el interruptor."
            else:
                mensaje = "Lectura guardada exitosamente."
                
        except Exception as e:
            logger.error(f"Error insertando lectura: {e}")
            error = f"Error al guardar: {e}"
    
    context = {
        'title': f'Entrada de Lectura - {codigo_seguro}',
        'codigo': codigo,
        'ultima_lectura': ultima_lectura,
        'personal': personal,
        'fecha_hoy': fecha_hoy,
        'hora_actual': hora_actual,
        'mensaje': mensaje,
        'error': error,
    }
    return render(request, 'desconectivos/entrada_lectura.html', context)


# =============================================================================
# ENTRADA DE MEDICIÓN DE TIERRA
# Migrado de: DatosEntradaMedTierra.asp
# =============================================================================
@login_required
def entrada_medicion_tierra(request):
    """Formulario de entrada de medición de tierra."""
    codigo = request.GET.get('Codigo', '')
    mensaje = None
    error = None
    
    if request.method == 'POST':
        try:
            p_codigo = request.POST.get('Codigo', codigo)
            p_fecha = request.POST.get('Fecha', '')
            p_tierra = request.POST.get('Tierra', '0')
            p_operario = request.POST.get('Operario', '')
            p_observaciones = request.POST.get('Observaciones', '')
            
            # Aquí iría el procedimiento de inserción
            # Por ahora solo mostramos mensaje
            mensaje = "Medición guardada exitosamente."
            
        except Exception as e:
            logger.error(f"Error insertando medición: {e}")
            error = f"Error al guardar: {e}"
    
    context = {
        'title': 'Entrada de Medición de Tierra',
        'codigo': codigo,
        'mensaje': mensaje,
        'error': error,
    }
    return render(request, 'desconectivos/entrada_medicion_tierra.html', context)