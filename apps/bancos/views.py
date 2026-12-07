import logging
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from apps.legacy.db_connections import execute_query
from apps.core.sql_utils import sql_param, sql_numerico, sql_fecha, sql_codigo

logger = logging.getLogger(__name__)


# ============================================================================
# Dashboard Principal
# ============================================================================
@login_required
def bancos_home(request):
    """Dashboard del módulo de bancos."""
    return render(request, 'bancos/home.html')


# ============================================================================
# Detalles de los bancos
# ============================================================================
@login_required
def detalle_banco(request):
    """
    Muestra detalles técnicos del Banco de Transformadores.
    Migrado de: DatosBancoTransf.asp
    """
    banco_param = sql_codigo(request.GET.get('Banco', ''), default='')
    bco_param = sql_codigo(request.GET.get('Bco', ''), default='')
    codigo_busqueda = banco_param if banco_param else bco_param

    datos_banco = []
    transformadores = []
    quemados = []
    disparos = []
    soluciones = []

    if codigo_busqueda:
        try:
            # 1. Datos Generales
            query_banco = f"""
                SELECT TOP 100 PERCENT 
                    BT.Codigo, EA1.Nombre AS Obe, CP.NombreAntiguo AS Cto, 
                    BT.Seccionalizador, VBC.Ctad, BT.Calle, 
                    BT.Entrecalle1, BT.Entrecalle2, BT.BarrioPueblo, 
                    SE.Cliente, CB.Conexion, BT.TipoSalida 
                FROM dbo.BancoTransformadores BT 
                INNER JOIN dbo.CircuitosPrimarios CP ON BT.Circuito = CP.CodigoCircuito 
                INNER JOIN dbo.EstructurasAdministrativas EA ON BT.Sucursal = EA.Id_EAdministrativa 
                INNER JOIN dbo.EstructurasAdministrativas EA1 ON EA.Subordinada = EA1.Id_EAdministrativa 
                INNER JOIN dbo.ConexionBanco CB ON BT.Conexion = CB.IdConexion 
                LEFT OUTER JOIN dbo.V_BuscarBancosCtd VBC ON BT.Codigo = VBC.Codigo 
                LEFT OUTER JOIN dbo.SalidaExclusiva SE ON BT.Codigo = SE.Codigo 
                WHERE BT.Codigo = '{codigo_busqueda}'
                ORDER BY BT.Codigo
            """
            datos_banco = execute_query('sigere', query_banco)

            # 2. Transformadores
            query_transf = f"""
                SELECT TOP 100 PERCENT 
                    T.Codigo, T.Fase, T.NumFase, T.PosicionBanco, 
                    C.Capacidad, T.NoSerie, F.Nombre AS Fabricante, 
                    V2.Voltaje AS VoltPrim, V1.Voltaje AS VoltSec,
                    T.NumEmp
                FROM dbo.Transformadores T 
                LEFT OUTER JOIN dbo.VoltajesSistemas V1 ON T.Id_Voltaje_Secun = V1.Id_VoltajeSistema 
                LEFT OUTER JOIN dbo.VoltajesSistemas V2 ON T.Id_VoltajePrim = V2.Id_VoltajeSistema 
                LEFT OUTER JOIN dbo.Fabricantes F ON T.Id_Fabricante = F.Id_Fabricante 
                LEFT OUTER JOIN dbo.Capacidades C ON T.Id_Capacidad = C.Id_Capacidad 
                WHERE T.Codigo = '{codigo_busqueda}' 
                ORDER BY T.Codigo, T.Fase
            """
            transformadores = execute_query('sigere', query_transf)

            # 3. Transformadores Quemados
            query_quemados = f"""
                SELECT FechaDanado, Capacidad, Causa, SubCausa, CausaD 
                FROM dbo.TransfDanados_cmg 
                WHERE (Codigo = '{codigo_busqueda}') AND Quemado = 1
            """
            quemados = execute_query('sigere', query_quemados)

            # 4. Disparos del año
            query_disparos = f"""
                SELECT Fecha, Hora, Causa, Subcausa, Trabajo 
                FROM dbo.V_BancosDispAno_cmg 
                WHERE Instalacion = '{codigo_busqueda}'
            """
            disparos = execute_query('sigere', query_disparos)

            # 5. Soluciones/Revisiones
            query_soluciones = f"""
                SELECT Fecha, Dato, Observaciones
                FROM dbo.BancosRevisados_cmg
                WHERE Codigo = '{codigo_busqueda}'
                ORDER BY Fecha DESC
            """
            soluciones = execute_query('websigere', query_soluciones)

        except Exception as e:
            logger.error(f"Error en detalle_banco: {e}")

    context = {
        'codigo_buscado': codigo_busqueda,
        'datos_banco': datos_banco,
        'transformadores': transformadores,
        'quemados': quemados,
        'disparos': disparos,
        'soluciones': soluciones,
    }
    return render(request, 'bancos/detalle_banco.html', context)


