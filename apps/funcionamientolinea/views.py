import logging
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from datetime import datetime, date
from apps.legacy.db_connections import execute_query

logger = logging.getLogger(__name__)

# =============================================================================
# HELPER FUNCTIONS - CORREGIDAS CON FALLBACKS ROBUSTOS
# =============================================================================

def _get_mes_actual():
    """Retorna el mes actual como número."""
    return datetime.now().month

def _get_ano_actual():
    """Retorna el año actual."""
    return datetime.now().year

def _parse_mes(request, default=None):
    """Obtiene el mes del request, con valor por defecto."""
    mes = request.GET.get('Mes') or request.GET.get('mes') or request.POST.get('Mes')
    if mes:
        try:
            return int(mes)
        except (ValueError, TypeError):
            pass
    return default if default is not None else _get_mes_actual()

def _parse_ano(request, default=None):
    """Obtiene el año del request, con valor por defecto."""
    ano = (request.GET.get('Ano') or 
           request.GET.get('ano') or 
           request.POST.get('Ano') or 
           request.POST.get('ano'))
    if ano:
        try:
            return int(ano)
        except (ValueError, TypeError):
            pass
    return default if default is not None else _get_ano_actual()

def _get_provincias():
    """Obtiene la lista de provincias (OBEs)."""
    try:
        result = execute_query('websigere', "EXEC dbo.Webcmg_GetEstProvincias")
        logger.info(f"✅ Provincias cargadas: {len(result) if result else 0}")
        return result or []
    except Exception as e:
        logger.error(f"❌ Error obteniendo provincias: {e}")
        return []

def _get_obe_unidades():
    """Obtiene la lista de unidades OBE."""
    try:
        result = execute_query('websigere', "EXEC dbo.Webcmg_GetEstObes")
        logger.info(f"✅ OBEs cargados: {len(result) if result else 0}")
        return result or []
    except Exception as e:
        logger.error(f"❌ Error obteniendo OBEs: {e}")
        return []

def _get_anos_disponibles():
    """
    Obtiene la lista de años disponibles.
    ✅ CORREGIDO: Siempre incluye el año actual y los últimos 5 años,
    independientemente de si el SP retorna datos o no.
    """
    anos_disponibles = []
    
    # Intentar obtener años desde el SP
    try:
        result = execute_query('websigere', "EXEC dbo.Webcmg_GetFunLinea_Ano")
        if result:
            # Normalizar: asegurar que cada dict tenga 'ano'
            for row in result:
                ano_val = row.get('ano') or row.get('Ano') or row.get('ANO')
                if ano_val:
                    try:
                        anos_disponibles.append({'ano': int(ano_val)})
                    except (ValueError, TypeError):
                        pass
            logger.info(f"✅ Años desde SP: {[a['ano'] for a in anos_disponibles]}")
    except Exception as e:
        logger.warning(f"⚠️ Error obteniendo años desde SP: {e}")
    
    # ✅ GARANTIZAR: Siempre incluir el año actual y los últimos 5 años
    current_year = datetime.now().year
    anos_garantizados = []
    
    for i in range(5):  # Últimos 5 años (incluyendo el actual)
        ano = current_year - i
        # Verificar si ya está en la lista
        if not any(a['ano'] == ano for a in anos_disponibles):
            anos_garantizados.append({'ano': ano})
    
    # Combinar y ordenar descendente
    anos_finales = anos_disponibles + anos_garantizados
    anos_finales.sort(key=lambda x: x['ano'], reverse=True)
    
    # Eliminar duplicados (por si acaso)
    anos_unicos = []
    anos_vistos = set()
    for ano in anos_finales:
        if ano['ano'] not in anos_vistos:
            anos_unicos.append(ano)
            anos_vistos.add(ano['ano'])
    
    logger.info(f"📅 Años finales disponibles: {[a['ano'] for a in anos_unicos]}")
    return anos_unicos

def _get_tipos_instalacion(tipo='%'):
    """Obtiene los tipos de instalación."""
    try:
        return execute_query('websigere', f"EXEC dbo.Webcmg_GetFunLinea_TInst '{tipo}'") or []
    except Exception as e:
        logger.error(f"❌ Error obteniendo tipos instalación: {e}")
        return []

