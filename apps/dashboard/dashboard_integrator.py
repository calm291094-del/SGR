# apps/dashboard/dashboard_integrator.py
"""
Integrador de datos para el Dashboard Principal.
Obtiene resúmenes de todos los módulos para mostrar en el dashboard.
"""
import logging
from datetime import datetime, timedelta
from apps.legacy.db_connections import execute_query
from apps.ctos_info import get_codigos_circuitos_13

logger = logging.getLogger(__name__)


# =============================================================================
# DATOS DEL MÓDULO APAGÓN
# =============================================================================
def get_resumen_apagon():
    """
    Obtiene resumen del módulo Apagón:
    - Circuitos abiertos/cerrados (Malla)
    - Clientes afectados
    """
    resumen = {
        'malla_abiertos': 0,
        'malla_cerrados': 0,
        'clientes_afectados': 0,
        'error': None
    }
    
    try:
        # Obtener códigos de circuitos 13kV
        codigos_circuitos_13 = get_codigos_circuitos_13()
        if not codigos_circuitos_13:
            logger.warning("⚠️ get_codigos_circuitos_13() está vacío")
            return resumen

        formatted_codes = ",".join([f"'{c}'" for c in codigos_circuitos_13])
        
        # 1. Contar abiertos y cerrados en MallaSecciones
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
                resumen['malla_abiertos'] = row.get('cantidad', 0)
            elif val is True or val == 1 or (isinstance(val, str) and val.upper() == 'TRUE'):
                resumen['malla_cerrados'] = row.get('cantidad', 0)
        
        # 2. Obtener códigos abiertos para buscar clientes
        query_abiertos = f"""
            SELECT DISTINCT Alimentador
            FROM MallaSecciones WITH (NOLOCK)
            WHERE Alimentador IN ({formatted_codes})
            AND (Energizada = 0 OR Energizada = 'FALSE' OR Energizada IS NULL)
        """
        res_abiertos = execute_query('sigere', query_abiertos)
        codigos_abiertos = [str(row.get('Alimentador')).strip().upper() 
                           for row in res_abiertos if row.get('Alimentador')]
        
        # 3. Buscar clientes usando función auxiliar
        if codigos_abiertos:
            try:
                from apps.ctos_info import _obtener_clientes_subsistema_v2
                mapa_clientes = _obtener_clientes_subsistema_v2(codigos_abiertos)
                resumen['clientes_afectados'] = sum(mapa_clientes.values())
                logger.info(f"✅ Apagón: {len(codigos_abiertos)} abiertos, {resumen['clientes_afectados']} clientes")
            except Exception as e:
                logger.error(f"Error obteniendo clientes apagón: {e}")
                
    except Exception as e:
        logger.error(f"❌ Error en resumen_apagon: {e}", exc_info=True)
        resumen['error'] = str(e)[:100]
    
    return resumen