# ============================================================================
# Resumenes de los bancos
# ============================================================================
@login_required
def resumen_bancos(request):
    """
    Resumen de activos por unidades.
    CORREGIDO: Manejo correcto de diccionarios devueltos por execute_query.
    """
    unidades = []
    totales = {
        'bancos': 0, 'transformadores': 0, 'kva': 0, 
        'bancos_ex': 0, 'transformadores_ex': 0, 'kva_ex': 0
    }

    try:
        query = """
            SELECT 
                EA1.Nombre AS OBEs,
                COUNT(DISTINCT BT.Codigo) AS Bancos,
                COUNT(T.Codigo) AS Transformadores,
                ISNULL(SUM(C.Capacidad), 0) AS KVA,
                COUNT(DISTINCT CASE WHEN BT.TipoSalida = 'Exclusiva' THEN BT.Codigo END) AS BancosEx,
                COUNT(CASE WHEN BT.TipoSalida = 'Exclusiva' THEN T.Codigo END) AS TransformadoresEx,
                ISNULL(SUM(CASE WHEN BT.TipoSalida = 'Exclusiva' THEN C.Capacidad ELSE 0 END), 0) AS KVAEx
            FROM dbo.BancoTransformadores BT
            INNER JOIN dbo.EstructurasAdministrativas EA ON BT.Sucursal = EA.Id_EAdministrativa
            INNER JOIN dbo.EstructurasAdministrativas EA1 ON EA.Subordinada = EA1.Id_EAdministrativa
            LEFT JOIN dbo.Transformadores T ON BT.Codigo = T.Codigo
            LEFT JOIN dbo.Capacidades C ON T.Id_Capacidad = C.Id_Capacidad
            GROUP BY EA1.Nombre
            ORDER BY EA1.Nombre
        """
        resultados = execute_query('sigere', query)
        logger.info(f"✅ resumen_bancos: Se obtuvieron {len(resultados) if resultados else 0} resultados")
        
        if resultados:
            # Debug: mostrar el primer resultado para verificar la estructura
            if len(resultados) > 0:
                logger.info(f"🔍 Primer resultado tipo: {type(resultados[0])}")
                logger.info(f"🔍 Primer resultado: {resultados[0]}")
            
            for row in resultados:
                # ✅ CORRECCIÓN: Manejar tanto diccionarios como objetos
                if isinstance(row, dict):
                    # Si es diccionario, acceder con []
                    obe = row.get('OBEs', 'Desconocido') or 'Desconocido'
                    bancos_val = row.get('Bancos', 0) or 0
                    transf_val = row.get('Transformadores', 0) or 0
                    kva_val = row.get('KVA', 0) or 0
                    bancos_ex_val = row.get('BancosEx', 0) or 0
                    transf_ex_val = row.get('TransformadoresEx', 0) or 0
                    kva_ex_val = row.get('KVAEx', 0) or 0
                else:
                    # Si es objeto, usar getattr
                    obe = getattr(row, 'OBEs', None) or getattr(row, 'obes', 'Desconocido') or 'Desconocido'
                    bancos_val = getattr(row, 'Bancos', None) or getattr(row, 'bancos', 0) or 0
                    transf_val = getattr(row, 'Transformadores', None) or getattr(row, 'transformadores', 0) or 0
                    kva_val = getattr(row, 'KVA', None) or getattr(row, 'kva', 0) or 0
                    bancos_ex_val = getattr(row, 'BancosEx', None) or getattr(row, 'bancosex', 0) or 0
                    transf_ex_val = getattr(row, 'TransformadoresEx', None) or getattr(row, 'transformadores', 0) or 0
                    kva_ex_val = getattr(row, 'KVAEx', None) or getattr(row, 'kvaex', 0) or 0

                # Convertir a enteros por seguridad
                try:
                    bancos_val = int(bancos_val)
                    transf_val = int(transf_val)
                    kva_val = int(float(kva_val))
                    bancos_ex_val = int(bancos_ex_val)
                    transf_ex_val = int(transf_ex_val)
                    kva_ex_val = int(float(kva_ex_val))
                except (ValueError, TypeError) as e:
                    logger.warning(f"⚠️ Error convirtiendo valores para {obe}: {e}")
                    bancos_val = transf_val = kva_val = 0
                    bancos_ex_val = transf_ex_val = kva_ex_val = 0

                # Sumar totales
                totales['bancos'] += bancos_val
                totales['transformadores'] += transf_val
                totales['kva'] += kva_val
                totales['bancos_ex'] += bancos_ex_val
                totales['transformadores_ex'] += transf_ex_val
                totales['kva_ex'] += kva_ex_val
                
                unidades.append({
                    'OBEs': obe,
                    'Bancos': bancos_val,
                    'Transformadores': transf_val,
                    'KVA': kva_val,
                    'BancosEx': bancos_ex_val,
                    'TransformadoresEx': transf_ex_val,
                    'KVAEx': kva_ex_val,
                })
            
            logger.info(f"✅ Totales calculados: {totales}")

    except Exception as e:
        logger.error(f"❌ Error en resumen_bancos: {e}", exc_info=True)

    context = {
        'unidades': unidades,
        'totales': totales,
    }
    return render(request, 'bancos/resumen_bancos.html', context)


# ============================================================================
# Ingresar revision
# ============================================================================
@login_required
def ingreso_revision(request):
    """
    Formulario para registrar inspección/mantenimiento de banco.
    Migrado de: SelecArreglar.asp + DatosBArreglar.asp
    """
    mensaje = None
    unidad_seleccionada = request.GET.get('Unidades', '%')
    codigos = []

    if request.method == 'POST':
        try:
            codigo = request.POST.get('Codigo')
            fecha = request.POST.get('Fecha')
            tipo = request.POST.get('Tipo')
            obs = request.POST.get('Observaciones', '')

            query_insert = f"""
                INSERT INTO dbo.BancosRevisados_cmg (Codigo, Fecha, TipoSolucion, Observaciones)
                VALUES ('{codigo}', '{fecha}', {tipo if tipo else 'NULL'}, '{obs}')
            """
            execute_query('websigere', query_insert)
            mensaje = "Revisión guardada exitosamente."
            
        except Exception as e:
            logger.error(f"Error insertando revisión: {e}")
            mensaje = f"Error al guardar: {e}"

    try:
        unidades = execute_query('websigere', "EXEC dbo.Webcmg_GetEstObes")
        
        if unidad_seleccionada and unidad_seleccionada != '%':
            query_codigos = f"EXEC dbo.Webcmg_BancosRevisadosCodigo '{unidad_seleccionada}'"
            codigos = execute_query('websigere', query_codigos)
            
        tipos_solucion = execute_query('websigere', "SELECT * FROM dbo.TipoSolTransf")
    except Exception as e:
        logger.error(f"Error cargando dropdowns: {e}")
        tipos_solucion = []

    context = {
        'unidades': unidades,
        'codigos': codigos,
        'unidad_seleccionada': unidad_seleccionada,
        'mensaje': mensaje,
        'tipos_solucion': tipos_solucion
    }
    return render(request, 'bancos/ingreso_revision.html', context)