def _get_instalaciones(tipo='%'):
    """Obtiene las instalaciones según tipo."""
    try:
        return execute_query('websigere', f"EXEC dbo.Webcmg_GetFunLinea_Inst '{tipo}'") or []
    except Exception as e:
        logger.error(f"❌ Error obteniendo instalaciones: {e}")
        return []

def _get_causas(nivel='Secundarias'):
    """Obtiene las causas según nivel."""
    try:
        return execute_query('websigere', f"EXEC dbo.Webcmg_Clasificador '{nivel}'") or []
    except Exception as e:
        logger.error(f"❌ Error obteniendo causas: {e}")
        return []

def _get_subcausas(nivel='0', causa='0'):
    """Obtiene las subcausas según nivel y causa."""
    try:
        return execute_query('websigere', f"EXEC dbo.Webcmg_ClasificadorSubCausa '{nivel}', '{causa}'") or []
    except Exception as e:
        logger.error(f"❌ Error obteniendo subcausas: {e}")
        return []

def _get_circuitos_interrupciones(obe='%', nivel='2'):
    """Obtiene circuitos para interrupciones."""
    try:
        return execute_query('websigere', f"EXEC dbo.Webcmg_GetCtoInterrupciones '{obe}', '{nivel}'") or []
    except Exception as e:
        logger.error(f"❌ Error obteniendo circuitos interrupciones: {e}")
        return []

# =============================================================================
# DASHBOARD PRINCIPAL
# =============================================================================

@login_required
def funcionamiento_linea_home(request):
    """Dashboard principal del módulo Funcionamiento de Líneas."""
    context = {
        'title': 'Funcionamiento de Líneas',
        'current_user': request.user,
    }
    return render(request, 'funcionamientolinea/home.html', context)

# =============================================================================
# INTERRUPCIONES POR CAUSAS (220KV, 110KV, 33KV, Subestaciones)
# ✅ CORREGIDO: Logging detallado + manejo de errores
# =============================================================================

@login_required
def interrupciones_por_causas(request):
    """
    Interrupciones por Causas del FL - Muestra 5 columnas:
    220 KV, 110 KV, 33 KV, Subestaciones Transmisión, Subestaciones Distribución
    """
    mes = _parse_mes(request)
    fl220, fl110, fl33, s110, s33 = [], [], [], [], []
    errores = []

    logger.info(f"🔍 Interrupciones por Causas - Mes: {mes}")

    # 220 KV
    try:
        fl220 = execute_query('websigere', f"EXEC dbo.Webcmg_FuncLineaCausa220 '{mes}'") or []
        logger.info(f"✅ FuncLineaCausa220: {len(fl220)} registros")
    except Exception as e:
        logger.error(f"❌ Error en FuncLineaCausa220: {e}")
        errores.append(f"220KV: {str(e)[:100]}")

    # 110 KV
    try:
        fl110 = execute_query('websigere', f"EXEC dbo.Webcmg_FuncLineaCausa110 '{mes}'") or []
        logger.info(f"✅ FuncLineaCausa110: {len(fl110)} registros")
    except Exception as e:
        logger.error(f"❌ Error en FuncLineaCausa110: {e}")
        errores.append(f"110KV: {str(e)[:100]}")

    # 33 KV
    try:
        fl33 = execute_query('websigere', f"EXEC dbo.Webcmg_FuncLineaCausa33 '{mes}'") or []
        logger.info(f"✅ FuncLineaCausa33: {len(fl33)} registros")
    except Exception as e:
        logger.error(f"❌ Error en FuncLineaCausa33: {e}")
        errores.append(f"33KV: {str(e)[:100]}")

    # Subestaciones Transmisión
    try:
        s110 = execute_query('websigere', f"EXEC dbo.Webcmg_FuncLineaCausaSub110 '{mes}'") or []
        logger.info(f"✅ FuncLineaCausaSub110: {len(s110)} registros")
    except Exception as e:
        logger.error(f"❌ Error en FuncLineaCausaSub110: {e}")
        errores.append(f"SubTrans: {str(e)[:100]}")

    # Subestaciones Distribución
    try:
        s33 = execute_query('websigere', f"EXEC dbo.Webcmg_FuncLineaCausaSub33 '{mes}'") or []
        logger.info(f"✅ FuncLineaCausaSub33: {len(s33)} registros")
    except Exception as e:
        logger.error(f"❌ Error en FuncLineaCausaSub33: {e}")
        errores.append(f"SubDist: {str(e)[:100]}")

    context = {
        'title': 'Interrupciones por Causas',
        'mes': mes,
        'fl220': fl220,
        'fl110': fl110,
        'fl33': fl33,
        's110': s110,
        's33': s33,
        'meses': range(1, 13),
        'errores': errores,  # Para mostrar en template
        'total_registros': len(fl220) + len(fl110) + len(fl33) + len(s110) + len(s33),
    }
    return render(request, 'funcionamientolinea/causas.html', context)