# =============================================================================
# DATOS DEL MÓDULO INFORMES (CORREGIDO)
# =============================================================================
def get_resumen_informes():
    """
    Obtiene resumen del módulo Informes:
    - Total circuitos 13kV
    - Circuitos afectados hoy
    - Tiempo promedio de afectación
    - Clientes afectados
    """
    resumen = {
        'total_circuitos': 0,
        'circuitos_afectados': 0,
        'tiempo_promedio_str': '00:00',
        'clientes_afectados': 0,
        'error': None
    }
    
    try:
        from apps.ctos_info import DATA_CIRCUITOS_13, _limpiar_codigo
        
        # Total de circuitos
        resumen['total_circuitos'] = len(DATA_CIRCUITOS_13)
        
        # Obtener códigos base
        codigos_base = set()
        for item in DATA_CIRCUITOS_13:
            cod = str(item.get('codigo', '')).strip().upper()
            if cod:
                cod_limpio = _limpiar_codigo(cod)
                codigos_base.add(cod_limpio)
                if cod_limpio.startswith('H') and len(cod_limpio) > 1:
                    codigos_base.add(cod_limpio[1:])
                elif not cod_limpio.startswith('H'):
                    codigos_base.add(f"H{cod_limpio}")
        
        # Circuitos afectados hoy (consultar manipulaciones)
        codigos_sql = ",".join([f"'{c}'" for c in codigos_base])
        
        query_afectados = f"""
            SELECT COUNT(DISTINCT m.Desconectivo) as circuitos
            FROM dbo.BloquesManip b WITH (NOLOCK)
            INNER JOIN dbo.manipulaciones m WITH (NOLOCK) ON b.Id_Bloque = m.Id_Bloque
            WHERE b.Tipo = 13
            AND m.Accion = 1
            AND CAST(m.HoraFecha AS DATE) = CAST(GETDATE() AS DATE)
            AND m.Desconectivo IN ({codigos_sql})
        """
        res_afectados = execute_query('sigere', query_afectados)
        if res_afectados and res_afectados[0]:
            resumen['circuitos_afectados'] = res_afectados[0].get('circuitos', 0)
        
        # Tiempo promedio (CORREGIDO - sin subconsulta anidada)
        query_tiempo = f"""
            SELECT 
                AVG(DATEDIFF(minute, m.HoraFecha, GETDATE())) as promedio_min
            FROM dbo.BloquesManip b WITH (NOLOCK)
            INNER JOIN dbo.manipulaciones m WITH (NOLOCK) ON b.Id_Bloque = m.Id_Bloque
            WHERE b.Tipo = 13
            AND m.Accion = 1
            AND CAST(m.HoraFecha AS DATE) = CAST(GETDATE() AS DATE)
            AND m.Desconectivo IN ({codigos_sql})
            AND NOT EXISTS (
                SELECT 1 
                FROM dbo.BloquesManip b2 
                INNER JOIN dbo.manipulaciones m2 ON b2.Id_Bloque = m2.Id_Bloque
                WHERE b2.Tipo = 13 
                AND m2.Accion = 2 
                AND m2.Desconectivo = m.Desconectivo 
                AND m2.HoraFecha > m.HoraFecha
            )
        """
        res_tiempo = execute_query('sigere', query_tiempo)
        if res_tiempo and res_tiempo[0]:
            prom_min = res_tiempo[0].get('promedio_min') or 0
            h = int(prom_min) // 60
            m = int(prom_min) % 60
            resumen['tiempo_promedio_str'] = f"{h:02d}:{m:02d}"
        
        # Clientes afectados (usar función auxiliar)
        try:
            from apps.ctos_info import _obtener_clientes_subsistema_v2
            mapa_clientes = _obtener_clientes_subsistema_v2(list(codigos_base))
            resumen['clientes_afectados'] = sum(mapa_clientes.values())
        except Exception as e:
            logger.error(f"Error obteniendo clientes informes: {e}")
            
        logger.info(f"✅ Informes: {resumen['circuitos_afectados']} circuitos afectados, {resumen['clientes_afectados']} clientes")
        
    except Exception as e:
        logger.error(f"❌ Error en resumen_informes: {e}", exc_info=True)
        resumen['error'] = str(e)[:100]
    
    return resumen


# =============================================================================
# DATOS DEL MÓDULO SWITCHING
# =============================================================================
def get_resumen_switching():
    """
    Obtiene resumen del módulo Switching:
    - Total bancos abiertos
    - Total desconectivos anormales
    - Problemas de malla activos
    - Manipulaciones de hoy
    """
    resumen = {
        'bancos_abiertos': 0,
        'desconectivos_anormales': 0,
        'problemas_malla': 0,
        'manipulaciones_hoy': 0,
        'error': None
    }
    
    try:
        # Bancos abiertos
        try:
            res_bancos = execute_query('websigere', "EXEC dbo.Web_SW_Listado_Bancos")
            if res_bancos:
                resumen['bancos_abiertos'] = len(res_bancos)
        except Exception as e:
            logger.warning(f"Error bancos: {e}")
        
        # Desconectivos anormales
        try:
            res_desc = execute_query('websigere', "EXEC dbo.Web_SW_Listado_Desconectivos")
            if res_desc:
                resumen['desconectivos_anormales'] = len(res_desc)
        except Exception as e:
            logger.warning(f"Error desconectivos: {e}")
        
        # Problemas de malla
        try:
            res_malla = execute_query('websigere', "EXEC dbo.Web_SW_Listado_Malla")
            if res_malla:
                resumen['problemas_malla'] = sum(1 for r in res_malla if r.get('Cantidad', 0) > 0)
        except Exception as e:
            logger.warning(f"Error malla: {e}")
        
        # Manipulaciones de hoy
        try:
            query_manip = """
                SELECT COUNT(*) as total
                FROM dbo.BloquesManip b WITH (NOLOCK)
                INNER JOIN dbo.manipulaciones m WITH (NOLOCK) ON b.Id_Bloque = m.Id_Bloque
                WHERE b.Tipo = 13
                AND CAST(m.HoraFecha AS DATE) = CAST(GETDATE() AS DATE)
            """
            res_manip = execute_query('sigere', query_manip)
            if res_manip and res_manip[0]:
                resumen['manipulaciones_hoy'] = res_manip[0].get('total', 0) or 0
        except Exception as e:
            logger.warning(f"Error manipulaciones: {e}")
        
        logger.info(f"✅ Switching: {resumen['bancos_abiertos']} bancos, {resumen['desconectivos_anormales']} desc, {resumen['problemas_malla']} malla")
        
    except Exception as e:
        logger.error(f"❌ Error en resumen_switching: {e}", exc_info=True)
        resumen['error'] = str(e)[:100]
    
    return resumen