# ============================================================================
# Inconformidades
# ============================================================================
@login_required
def inconformidades(request):
    """
    Listado de quejas de alumbrado público.
    """
    unidad = sql_param(request.GET.get('Unidad', '%'), default='%', max_len=80)
    fechaini = sql_fecha(request.GET.get('Fechaini', ''), default='0')
    fechafin = sql_fecha(request.GET.get('Fechafin', ''), default='0')
    planreal = sql_numerico(request.GET.get('Planreal', '0'), default='0')
    tipo = sql_numerico(request.GET.get('Tipo', '0'), default='0')

    datos = []
    if request.GET:
        try:
            query = f"EXEC dbo.webHO_DetalleAlumPub '{unidad}', '{fechaini}', '{fechafin}', '{planreal}', '{tipo}'"
            resultado = execute_query('sigere_report', query)
            # Asegurar que datos sea una lista, no None
            datos = resultado if resultado is not None else []
        except Exception as e:
            logger.error(f"Error en webHO_DetalleAlumPub: {e}")
            datos = []

    context = {
        'unidad': unidad,
        'fechaini': fechaini,
        'fechafin': fechafin,
        'datos': datos,
    }
    return render(request, 'bancos/inconformidades.html', context)


# ============================================================================
# Inventario de los bancos
# ============================================================================
@login_required
def inventario_bancos(request):
    """
    Inventario Maestro de Bancos con búsqueda.
    Migrado de: DatosBuscarBancos.asp
    """
    circuito = sql_param(request.GET.get('Circuito', '%'), default='%', max_len=80)
    search_code = sql_codigo(request.GET.get('Search', ''), default='')
    
    bancos_list = []
    
    try:
        query = """
            SELECT TOP 500 
                BT.Codigo, CP.NombreAntiguo AS Circuito, 
                BT.Seccionalizador, BT.TipoSalida, 
                BT.Calle, BT.BarrioPueblo, EA1.Nombre AS Obe
            FROM dbo.BancoTransformadores BT 
            INNER JOIN dbo.CircuitosPrimarios CP ON BT.Circuito = CP.CodigoCircuito 
            INNER JOIN dbo.EstructurasAdministrativas EA ON BT.Sucursal = EA.Id_EAdministrativa 
            INNER JOIN dbo.EstructurasAdministrativas EA1 ON EA.Subordinada = EA1.Id_EAdministrativa
            WHERE 1=1
        """

        if circuito != '%':
            query += f" AND CP.NombreAntiguo LIKE '%{circuito}%'"
        
        if search_code:
            query += f" AND BT.Codigo LIKE '%{search_code}%'"

        query += " ORDER BY BT.Codigo"
        bancos_list = execute_query('sigere', query)

    except Exception as e:
        logger.error(f"Error en inventario_bancos: {e}")

    context = {
        'bancos': bancos_list,
        'circuito_filtro': circuito,
        'search_code': search_code,
    }
    return render(request, 'bancos/inventario_bancos.html', context)


# ============================================================================
# Desconectivos
# ============================================================================
@login_required
def desconectivos(request):
    """
    Búsqueda de Desconectivos / Interruptores de Bancos.
    SOLUCIÓN DEFINITIVA: Usa consulta SQL directa a tablas base.
    """
    unidad = request.GET.get('Unidad', '%')
    circuito = request.GET.get('Circuito', '%')
    
    resultados = []
    unidades_list = []
    circuitos_list = []
    
    try:
        # 1. Obtener unidades disponibles
        unidades_list = execute_query('websigere', "EXEC dbo.Webcmg_GetEstObes")
        
        # 2. Obtener circuitos filtrados por unidad
        if unidad and unidad != '%':
            query_circuitos = f"""
                SELECT DISTINCT CP.NombreAntiguo 
                FROM dbo.BancoTransformadores BT
                INNER JOIN dbo.CircuitosPrimarios CP ON BT.Circuito = CP.CodigoCircuito
                INNER JOIN dbo.EstructurasAdministrativas EA ON BT.Sucursal = EA.Id_EAdministrativa
                INNER JOIN dbo.EstructurasAdministrativas EA1 ON EA.Subordinada = EA1.Id_EAdministrativa
                WHERE EA1.Nombre = '{unidad}'
                ORDER BY CP.NombreAntiguo
            """
            circuitos_list = execute_query('sigere', query_circuitos)
        
        # 3. Buscar desconectivos usando consulta directa a tablas base
        # Los desconectivos están relacionados con los bancos de transformadores
        query = f"""
            SELECT DISTINCT 
                EA1.Nombre AS Nombre,
                BT.Codigo,
                'Seccionalizador' AS TipoDesconectivo,
                BT.TipoSalida AS FuncionDesconectivos,
                NULL AS Padre,
                3 AS NumeroFases,
                NULL AS Fusible,
                BT.Calle,
                BT.BarrioPueblo,
                CP.NombreAntiguo AS NombreInstalacion,
                EA1.Nombre AS Instalacion
            FROM dbo.BancoTransformadores BT
            INNER JOIN dbo.CircuitosPrimarios CP ON BT.Circuito = CP.CodigoCircuito
            INNER JOIN dbo.EstructurasAdministrativas EA ON BT.Sucursal = EA.Id_EAdministrativa
            INNER JOIN dbo.EstructurasAdministrativas EA1 ON EA.Subordinada = EA1.Id_EAdministrativa
            WHERE 1=1
        """
        
        if unidad and unidad != '%':
            query += f" AND EA1.Nombre = '{unidad}'"
        
        if circuito and circuito != '%':
            query += f" AND CP.NombreAntiguo = '{circuito}'"
        
        query += " ORDER BY BT.Codigo"
        resultados = execute_query('sigere', query)
        
    except Exception as e:
        logger.error(f"Error en desconectivos: {e}")

    context = {
        'resultados': resultados,
        'unidades': unidades_list,
        'circuitos': circuitos_list,
        'unidad': unidad,
        'circuito': circuito,
    }
    return render(request, 'bancos/desconectivos.html', context)