# =============================================================================
# INTERRUPCIONES MENSUALES
# =============================================================================

@login_required
def interrupciones_mensuales(request):
    """Interrupciones Mensuales de Transmisión por Instalaciones."""
    mes = _parse_mes(request)
    listado, total = [], []

    logger.info(f"🔍 Interrupciones Mensuales - Mes: {mes}")

    try:
        listado = execute_query('websigere', f"EXEC dbo.Webcmg_FuncLineaMes '{mes}'") or []
        logger.info(f"✅ FuncLineaMes: {len(listado)} registros")
    except Exception as e:
        logger.error(f"❌ Error en FuncLineaMes: {e}")

    try:
        total = execute_query('websigere', f"EXEC dbo.Webcmg_FuncLineaMesT {mes}") or []
        logger.info(f"✅ FuncLineaMesT: {len(total)} registros")
    except Exception as e:
        logger.error(f"❌ Error en FuncLineaMesT: {e}")

    context = {
        'title': 'Interrupciones Mensuales',
        'mes': mes,
        'ano_actual': _get_ano_actual(),
        'ano_anterior': _get_ano_actual() - 1,
        'listado': listado,
        'total': total[0] if total else None,
        'meses': range(1, 13),
        'tiene_datos': len(listado) > 0,
    }
    return render(request, 'funcionamientolinea/mensual.html', context)

# =============================================================================
# INTERRUPCIONES ACUMULADAS
# =============================================================================

@login_required
def interrupciones_acumuladas(request):
    """Interrupciones Acumuladas de Transmisión hasta el mes seleccionado."""
    mes = _parse_mes(request)
    listado, total = [], []

    logger.info(f"🔍 Interrupciones Acumuladas - Mes: {mes}")

    try:
        listado = execute_query('websigere', f"EXEC dbo.Webcmg_FuncLineaMesAcu '{mes}'") or []
        logger.info(f"✅ FuncLineaMesAcu: {len(listado)} registros")
    except Exception as e:
        logger.error(f"❌ Error en FuncLineaMesAcu: {e}")

    try:
        total = execute_query('websigere', f"EXEC dbo.Webcmg_FuncLineaMesTAcu {mes}") or []
        logger.info(f"✅ FuncLineaMesTAcu: {len(total)} registros")
    except Exception as e:
        logger.error(f"❌ Error en FuncLineaMesTAcu: {e}")

    context = {
        'title': 'Interrupciones Acumuladas',
        'mes': mes,
        'ano_actual': _get_ano_actual(),
        'ano_anterior': _get_ano_actual() - 1,
        'listado': listado,
        'total': total[0] if total else None,
        'meses': range(1, 13),
        'tiene_datos': len(listado) > 0,
    }
    return render(request, 'funcionamientolinea/acumulado.html', context)

# =============================================================================
# INTERRUPCIONES DIARIAS
# ✅ CORREGIDO: Manejo correcto de diccionarios
# =============================================================================