# =============================================================================
# DATOS DEL MÓDULO GENERACIÓN
# =============================================================================
def get_resumen_generacion():
    """
    Obtiene resumen del módulo Generación:
    - MW disponibles
    - MW sincronizados
    - MW en avería
    - MW en mantenimiento
    - Máquinas por estado
    """
    resumen = {
        'mw_disponibles': 0,
        'mw_sincronizados': 0,
        'mw_averia': 0,
        'mw_mantenimiento': 0,
        'maquinas_disponibles': 0,
        'maquinas_sincronizadas': 0,
        'maquinas_averia': 0,
        'maquinas_mantenimiento': 0,
        'fecha_actualizacion': datetime.now().strftime('%H:%M'),
        'error': None
    }
    
    try:
        # Estado general (MW Totales)
        try:
            total = execute_query('websigere', "EXEC dbo.Web_Gen_MW_Total")
            if total and total[0]:
                row = total[0]
                resumen['mw_disponibles'] = round(float(row.get('Disp', 0) or 0), 2)
                resumen['mw_sincronizados'] = round(float(row.get('Sinc', 0) or 0), 2)
                resumen['mw_averia'] = round(float(row.get('Aver', 0) or 0), 2)
                resumen['mw_mantenimiento'] = round(float(row.get('Mtto', 0) or 0), 2)
        except Exception as e:
            logger.warning(f"Error MW total: {e}")
        
        # Conteo de máquinas por estado
        try:
            maquinas = execute_query('websigere', "EXEC dbo.Web_Gen_Maquinas")
            if maquinas and maquinas[0]:
                row = maquinas[0]
                resumen['maquinas_disponibles'] = int(row.get('Disp', 0) or 0)
                resumen['maquinas_sincronizadas'] = int(row.get('Sinc', 0) or 0)
                resumen['maquinas_averia'] = int(row.get('Aver', 0) or 0)
                resumen['maquinas_mantenimiento'] = int(row.get('Mtto', 0) or 0)
        except Exception as e:
            logger.warning(f"Error máquinas: {e}")
        
        logger.info(f"✅ Generación: {resumen['mw_sincronizados']} MW sinc, {resumen['maquinas_sincronizadas']} máquinas")
        
    except Exception as e:
        logger.error(f"❌ Error en resumen_generacion: {e}", exc_info=True)
        resumen['error'] = str(e)[:100]
    
    return resumen


# =============================================================================
# FUNCIÓN PRINCIPAL: OBTENER TODOS LOS RESÚMENES
# =============================================================================
def get_all_resumenes():
    """
    Obtiene todos los resúmenes de módulos para el dashboard.
    """
    logger.info("🔄 Obteniendo resúmenes de todos los módulos...")
    
    resumenes = {
        'apagon': get_resumen_apagon(),
        'informes': get_resumen_informes(),
        'switching': get_resumen_switching(),
        'generacion': get_resumen_generacion(),
        'timestamp': datetime.now().strftime('%d/%m/%Y %H:%M:%S')
    }
    
    # Log de resumen
    logger.info(f"✅ Resúmenes obtenidos:")
    logger.info(f"   - Apagón: {resumenes['apagon']['malla_abiertos']} abiertos, {resumenes['apagon']['clientes_afectados']} clientes")
    logger.info(f"   - Informes: {resumenes['informes']['circuitos_afectados']} circuitos, {resumenes['informes']['clientes_afectados']} clientes")
    logger.info(f"   - Switching: {resumenes['switching']['bancos_abiertos']} bancos, {resumenes['switching']['problemas_malla']} problemas malla")
    logger.info(f"   - Generación: {resumenes['generacion']['mw_sincronizados']} MW sinc")
    
    return resumenes