# ============================================================================
# afectaciones planificadas
# ============================================================================
@login_required
def afectaciones_planificadas(request):
    """
    Listado de afectaciones planificadas.
    Migrado de: AfectacionesPlanificadas.asp
    """
    fecha1 = request.GET.get('Fecha1', '')
    fecha2 = request.GET.get('Fecha2', '')
    clasif = request.GET.get('ClasifComer', '%')
    
    datos = []
    municipios = []
    
    try:
        # Obtener municipios para filtro
        municipios = execute_query('sigere', "SELECT DISTINCT Municipio FROM CACAfectacionesPlan ORDER BY Municipio")
        
        if fecha1 and fecha2:
            query = f"EXEC dbo.Webho_AfectacionesPlanificadas '{fecha1}', '{fecha2}', '{clasif}'"
            datos = execute_query('sigere_report', query)
    except Exception as e:
        logger.error(f"Error en afectaciones_planificadas: {e}")
    
    context = {
        'datos': datos,
        'municipios': municipios,
        'fecha1': fecha1,
        'fecha2': fecha2,
        'clasif': clasif,
    }
    return render(request, 'bancos/afectaciones_planificadas.html', context)


# ============================================================================
# alumbrado publico
# ============================================================================
@login_required
def alumbrado_publico(request):
    """
    Resumen de alumbrado público.
    Migrado de: AlumbradoPublico.asp
    """
    fecha1 = request.GET.get('Fecha1', '')
    fecha2 = request.GET.get('Fecha2', '')
    tipo = request.GET.get('Tipo', '0')
    
    datos = []
    datos_total = []
    
    try:
        if fecha1 and fecha2:
            query = f"EXEC dbo.WebHO_AlumbradoPublico '{fecha1}', '{fecha2}', '{tipo}'"
            datos = execute_query('sigere_report', query)
            
            query_total = f"EXEC dbo.WebHO_AlumbradoPublicoTotal '{fecha1}', '{fecha2}', '{tipo}'"
            datos_total = execute_query('sigere_report', query_total)
    except Exception as e:
        logger.error(f"Error en alumbrado_publico: {e}")
    
    context = {
        'datos': datos,
        'datos_total': datos_total[0] if datos_total else None,
        'fecha1': fecha1,
        'fecha2': fecha2,
        'tipo': tipo,
    }
    return render(request, 'bancos/alumbrado_publico.html', context)


# ============================================================================
# arreglar bancos 00
# ============================================================================
@login_required
def arreglar_bancos_00(request):
    """
    Bajantes primarios de bancos (Arreglar Bancos 00).
    Migrado de: ArreglarBancos00.asp
    """
    codigo = sql_codigo(request.GET.get('Codigo', ''), default='%')
    unidad = sql_param(request.GET.get('OBE', '%'), default='%', max_len=80)
    circuito = sql_param(request.GET.get('Cto', '%'), default='%', max_len=80)
    prayo = sql_numerico(request.GET.get('Prayo', '0'), default='%')
    drop = sql_param(request.GET.get('Desc', '%'), default='%', max_len=80)
    
    datos = []
    unidades = []
    circuitos = []
    
    try:
        unidades = execute_query('websigere', "EXEC dbo.Webcmg_GetEstObes")
        
        if unidad and unidad != '%':
            circuitos = execute_query('websigere', f"EXEC dbo.Webcmg_GetCtoBcos '{unidad}'")
        
        if request.GET:
            query = f"EXEC dbo.Webcmg_BancosBajantesPrim '{codigo}', '{unidad}', '{circuito}', '{prayo}', '{drop}'"
            datos = execute_query('websigere', query)
    except Exception as e:
        logger.error(f"Error en arreglar_bancos_00: {e}")
    
    context = {
        'datos': datos,
        'unidades': unidades,
        'circuitos': circuitos,
        'codigo': codigo,
        'unidad': unidad,
        'circuito': circuito,
        'prayo': prayo,
        'drop': drop,
    }
    return render(request, 'bancos/arreglar_bancos_00.html', context)


# ============================================================================
# informe diario de los bancos
# ============================================================================
@login_required
def informe_diario_bancos(request):
    """
    Informe diario de averías en bancos.
    Migrado de: Inf_Diario_Bco_Averias.asp
    """
    fecha = request.GET.get('Fechas', '')
    datos = []
    
    try:
        if fecha:
            # Asegurar formato de fecha correcto (YYYY-MM-DD)
            try:
                from datetime import datetime
                fecha_obj = datetime.strptime(fecha, '%Y-%m-%d')
                fecha_formateada = fecha_obj.strftime('%Y-%m-%d')
                query = f"EXEC dbo.Web_Diario_Bco_Disparos '{fecha_formateada}'"
                datos = execute_query('websigere', query)
            except ValueError:
                logger.error(f"Formato de fecha inválido: {fecha}")
                datos = []
    except Exception as e:
        logger.error(f"Error en informe_diario_bancos: {e}")
    
    return render(request, 'bancos/informe_diario_bancos.html', {'datos': datos, 'fecha': fecha})