@login_required
def interrupciones_diarias(request):
    """Interrupciones Diarias en Transmisión - Muestra día por día del mes."""
    mes = _parse_mes(request)
    listado = []

    logger.info(f"🔍 Interrupciones Diarias - Mes: {mes}")

    try:
        listado = execute_query('websigere', f"EXEC dbo.Webcmg_FuncLineaDiario '{mes}'") or []
        logger.info(f"✅ FuncLineaDiario: {len(listado)} registros retornados")
        
        # Debug: mostrar primera fila
        if listado and len(listado) > 0:
            logger.info(f"📋 Primera fila: {listado[0]}")
    except Exception as e:
        logger.error(f"❌ Error en FuncLineaDiario: {e}")

    # ✅ CORREGIDO: Procesar fila de totales (manejando diccionarios)
    total_row = None
    dias_data = []
    
    for row in listado:
        # Manejar tanto objetos como diccionarios
        if isinstance(row, dict):
            dis220 = row.get('Dis220')
            mes_val = row.get('Mes')
        else:
            dis220 = getattr(row, 'Dis220', None)
            mes_val = getattr(row, 'Mes', None)
        
        # Detectar fila de totales (Dis220 es None pero tiene Mes)
        if dis220 is None and mes_val is not None:
            total_row = row
            logger.info(f"📊 Fila de totales detectada: {row}")
        else:
            dias_data.append(row)

    logger.info(f"📊 Procesado: {len(dias_data)} días + total_row={'Sí' if total_row else 'No'}")

    context = {
        'title': 'Interrupciones Diarias',
        'mes': mes,
        'ano_actual': _get_ano_actual(),
        'dias_data': dias_data,
        'total_row': total_row,
        'meses': range(1, 13),
        'tiene_datos': len(dias_data) > 0,
    }
    return render(request, 'funcionamientolinea/diario.html', context)

# =============================================================================
# LISTADO DE AVERÍAS (con filtros avanzados)
# =============================================================================

@login_required
def listado_averias(request):
    """Listado de Averías del Funcionamiento de Línea con múltiples filtros."""
    fecha1 = request.GET.get('Fecha1', '')
    fecha2 = request.GET.get('Fecha2', '')
    cto = request.GET.get('Cto', '%')
    unidad = request.GET.get('Obe', '%')
    voltaje = request.GET.get('Voltaje', '%')
    tipo = request.GET.get('Tipo', '0')
    causa = request.GET.get('Causa', '%')
    subcausa = request.GET.get('SubCausa', '%')
    mes = request.GET.get('Mes', '%')
    afectaciones = request.GET.get('Afectaciones', '0')
    ueb = request.GET.get('Ueb', '%')
    
    listado = []
    total_registros = 0
    tiempo_total = 0

    provincias = _get_provincias()
    unidades = _get_obe_unidades()
    tipos_instalacion = _get_tipos_instalacion()
    causas_list = _get_causas('1')
    subcausas_list = _get_subcausas()

    if request.GET and (fecha1 or fecha2 or cto != '%' or unidad != '%'):
        try:
            query = f"""
                EXEC dbo.Webcmg_FuncionamientoLineaListado 
                '{fecha1}', '{fecha2}', '{cto}', '{unidad}', '{voltaje}', 
                '{tipo}', '{causa}', '{subcausa}', '{mes}', '{afectaciones}', '{ueb}'
            """
            listado = execute_query('websigere', query) or []
            total_registros = len(listado)
            logger.info(f"✅ FuncionamientoLineaListado: {total_registros} registros")
            
            if listado and len(listado) > 0:
                primera_fila = listado[0]
                if isinstance(primera_fila, dict):
                    tiempo_total = primera_fila.get('TpoTotal', 0) or 0
                else:
                    tiempo_total = getattr(primera_fila, 'TpoTotal', 0) or 0
        except Exception as e:
            logger.error(f"❌ Error en FuncionamientoLineaListado: {e}")

    context = {
        'title': 'Listado de Averías',
        'listado': listado,
        'total_registros': total_registros,
        'tiempo_total': tiempo_total,
        'provincias': provincias,
        'unidades': unidades,
        'tipos_instalacion': tipos_instalacion,
        'causas_list': causas_list,
        'subcausas_list': subcausas_list,
        'filtros': {
            'fecha1': fecha1,
            'fecha2': fecha2,
            'cto': cto,
            'unidad': unidad,
            'voltaje': voltaje,
            'tipo': tipo,
            'causa': causa,
            'subcausa': subcausa,
            'mes': mes,
            'afectaciones': afectaciones,
            'ueb': ueb,
        }
    }
    return render(request, 'funcionamientolinea/listado_averias.html', context)