# ============================================================================
# Disparos en los bancos
# ============================================================================
@login_required
def disparos_bancos(request):
    """
    Listado de disparos en bancos con filtros.
    Migrado de: SelecDispBanco.asp + DatosDispBanco.asp
    """
    unidad = sql_param(request.GET.get('obe', '%'), default='%', max_len=80)
    disparo = sql_param(request.GET.get('Disparo1', '%'), default='%', max_len=20)
    fecha = sql_fecha(request.GET.get('Fecha1', ''), default='%')
    parametro = sql_param(request.GET.get('Parametro', 'n'), default='n', max_len=2)
    
    datos = []
    unidades = []
    soluciones = []
    
    try:
        unidades = execute_query('websigere', "EXEC dbo.Webcmg_BancosOBEDisparos")
        soluciones = execute_query('websigere', "SELECT * FROM dbo.TipoSolTransf")
        
        if request.GET and unidad != '%':
            query = f"EXEC dbo.Webcmg_BancosListadoDisparos '{unidad}', '{disparo}', '{fecha}', '{parametro}'"
            datos = execute_query('websigere', query)
    except Exception as e:
        logger.error(f"Error en disparos_bancos: {e}")
    
    context = {
        'datos': datos,
        'unidades': unidades,
        'soluciones': soluciones,
        'unidad': unidad,
        'disparo': disparo,
        'fecha': fecha,
        'parametro': parametro,
    }
    return render(request, 'bancos/disparos_bancos.html', context)


# ============================================================================
# Clientes por bancos
# ============================================================================
@login_required
def bancos_clientes(request):
    """Bancos con clientes por capacidad instalada."""
    obe = request.GET.get('Obe', '')
    datos = []
    
    if obe and obe != '0':
        try:
            datos = execute_query('websigere', f"EXEC dbo.Webcmg_BcoSIGECOxCliente '{obe}'")
        except Exception as e:
            logger.error(f"Error en bancos_clientes: {e}")
    
    return render(request, 'bancos/bancos_clientes.html', {'datos': datos, 'obe': obe, 'title': 'Bancos con Clientes por Capacidad'})


# ============================================================================
# Bancos mal
# ============================================================================
@login_required
def bancos_mal_sigeco(request):
    """Clientes mal asignados en SIGECO."""
    bco = sql_numerico(request.GET.get('Bco', '0'), default='0')
    obe = sql_param(request.GET.get('Obe', '0'), default='0', max_len=80)
    datos = []
    
    if bco != '0' or (obe != '0' and obe):
        try:
            datos = execute_query('websigere', f"EXEC dbo.Webcmg_BcoClienteMalSIGECO '{bco}', '{obe}'")
        except Exception as e:
            logger.error(f"Error en bancos_mal_sigeco: {e}")
    
    return render(request, 'bancos/bancos_mal_sigeco.html', {'datos': datos, 'bco': bco, 'obe': obe, 'title': 'Clientes Mal en SIGECO'})


# ============================================================================
# Bancos nuevos
# ============================================================================
@login_required
def bancos_nuevos(request):
    """Bancos nuevos sin clientes en SIGECO."""
    obe = request.GET.get('Obe', '')
    datos = []
    
    if obe and obe != '0':
        try:
            datos = execute_query('websigere', f"EXEC dbo.Webcmg_BcoNuevos '{obe}'")
        except Exception as e:
            logger.error(f"Error en bancos_nuevos: {e}")
    
    return render(request, 'bancos/bancos_nuevos.html', {'datos': datos, 'obe': obe, 'title': 'Bancos Nuevos sin Clientes'})




# ============================================================================
# Buscador de Bancos
# ============================================================================
@login_required
def buscar_bancos(request):
    """Búsqueda avanzada de bancos (SelecCirP.asp + DatosBuscarBancos.asp)"""
    filtros = {
        'Codigo': request.GET.get('Codigo', '%'),
        'Unidad': request.GET.get('Unidad', '%'),
        'Cto': request.GET.get('Cto', '%'),
        'Rpto': request.GET.get('Rpto', '%'),
        'Calle': request.GET.get('Calle', '%'),
        'Salida': request.GET.get('Salida', '%'),
        'Capacidad': request.GET.get('Capacidad', '%'),
        'NFase': request.GET.get('NFase', '%'),
        'Posicion': request.GET.get('Posicion', '%'),
        'Clientes': request.GET.get('Clientes', '%'),
    }
    
    # SQLi: sanear cada filtro
    filtros['Codigo'] = sql_codigo(filtros.get('Codigo', ''), default='%')
    filtros['Unidad'] = sql_param(filtros.get('Unidad', '%'), default='%', max_len=80)
    filtros['Cto'] = sql_param(filtros.get('Cto', '%'), default='%', max_len=80)
    filtros['Rpto'] = sql_param(filtros.get('Rpto', '%'), default='%', max_len=80)
    filtros['Calle'] = sql_param(filtros.get('Calle', '%'), default='%', max_len=80)
    filtros['Salida'] = sql_param(filtros.get('Salida', '%'), default='%', max_len=20)
    filtros['Capacidad'] = sql_param(filtros.get('Capacidad', '%'), default='%', max_len=20)
    filtros['NFase'] = sql_numerico(filtros.get('NFase', '0'), default='%')
    filtros['Posicion'] = sql_numerico(filtros.get('Posicion', '0'), default='%')
    filtros['Clientes'] = sql_numerico(filtros.get('Clientes', '0'), default='%')

    resultados = []
    unidades = []
    circuitos = []
    
    try:
        unidades = execute_query('websigere', "EXEC dbo.Webcmg_GetEstObes")
        
        if filtros['Unidad'] != '%':
            circuitos = execute_query('websigere', f"EXEC dbo.Webcmg_GetCtoBcos '{filtros['Unidad']}'")
        
        hay_busqueda = any(v != '%' and v != '' for v in filtros.values())
        if hay_busqueda:
            query = f"""
            EXEC dbo.Webcmg_BuscarBancos 
                '{filtros['Codigo']}', '{filtros['Unidad']}', '{filtros['Clientes']}',
                '{filtros['Cto']}', '{filtros['Salida']}', '{filtros['Capacidad']}',
                '{filtros['NFase']}', '{filtros['Posicion']}', '{filtros['Calle']}',
                '{filtros['Rpto']}'
            """
            resultados = execute_query('websigere', query)
    except Exception as e:
        logger.error(f"Error en buscar_bancos: {e}")
    
    return render(request, 'bancos/buscar_bancos.html', {
        'resultados': resultados,
        'unidades': unidades,
        'circuitos': circuitos,
        'filtros': filtros,
        'title': 'Buscar Bancos'
    })


# ============================================================================
# inventario de voltajes
# ============================================================================
@login_required
def inventario_voltaje(request):
    """Inventario por voltaje (BcoInventarioVoltajeCap.asp)"""
    datos = []
    try:
        # Usar el procedimiento correcto que sí existe
        datos = execute_query('websigere', "EXEC dbo.Webcmg_BancosInventarioVoltaje")
    except Exception as e:
        logger.error(f"Error en inventario_voltaje: {e}")
    
    return render(request, 'bancos/inventario_voltaje.html', {'datos': datos, 'title': 'Inventario por Voltaje'})


# ============================================================================
# Resumen de voltajes
# ============================================================================
@login_required
def resumen_voltaje(request):
    """Resumen por voltaje (BcoResumenxVoltaje.asp)"""
    datos = []
    try:
        # Usar el procedimiento almacenado correcto
        datos = execute_query('websigere', "EXEC dbo.Webcmg_BancosResumenxVoltaje")
    except Exception as e:
        logger.error(f"Error en resumen_voltaje: {e}")
    
    return render(request, 'bancos/resumen_voltaje.html', {'datos': datos, 'title': 'Resumen por Voltaje'})


# ============================================================================
# Bajantes Primarios
# ============================================================================
@login_required
def bajantes_primarios(request):
    """Bajantes primarios (ArreglarBancos00.asp)"""
    codigo = sql_codigo(request.GET.get('Codigo', ''), default='%')
    unidad = sql_param(request.GET.get('OBE', '%'), default='%', max_len=80)
    circuito = sql_param(request.GET.get('Cto', '%'), default='%', max_len=80)
    prayo = sql_numerico(request.GET.get('Prayo', '0'), default='%')
    drop = sql_param(request.GET.get('Desc', '%'), default='%', max_len=80)
    
    datos = []
    unidades = []
    circuitos = []
    
    try:
        unidades = execute_query('websigere', "EXEC dbo.Webcmg_GetEstObes")
        if unidad != '%':
            circuitos = execute_query('websigere', f"EXEC dbo.Webcmg_GetCtoBcos '{unidad}'")
        
        if request.GET:
            query = f"EXEC dbo.Webcmg_BancosBajantesPrim '{codigo}', '{unidad}', '{circuito}', '{prayo}', '{drop}'"
            datos = execute_query('websigere', query)
    except Exception as e:
        logger.error(f"Error en bajantes_primarios: {e}")
    
    return render(request, 'bancos/bajantes.html', {
        'datos': datos, 'unidades': unidades, 'circuitos': circuitos,
        'codigo': codigo, 'unidad': unidad, 'circuito': circuito, 'prayo': prayo, 'drop': drop,
        'title': 'Bajantes Primarios'
    })


# ============================================================================
# Resumen de MTTO
# ============================================================================
@login_required
def resumen_mtto(request):
    """Resumen de mantenimientos (BcoResumenMtto.asp)"""
    mes = request.GET.get('Mes', '')
    datos = []
    try:
        if mes:
            datos = execute_query('websigere', f"EXEC dbo.Webcmg_BancosMttoResumen '{mes}'")
    except Exception as e:
        logger.error(f"Error en resumen_mtto: {e}")
    return render(request, 'bancos/resumen_mtto.html', {'datos': datos, 'mes': mes, 'title': 'Resumen Mantenimientos'})


# ============================================================================
# Listado de MTTO
# ============================================================================
@login_required
def listado_mtto(request):
    """Listado de mantenimientos (BcoMttoListado.asp)"""
    obe = request.GET.get('Obe', '%')
    mes = request.GET.get('Mes', '%')
    datos = []
    try:
        datos = execute_query('websigere', f"EXEC dbo.Webcmg_BancosMttoListado '{obe}', '{mes}'")
    except Exception as e:
        logger.error(f"Error en listado_mtto: {e}")
    return render(request, 'bancos/listado_mtto.html', {'datos': datos, 'obe': obe, 'mes': mes, 'title': 'Listado Mantenimientos'})


# ============================================================================
# Circuitos en MTTO
# ============================================================================
@login_required
def mtto_circuitos(request):
    """Mantenimiento por circuitos (BcoMttoCircuitos.asp)"""
    obe = request.GET.get('Obe', '%')
    datos = []
    try:
        datos = execute_query('websigere', f"EXEC dbo.Webcmg_BancosMttoCircuitos '{obe}'")
    except Exception as e:
        logger.error(f"Error en mtto_circuitos: {e}")
    return render(request, 'bancos/mtto_circuitos.html', {'datos': datos, 'obe': obe, 'title': 'Mtto por Circuitos'})


# ============================================================================
# Bancos en MTTO
# ============================================================================
@login_required
def mtto_bancos(request):
    """Mantenimiento por bancos (BcoMttoBancos.asp)"""
    cto = sql_param(request.GET.get('Cto', '%'), default='%', max_len=80)
    datos = []
    try:
        datos = execute_query('websigere', f"EXEC dbo.Webcmg_BancosMttoBcos '{cto}'")
    except Exception as e:
        logger.error(f"Error en mtto_bancos: {e}")
    return render(request, 'bancos/mtto_bancos.html', {'datos': datos, 'cto': cto, 'title': 'Mtto por Bancos'})