# =============================================================================
# INFORMACIÓN DEL FUNCIONAMIENTO DE LÍNEA
# ✅ CORREGIDO: Mejor manejo de años
# =============================================================================

@login_required
def informacion_funcionamiento(request):
    """Información detallada del Funcionamiento de Línea."""
    unidad = request.GET.get('OBE', '%')
    mes = _parse_mes(request, default='%')
    ano = _parse_ano(request, default='%')
    listado = []
    total_registros = 0

    provincias = _get_provincias()
    anos = _get_anos_disponibles()

    logger.info(f"🔍 Información FL - Unidad: {unidad}, Mes: {mes}, Año: {ano}")

    if request.GET and (unidad != '%' or mes != '%' or ano != '%'):
        try:
            listado = execute_query(
                'websigere',
                f"EXEC dbo.Webcmg_Funcionamiento_de_Linea '{unidad}', '{mes}', '{ano}'"
            ) or []
            total_registros = len(listado)
            logger.info(f"✅ Funcionamiento_de_Linea: {total_registros} registros")
        except Exception as e:
            logger.error(f"❌ Error en Funcionamiento_de_Linea: {e}")

    context = {
        'title': 'Información del Funcionamiento',
        'listado': listado,
        'total_registros': total_registros,
        'provincias': provincias,
        'anos': anos,
        'unidad': unidad,
        'mes': mes,
        'ano': ano,
        'meses': range(1, 13),
        'tiene_datos': len(listado) > 0,
    }
    return render(request, 'funcionamientolinea/informacion.html', context)

# =============================================================================
# INTERRUPCIONES POR MUNICIPIO / UNIDADES
# ✅ CORREGIDO: Manejo robusto de años y nivel
# =============================================================================

@login_required
def interrupciones_por_municipio(request):
    """Interrupciones por Unidades (Municipios) - Subtransmisión o Transmisión."""
    ano = _parse_ano(request)
    nivel = request.GET.get('Nivel', request.GET.get('nivel', 'U'))  # U=Subtransmisión, X=Transmisión
    averias = []

    anos = _get_anos_disponibles()

    logger.info(f"🔍 FuncLineaMpio - Año: {ano}, Nivel: {nivel}")
    logger.info(f"📋 Años disponibles: {[a.get('ano') for a in anos]}")

    try:
        averias = execute_query(
            'websigere',
            f"EXEC dbo.Webcmg_FuncLineaMpio '{ano}', '{nivel}'"
        ) or []
        logger.info(f"✅ FuncLineaMpio: {len(averias)} registros")
        
        if averias and len(averias) > 0:
            logger.info(f"📋 Primera fila: {averias[0]}")
    except Exception as e:
        logger.error(f"❌ Error en FuncLineaMpio: {e}")

    context = {
        'title': 'Interrupciones por Unidades',
        'ano': ano,
        'nivel': nivel,
        'averias': averias,
        'anos': anos,
        'tiene_datos': len(averias) > 0,
    }
    return render(request, 'funcionamientolinea/por_municipio.html', context)

# =============================================================================
# INTERRUPCIONES POR CIRCUITO
# =============================================================================

@login_required
def interrupciones_por_circuito(request):
    """Interrupciones por Circuitos del FL - 220KV, 110KV, 33KV."""
    mes = _parse_mes(request)
    fl220, fl110, fl33 = [], [], []

    logger.info(f"🔍 Interrupciones por Circuito - Mes: {mes}")

    try:
        fl220 = execute_query('websigere', f"EXEC dbo.Webcmg_FuncLineaCto220 '{mes}'") or []
        logger.info(f"✅ FuncLineaCto220: {len(fl220)} registros")
    except Exception as e:
        logger.error(f"❌ Error en FuncLineaCto220: {e}")

    try:
        fl110 = execute_query('websigere', f"EXEC dbo.Webcmg_FuncLineaCto110 '{mes}'") or []
        logger.info(f"✅ FuncLineaCto110: {len(fl110)} registros")
    except Exception as e:
        logger.error(f"❌ Error en FuncLineaCto110: {e}")

    try:
        fl33 = execute_query('websigere', f"EXEC dbo.Webcmg_FuncLineaCto33 '{mes}'") or []
        logger.info(f"✅ FuncLineaCto33: {len(fl33)} registros")
    except Exception as e:
        logger.error(f"❌ Error en FuncLineaCto33: {e}")

    context = {
        'title': 'Interrupciones por Circuitos',
        'mes': mes,
        'ano_actual': _get_ano_actual(),
        'fl220': fl220,
        'fl110': fl110,
        'fl33': fl33,
        'meses': range(1, 13),
        'tiene_datos': len(fl220) + len(fl110) + len(fl33) > 0,
    }
    return render(request, 'funcionamientolinea/por_circuito.html', context)

# =============================================================================
# ENTRADA DE DATOS (CRUD)
# =============================================================================

@login_required
def entrada_datos(request):
    """Entrada de Datos del Funcionamiento de Líneas."""
    mensaje = None
    error = None
    
    obe = request.GET.get('obe') or request.POST.get('obe') or '0'
    tipo = request.GET.get('tipo') or request.POST.get('tipo') or '0'
    cto = request.GET.get('cto') or request.POST.get('cto') or '0'
    km = request.GET.get('Km') or request.POST.get('Km') or '0'
    poste = request.GET.get('Poste') or request.POST.get('Poste') or '0'
    fase = request.GET.get('fase') or request.POST.get('fase') or ' '
    fecha1 = request.GET.get('Fecha1') or request.POST.get('Fecha1') or '01/01/2000'
    hora1 = request.GET.get('Hora1') or request.POST.get('Hora1') or '00:01:00'
    fecha2 = request.GET.get('Fecha2') or request.POST.get('Fecha2') or '01/01/2000'
    hora2 = request.GET.get('Hora2') or request.POST.get('Hora2') or '00:01:00'
    causa = request.GET.get('Causa') or request.POST.get('Causa') or '0'
    subcausa = request.GET.get('Subcausa') or request.POST.get('Subcausa') or '0'
    observaciones = request.GET.get('Observaciones') or request.POST.get('Observaciones') or ' '
    datos = request.GET.get('Datos') or request.POST.get('Datos') or '0'
    mw = request.GET.get('mw') or request.POST.get('mw') or ' 0'

    provincias = _get_provincias()
    tipos_instalacion = _get_tipos_instalacion()
    instalaciones = _get_instalaciones(tipo) if tipo != '0' else []
    causas_list = _get_causas()
    subcausas_list = _get_subcausas('0', causa) if causa != '0' else []
    megaw = []

    if cto != '0' and cto:
        try:
            megaw = execute_query('websigere', f"EXEC dbo.Webcmg_GetFunLinea_MW '{cto}'") or []
        except Exception as e:
            logger.error(f"❌ Error obteniendo MW: {e}")

    if request.method == 'POST' and datos == '1':
        try:
            query = f"""
                EXEC dbo.Webcmg_FuncionamientoLineaIns 
                '{obe}', '{cto}', '{fecha1}', '{hora1}', '{fecha2}', '{hora2}',
                '{fase}', '{causa}', '{subcausa}', '{km}', '{poste}', 
                '{observaciones}', '{datos}', '{mw}'
            """
            execute_query('websigere', query)
            mensaje = "Datos insertados correctamente."
        except Exception as e:
            logger.error(f"❌ Error insertando datos: {e}")
            error = f"Error al insertar: {e}"

    context = {
        'title': 'Entrada de Datos',
        'mensaje': mensaje,
        'error': error,
        'provincias': provincias,
        'tipos_instalacion': tipos_instalacion,
        'instalaciones': instalaciones,
        'causas_list': causas_list,
        'subcausas_list': subcausas_list,
        'megaw': megaw[0] if megaw else None,
        'filtros': {
            'obe': obe, 'tipo': tipo, 'cto': cto, 'km': km, 'poste': poste,
            'fase': fase, 'fecha1': fecha1, 'hora1': hora1, 'fecha2': fecha2,
            'hora2': hora2, 'causa': causa, 'subcausa': subcausa,
            'observaciones': observaciones, 'mw': mw,
        }
    }
    return render(request, 'funcionamientolinea/entrada_datos.html', context)

# =============================================================================
# ARREGLAR DATOS (Lista para editar)
# =============================================================================