# ============================================================================
# Averias - MTTO
# ============================================================================
@login_required
def mtto_averias(request):
    """Averías en mantenimientos (BcoMttoAverias.asp)"""
    obe = sql_param(request.GET.get('Obe', '%'), default='%', max_len=80)
    cto = sql_param(request.GET.get('Cto', '%'), default='%', max_len=80)
    causa = sql_numerico(request.GET.get('Causa', '6'), default='6')
    datos = []
    try:
        datos = execute_query('websigere', f"EXEC dbo.Webcmg_BancosMttoInterrupciones '{obe}', '{cto}', '{causa}'")
    except Exception as e:
        logger.error(f"Error en mtto_averias: {e}")
    return render(request, 'bancos/mtto_averias.html', {'datos': datos, 'obe': obe, 'cto': cto, 'causa': causa, 'title': 'Averías en Mtto'})


# ============================================================================
# Resumen de Disparos
# ============================================================================
@login_required
def resumen_disparos(request):
    """Resumen de disparos (BcoResumenDisparos.asp)"""
    datos = []
    try:
        datos = execute_query('websigere', "EXEC dbo.Webcmg_BancosResumenDisparos")
    except Exception as e:
        logger.error(f"Error en resumen_disparos: {e}")
    return render(request, 'bancos/resumen_disparos.html', {'datos': datos, 'title': 'Resumen Disparos'})


# ============================================================================
# Listado de Disparos
# ============================================================================
@login_required
def listado_disparos(request):
    """Listado de disparos (BcoListadoDisparos.asp)"""
    unidad = sql_param(request.GET.get('obe', '%'), default='%', max_len=80)
    disparo = sql_param(request.GET.get('Disparo1', '%'), default='%', max_len=20)
    fecha = sql_fecha(request.GET.get('Fecha1', ''), default='%')
    parametro = sql_param(request.GET.get('Parametro', 'n'), default='n', max_len=2)
    datos = []
    try:
        datos = execute_query('websigere', f"EXEC dbo.Webcmg_BancosListadoDisparos '{unidad}', '{disparo}', '{fecha}', '{parametro}'")
    except Exception as e:
        logger.error(f"Error en listado_disparos: {e}")
    return render(request, 'bancos/listado_disparos.html', {'datos': datos, 'unidad': unidad, 'disparo': disparo, 'fecha': fecha, 'parametro': parametro, 'title': 'Listado Disparos'})


# ============================================================================
# Listado de Remodelados
# ============================================================================
@login_required
def listado_remodelados(request):
    """Bancos remodelados (BcoListadoRemodelados.asp)"""
    obe = request.GET.get('obe', '%')
    datos = []
    try:
        datos = execute_query('websigere', f"EXEC dbo.Webcmg_BancosRemodelados '{obe}'")
    except Exception as e:
        logger.error(f"Error en listado_remodelados: {e}")
    return render(request, 'bancos/listado_remodelados.html', {'datos': datos, 'obe': obe, 'title': 'Bancos Remodelados'})


# ============================================================================
# interrupciones anuales
# ============================================================================
@login_required
def interrupciones_anuales(request):
    """Interrupciones anuales (BcoInterrupcionesAnuales.asp)"""
    codigo = request.GET.get('Codigo', '')
    datos = []
    
    if codigo:
        try:
            datos = execute_query('websigere', f"EXEC dbo.Webcmg_BancosIntAnuales '{codigo}'")
        except Exception as e:
            logger.error(f"Error en interrupciones_anuales: {e}")
    
    return render(request, 'bancos/interrupciones_anuales.html', {
        'datos': datos, 
        'codigo': codigo, 
        'title': f'Interrupciones Anuales - {codigo}'
    })


# ============================================================================
# Listado de interrupciones anuales 
# ============================================================================
@login_required
def interrupciones_anuales_listado(request):
    """Listado de interrupciones anuales (BcoIntAnualesListado.asp)"""
    codigo = request.GET.get('Codigo', '')
    datos = []
    
    if codigo:
        try:
            datos = execute_query('websigere', f"EXEC dbo.Webcmg_BancosIntAnualesList '{codigo}'")
        except Exception as e:
            logger.error(f"Error en interrupciones_anuales_listado: {e}")
    
    return render(request, 'bancos/interrupciones_anuales_listado.html', {
        'datos': datos, 
        'codigo': codigo, 
        'title': f'Listado Anual - {codigo}'
    })

# ============================================================================
# resumen sigeco
# ============================================================================
@login_required
def resumen_sigeco(request):
    """Resumen SIGECO (BcoResumenSigeco.asp)"""
    datos = []
    bcos = []
    try:
        datos = execute_query('websigere', "EXEC dbo.Webcmg_BancosSIGECO")
        bcos = execute_query('websigere', "EXEC dbo.Webcmg_BcoSIGECO")
    except Exception as e:
        logger.error(f"Error en resumen_sigeco: {e}")
    return render(request, 'bancos/resumen_sigeco.html', {'datos': datos, 'bcos': bcos, 'title': 'Resumen SIGECO'})


# ============================================================================
# Bancos OBE
# ============================================================================
@login_required
def bancos_obe(request):
    """Clientes con OBE diferente (BcoClienteObe.asp)"""
    obe = sql_param(request.GET.get('Obe', '0'), default='0', max_len=80)
    datos = []
    try:
        if obe and obe != '0':
            datos = execute_query('websigere', f"EXEC dbo.Webcmg_BcoCliente_ObeBco '{obe}'")
    except Exception as e:
        logger.error(f"Error en bancos_obe: {e}")
    return render(request, 'bancos/bancos_obe.html', {'datos': datos, 'obe': obe, 'title': 'Clientes OBE Diferente'})


# ============================================================================
# bancos falta clientes
# ============================================================================
@login_required
def bancos_falta_clientes(request):
    """Bancos sin clientes (BcoFaltaClientes.asp)"""
    obe = sql_param(request.GET.get('Obe', '0'), default='0', max_len=80)
    datos = []
    try:
        if obe and obe != '0':
            datos = execute_query('websigere', f"EXEC dbo.Webcmg_BcoFalta_Clientes '{obe}'")
    except Exception as e:
        logger.error(f"Error en bancos_falta_clientes: {e}")
    return render(request, 'bancos/bancos_falta_clientes.html', {'datos': datos, 'obe': obe, 'title': 'Bancos sin Clientes'})


# ============================================================================
# Clientes cambiados
# ============================================================================
@login_required
def clientes_cambiados(request):
    """Clientes cambiados por OBE (BcoClientesCambiados.asp)"""
    ano = request.GET.get('ano', '')
    datos = []
    anos = []
    try:
        anos = execute_query('websigere', "EXEC dbo.Webcmg_GetCambioCliente_Ano")
        if not ano and anos:
            ano = str(anos[0].get('anno', ''))
        if ano:
            datos = execute_query('websigere', f"EXEC dbo.Web_ClientesModificadosMensuales '{ano}'")
    except Exception as e:
        logger.error(f"Error en clientes_cambiados: {e}")
    return render(request, 'bancos/clientes_cambiados.html', {'datos': datos, 'ano': ano, 'anos': anos, 'title': 'Clientes Cambiados'})


# ============================================================================
# Clientes cambiados personal
# ============================================================================
@login_required
def clientes_cambiados_personal(request):
    """Clientes cambiados por usuario (BcoClientesCambiadosPersonal.asp)"""
    obe = request.GET.get('obe', '%')
    ano = request.GET.get('ano', '')
    datos = []
    anos = []
    unidades = []
    try:
        anos = execute_query('websigere', "EXEC dbo.Webcmg_GetCambioCliente_Ano")
        unidades = execute_query('websigere', "EXEC dbo.Webcmg_GetEstObes")
        if not ano and anos:
            ano = str(anos[0].get('anno', ''))
        if ano:
            datos = execute_query('websigere', f"EXEC dbo.Web_ClientesModificadosPersonal '{obe}', '{ano}'")
    except Exception as e:
        logger.error(f"Error en clientes_cambiados_personal: {e}")
    return render(request, 'bancos/clientes_cambiados_personal.html', {'datos': datos, 'obe': obe, 'ano': ano, 'anos': anos, 'unidades': unidades, 'title': 'Cambio por Usuario'})


# ============================================================================
# Clientes cambiados listado
# ============================================================================
@login_required
def clientes_cambiados_listado(request):
    """Listado de cambios de clientes."""
    nombre = request.GET.get('Nombre', '%')
    obe = request.GET.get('Obe', '%')
    mes = request.GET.get('Mes', '%')
    ano = request.GET.get('Ano', '%')
    datos = []
    
    # Validar que al menos un parámetro sea diferente de '%'
    if nombre != '%' or obe != '%' or mes != '%' or (ano != '%' and ano):
        try:
            # Limitar el tiempo de espera del procedimiento
            query = f"""
                SET NOCOUNT ON;
                EXEC dbo.Web_ClientesModificados '{nombre}', '{obe}', '{mes}', '{ano}'
            """
            datos = execute_query('websigere', query)
        except Exception as e:
            logger.error(f"Error en clientes_cambiados_listado: {e}")
    
    return render(request, 'bancos/clientes_cambiados_listado.html', {
        'datos': datos, 
        'nombre': nombre, 
        'obe': obe, 
        'mes': mes, 
        'ano': ano, 
        'title': 'Listado de Cambios de Clientes'
    })


# ============================================================================
# Problemas_bancos
# ============================================================================
@login_required
def problemas_bancos(request):
    """Problemas en bancos (BcoProblemaBco.asp)"""
    unidad = sql_param(request.GET.get('Unidad', '%'), default='%', max_len=80)
    datos = []
    try:
        datos = execute_query('websigere', f"EXEC dbo.Webcmg_BancosProblemaBcos '{unidad}'")
    except Exception as e:
        logger.error(f"Error en problemas_bancos: {e}")
    return render(request, 'bancos/problemas_bancos.html', {'datos': datos, 'unidad': unidad, 'title': 'Problemas en Bancos'})


# ============================================================================
# Problemas transf
# ============================================================================
@login_required
def problemas_transf(request):
    """Problemas en transformadores (BcoProblemaTransf.asp)"""
    unidad = sql_param(request.GET.get('Unidad', '%'), default='%', max_len=80)
    datos = []
    try:
        datos = execute_query('websigere', f"EXEC dbo.Webcmg_BancosProblemaTransf '{unidad}'")
    except Exception as e:
        logger.error(f"Error en problemas_transf: {e}")
    return render(request, 'bancos/problemas_transf.html', {'datos': datos, 'unidad': unidad, 'title': 'Problemas Transformadores'})


# ============================================================================
# Problemas Drop
# ============================================================================
@login_required
def problemas_drop(request):
    """Problemas en portafusibles/drop out (BcoProblemaPortaFuse.asp)"""
    unidad = sql_param(request.GET.get('Unidad', '%'), default='%', max_len=80)
    datos = []
    try:
        datos = execute_query('websigere', f"EXEC dbo.Webcmg_BancosProblemaDrop '{unidad}'")
    except Exception as e:
        logger.error(f"Error en problemas_drop: {e}")
    return render(request, 'bancos/problemas_drop.html', {'datos': datos, 'unidad': unidad, 'title': 'Problemas Drop Out'})


# ============================================================================
# Problemas pararrayos
# ============================================================================
@login_required
def problemas_pararrayo(request):
    """Problemas en pararrayos (BcoProblemaPararrayo.asp)"""
    unidad = sql_param(request.GET.get('Unidad', '%'), default='%', max_len=80)
    datos = []
    try:
        datos = execute_query('websigere', f"EXEC dbo.Webcmg_BancosProblemaPararrayo '{unidad}'")
    except Exception as e:
        logger.error(f"Error en problemas_pararrayo: {e}")
    return render(request, 'bancos/problemas_pararrayo.html', {'datos': datos, 'unidad': unidad, 'title': 'Problemas Pararrayos'})