@login_required
def arreglar_datos(request):
    """Listado de registros para arreglar/modificar."""
    unidad = request.GET.get('obe', '%')
    listado = []

    try:
        listado = execute_query(
            'websigere',
            f"EXEC dbo.Webcmg_GetEstFunLinea '{unidad}'"
        ) or []
        logger.info(f"✅ GetEstFunLinea: {len(listado)} registros")
    except Exception as e:
        logger.error(f"❌ Error en GetEstFunLinea: {e}")

    context = {
        'title': 'Arreglar Datos',
        'listado': listado,
        'unidad': unidad,
        'tiene_datos': len(listado) > 0,
    }
    return render(request, 'funcionamientolinea/arreglar_datos.html', context)

# =============================================================================
# ARREGLAR DATOS - UPDATE
# =============================================================================

@login_required
def arreglar_datos_update(request):
    """Actualizar un registro específico de Funcionamiento de Línea."""
    if request.method != 'POST':
        return redirect('funcionamientolinea:arreglar_datos')
    
    numero = request.POST.get('MM_recordId')
    obe = request.POST.get('Unidad', '0')
    cto = request.POST.get('Cto', '0')
    km = request.POST.get('Km', '0')
    poste = request.POST.get('Poste', '0')
    fase = request.POST.get('fase', ' ')
    fecha_inicio = request.POST.get('FechaInicio')
    fecha_fin = request.POST.get('Fechafin')
    causa = request.POST.get('Causa', '0')
    subcausa = request.POST.get('Subcausa', '0')
    mw = request.POST.get('mw', '0')
    averia = 1 if request.POST.get('Averia') else 0
    mpio = request.POST.get('ueb', '0')
    observaciones = request.POST.get('Observaciones', '')

    try:
        query = f"""
            UPDATE dbo.FuncionamientoLinea_cmg 
            SET Obe = {obe}, 
                CodigoCircuito = '{cto}', 
                Km = {km}, 
                Poste = {poste}, 
                Fase = '{fase}', 
                FechaInicio = '{fecha_inicio}', 
                FechaFin = '{fecha_fin}', 
                Causa = {causa}, 
                SubCausa = {subcausa}, 
                MW = {mw}, 
                Averia = {averia}, 
                Mpio = {mpio}, 
                Observaciones = '{observaciones}'
            WHERE Numero = {numero}
        """
        execute_query('websigere', query)
        return redirect('funcionamientolinea:arreglar_datos')
    except Exception as e:
        logger.error(f"❌ Error actualizando registro: {e}")
        return render(request, 'funcionamientolinea/error.html', {
            'error': str(e),
            'title': 'Error al Actualizar'
        })

# =============================================================================
# HO TRANSMISIÓN (Vista de Switching)
# =============================================================================

@login_required
def ho_transmision(request):
    """Interrupciones de la Transmisión - Vista desde Switching."""
    fecha1 = request.GET.get('Fecha1', '')
    fecha2 = request.GET.get('Fecha2', '')
    voltaje = request.GET.get('Voltaje', 'Transmisión Holguín')
    listado = []

    voltajes = [
        'Transmisión Holguín',
        'Transmisión Tunas',
        'Subtransmisión Holguín',
    ]

    if request.GET and fecha1 and fecha2:
        try:
            f1 = fecha1.replace("'", "''")
            f2 = fecha2.replace("'", "''")
            v = voltaje.replace("'", "''")
            
            query = f"EXEC dbo.Func_Linea_EmpresaWEB '{f1}', '{f2}', '{v}'"
            listado = execute_query('switching', query) or []
            logger.info(f"✅ Func_Linea_EmpresaWEB: {len(listado)} registros")
        except Exception as e:
            logger.error(f"❌ Error en Func_Linea_EmpresaWEB: {e}")

    fecha_hoy = datetime.now().strftime('%Y.%m.%d')

    context = {
        'title': 'Interrupciones Transmisión (HO)',
        'listado': listado,
        'voltajes': voltajes,
        'voltaje_seleccionado': voltaje,
        'fecha1': fecha1 or fecha_hoy,
        'fecha2': fecha2 or fecha_hoy,
        'tiene_datos': len(listado) > 0,
    }
    return render(request, 'funcionamientolinea/ho_transmision.html', context)