# =========================================================================
# 0. CONFIGURACIÓN DEL ENTORNO DJANGO (¡DEBE IR PRIMERO!)
# =========================================================================
import os
import sys
import django

# =========================================================================
# CONFIGURACIÓN DJANGO
# Agregar la ruta del proyecto al path
# Si el proyecto está un nivel arriba, usa:
# BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# sys.path.append(BASE_DIR)
# =========================================================================
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# Configurar Django ANTES de cualquier importación de modelos
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kalm.settings')
django.setup()

# =========================================================================
# 1. IMPORTACIONES ESTÁNDAR Y DE TERCEROS
# =========================================================================
import uuid
import re
import json
import logging
import traceback
from apscheduler.schedulers.blocking import BlockingScheduler
from datetime import datetime, timedelta
from pathlib import Path

# =========================================================================
# 2. IMPORTAR CONEXIÓN A BD
# =========================================================================
from apps.legacy.db_connections import execute_query

# =========================================================================
# 3. IMPORTAR DATOS Y HELPERS DE CTOS_INFO
# =========================================================================
from apps.ctos_info import (
    # Funciones getter (nuevas)
    get_circuitos_13, get_circuitos_33,
    get_mapa_nombres_13, get_mapa_nombres_33,
    get_codigos_circuitos_13, get_codigos_33kv,
    get_herencia_interna, get_herencia_manual,
    get_mapa_municipio, get_orden_municipios,
    get_municipio_normalizado, get_mapa_bloques,
    get_indices_busqueda,
    execute_with_retry,
    # Funciones helper
    _identificar_municipio, _sumar_clientes_municipio, _obtener_mapa_herencia_inversa,
    _buscar_en_herencia_inversa, _obtener_y_procesar_vinculados, _limpiar_codigo,
    _buscar_clientes_para_codigo, _obtener_mapa_clientes, _obtener_mapa_clientes_ap,
    _obtener_padre_13kv, _obtener_clientes_subsistema_v2, _aplicar_herencia_eventos,
    _buscar_nombres_circuitos, _verificar_integridad_datos, _get_info_circuito,
    _filtrar_cerrados_por_malla, _filtrar_abiertos_por_malla, _procesar_cerrados_base,
    _obtener_consumo_circuitos, _obtener_historico_consumo,
)

# =========================================================================
# 4. CONFIGURACIÓN DE CORREO
# =========================================================================
from django.conf import settings

# if not getattr(settings, 'EMAIL_BACKEND', None):
    # settings.EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'

# =========================================================================
# 5. IMPORTAR LÓGICA (VIEWS)
# =========================================================================
from django.core.mail import EmailMessage
from django.template.loader import render_to_string

from apps.informes.views import (
    _obtener_datos_cuadro_mando,
    _obtener_datos_tiempo_continua,
    _get_parte_diario_context,
)

# =========================================================================
# 6. CONFIGURACIÓN DE LOGGING
# =========================================================================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)


from django.core.mail import get_connection, EmailMessage
from django.conf import settings

def enviar_correo_smtp(subject, html_content, recipient_list, doc_filename=None, doc_bytes=None):
    """
    Envía el correo forzando el backend SMTP para evitar que Django 
    lo imprima en la consola por error de configuración.
    """
    # Forzamos la conexión SMTP explícitamente
    connection = get_connection(
        backend='django.core.mail.backends.smtp.EmailBackend',
        fail_silently=False,
    )
    
    email = EmailMessage(
        subject=subject,
        body=html_content,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=recipient_list,
        connection=connection  # <-- CLAVE: Le pasamos la conexión SMTP directa
    )
    email.content_subtype = "html"
    
    if doc_filename and doc_bytes:
        email.attach(doc_filename, doc_bytes, 'application/msword')
        
    return email.send()


# =========================================================================
# FUNCIÓN AUXILIAR: Corregir nombres de circuitos
# =========================================================================
def _corregir_nombres_circuitos(lista_circuitos):
    """
    Revisa una lista de circuitos y corrige los nombres que vengan como
    '(Pendiente)', 'DESC: ...' o 'COD: ...' usando búsqueda robusta en BD + estáticos.
    
    Esto soluciona el problema donde _procesar_cerrados_base no encuentra
    los nombres por deadlocks o consultas fallidas.
    """
    # 1. Identificar cuáles necesitan corrección
    descs_sin_nombre = []
    for row in lista_circuitos:
        nombre = row.get('NOMBRECIRCUITO', '')
        if not nombre or nombre == '(Pendiente)' or nombre.startswith('DESC:') or nombre.startswith('COD:'):
            desc = row.get('DESCONECTIVO', '')
            if desc:
                descs_sin_nombre.append(desc)
    
    if not descs_sin_nombre:
        logger.info("✅ Todos los circuitos ya tienen nombre correcto.")
        return lista_circuitos
    
    logger.info(f"🔍 Corrigiendo {len(descs_sin_nombre)} nombres de circuitos...")
    
    # 2. Buscar nombres usando la función robusta de ctos_info
    try:
        mapa_nombres_bd = _buscar_nombres_circuitos(descs_sin_nombre)
    except Exception as e:
        logger.error(f"Error buscando nombres en BD: {e}")
        mapa_nombres_bd = {}
    
    # 3. Aplicar correcciones
    corregidos = 0
    for row in lista_circuitos:
        nombre_actual = row.get('NOMBRECIRCUITO', '')
        if not nombre_actual or nombre_actual == '(Pendiente)' or nombre_actual.startswith('DESC:') or nombre_actual.startswith('COD:'):
            desc = row.get('DESCONECTIVO', '')
            desc_limpio = _limpiar_codigo(desc)
            
            # Intento 1: Nombre desde BD (búsqueda robusta)
            nombre_nuevo = mapa_nombres_bd.get(desc_limpio)
            
            # Intento 2: Quitar prefijo 'H' y buscar de nuevo
            if not nombre_nuevo and desc_limpio.startswith('H'):
                nombre_nuevo = mapa_nombres_bd.get(desc_limpio[1:])
            
            # Intento 3: Agregar prefijo 'H' y buscar
            if not nombre_nuevo and not desc_limpio.startswith('H'):
                nombre_nuevo = mapa_nombres_bd.get(f"H{desc_limpio}")
            
            # Intento 4: Mapa estático (fallback definitivo)
            if not nombre_nuevo:
                nombre_nuevo = get_mapa_nombres_13().get(desc_limpio)
            if not nombre_nuevo and desc_limpio.startswith('H'):
                nombre_nuevo = get_mapa_nombres_13().get(desc_limpio[1:])
            if not nombre_nuevo and not desc_limpio.startswith('H'):
                nombre_nuevo = get_mapa_nombres_13().get(f"H{desc_limpio}")
           
            # Si encontramos nombre, actualizar
            if nombre_nuevo:
                row['NOMBRECIRCUITO'] = nombre_nuevo
                corregidos += 1
                logger.debug(f"  ✓ {desc} → {nombre_nuevo}")
            else:
                # Último recurso: usar el código limpio como nombre
                row['NOMBRECIRCUITO'] = f"Circuito {desc}"
                logger.debug(f"  ⚠ {desc} → Sin nombre encontrado, usando código")
    
    logger.info(f"✅ Nombres corregidos: {corregidos}/{len(descs_sin_nombre)}")
    return lista_circuitos


# =========================================================================
# 2. FUNCIONES DE ENVÍO
# =========================================================================

# =========================================================================
# FUNCIÓN: ENVIAR RESUMEN APAGÓN PROFESIONAL
# =========================================================================
def enviar_resumen_apagon():
    """
    Genera y envía por correo el Resumen Apagón Profesional con:
    - KPIs destacados (circuitos con/sin corriente, clientes afectados)
    - Tabla completa de todos los circuitos 13kV
    - Lógica de herencia 33kV -> 13kV
    - Cálculo de duración y uptime
    """
    try:
        unique_id = uuid.uuid4().hex[:6]
        logger.info(f"⚡ Iniciando envío Resumen Apagón Profesional [ID:{unique_id}]...")
        
        fecha_actual = datetime.now()
        
        # =====================================================================
        # 1. PREPARACIÓN DE DATOS ESTÁTICOS
        # =====================================================================
        codigos_estaticos_13 = set()
        mapa_datos_estaticos = {}
        for item in get_circuitos_13():
            cod = str(item.get('codigo', '')).strip().upper()
            if cod:
                cod_limpio = _limpiar_codigo(cod)
                codigos_estaticos_13.add(cod_limpio)
                mapa_datos_estaticos[cod_limpio] = {
                    'nombre': item.get('circuito'),
                    'municipio': item.get('municipio')
                }
                if cod_limpio.startswith('H') and len(cod_limpio) > 1:
                    mapa_datos_estaticos[cod_limpio[1:]] = mapa_datos_estaticos[cod_limpio]
        
        # =====================================================================
        # 2. OBTENER CLIENTES REALES
        # =====================================================================
        mapa_clientes = _obtener_clientes_subsistema_v2(list(codigos_estaticos_13))
        
        # =====================================================================
        # 3. CONSULTA DE EVENTOS Y HERENCIA
        # =====================================================================
        from collections import defaultdict
        eventos_por_desc = defaultdict(list)
        
        try:
            codigos_a_buscar = set(codigos_estaticos_13)
            for padre in get_herencia_manual().keys():
                codigos_a_buscar.add(_limpiar_codigo(padre))
            
            codigos_sql = ",".join([f"'{c}'" for c in codigos_a_buscar])
            query_eventos = f"""
            SELECT Desconectivo, HoraFecha, Accion
            FROM dbo.manipulaciones WITH (NOLOCK)
            WHERE Desconectivo IN ({codigos_sql})
            AND Accion IN (1, 2)
            AND (Anulada IS NULL OR Anulada = 0)
            AND HoraFecha >= DATEADD(day, -7, GETDATE())
            ORDER BY Desconectivo, HoraFecha ASC
            """
            res_eventos = execute_query('sigere', query_eventos)
            for row in res_eventos:
                desc = _limpiar_codigo(str(row.get('Desconectivo', '')).upper())
                if desc:
                    eventos_por_desc[desc].append(row)
        except Exception as e:
            logger.error(f"Error consultando eventos: {e}")
        
        # Aplicar herencia 33kV -> 13kV
        for padre_raw, lista_hijos in get_herencia_manual().items():
            padre_limpio = _limpiar_codigo(str(padre_raw))
            if padre_limpio in eventos_por_desc:
                eventos_padre = eventos_por_desc[padre_limpio]
                for hijo_raw in lista_hijos:
                    hijo_limpio = _limpiar_codigo(str(hijo_raw))
                    if hijo_limpio in codigos_estaticos_13:
                        for ev in eventos_padre:
                            ev_copy = ev.copy()
                            ev_copy['heredado_de'] = padre_limpio
                            eventos_por_desc[hijo_limpio].append(ev_copy)
        
        # =====================================================================
        # 4. PROCESAMIENTO DE ESTADO
        # =====================================================================
        tabla_final = []
        now = datetime.now()
        
        acumuladores = {
            'total_circuitos': 0,
            'sin_corriente_count': 0,
            'con_corriente_count': 0,
            'clientes_sin_corriente': 0,
            'clientes_con_corriente': 0,
            'tiempo_sin_total_seg': 0,
            'tiempo_con_total_seg': 0,
            'max_sin': {'seg': 0, 'fila': None},
            'max_uptime': {'seg': 0, 'fila': None}
        }
        
        for cod_limpio in codigos_estaticos_13:
            info_base = mapa_datos_estaticos.get(cod_limpio)
            if not info_base:
                continue
            
            eventos = eventos_por_desc.get(cod_limpio, [])
            clientes_val = mapa_clientes.get(cod_limpio, 0)
            
            fila = {
                'codigo': cod_limpio,
                'interruptor': info_base['nombre'],
                'municipio': info_base['municipio'],
                'clientes': clientes_val,
                'fecha_apertura': '',
                'hora_apertura': '',
                'fecha_cierre': '',
                'hora_cierre': '',
                'duracion_str': '00:00:00',
                'duracion_segundos': 0,
                'uptime_str': '00:00:00',
                'uptime_segundos': 0,
                'estado': '🟡 Sin Datos',
                'estado_class': 'badge-secondary',
                'clase_fila': 'table-light'
            }
            
            eventos.sort(key=lambda x: x['HoraFecha'])
            ultima_apertura = None
            ultimo_cierre = None
            
            for ev in reversed(eventos):
                if ev.get('Accion') == 1:
                    ultima_apertura = ev['HoraFecha']
                    break
            
            if ultima_apertura:
                for ev in eventos:
                    if ev.get('Accion') == 2 and ev['HoraFecha'] > ultima_apertura:
                        ultimo_cierre = ev['HoraFecha']
                        break
            
            if ultima_apertura:
                fila['fecha_apertura'] = ultima_apertura.strftime('%d/%m/%Y')
                fila['hora_apertura'] = ultima_apertura.strftime('%H:%M:%S')
                
                if ultimo_cierre:
                    # CON CORRIENTE
                    fila['fecha_cierre'] = ultimo_cierre.strftime('%d/%m/%Y')
                    fila['hora_cierre'] = ultimo_cierre.strftime('%H:%M:%S')
                    
                    delta = ultimo_cierre - ultima_apertura
                    duracion_seg = int(delta.total_seconds())
                    h, m, s = duracion_seg // 3600, (duracion_seg % 3600) // 60, duracion_seg % 60
                    fila['duracion_str'] = f"{h:02d}:{m:02d}:{s:02d}"
                    fila['duracion_segundos'] = duracion_seg
                    
                    delta_uptime = now - ultimo_cierre
                    uptime_seg = int(delta_uptime.total_seconds())
                    uh, um, us = uptime_seg // 3600, (uptime_seg % 3600) // 60, uptime_seg % 60
                    fila['uptime_str'] = f"{uh:02d}:{um:02d}:{us:02d}"
                    fila['uptime_segundos'] = uptime_seg
                    
                    fila['estado'] = '✅ Con Corriente'
                    fila['estado_class'] = 'badge-success'
                    fila['clase_fila'] = 'table-success'
                    
                    acumuladores['con_corriente_count'] += 1
                    acumuladores['clientes_con_corriente'] += clientes_val
                    acumuladores['tiempo_con_total_seg'] += duracion_seg
                    
                    if uptime_seg > acumuladores['max_uptime']['seg']:
                        acumuladores['max_uptime'] = {'seg': uptime_seg, 'fila': fila}
                else:
                    # SIN CORRIENTE
                    delta = now - ultima_apertura
                    duracion_seg = int(delta.total_seconds())
                    h, m, s = duracion_seg // 3600, (duracion_seg % 3600) // 60, duracion_seg % 60
                    fila['duracion_str'] = f"{h:02d}:{m:02d}:{s:02d}"
                    fila['duracion_segundos'] = duracion_seg
                    
                    fila['estado'] = '⚠️ Sin Corriente'
                    fila['estado_class'] = 'badge-danger'
                    fila['clase_fila'] = 'table-danger'
                    
                    acumuladores['sin_corriente_count'] += 1
                    acumuladores['clientes_sin_corriente'] += clientes_val
                    acumuladores['tiempo_sin_total_seg'] += duracion_seg
                    
                    if duracion_seg > acumuladores['max_sin']['seg']:
                        acumuladores['max_sin'] = {'seg': duracion_seg, 'fila': fila}
            
            acumuladores['total_circuitos'] += 1
            tabla_final.append(fila)
        
        # Ordenar: Sin corriente primero, luego por duración descendente
        tabla_final.sort(key=lambda x: (
            0 if 'Sin Corriente' in x['estado'] else 1,
            -x['duracion_segundos']
        ))
        
        # Cálculos finales
        def format_hms(seg):
            h, rem = divmod(seg, 3600)
            m, s = divmod(rem, 60)
            return f"{h:02d}:{m:02d}:{s:02d}"
        
        avg_sin = acumuladores['tiempo_sin_total_seg'] // acumuladores['sin_corriente_count'] if acumuladores['sin_corriente_count'] > 0 else 0
        avg_con = acumuladores['tiempo_con_total_seg'] // acumuladores['con_corriente_count'] if acumuladores['con_corriente_count'] > 0 else 0
        
        # =====================================================================
        # 5. GENERAR HTML PARA CORREO
        # =====================================================================
        # Separar circuitos por estado para mostrar primero los críticos
        sin_corriente = [f for f in tabla_final if 'Sin Corriente' in f['estado']]
        con_corriente = [f for f in tabla_final if 'Con Corriente' in f['estado']]
        sin_datos = [f for f in tabla_final if 'Sin Datos' in f['estado']]
        
        html_content = f"""
        <!DOCTYPE html>
        <html xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:w="urn:schemas-microsoft-com:office:word" xmlns="http://www.w3.org/TR/REC-html40">
        <head>
            <meta charset="utf-8">
            <title>Resumen Apagón Profesional</title>
        </head>
        <body style="font-family: 'Segoe UI', Tahoma, sans-serif; font-size: 12px; color: #dc2626; margin: 20px; background: #f5f5f5;">
            <div style="max-width: 1200px; margin: 0 auto; background: white; border-radius: 8px; overflow: hidden; box-shadow: 0 2px 8px rgba(0,0,0,0.1);">
                
                <!-- ENCABEZADO -->
                <div style="background: linear-gradient(135deg, #1e3a8a 0%, #2563eb 100%); padding: 25px; color: black;">
                    <h1 style="margin: 0; font-size: 22px; font-weight: 800;">
                        ⚡ Resumen Apagón Profesional
                    </h1>
                    <p style="margin: 8px 0 0 0; font-size: 13px; opacity: 0.9;">
                        Monitoreo en tiempo real de circuitos 13kV y afectación a clientes
                    </p>
                    <p style="margin: 5px 0 0 0; font-size: 11px; opacity: 0.75;">
                        📅 Generado: {fecha_actual.strftime('%d/%m/%Y %H:%M:%S')} | ID: {unique_id}
                    </p>
                </div>
                
                <!-- KPIs PRINCIPALES -->
                <div style="padding: 20px; background: #f8fafc; border-bottom: 1px solid #e5e7eb;">
                    <table style="width: 100%; border-collapse: collapse;">
                        <tr>
                            <td style="width: 20%; text-align: center; padding: 10px; border-right: 1px solid #e5e7eb;">
                                <div style="font-size: 24px; font-weight: 900; color: #1e40af;">{acumuladores['total_circuitos']}</div>
                                <div style="font-size: 10px; color: #6b7280; text-transform: uppercase; font-weight: 600;">Total Circuitos</div>
                            </td>
                            <td style="width: 20%; text-align: center; padding: 10px; border-right: 1px solid #e5e7eb;">
                                <div style="font-size: 24px; font-weight: 900; color: #059669;">{acumuladores['con_corriente_count']}</div>
                                <div style="font-size: 10px; color: #6b7280; text-transform: uppercase; font-weight: 600;">✅ Con Corriente</div>
                            </td>
                            <td style="width: 20%; text-align: center; padding: 10px; border-right: 1px solid #e5e7eb;">
                                <div style="font-size: 24px; font-weight: 900; color: #dc2626;">{acumuladores['sin_corriente_count']}</div>
                                <div style="font-size: 10px; color: #6b7280; text-transform: uppercase; font-weight: 600;">⚠️ Sin Corriente</div>
                            </td>
                            <td style="width: 20%; text-align: center; padding: 10px; border-right: 1px solid #e5e7eb;">
                                <div style="font-size: 24px; font-weight: 900; color: #dc2626;">{acumuladores['clientes_sin_corriente']:,}</div>
                                <div style="font-size: 10px; color: #6b7280; text-transform: uppercase; font-weight: 600;">Clientes Afectados</div>
                            </td>
                            <td style="width: 20%; text-align: center; padding: 10px;">
                                <div style="font-size: 24px; font-weight: 900; color: #059669;">{acumuladores['clientes_con_corriente']:,}</div>
                                <div style="font-size: 10px; color: #6b7280; text-transform: uppercase; font-weight: 600;">Clientes OK</div>
                            </td>
                        </tr>
                    </table>
                </div>
                
                <!-- PROMEDIOS -->
                <div style="padding: 15px 20px; background: #eff6ff; border-bottom: 1px solid #e5e7eb;">
                    <table style="width: 100%; border-collapse: collapse;">
                        <tr>
                            <td style="text-align: center; padding: 8px;">
                                <strong style="color: #1e40af;">Promedio Sin Corriente:</strong> 
                                <span style="font-family: monospace; font-weight: 700; color: #dc2626;">{format_hms(avg_sin)}</span>
                            </td>
                            <td style="text-align: center; padding: 8px;">
                                <strong style="color: #1e40af;">Promedio Con Corriente:</strong> 
                                <span style="font-family: monospace; font-weight: 700; color: #059669;">{format_hms(avg_con)}</span>
                            </td>
                            <td style="text-align: center; padding: 8px;">
                                <strong style="color: #1e40af;">Máx Sin Corriente:</strong> 
                                <span style="font-family: monospace; font-weight: 700; color: #dc2626;">
                                    {acumuladores['max_sin']['fila']['interruptor'] if acumuladores['max_sin']['fila'] else '---'} 
                                    ({format_hms(acumuladores['max_sin']['seg'])})
                                </span>
                            </td>
                            <td style="text-align: center; padding: 8px;">
                                <strong style="color: #1e40af;">Máx Uptime:</strong> 
                                <span style="font-family: monospace; font-weight: 700; color: #059669;">
                                    {acumuladores['max_uptime']['fila']['interruptor'] if acumuladores['max_uptime']['fila'] else '---'} 
                                    ({format_hms(acumuladores['max_uptime']['seg'])})
                                </span>
                            </td>
                        </tr>
                    </table>
                </div>
        """
        
        # =====================================================================
        # TABLA: CIRCUITOS SIN CORRIENTE (CRÍTICOS)
        # =====================================================================
        if sin_corriente:
            html_content += f"""
                <div style="padding: 20px;">
                    <h2 style="color: #dc2626; font-size: 16px; margin: 0 0 12px 0; border-left: 4px solid #dc2626; padding-left: 10px;">
                        ⚠️ Circuitos SIN Corriente ({len(sin_corriente)})
                    </h2>
                    <table style="width: 100%; border-collapse: collapse; font-size: 11px;">
                        <thead>
                            <tr style="background: #fee2e2;">
                                <th style="padding: 8px; text-align: left; border: 1px solid #fecaca; font-weight: 700;">Código</th>
                                <th style="padding: 8px; text-align: left; border: 1px solid #fecaca; font-weight: 700;">Circuito</th>
                                <th style="padding: 8px; text-align: left; border: 1px solid #fecaca; font-weight: 700;">Municipio</th>
                                <th style="padding: 8px; text-align: center; border: 1px solid #fecaca; font-weight: 700;">Clientes</th>
                                <th style="padding: 8px; text-align: center; border: 1px solid #fecaca; font-weight: 700;">Apertura</th>
                                <th style="padding: 8px; text-align: center; border: 1px solid #fecaca; font-weight: 700;">Tiempo Sin Servicio</th>
                            </tr>
                        </thead>
                        <tbody>
            """
            for fila in sin_corriente:
                html_content += f"""
                            <tr style="background: #fef2f2;">
                                <td style="padding: 6px 8px; border: 1px solid #fecaca; font-family: monospace; font-weight: 700; color: #991b1b;">{fila['codigo']}</td>
                                <td style="padding: 6px 8px; border: 1px solid #fecaca; font-weight: 600;">{fila['interruptor']}</td>
                                <td style="padding: 6px 8px; border: 1px solid #fecaca;">{fila['municipio']}</td>
                                <td style="padding: 6px 8px; border: 1px solid #fecaca; text-align: center; font-weight: 700;">{fila['clientes']:,}</td>
                                <td style="padding: 6px 8px; border: 1px solid #fecaca; text-align: center; font-family: monospace;">{fila['fecha_apertura']}<br><small>{fila['hora_apertura']}</small></td>
                                <td style="padding: 6px 8px; border: 1px solid #fecaca; text-align: center; font-family: monospace; font-weight: 900; color: #dc2626; font-size: 13px;">{fila['duracion_str']}</td>
                            </tr>
                """
            html_content += """
                        </tbody>
                    </table>
                </div>
            """
        
        # =====================================================================
        # TABLA: CIRCUITOS CON CORRIENTE (TOP 20 POR UPTIME)
        # =====================================================================
        con_corriente_sorted = sorted(con_corriente, key=lambda x: -x['uptime_segundos'])
        top_con = con_corriente_sorted[:20]
        
        if top_con:
            html_content += f"""
                <div style="padding: 20px; background: #f8fafc;">
                    <h2 style="color: #059669; font-size: 16px; margin: 0 0 12px 0; border-left: 4px solid #059669; padding-left: 10px;">
                        ✅ Circuitos CON Corriente - Top 20 por Uptime ({len(con_corriente)} total)
                    </h2>
                    <table style="width: 100%; border-collapse: collapse; font-size: 11px;">
                        <thead>
                            <tr style="background: #d1fae5;">
                                <th style="padding: 8px; text-align: left; border: 1px solid #a7f3d0; font-weight: 700;">Código</th>
                                <th style="padding: 8px; text-align: left; border: 1px solid #a7f3d0; font-weight: 700;">Circuito</th>
                                <th style="padding: 8px; text-align: left; border: 1px solid #a7f3d0; font-weight: 700;">Municipio</th>
                                <th style="padding: 8px; text-align: center; border: 1px solid #a7f3d0; font-weight: 700;">Clientes</th>
                                <th style="padding: 8px; text-align: center; border: 1px solid #a7f3d0; font-weight: 700;">Restaurado</th>
                                <th style="padding: 8px; text-align: center; border: 1px solid #a7f3d0; font-weight: 700;">Uptime</th>
                            </tr>
                        </thead>
                        <tbody>
            """
            for fila in top_con:
                html_content += f"""
                            <tr style="background: #ecfdf5;">
                                <td style="padding: 6px 8px; border: 1px solid #a7f3d0; font-family: monospace; font-weight: 700; color: #065f46;">{fila['codigo']}</td>
                                <td style="padding: 6px 8px; border: 1px solid #a7f3d0; font-weight: 600;">{fila['interruptor']}</td>
                                <td style="padding: 6px 8px; border: 1px solid #a7f3d0;">{fila['municipio']}</td>
                                <td style="padding: 6px 8px; border: 1px solid #a7f3d0; text-align: center; font-weight: 700;">{fila['clientes']:,}</td>
                                <td style="padding: 6px 8px; border: 1px solid #a7f3d0; text-align: center; font-family: monospace;">{fila['fecha_cierre']}<br><small>{fila['hora_cierre']}</small></td>
                                <td style="padding: 6px 8px; border: 1px solid #a7f3d0; text-align: center; font-family: monospace; font-weight: 900; color: #059669; font-size: 13px;">{fila['uptime_str']}</td>
                            </tr>
                """
            html_content += """
                        </tbody>
                    </table>
                </div>
            """
        
        # =====================================================================
        # PIE DE PÁGINA
        # =====================================================================
        html_content += f"""
                <div style="padding: 15px 20px; background: #1f2937; color: #9ca3af; font-size: 10px; text-align: center;">
                    <p style="margin: 0;">
                        ⚡ <strong>SIGERE - UNE Holguín</strong> | Sistema de Monitoreo en Tiempo Real
                    </p>
                    <p style="margin: 5px 0 0 0; opacity: 0.7;">
                        Este reporte se envía automáticamente 5 veces al día (8AM, 10AM, 1PM, 4PM, 9PM)
                    </p>
                </div>
            </div>
        </body>
        </html>
        """
        
        # =====================================================================
        # 6. ENVÍO DEL CORREO
        # =====================================================================
        doc_filename = f"Resumen_Apagon_{fecha_actual.strftime('%Y%m%d_%H%M')}.doc"
        subject = f"⚡ Resumen Apagón - {fecha_actual.strftime('%d/%m %H:%M')} | {acumuladores['sin_corriente_count']} sin luz | {acumuladores['clientes_sin_corriente']:,} clientes [ID:{unique_id}]"
        
        recipient_list = [email.strip() for email in os.environ.get('EMAIL_RECIPIENTS_CUADRO', '').split(',') if email.strip()]
        
        logger.info(f"📤 Enviando Resumen Apagón a: {recipient_list}")
        logger.info(f"   📊 Stats: {acumuladores['con_corriente_count']} con luz | {acumuladores['sin_corriente_count']} sin luz | {acumuladores['clientes_sin_corriente']:,} clientes afectados")
        
        if recipient_list:
            # Detectamos si la variable de bytes se llama doc_bytes o es el html_content
            adjunto_bytes = doc_bytes if 'doc_bytes' in locals() else html_content.encode('utf-8')
        
            num_sent = enviar_correo_smtp(
                subject=subject,
                html_content=html_content,
                recipient_list=recipient_list,
                doc_filename=doc_filename,
                doc_bytes=adjunto_bytes
            )
            logger.info(f"✅ Resumen Apagón enviado. (Servidor: {num_sent})")
        else:
            logger.warning("⚠️ No hay destinatarios para RESUMEN APAGÓN.")
            
    except Exception as e:
        logger.error(f"❌ Error en tarea Resumen Apagón: {e}")
        import traceback
        logger.error(traceback.format_exc())

# =============================================================================
# FUNCIÓN enviar_cuadro_mando (SIN CAMBIOS - Ya funciona bien)
# =============================================================================
def enviar_cuadro_mando():
    try:
        logger.info("📊 Ejecutando tarea: Cuadro de Mando Diario...")
        
        fecha_reporte_str = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')
        fecha_actual_str = datetime.now().strftime('%d/%m/%Y %H:%M')
        
        data, total, labels, clientes, tiempos, circuitos = _obtener_datos_cuadro_mando(fecha_reporte_str)
        
        def fmt(num):
            try:
                return f"{int(num):,}"
            except:
                return str(num)

        html_content = f"""
        <!DOCTYPE html>
        <html xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:w="urn:schemas-microsoft-com:office:word" xmlns="http://www.w3.org/TR/REC-html40">
        <head>
            <meta charset="utf-8">
            <title>Cuadro de Mando</title>
        </head>
        <body style="font-family: 'Segoe UI', Tahoma, sans-serif; font-size: 12px; color: #333; margin: 20px;">
            <h2 style="color: #1e40af; text-align: center; border-bottom: 2px solid #1e40af; padding-bottom: 10px;">
                📊 Cuadro de Mando - Circuitos 13kV
            </h2>
            <p style="text-align: center; font-size: 11px; color: #555;">
                <strong>Fecha del Informe:</strong> {fecha_reporte_str} &nbsp;|&nbsp; 
                <strong>Generado:</strong> {fecha_actual_str}
            </p>
            
            <h3 style="color: #333; margin-top: 20px; border-left: 4px solid #1e40af; padding-left: 10px;">Resumen Provincial</h3>
            <table border="1" cellpadding="8" cellspacing="0" style="border-collapse: collapse; width: 100%; margin-top: 10px; border: 1px solid #999;">
                <tr>
                    <th style="background-color: #f0f0f0; border: 1px solid #999; padding: 8px; text-align: center;">Total Población</th>
                    <th style="background-color: #f0f0f0; border: 1px solid #999; padding: 8px; text-align: center;">Total Clientes</th>
                    <th style="background-color: #f0f0f0; border: 1px solid #999; padding: 8px; text-align: center;">Clientes Afectados</th>
                    <th style="background-color: #f0f0f0; border: 1px solid #999; padding: 8px; text-align: center;">Circuitos Afectados</th>
                </tr>
                <tr>
                    <td style="border: 1px solid #999; padding: 8px; text-align: center;">{fmt(total.get('pob', 0))}</td>
                    <td style="border: 1px solid #999; padding: 8px; text-align: center;">{fmt(total.get('cli', 0))}</td>
                    <td style="border: 1px solid #999; padding: 8px; text-align: center; color: #dc2626; font-weight: bold;">{fmt(total.get('cli_af', 0))}</td>
                    <td style="border: 1px solid #999; padding: 8px; text-align: center; color: #dc2626; font-weight: bold;">{total.get('cir_af', 0)}</td>
                </tr>
                <tr>
                    <th style="background-color: #f0f0f0; border: 1px solid #999; padding: 8px; text-align: center;">Tiempo Promedio</th>
                    <th style="background-color: #f0f0f0; border: 1px solid #999; padding: 8px; text-align: center;">Circuitos Totales</th>
                    <th style="background-color: #f0f0f0; border: 1px solid #999; padding: 8px; text-align: center;">Eventos Rescatados</th>
                    <th style="background-color: #f0f0f0; border: 1px solid #999; padding: 8px; text-align: center;">No Identificados</th>
                </tr>
                <tr>
                    <td style="border: 1px solid #999; padding: 8px; text-align: center;">{total.get('tiempo_str', '00:00')}</td>
                    <td style="border: 1px solid #999; padding: 8px; text-align: center;">{total.get('cant_circuitos_total', 0)}</td>
                    <td style="border: 1px solid #999; padding: 8px; text-align: center;">{total.get('rescatados_nivel5', 0)}</td>
                    <td style="border: 1px solid #999; padding: 8px; text-align: center;">{total.get('no_identificados_final', 0)}</td>
                </tr>
            </table>

            <h3 style="color: #333; margin-top: 30px; border-left: 4px solid #1e40af; padding-left: 10px;">📋 Resumen General por Municipio</h3>
            <table border="1" cellpadding="8" cellspacing="0" style="border-collapse: collapse; width: 100%; margin-top: 10px; border: 1px solid #999; font-size: 11px;">
                <thead>
                    <tr>
                        <th style="background-color: #f0f0f0; border: 1px solid #999; padding: 8px; text-align: left;">Municipio</th>
                        <th style="background-color: #f0f0f0; border: 1px solid #999; padding: 8px; text-align: center;">Población</th>
                        <th style="background-color: #f0f0f0; border: 1px solid #999; padding: 8px; text-align: center;">CP</th>
                        <th style="background-color: #f0f0f0; border: 1px solid #999; padding: 8px; text-align: center;">Circ</th>
                        <th style="background-color: #f0f0f0; border: 1px solid #999; padding: 8px; text-align: center;">Clientes</th>
                        <th style="background-color: #f0f0f0; border: 1px solid #999; padding: 8px; text-align: center;">Cli. Afectados</th>
                        <th style="background-color: #f0f0f0; border: 1px solid #999; padding: 8px; text-align: center;">Circuitos</th>
                        <th style="background-color: #f0f0f0; border: 1px solid #999; padding: 8px; text-align: center;">Circ. Afectados</th>
                        <th style="background-color: #f0f0f0; border: 1px solid #999; padding: 8px; text-align: center;">Tiempo Promedio</th>
                    </tr>
                </thead>
                <tbody>
        """
        
        if data:
            for row in data:
                municipio = row.get('municipio', 'Desconocido')
                poblacion = row.get('poblacion', 0) 
                cp = row.get('cp', 0)
                circ = row.get('circ', 0)
                clientes = row.get('clientes', 0)
                cli_afectados = row.get('clientes_afectados', 0)
                cant_circuitos = row.get('cantidad_circuitos', 0)
                circ_afectados = row.get('circuitos_afectados', 0)
                tiempo = row.get('tiempo', '00:00')

                html_content += f"""
                    <tr>
                        <td style="border: 1px solid #999; padding: 8px; text-align: left;"><strong>{municipio}</strong></td>
                        <td style="border: 1px solid #999; padding: 8px; text-align: center;">{fmt(poblacion)}</td>
                        <td style="border: 1px solid #999; padding: 8px; text-align: center;">{cp}</td>
                        <td style="border: 1px solid #999; padding: 8px; text-align: center;">{circ}</td>
                        <td style="border: 1px solid #999; padding: 8px; text-align: center;">{fmt(clientes)}</td>
                        <td style="border: 1px solid #999; padding: 8px; text-align: center; color: #dc2626; font-weight: bold;">{fmt(cli_afectados)}</td>
                        <td style="border: 1px solid #999; padding: 8px; text-align: center;">{cant_circuitos}</td>
                        <td style="border: 1px solid #999; padding: 8px; text-align: center; color: #dc2626; font-weight: bold;">{circ_afectados}</td>
                        <td style="border: 1px solid #999; padding: 8px; text-align: center;">{tiempo}</td>
                    </tr>
                """
        
        html_content += f"""
                </tbody>
                <tfoot>
                    <tr style="background-color: #e0e0e0; font-weight: bold;">
                        <td style="border: 1px solid #999; padding: 8px; text-align: left;">TOTAL PROVINCIA</td>
                        <td style="border: 1px solid #999; padding: 8px; text-align: center;">{fmt(total.get('pob', 0))}</td>
                        <td style="border: 1px solid #999; padding: 8px; text-align: center;">{total.get('cant', 0)}</td>
                        <td style="border: 1px solid #999; padding: 8px; text-align: center;">{total.get('cant', 0)}</td>
                        <td style="border: 1px solid #999; padding: 8px; text-align: center;">{fmt(total.get('cli', 0))}</td>
                        <td style="border: 1px solid #999; padding: 8px; text-align: center; color: #dc2626;">{fmt(total.get('cli_af', 0))}</td>
                        <td style="border: 1px solid #999; padding: 8px; text-align: center;">{total.get('cant_circuitos_total', 0)}</td>
                        <td style="border: 1px solid #999; padding: 8px; text-align: center; color: #dc2626;">{total.get('cir_af', 0)}</td>
                        <td style="border: 1px solid #999; padding: 8px; text-align: center;">{total.get('tiempo_str', '00:00')}</td>
                    </tr>
                </tfoot>
            </table>
            
            <div style="margin-top: 30px; font-size: 10px; color: #666; text-align: center; border-top: 1px solid #ddd; padding-top: 10px;">
                Generado automáticamente por ElectroVisión Holguín - Sistema de Monitoreo SIGERE
            </div>
        </body>
        </html>
        """
        
        doc_filename = f"Cuadro_Mando_{fecha_reporte_str}.doc"
        unique_id = uuid.uuid4().hex[:6]
        subject = f"📊 Reporte Cuadro de Mando - {fecha_reporte_str} [ID:{unique_id}]"
        
        recipient_list = [email.strip() for email in os.environ.get('EMAIL_RECIPIENTS_CUADRO', '').split(',') if email.strip()]
        
        logger.info(f"📤 Enviando Cuadro de Mando a: {recipient_list}")

        if recipient_list:
            # Detectamos si la variable de bytes se llama doc_bytes o es el html_content
            adjunto_bytes = doc_bytes if 'doc_bytes' in locals() else html_content.encode('utf-8')
        
            num_sent = enviar_correo_smtp(
                subject=subject,
                html_content=html_content,
                recipient_list=recipient_list,
                doc_filename=doc_filename,
                doc_bytes=adjunto_bytes
            )
        else:
            logger.warning("⚠️ No hay destinatarios para CUADRO DE MANDO.")
            
    except Exception as e:
        logger.error(f"❌ Error en tarea Cuadro de Mando: {e}")
        import traceback
        logger.error(traceback.format_exc())


# =============================================================================
# FUNCIÓN: ENVIAR COMPARATIVO
# =============================================================================
def enviar_comparativo():
    """
    Envía el Reporte Comparativo usando exactamente la misma lógica
    que la página reporte_comparativo_circuitos.

    No modifica views.py.
    """
    try:
        unique_id = uuid.uuid4().hex[:6]
        logger.info(f"⚡ Iniciando envío Reporte Comparativo [ID:{unique_id}]...")

        from collections import defaultdict

        now = datetime.now()

        # =====================================================================
        # 1. MISMA CONSULTA QUE LA PÁGINA
        # =====================================================================
        query_eventos = """
            SELECT 
                m.Desconectivo,
                m.HoraFecha,
                m.Accion
            FROM dbo.BloquesManip b WITH (NOLOCK)
            INNER JOIN dbo.manipulaciones m WITH (NOLOCK) ON b.Id_Bloque = m.Id_Bloque
            WHERE b.Tipo = 13 
              AND m.Accion IN (1, 2) 
              AND CAST(m.HoraFecha AS DATE) >= DATEADD(day, -7, GETDATE())
              AND (m.Anulada IS NULL OR m.Anulada = 0)
              AND m.Desconectivo NOT LIKE 'MB%%'
            ORDER BY m.Desconectivo, m.HoraFecha ASC
        """

        try:
            eventos_raw = execute_with_retry('sigere', query_eventos)
        except Exception as e:
            logger.warning(f"⚠️ execute_with_retry falló, usando execute_query normal: {e}")
            eventos_raw = execute_query('sigere', query_eventos)

        # =====================================================================
        # 2. AGRUPAR EVENTOS POR DESCONECTIVO
        # =====================================================================
        desc_eventos = defaultdict(list)

        for row in eventos_raw:
            desc = row.get('Desconectivo')
            if not desc:
                continue

            desc_eventos[desc].append({
                'fecha': row.get('HoraFecha'),
                'accion': row.get('Accion')
            })

        abiertos_lista = []
        cerrados_lista = []
        todos_desconectivos = set()

        # =====================================================================
        # 3. PROCESAR ABIERTOS Y CERRADOS IGUAL QUE LA PÁGINA
        # =====================================================================
        for desc, lista_ev in desc_eventos.items():
            if not lista_ev:
                continue

            todos_desconectivos.add(desc)

            ultimo_evento = lista_ev[-1]
            es_abierto = (ultimo_evento['accion'] == 1)

            fecha_a1 = None
            fecha_a2 = None

            for ev in reversed(lista_ev):
                if ev['accion'] == 1 and fecha_a1 is None:
                    fecha_a1 = ev['fecha']
                elif ev['accion'] == 2 and fecha_a2 is None:
                    fecha_a2 = ev['fecha']

                if fecha_a1 and fecha_a2:
                    break

            if fecha_a1 is None and es_abierto:
                fecha_a1 = ultimo_evento['fecha']

            if fecha_a1 is None:
                continue

            minutos_cont = 0
            minutos_serv = 0
            tiempo_str = "---"
            servicio_str = "---"
            cont_str = "---"
            color = 'bg-secondary'

            if fecha_a1 and fecha_a2:
                delta = fecha_a2 - fecha_a1
                minutos_calc = int(delta.total_seconds() / 60)
                tiempo_str = f"{minutos_calc // 60:02d}:{minutos_calc % 60:02d}"

            if fecha_a2:
                delta_serv = now - fecha_a2
                minutos_serv = int(delta_serv.total_seconds() / 60)
                servicio_str = f"{minutos_serv // 60:02d}:{minutos_serv % 60:02d}"

            if fecha_a1:
                delta_cont = now - fecha_a1
                minutos_cont = int(delta_cont.total_seconds() / 60)
                cont_str = f"{minutos_cont // 60:02d}:{minutos_cont % 60:02d}"

                if es_abierto:
                    if minutos_cont >= 1440:
                        color = 'bg-danger'
                    elif minutos_cont >= 240:
                        color = 'bg-warning text-dark'
                    else:
                        color = 'bg-success'

            registro = {
                'DESCONECTIVO': desc,
                'NOMBRECIRCUITO': '(Pendiente)',
                'FECHA_A1': fecha_a1,
                'FECHA_A2': fecha_a2,
                'TIEMPO_CALCULADO': tiempo_str,
                'TIEMPO_SERVICIO': servicio_str,
                'TIEMPO_CONTINUO': cont_str,
                'BADGE_COLOR': color,
                'BADGE_COLOR_SERVICIO': 'bg-danger text-white' if minutos_serv >= 180 else 'bg-secondary',
                'CLIENTES_AFECTADOS': 0,
                'MIN_CONTINUO': minutos_cont,
                'MIN_SERVICIO': minutos_serv,
                'es_abierto': es_abierto
            }

            if es_abierto:
                abiertos_lista.append(registro)
            elif fecha_a2:
                cerrados_lista.append(registro)

        # =====================================================================
        # 4. MISMO FILTRO DE CERRADOS QUE LA PÁGINA
        # =====================================================================
        cerrados_lista = [
            r for r in cerrados_lista
            if r.get('MIN_SERVICIO', 0) <= (3 * 24 * 60)
        ]

        # =====================================================================
        # 5. BUSCAR NOMBRES IGUAL QUE LA PÁGINA
        # =====================================================================
        if todos_desconectivos:
            try:
                mapa_nombres = _buscar_nombres_circuitos(list(todos_desconectivos))

                for lista in [abiertos_lista, cerrados_lista]:
                    for row in lista:
                        desc_limpio = re.sub(r'[^A-Za-z0-9]', '', str(row['DESCONECTIVO']).upper())
                        nombre = mapa_nombres.get(desc_limpio)

                        if nombre:
                            row['NOMBRECIRCUITO'] = nombre
                        else:
                            row['NOMBRECIRCUITO'] = f"DESC: {desc_limpio}"

            except Exception as e:
                logger.error(f"Error buscando nombres en comparativo: {e}")

        # =====================================================================
        # 6. BUSCAR CLIENTES IGUAL QUE LA PÁGINA
        # =====================================================================
        if todos_desconectivos:
            try:
                desconectivos_limpios = list(set([
                    re.sub(r'[^A-Za-z0-9]', '', str(d).upper())
                    for d in todos_desconectivos
                ]))

                mapa_clientes = _obtener_clientes_subsistema_v2(desconectivos_limpios)

                if sum(1 for v in mapa_clientes.values() if v > 0) < len(desconectivos_limpios) * 0.5:
                    mapa_clientes_ap = _obtener_mapa_clientes_ap(desconectivos_limpios)

                    for desc, clientes in mapa_clientes_ap.items():
                        if clientes > 0 and not mapa_clientes.get(desc):
                            mapa_clientes[desc] = clientes

                for lista in [abiertos_lista, cerrados_lista]:
                    for row in lista:
                        desc_limpio = re.sub(r'[^A-Za-z0-9]', '', str(row['DESCONECTIVO']).upper())
                        row['CLIENTES_AFECTADOS'] = mapa_clientes.get(desc_limpio, 0) or 0

            except Exception as e:
                logger.error(f"Error buscando clientes en comparativo: {e}")

        # =====================================================================
        # 7. ORDENAR IGUAL QUE LA PÁGINA
        # =====================================================================
        abiertos_lista.sort(key=lambda x: x.get('MIN_CONTINUO', 0) or 0, reverse=True)
        cerrados_lista.sort(key=lambda x: x.get('MIN_SERVICIO', 0) or 0, reverse=True)

        # =====================================================================
        # 8. ESTADÍSTICAS IGUAL QUE LA PÁGINA
        # =====================================================================
        def _calc_stats(lista, key_time, nombre_top_key='NOMBRECIRCUITO'):
            if not lista:
                return {
                    'total_clientes': 0,
                    'cantidad': 0,
                    'tiempo_promedio_str': '00:00',
                    'tiempo_maximo_str': '00:00',
                    'tiempo_acumulado_hrs': 0,
                    'top_circuito': '---',
                    'chart_data': json.dumps([]),
                    'chart_labels': json.dumps([])
                }

            total_clientes = sum(r.get('CLIENTES_AFECTADOS', 0) or 0 for r in lista)
            cantidad = len(lista)
            tiempos = [r.get(key_time, 0) or 0 for r in lista]
            total_minutos = sum(tiempos)

            if cantidad > 0:
                avg_min = total_minutos / cantidad
                max_min = max(tiempos)
            else:
                avg_min = 0
                max_min = 0

            avg_str = f"{int(avg_min // 60):02d}:{int(avg_min % 60):02d}"
            max_str = f"{int(max_min // 60):02d}:{int(max_min % 60):02d}"

            lista_ordenada = sorted(
                lista,
                key=lambda x: x.get(key_time, 0) or 0,
                reverse=True
            )[:15]

            chart_data = [r.get(key_time, 0) or 0 for r in lista_ordenada]
            chart_labels = [
                r.get(nombre_top_key, 'Desconocido') or 'Desconocido'
                for r in lista_ordenada
            ]

            return {
                'total_clientes': total_clientes,
                'cantidad': cantidad,
                'tiempo_promedio_str': avg_str,
                'tiempo_maximo_str': max_str,
                'tiempo_acumulado_hrs': round(total_minutos / 60, 1),
                'top_circuito': lista_ordenada[0].get(nombre_top_key, '---') if lista_ordenada else '---',
                'chart_data': json.dumps(chart_data),
                'chart_labels': json.dumps(chart_labels)
            }

        stats_abiertos = _calc_stats(abiertos_lista, 'MIN_CONTINUO')
        stats_cerrados = _calc_stats(cerrados_lista, 'MIN_SERVICIO')

        # =====================================================================
        # 9. CONTEXTO IGUAL QUE LA PÁGINA
        # =====================================================================
        context = {
            'title': '📊 Reporte Comparativo: Abiertos vs Cerrados',
            'abiertos': abiertos_lista,
            'cerrados': cerrados_lista,
            'stats_abiertos': stats_abiertos,
            'stats_cerrados': stats_cerrados,
            'total_abiertos': len(abiertos_lista),
            'total_cerrados': len(cerrados_lista),
            'filter_date': 'Abiertos: Últimos 7 días | Cerrados: Últimos 3 días'
        }

        # =====================================================================
        # 10. CUERPO HTML PARA CORREO
        # =====================================================================
        # Generamos un HTML sencillo sin dependencias externas
        def _generar_html_comparativo(context):
            abiertos = context['abiertos']
            cerrados = context['cerrados']
            stats_abiertos = context['stats_abiertos']
            stats_cerrados = context['stats_cerrados']
            total_abiertos = context['total_abiertos']
            total_cerrados = context['total_cerrados']
            fecha_hora = datetime.now().strftime('%d/%m/%Y %H:%M')

            # Construir filas de tablas
            filas_abiertos = ""
            for row in abiertos[:20]:  # limitar a 20 para no sobrecargar
                filas_abiertos += f"""
                <tr>
                    <td>{row.get('DESCONECTIVO', '')}</td>
                    <td>{row.get('NOMBRECIRCUITO', '')}</td>
                    <td>{row.get('FECHA_A1', '')}</td>
                    <td><strong>{row.get('TIEMPO_CONTINUO', '---')}</strong></td>
                    <td style="text-align:right;">{row.get('CLIENTES_AFECTADOS', 0)}</td>
                </tr>
                """

            filas_cerrados = ""
            for row in cerrados[:20]:
                filas_cerrados += f"""
                <tr>
                    <td>{row.get('DESCONECTIVO', '')}</td>
                    <td>{row.get('NOMBRECIRCUITO', '')}</td>
                    <td>{row.get('FECHA_A2', '')}</td>
                    <td><strong>{row.get('TIEMPO_SERVICIO', '---')}</strong></td>
                    <td style="text-align:right;">{row.get('CLIENTES_AFECTADOS', 0)}</td>
                </tr>
                """

            html = f"""
            <!DOCTYPE html>
            <html>
            <head>
                <meta charset="utf-8">
                <title>Reporte Comparativo</title>
                <style>
                    body {{ font-family: 'Segoe UI', Tahoma, sans-serif; font-size: 12px; color: #333; margin: 20px; background: #f5f5f5; }}
                    .container {{ max-width: 1200px; margin: 0 auto; background: white; border-radius: 8px; padding: 20px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }}
                    h1 {{ color: #1e3a8a; font-size: 22px; border-bottom: 2px solid #1e3a8a; padding-bottom: 10px; }}
                    h2 {{ color: #1e40af; font-size: 16px; margin-top: 25px; border-left: 4px solid #1e40af; padding-left: 10px; }}
                    table {{ width: 100%; border-collapse: collapse; font-size: 11px; margin: 10px 0; }}
                    th {{ background: #e2e8f0; padding: 8px; border: 1px solid #cbd5e1; text-align: left; }}
                    td {{ padding: 6px 8px; border: 1px solid #cbd5e1; }}
                    .badge {{ display: inline-block; padding: 3px 10px; border-radius: 12px; font-weight: 700; }}
                    .bg-danger {{ background: #fee2e2; color: #991b1b; }}
                    .bg-warning {{ background: #fef3c7; color: #92400e; }}
                    .bg-success {{ background: #d1fae5; color: #065f46; }}
                    .bg-secondary {{ background: #f1f5f9; color: #475569; }}
                    .stats-grid {{ display: flex; gap: 20px; flex-wrap: wrap; margin: 15px 0; }}
                    .stat-box {{ background: #f8fafc; padding: 12px 20px; border-radius: 8px; border: 1px solid #e2e8f0; flex: 1; min-width: 150px; }}
                    .stat-label {{ font-size: 10px; text-transform: uppercase; color: #64748b; }}
                    .stat-value {{ font-size: 20px; font-weight: 800; color: #1e293b; }}
                    .footer {{ margin-top: 30px; font-size: 10px; color: #94a3b8; text-align: center; border-top: 1px solid #e2e8f0; padding-top: 15px; }}
                </style>
            </head>
            <body>
                <div class="container">
                    <h1>📊 Reporte Comparativo: Abiertos vs Cerrados</h1>
                    <p style="color: #64748b; font-size: 13px;">
                        Generado: {fecha_hora} | Abiertos: últimos 7 días | Cerrados: últimos 3 días
                        <span style="float:right; background:#e2e8f0; padding:3px 12px; border-radius:12px;">ID: {context.get('unique_id', '---')}</span>
                    </p>

                    <!-- Estadísticas rápidas -->
                    <div class="stats-grid">
                        <div class="stat-box">
                            <div class="stat-label">🔴 Abiertos</div>
                            <div class="stat-value" style="color:#dc2626;">{total_abiertos}</div>
                            <div style="font-size:11px; color:#64748b;">Clientes: {stats_abiertos['total_clientes']:,}</div>
                        </div>
                        <div class="stat-box">
                            <div class="stat-label">🟢 Cerrados</div>
                            <div class="stat-value" style="color:#059669;">{total_cerrados}</div>
                            <div style="font-size:11px; color:#64748b;">Clientes: {stats_cerrados['total_clientes']:,}</div>
                        </div>
                        <div class="stat-box">
                            <div class="stat-label">⏱️ Promedio Abiertos</div>
                            <div class="stat-value">{stats_abiertos['tiempo_promedio_str']}</div>
                        </div>
                        <div class="stat-box">
                            <div class="stat-label">⏱️ Promedio Cerrados</div>
                            <div class="stat-value">{stats_cerrados['tiempo_promedio_str']}</div>
                        </div>
                    </div>

                    <h2>🔴 Circuitos Abiertos ({total_abiertos}) – Top 20</h2>
                    <table>
                        <thead>
                            <tr>
                                <th>Desconectivo</th>
                                <th>Circuito</th>
                                <th>Apertura</th>
                                <th>Tiempo sin servicio</th>
                                <th>Clientes</th>
                            </tr>
                        </thead>
                        <tbody>
                            {filas_abiertos if filas_abiertos else '<tr><td colspan="5" style="text-align:center;">No hay circuitos abiertos</td></tr>'}
                        </tbody>
                    </table>

                    <h2>🟢 Circuitos Cerrados ({total_cerrados}) – Top 20</h2>
                    <table>
                        <thead>
                            <tr>
                                <th>Desconectivo</th>
                                <th>Circuito</th>
                                <th>Cierre</th>
                                <th>Tiempo con servicio</th>
                                <th>Clientes</th>
                            </tr>
                        </thead>
                        <tbody>
                            {filas_cerrados if filas_cerrados else '<tr><td colspan="5" style="text-align:center;">No hay circuitos cerrados recientes</td></tr>'}
                        </tbody>
                    </table>

                    <div class="footer">
                        ⚡ SIGERE - UNE Holguín | Reporte generado automáticamente
                    </div>
                </div>
            </body>
            </html>
            """
            return html

        html_content = _generar_html_comparativo(context)

        # =====================================================================
        # 11. ADJUNTO DOC
        # =====================================================================
        doc_filename = f"Reporte_Comparativo_{datetime.now().strftime('%Y-%m-%d_%H%M')}.doc"
        doc_bytes = html_content.encode('utf-8')

        # =====================================================================
        # 12. ENVÍO
        # =====================================================================
        subject = f"⚠ Reporte Comparativo {datetime.now().strftime('%H:%M')} [ID:{unique_id}]"

        recipient_list = [
            email.strip()
            for email in os.environ.get('EMAIL_RECIPIENTS_COMPARATIVO', '').split(',')
            if email.strip()
        ]

        logger.info(
            f"📧 Enviando Comparativo a: {recipient_list} "
            f"(Abiertos: {len(abiertos_lista)}, Cerrados: {len(cerrados_lista)})"
        )

        if recipient_list:
            adjunto_bytes = html_content.encode('utf-8')
            num_sent = enviar_correo_smtp(
                subject=subject,
                html_content=html_content,
                recipient_list=recipient_list,
                doc_filename=doc_filename,
                doc_bytes=adjunto_bytes
            )
            logger.info(f"✅ Tarea completada. Server reportó: {num_sent} envío(s).")
        else:
            logger.warning("⚠️ No hay destinatarios para EMAIL_RECIPIENTS_COMPARATIVO.")

    except Exception as e:
        logger.error(f"❌ Error en tarea Comparativo: {e}")
        logger.error(traceback.format_exc())


# =============================================================================
# FUNCIÓN enviar_tiempo_continua (SIN CAMBIOS)
# =============================================================================
def enviar_tiempo_continua(): 
    try:
        unique_id = uuid.uuid4().hex[:6]
        logger.info(f"⏱️ Iniciando envío Tiempo Continua Ctos 13 [ID:{unique_id}]...")
        
        fecha_reporte_dt = datetime.now().date() - timedelta(days=1)
        fecha_reporte_str = fecha_reporte_dt.strftime('%Y-%m-%d')
        fecha_hoy_str = datetime.now().strftime('%d/%m/%Y %H:%M')

        datos, promedios = _obtener_datos_tiempo_continua(fecha_reporte_dt)
        
        html_content = f"""
        <!DOCTYPE html>
        <html xmlns:o='urn:schemas-microsoft-com:office:office' xmlns:w='urn:schemas-microsoft-com:office:word' xmlns='http://www.w3.org/TR/REC-html40'>
        <head>
            <meta charset="utf-8">
            <title>Tiempo Continuo Ctos 13</title>
        </head>
        <body style="font-family: 'Calibri', 'Arial', sans-serif; font-size: 11pt; color: #333;">
            <h2 style="color: #0d6efd; margin-bottom: 5px;">⏱️ Tiempo Continuo Ctos 13</h2>
            <p style="font-size: 10pt; color: #666; margin-top: 0;">Fecha del reporte: {fecha_reporte_str} | Generado por ElectroVisión Holguín - Sistema de Monitoreo SIGERE</p>
            
            <table border="1" cellpadding="10" cellspacing="0" style="border-collapse: collapse; width: 100%; margin-top: 20px; border: 1px solid #dee2e6;">
                <thead>
                    <tr>
                        <th style="background-color: #f8f9fa; border: 1px solid #dee2e6; padding: 10px; text-align: center; font-weight: bold; color: #495057;">Desconectivo</th>
                        <th style="background-color: #f8f9fa; border: 1px solid #dee2e6; padding: 10px; text-align: center; font-weight: bold; color: #495057;">Circuito</th>
                        <th style="background-color: #f8f9fa; border: 1px solid #dee2e6; padding: 10px; text-align: center; font-weight: bold; color: #495057;">Hora Abierto</th>
                        <th style="background-color: #f8f9fa; border: 1px solid #dee2e6; padding: 10px; text-align: center; font-weight: bold; color: #495057;">Hora Cerrado</th>
                        <th style="background-color: #f8f9fa; border: 1px solid #dee2e6; padding: 10px; text-align: center; font-weight: bold; color: #495057;">Tiempo Continuo</th>
                    </tr>
                </thead>
                <tbody>
        """
        
        if not datos:
            html_content += "<tr><td colspan='5' style='text-align: center; padding: 20px; color: #888;'>No se encontraron registros para esta fecha.</td></tr>"
        else:
            for reg in datos:
                desconectivo = reg.get('desconectivo', '---')
                circuito = reg.get('circuito', '---')
                hora_abierto = reg.get('hora_abierto', '--:--')
                fecha_abierto = reg.get('fecha_abierto', '--/--')
                hora_cerrado = reg.get('hora_cerrado', '--:--')
                fecha_cerrado = reg.get('fecha_cerrado', '--/--')
                tiempo_str = reg.get('tiempo_str', '00:00:00')
                
                es_cruce = reg.get('es_cruce', False)
                cruce_text = ""
                if es_cruce:
                    cruce_text = "<br><span style='color: #d97706; font-size: 9pt; font-weight: bold;'>(Cruce de día)</span>"

                html_content += f"""
                    <tr>
                        <td style="border: 1px solid #dee2e6; padding: 10px; text-align: left;">
                            <strong>{desconectivo}</strong>
                        </td>
                        <td style="border: 1px solid #dee2e6; padding: 10px; text-align: center;">{circuito}</td>
                        <td style="border: 1px solid #dee2e6; padding: 10px; text-align: center;">
                            {hora_abierto}<br>
                            <span style='font-size:9pt; color:#666;'>{fecha_abierto}</span>
                        </td>
                        <td style="border: 1px solid #dee2e6; padding: 10px; text-align: center;">
                            {hora_cerrado}<br>
                            <span style='font-size:9pt; color:#666;'>{fecha_cerrado}</span>{cruce_text}
                        </td>
                        <td style="border: 1px solid #dee2e6; padding: 10px; text-align: center;">
                            <strong>{tiempo_str}</strong>
                        </td>
                    </tr>
                """

        html_content += f"""
                </tbody>
                <tfoot>
                    <tr style="background-color: #e9ecef; font-weight: bold;">
                        <td colspan="4" style="text-align: right; padding-right: 15px; border: 1px solid #dee2e6; padding: 10px;">
                            PROMEDIO GENERAL ({len(datos)} eventos):
                        </td>
                        <td style="text-align: center; border: 1px solid #dee2e6; padding: 10px;">
                            {promedio_str}
                        </td>
                    </tr>
                </tfoot>
            </table>
            
            <div class="footer" style="margin-top: 30px; font-size: 9pt; color: #888; text-align: right;">
                Sistema SIGERE - UNE Holguín | Generado automáticamente el {fecha_hoy_str}
            </div>
        </body>
        </html>
        """
        
        doc_filename = f"Tiempo_Continua_Ctos13_{fecha_reporte_str}.doc"
        subject = f"⏱️ Tiempo Continua Ctos 13 - {fecha_reporte_str} [ID:{unique_id}]"
        recipient_list = [email.strip() for email in os.environ.get('EMAIL_RECIPIENTS_CONTINUA', '').split(',') if email.strip()]
        
        logger.info(f"📨 Preparando envío Tiempo Continua. Registros a enviar: {len(datos)}")

        if recipient_list:
            # Detectamos si la variable de bytes se llama doc_bytes o es el html_content
            adjunto_bytes = doc_bytes if 'doc_bytes' in locals() else html_content.encode('utf-8')
        
            num_sent = enviar_correo_smtp(
                subject=subject,
                html_content=html_content,
                recipient_list=recipient_list,
                doc_filename=doc_filename,
                doc_bytes=adjunto_bytes
            )
            logger.info(f"✅ Tiempo Continua enviado exitosamente. (Servidor reportó: {num_sent})")
        else:
            logger.warning("⚠️ No hay destinatarios configurados para TIEMPO CONTINUA.")
            
    except Exception as e:
        logger.error(f"❌ Error crítico en tarea Tiempo Continua: {e}")
        import traceback
        logger.error(traceback.format_exc())


# =============================================================================
# FUNCIÓN enviar_parte_cd (PARA SCHEDULER) - CON MODO DIARIO/GENERAL
# =============================================================================
def enviar_parte_cd():
    """
    Genera y envía por correo el Parte CD - Reporte Diario
    Ahora incluye modo 'diario' (por defecto) y 'general' (tiempos reales)
    """
    try:
        unique_id = uuid.uuid4().hex[:6]
        logger.info(f"📊 Iniciando envío Parte CD [ID:{unique_id}]...")
        
        from datetime import datetime as dt
        from collections import defaultdict
        from django.core.mail import EmailMessage
        from django.conf import settings
        
        # =========================================================================
        # 1. CONFIGURACIÓN DE FECHAS Y MODO
        # =========================================================================
        fecha_actual = dt.now()
        
        # MODO: Por defecto 'diario' (día anterior), pero se puede cambiar a 'general'
        # Para el scheduler automático, usamos 'diario' por defecto
        modo = 'general'  # Cambiar a 'general' si se quiere enviar tiempos reales
        
        if modo == 'diario':
            target_date = fecha_actual.date() - timedelta(days=1)
        else:
            target_date = fecha_actual.date()
        
        query_start = (target_date - timedelta(days=1)).strftime('%Y-%m-%d')
        query_end = (target_date + timedelta(days=1)).strftime('%Y-%m-%d')
        target_datetime_start = dt.combine(target_date, dt.min.time())
        target_datetime_end = dt.combine(target_date, dt.max.time())
        
        etiqueta_modo = "General - Tiempos Reales" if modo == 'general' else "Diario"
        
        # =========================================================================
        # 2. IMPORTAR DATOS
        # =========================================================================
        from apps.ctos_info import (
            get_circuitos_13, get_mapa_bloques, get_mapa_nombres_13,
            get_mapa_nombres_33, get_herencia_manual, get_herencia_interna,
            _identificar_municipio, _obtener_clientes_subsistema_v2,
            _obtener_mapa_clientes_ap, _limpiar_codigo
        )
        
        # =========================================================================
        # 3. CONSULTA DE EVENTOS (Ventana ampliada para modo general)
        # =========================================================================
        query_eventos = f"""
        SELECT m.Desconectivo, m.HoraFecha, m.Accion, b.Tipo
        FROM dbo.BloquesManip b WITH (NOLOCK)
        INNER JOIN dbo.manipulaciones m WITH (NOLOCK) ON b.Id_Bloque = m.Id_Bloque
        WHERE b.Tipo IN (13, 33)
          AND m.Accion IN (1, 2)
          AND (m.Anulada IS NULL OR m.Anulada = 0)
          AND CAST(m.HoraFecha AS DATE) >= CAST('{query_start}' AS DATE)
          AND CAST(m.HoraFecha AS DATE) <= CAST('{query_end}' AS DATE)
          AND m.Desconectivo NOT LIKE 'MB%%'
        ORDER BY m.Desconectivo, m.HoraFecha ASC
        """
        eventos_raw = execute_query('sigere', query_eventos)
        
        # =========================================================================
        # 4. AGRUPAR Y APLICAR HERENCIA
        # =========================================================================
        eventos_agrupados = defaultdict(list)
        for row in eventos_raw:
            desc = row.get('Desconectivo')
            if desc:
                eventos_agrupados[_limpiar_codigo(str(desc).upper())].append(row)
        
        # Herencia Interna 13kV
        for cod_fuente_raw, lista_destinos in get_herencia_interna().items():
            cod_fuente_limpio = _limpiar_codigo(str(cod_fuente_raw))
            if cod_fuente_limpio in eventos_agrupados:
                for cod_destino_raw in lista_destinos:
                    cod_destino_limpio = _limpiar_codigo(str(cod_destino_raw))
                    for ev in eventos_agrupados[cod_fuente_limpio]:
                        ev_copy = ev.copy()
                        ev_copy['Desconectivo'] = cod_destino_raw
                        ev_copy['heredado_de'] = cod_fuente_raw
                        eventos_agrupados[cod_destino_limpio].append(ev_copy)
        
        # Herencia 33kV -> 13kV
        for padre_33_raw, lista_hijos_13 in get_herencia_manual().items():
            padre_limpio = _limpiar_codigo(str(padre_33_raw))
            if padre_limpio in eventos_agrupados:
                for hijo_13_raw in lista_hijos_13:
                    hijo_limpio = _limpiar_codigo(str(hijo_13_raw))
                    for ev in eventos_agrupados[padre_limpio]:
                        ev_copy = ev.copy()
                        ev_copy['Desconectivo'] = hijo_13_raw
                        ev_copy['heredado_de'] = padre_33_raw
                        eventos_agrupados[hijo_limpio].append(ev_copy)
        
        # =========================================================================
        # 5. PROCESAR PARES (CON LÓGICA DE MODO)
        # =========================================================================
        datos_reporte = []
        lista_codigos_a_buscar = []
        
        for desc_limpio, eventos in eventos_agrupados.items():
            eventos.sort(key=lambda x: x['HoraFecha'])
            pila = []
            
            for ev in eventos:
                accion = ev.get('Accion')
                tiempo = ev.get('HoraFecha')
                heredado_de = ev.get('heredado_de')
                desc_original = ev.get('Desconectivo', desc_limpio)
                
                if accion == 1:
                    pila.append({'tiempo': tiempo, 'heredado_de': heredado_de, 'desc': desc_original})
                elif accion == 2:
                    if pila:
                        top = pila.pop()
                        t_apertura = top['tiempo']
                        
                        # ★ LÓGICA DE FILTRADO SEGÚN MODO ★
                        if modo == 'diario':
                            # MODO DIARIO: Recortar al día seleccionado
                            inicio_solapado = max(t_apertura, target_datetime_start)
                            fin_solapado = min(tiempo, target_datetime_end)
                            if inicio_solapado < fin_solapado:
                                datos_reporte.append({
                                    'desc': desc_original,
                                    'desc_limpio': desc_limpio,
                                    'inicio': t_apertura,
                                    'fin': tiempo,
                                    'duracion_seg': (fin_solapado - inicio_solapado).total_seconds(),
                                    'heredado_de': top['heredado_de']
                                })
                                lista_codigos_a_buscar.append(desc_limpio)
                        else:
                            # MODO GENERAL: Filtrar por solapamiento, pero usar duración real
                            if t_apertura <= target_datetime_end and tiempo >= target_datetime_start:
                                datos_reporte.append({
                                    'desc': desc_original,
                                    'desc_limpio': desc_limpio,
                                    'inicio': t_apertura,
                                    'fin': tiempo,
                                    'duracion_seg': (tiempo - t_apertura).total_seconds(),
                                    'heredado_de': top['heredado_de']
                                })
                                lista_codigos_a_buscar.append(desc_limpio)
            
            # Eventos que quedaron abiertos
            while pila:
                top = pila.pop()
                t_apertura = top['tiempo']
                if t_apertura <= target_datetime_end:
                    if modo == 'diario':
                        duracion = (target_datetime_end - t_apertura).total_seconds()
                        fin_reporte = target_datetime_end
                    else:
                        # MODO GENERAL: Usar tiempo real hasta ahora
                        fin_reporte = fecha_actual
                        duracion = (fin_reporte - t_apertura).total_seconds()
                    
                    datos_reporte.append({
                        'desc': top['desc'],
                        'desc_limpio': desc_limpio,
                        'inicio': t_apertura,
                        'fin': None if modo == 'general' else fin_reporte,
                        'duracion_seg': duracion,
                        'heredado_de': top['heredado_de']
                    })
                    lista_codigos_a_buscar.append(desc_limpio)
        
        # =========================================================================
        # 6. CLIENTES
        # =========================================================================
        mapa_clientes = {}
        if lista_codigos_a_buscar:
            try:
                mapa_clientes = _obtener_clientes_subsistema_v2(list(set(lista_codigos_a_buscar)))
                faltantes = [c for c in set(lista_codigos_a_buscar) if c not in mapa_clientes or mapa_clientes[c] == 0]
                if faltantes:
                    mapa_legacy = _obtener_mapa_clientes_ap(faltantes)
                    mapa_clientes.update(mapa_legacy)
            except Exception as e:
                logger.error(f"Error clientes: {e}")
        
        # =========================================================================
        # 7. ENRIQUECIMIENTO
        # =========================================================================
        def _obtener_zona_afectada(interruptor):
            if not interruptor: return ""
            desc_limpio_zona = re.sub(r'[^A-Za-z0-9]', '', str(interruptor).upper())
            try:
                query_33 = f"SELECT ZonaAfectada FROM dbo.ap_circuitos WITH (NOLOCK) WHERE Circuito33 LIKE '%{desc_limpio_zona}%'"
                res_33 = execute_query('sigere', query_33)
                if res_33:
                    zonas = [str(r.get('ZonaAfectada', '')).strip() for r in res_33 if r.get('ZonaAfectada')]
                    if zonas: return ", ".join(zonas)
                query_p = f"SELECT ZonaAfectada FROM dbo.ap_circuitos WITH (NOLOCK) WHERE CircuitoP LIKE '%{desc_limpio_zona}%'"
                res_p = execute_query('sigere', query_p)
                if res_p:
                    zonas = [str(r.get('ZonaAfectada', '')).strip() for r in res_p if r.get('ZonaAfectada')]
                    if zonas: return ", ".join(zonas)
            except: pass
            return ""
        
        clientes_apagados_sum = 0
        conteo_10_20 = 0
        conteo_mayor_20 = 0
        total_duracion_segundos = 0
        max_duracion_segundos = 0
        
        for item in datos_reporte:
            desc_limpio = item['desc_limpio']
            desc_raw = item['desc']

            info_bloque = get_mapa_bloques().get(desc_limpio)  # ✅ Con paréntesis
            nombre_circuito = info_bloque['nombre_original'] if info_bloque else get_mapa_nombres_13().get(desc_limpio)  # ✅ Con paréntesis
            if not nombre_circuito: nombre_circuito = get_mapa_nombres_33().get(desc_limpio)  # ✅ Con paréntesis
            if not nombre_circuito: nombre_circuito = desc_raw
            bloque = info_bloque['bloque'] if info_bloque else "Desconocido"
            
            municipio_res = _identificar_municipio(desc_limpio)
            municipio = municipio_res[0] if municipio_res and municipio_res[0] else "N/A"
            
            clientes_val = mapa_clientes.get(desc_limpio, 0)
            clientes_apagados_sum += clientes_val
            
            duracion = item['duracion_seg']
            total_duracion_segundos += duracion
            if duracion > max_duracion_segundos: max_duracion_segundos = duracion
            
            hora_inicio = item['inicio'].hour
            if 10 <= hora_inicio < 20: conteo_10_20 += 1
            elif hora_inicio >= 20: conteo_mayor_20 += 1
            
            zona = _obtener_zona_afectada(desc_limpio)
            
            desde_str = item['inicio'].strftime('%d/%m/%y %H:%M')
            if item['fin']:
                hasta_str = item['fin'].strftime('%d/%m/%y %H:%M')
            else:
                hasta_str = "Aún Abierto" if modo == 'general' else "23:59"
            
            h = int(duracion // 3600)
            m = int((duracion % 3600) // 60)
            h_min_str = f"{h:02d}:{m:02d}"
            
            # En modo diario, limitar a 24h
            if modo == 'diario' and h > 24:
                h_min_str = "24:00"
            
            marca_herencia = f" (de {item['heredado_de']})" if item.get('heredado_de') else ""
            
            item.update({
                'circuito': nombre_circuito,
                'interruptor': desc_raw,
                'municipio': municipio,
                'bloque': bloque,
                'desde': desde_str,
                'hasta': hasta_str,
                'h_min': h_min_str,
                'poblacion_afectada': clientes_val,
                'zona_afectada': zona,
                'marca_herencia': marca_herencia
            })
        
        datos_reporte.sort(key=lambda x: (x['circuito'] or '').upper())
        
        # =========================================================================
        # 8. CIRCUITOS APAGABLES
        # =========================================================================
        total_sistema_circuitos = len(get_circuitos_13())
        circuitos_apagables = total_sistema_circuitos
        try:
            query_bloque_7 = "SELECT COUNT(DISTINCT CircuitoP) AS total_bloque_7 FROM dbo.ap_circuitos WITH (NOLOCK) WHERE Bloque = 7"
            res_b7 = execute_query('sigere', query_bloque_7)
            if res_b7 and res_b7[0].get('total_bloque_7') is not None:
                excluidos = int(res_b7[0]['total_bloque_7'])
                circuitos_apagables = max(0, total_sistema_circuitos - excluidos)
        except: pass
        
        # =========================================================================
        # 9. TOTAL CLIENTES (SUMA DIRECTA)
        # =========================================================================
        total_sistema_clientes = 0
        try:
            codigos_totales = [re.sub(r'[^A-Za-z0-9]', '', str(i['codigo']).upper()) for i in get_circuitos_13()]  # ✅ Con paréntesis
            codigos_sql = ",".join([f"'{c}'" for c in codigos_totales])
            query_total = f"""
            SELECT SUM(Clientes) as total
            FROM dbo.ap_circuitos WITH (NOLOCK)
            WHERE CircuitoP IN ({codigos_sql}) AND Clientes IS NOT NULL AND Clientes > 0
            """
            res_total = execute_query('sigere', query_total)
            if res_total and res_total[0].get('total'):
                total_sistema_clientes = int(res_total[0]['total'])
        except: pass
        
        # =========================================================================
        # 10. PROMEDIOS (CON LÓGICA DE MODO)
        # =========================================================================
        circuitos_apagados_count = len(datos_reporte)
        promedio_seg = total_duracion_segundos / circuitos_apagados_count if circuitos_apagados_count > 0 else 0
        h_prom = int(promedio_seg // 3600)
        m_prom = int((promedio_seg % 3600) // 60)
        s_prom = int(promedio_seg % 60)
        
        # En modo diario, limitar a 24h
        if modo == 'diario' and h_prom > 24:
            h_prom, m_prom, s_prom = 24, 0, 0
        
        tiempo_promedio_str = f"{h_prom:02d}:{m_prom:02d}:{s_prom:02d}"
        
        h_max = int(max_duracion_segundos // 3600)
        m_max = int((max_duracion_segundos % 3600) // 60)
        s_max = int(max_duracion_segundos % 60)
        
        # En modo diario, limitar a 24h
        if modo == 'diario' and h_max > 24:
            h_max, m_max, s_max = 24, 0, 0
        
        tiempo_maximo_str = f"{h_max:02d}:{m_max:02d}:{s_max:02d}"
        
        # =========================================================================
        # 11. GENERAR HTML (CON INDICADOR DE MODO)
        # =========================================================================
        def fmt(num):
            try: return f"{int(num):,}"
            except: return str(num)
        
        # Color del badge según modo
        modo_badge_color = "#fef3c7" if modo == 'general' else "#dbeafe"
        modo_badge_text = "#92400e" if modo == 'general' else "#1e40af"
        
        html_content = f"""
        <!DOCTYPE html>
        <html xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:w="urn:schemas-microsoft-com:office:word" xmlns="http://www.w3.org/TR/REC-html40">
        <head><meta charset="utf-8"><title>Parte CD</title></head>
        <body style="font-family: 'Segoe UI', Tahoma, sans-serif; font-size: 12px; color: #333; margin: 20px; background: #f5f5f5;">
            <div style="max-width: 1400px; margin: 0 auto; background: white; border-radius: 8px; overflow: hidden; box-shadow: 0 2px 8px rgba(0,0,0,0.1);">
                <div style="background: linear-gradient(135deg, #1e3a8a 0%, #2563eb 100%); padding: 25px; color: white;">
                    <h1 style="margin: 0; font-size: 22px; font-weight: 800;">
                        📊 Parte CD - Reporte 
                        <span style="display: inline-block; padding: 4px 12px; border-radius: 20px; font-size: 12px; font-weight: 700; background: {modo_badge_color}; color: {modo_badge_text}; margin-left: 10px;">
                            {etiqueta_modo}
                        </span>
                    </h1>
                    <p style="margin: 8px 0 0 0; font-size: 13px;">Fecha del Reporte: <strong>{target_date.strftime('%d/%m/%Y')}</strong></p>
                    <p style="margin: 5px 0 0 0; font-size: 11px; opacity: 0.75;">
                        Generado: {fecha_actual.strftime('%d/%m/%Y %H:%M:%S')} | ID: {unique_id}
                        {('| <span style="color: #fbbf24; font-weight: 600;">⏱️ Mostrando tiempos reales completos</span>' if modo == 'general' else '')}
                    </p>
                </div>
                
                <div style="padding: 20px;">
                    <h2 style="color: #1e40af; font-size: 16px; border-left: 4px solid #1e40af; padding-left: 10px;">1. Situación general del sistema</h2>
                    <table style="width: 100%; border-collapse: collapse; font-size: 11px; margin: 15px 0;">
                        <thead>
                            <tr style="background: #e2e8f0;">
                                <th style="padding: 8px; border: 1px solid #cbd5e1;">Circuitos</th>
                                <th style="padding: 8px; border: 1px solid #cbd5e1;">Apagables</th>
                                <th style="padding: 8px; border: 1px solid #cbd5e1;">Total Clientes</th>
                                <th style="padding: 8px; border: 1px solid #cbd5e1;">Clientes Apagados</th>
                                <th style="padding: 8px; border: 1px solid #cbd5e1;">Circuitos Apagados</th>
                                <th style="padding: 8px; border: 1px solid #cbd5e1;">10:00-20:00h</th>
                                <th style="padding: 8px; border: 1px solid #cbd5e1;">&gt;20:00h</th>
                                <th style="padding: 8px; border: 1px solid #cbd5e1;">T. Promedio</th>
                                <th style="padding: 8px; border: 1px solid #cbd5e1;">T. Máximo</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr>
                                <td style="padding: 8px; border: 1px solid #cbd5e1; text-align: center;">{total_sistema_circuitos}</td>
                                <td style="padding: 8px; border: 1px solid #cbd5e1; text-align: center;">{circuitos_apagables}</td>
                                <td style="padding: 8px; border: 1px solid #cbd5e1; text-align: center;">{fmt(total_sistema_clientes)}</td>
                                <td style="padding: 8px; border: 1px solid #cbd5e1; text-align: center; color: #dc2626; font-weight: 800;">{fmt(clientes_apagados_sum)}</td>
                                <td style="padding: 8px; border: 1px solid #cbd5e1; text-align: center; color: #dc2626; font-weight: 800;">{circuitos_apagados_count}</td>
                                <td style="padding: 8px; border: 1px solid #cbd5e1; text-align: center;">{conteo_10_20}</td>
                                <td style="padding: 8px; border: 1px solid #cbd5e1; text-align: center;">{conteo_mayor_20}</td>
                                <td style="padding: 8px; border: 1px solid #cbd5e1; text-align: center; font-family: monospace;">{tiempo_promedio_str}</td>
                                <td style="padding: 8px; border: 1px solid #cbd5e1; text-align: center; font-family: monospace;">{tiempo_maximo_str}</td>
                            </tr>
                        </tbody>
                    </table>
                </div>
                
                <div style="padding: 20px; background: #f8fafc;">
                    <h2 style="color: #1e40af; font-size: 16px; border-left: 4px solid #1e40af; padding-left: 10px;">
                        2. Resumen de afectaciones 
                        {'en el día' if modo == 'diario' else '(tiempos reales)'}
                    </h2>
        """
        
        if datos_reporte:
            html_content += """
                    <table style="width: 100%; border-collapse: collapse; font-size: 10px;">
                        <thead>
                            <tr style="background: #1e293b; color: white;">
                                <th style="padding: 8px; border: 1px solid #cbd5e1;">Circuito</th>
                                <th style="padding: 8px; border: 1px solid #cbd5e1;">Interruptor</th>
                                <th style="padding: 8px; border: 1px solid #cbd5e1;">Municipio</th>
                                <th style="padding: 8px; border: 1px solid #cbd5e1;">Bloque</th>
                                <th style="padding: 8px; border: 1px solid #cbd5e1;">Desde</th>
                                <th style="padding: 8px; border: 1px solid #cbd5e1;">Hasta</th>
                                <th style="padding: 8px; border: 1px solid #cbd5e1;">H/Min</th>
                                <th style="padding: 8px; border: 1px solid #cbd5e1;">Población</th>
                                <th style="padding: 8px; border: 1px solid #cbd5e1;">Zona Afectada</th>
                            </tr>
                        </thead>
                        <tbody>
            """
            
            for idx, fila in enumerate(datos_reporte):
                bg_color = "#ffffff" if idx % 2 == 0 else "#f8fafc"
                html_content += f"""
                            <tr style="background: {bg_color};">
                                <td style="padding: 6px 8px; border: 1px solid #e5e7eb; font-weight: 700; color: #2563eb;">{fila['circuito']}{f'<span style="color: #6b7280; font-size: 9px;">{fila["marca_herencia"]}</span>' if fila['marca_herencia'] else ''}</td>
                                <td style="padding: 6px 8px; border: 1px solid #e5e7eb; font-family: monospace;">{fila['interruptor']}</td>
                                <td style="padding: 6px 8px; border: 1px solid #e5e7eb;">{fila['municipio']}</td>
                                <td style="padding: 6px 8px; border: 1px solid #e5e7eb; text-align: center;">{fila['bloque']}</td>
                                <td style="padding: 6px 8px; border: 1px solid #e5e7eb; text-align: center; font-family: monospace;">{fila['desde']}</td>
                                <td style="padding: 6px 8px; border: 1px solid #e5e7eb; text-align: center; font-family: monospace;">{fila['hasta']}</td>
                                <td style="padding: 6px 8px; border: 1px solid #e5e7eb; text-align: center; font-family: monospace;">{fila['h_min']}</td>
                                <td style="padding: 6px 8px; border: 1px solid #e5e7eb; text-align: right;">{fmt(fila['poblacion_afectada'])}</td>
                                <td style="padding: 6px 8px; border: 1px solid #e5e7eb; font-size: 11px;">{fila['zona_afectada']}</td>
                            </tr>
                """
            
            html_content += """
                        </tbody>
                    </table>
            """
        else:
            html_content += '<div style="text-align: center; padding: 30px; color: #888;">No se registraron afectaciones.</div>'
        
        html_content += f"""
                </div>
                <div style="padding: 15px 20px; background: #1f2937; color: #9ca3af; font-size: 10px; text-align: center;">
                    <p style="margin: 0;">📊 <strong>SIGERE - UNE Holguín</strong> | Parte CD - Reporte {etiqueta_modo}</p>
                </div>
            </div>
        </body>
        </html>
        """
        
        # =========================================================================
        # 12. ENVÍO
        # =========================================================================
        doc_filename = f"Parte_CD_{target_date.strftime('%Y%m%d')}.doc"
        subject = f"📊 Parte CD ({etiqueta_modo}) - {target_date.strftime('%d/%m/%Y')} | {circuitos_apagados_count} circuitos | {clientes_apagados_sum:,} clientes [ID:{unique_id}]"
        
        recipient_list = [email.strip() for email in os.environ.get('EMAIL_RECIPIENTS_PARTE_CD', '').split(',') if email.strip()]
        
        logger.info(f"📤 Enviando Parte CD ({etiqueta_modo}) a: {recipient_list}")
        
        if recipient_list:
            # Detectamos si la variable de bytes se llama doc_bytes o es el html_content
            adjunto_bytes = doc_bytes if 'doc_bytes' in locals() else html_content.encode('utf-8')
        
            num_sent = enviar_correo_smtp(
                subject=subject,
                html_content=html_content,
                recipient_list=recipient_list,
                doc_filename=doc_filename,
                doc_bytes=adjunto_bytes
            )
            logger.info(f"✅ Parte CD enviado. (Servidor: {num_sent})")
        else:
            logger.warning("⚠️ No hay destinatarios para PARTE CD.")
            
    except Exception as e:
        logger.error(f"❌ Error en tarea Parte CD: {e}")
        import traceback
        logger.error(traceback.format_exc())



# =============================================================================
# HELPER: GENERAR HTML PARA PARTE DIARIO
# =============================================================================
def _generar_html_parte_diario(context, fecha_seleccionada):
    """
    Genera un HTML simple para enviar el Parte Diario por correo.
    No depende de base.html ni de plantillas complejas.
    """
    from django.utils.html import escape

    def e(value):
        return escape('' if value is None else str(value))

    def to_float(value):
        try:
            return float(value or 0)
        except Exception:
            return 0.0

    def num(value, decimals=2):
        try:
            return format(float(value or 0), f'.{decimals}f')
        except Exception:
            return '0' if decimals == 0 else '0.00'

    def nested(d, *keys, default=''):
        cur = d
        for key in keys:
            if not isinstance(cur, dict):
                return default
            cur = cur.get(key)
        return default if cur is None else default

    def table(headers, rows, empty_text='Sin datos'):
        html = ['<table><thead><tr>']
        for h in headers:
            html.append(f'<th>{e(h)}</th>')
        html.append('</tr></thead><tbody>')

        if rows:
            for row in rows:
                html.append('<tr>')
                for cell in row:
                    html.append(f'<td>{e(cell)}</td>')
                html.append('</tr>')
        else:
            html.append(
                f'<tr><td colspan="{len(headers)}">{e(empty_text)}</td></tr>'
            )

        html.append('</tbody></table>')
        return ''.join(html)

    def section(title):
        return f'<h2>{e(title)}</h2>'

    def subsection(title):
        return f'<h4>{e(title)}</h4>'

    energia = context.get('energia') or {}
    demanda = context.get('demanda_data') or {}
    total_potencia = context.get('potencia_total', 0)

    def pct_potencia(value):
        total = to_float(total_potencia)
        val = to_float(value)
        return round((val / total) * 100, 2) if total > 0 else 0

    parts = []

    # =====================================================================
    # CABECERA
    # =====================================================================
    parts.append(f'''
    <h1>📋 PARTE DIARIO</h1>
    <p>
        <b>UEB Despacho Eléctrico Holguín</b><br>
        Fecha: {e(fecha_seleccionada.strftime('%d/%m/%Y'))}<br>
        Despachador: {e(context.get('despachador', 'Sistema'))}
    </p>
    ''')

    # =====================================================================
    # DISPONIBILIDAD GENERACIÓN
    # =====================================================================
    parts.append(section('⚡ Resumen de Disponibilidad en Generación'))
    parts.append(
        table(
            ['Unidad', 'E/L'],
            [
                ['Felton 1', context.get('felton1_estado', '')],
                ['Felton 2', context.get('felton2_estado', '')],
            ],
            empty_text='Sin datos de disponibilidad.'
        )
    )

    # =====================================================================
    # GENERACIÓN DISTRIBUIDA
    # =====================================================================
    parts.append(section('🔋 Generación Distribuida'))
    parts.append(
        table(
            ['Generación Distribuida', 'MW', '%'],
            [
                [
                    'Potencia disponible GEA',
                    num(context.get('potencia_gea')),
                    num(pct_potencia(context.get('potencia_gea')))
                ],
                [
                    'Potencia disponible GEB',
                    num(context.get('potencia_geb')),
                    num(pct_potencia(context.get('potencia_geb')))
                ],
                [
                    'Potencia disponible total',
                    num(total_potencia),
                    '100.00' if to_float(total_potencia) > 0 else '0.00'
                ],
            ],
            empty_text='Sin datos de generación distribuida.'
        )
    )

    # =====================================================================
    # PLAN / CONSUMO DIESEL
    # =====================================================================
    parts.append(section('⛽ Plan de Consumo DIESEL'))
    parts.append(
        table(
            ['Concepto', 'Valor'],
            [
                ['Plan de consumo DIESEL del día', num(context.get('plan_diesel'))],
                ['Consumo real DIESEL del día', num(context.get('consumo_diesel_real'))],
            ],
            empty_text='Sin datos de DIESEL.'
        )
    )

    # =====================================================================
    # CONSUMO FUEL
    # =====================================================================
    parts.append(section('⛽ Consumo de Fuel'))
    parts.append(
        table(
            ['Concepto', 'Valor'],
            [
                ['Fuel Felton', num(energia.get('fuel_felton'))],
                ['Fuel Moa', num(energia.get('fuel_moa'))],
            ],
            empty_text='Sin datos de Fuel.'
        )
    )

    # =====================================================================
    # INDICADORES
    # =====================================================================
    parts.append(section('📊 Indicadores'))
    parts.append(
        table(
            [
                'Cobertura comb.',
                'Disponibilidad',
                'Índice de consumo',
                'Confiabilidad acumulada',
                'Sin Níquel'
            ],
            [
                [
                    context.get('cobertura_comb', ''),
                    context.get('disponibilidad', ''),
                    context.get('indice_consumo', ''),
                    context.get('confiabilidad', ''),
                    num(context.get('sin_niquel')),
                ]
            ],
            empty_text='Sin indicadores.'
        )
    )

    # =====================================================================
    # ENERGÍA ENTREGADA
    # =====================================================================
    parts.append(section('🔋 Energía Entregada'))

    energia_rows = [
        ['GEA', num(energia.get('gea_mwh')), num(energia.get('pct_gea'))],
        ['GEB', num(energia.get('geb_mwh')), num(energia.get('pct_geb'))],
        [
            'SubTotal Emergencia',
            num(energia.get('subtotal_gea_geb')),
            num(energia.get('pct_subtotal'))
        ],
        ['P. Eolico', num(energia.get('p_eolico')), num(energia.get('pct_p_eolico'))],
        ['PCHE Moa', num(energia.get('pche_moa')), num(energia.get('pct_pche_moa'))],
        ['PCHE Mayarí', num(energia.get('pche_mayari')), num(energia.get('pct_pche_mayari'))],
        ['PSFV Yuraguanal', num(energia.get('psfv_yuraguanal')), num(energia.get('pct_psfv_yuraguanal'))],
        ['PSFV Miramar', num(energia.get('psfv_miramar')), num(energia.get('pct_psfv_miramar'))],
        ['PSFV Corua', num(energia.get('psfv_corua')), num(energia.get('pct_psfv_corua'))],
        ['PSFV Providencia', num(energia.get('psfv_providencia')), num(energia.get('pct_psfv_providencia'))],
        ['PSFV Pilón', num(energia.get('psfv_pilon')), num(energia.get('pct_psfv_pilon'))],
        ['PSFV Caridad', num(energia.get('psfv_caridad')), num(energia.get('pct_psfv_caridad'))],
        ['PSFV Cueto', num(energia.get('psfv_cueto')), num(energia.get('pct_psfv_cueto'))],
        ['PSFV Cocal', num(energia.get('psfv_cocal')), num(energia.get('pct_psfv_cocal'))],
        ['PSFV Serones II', num(energia.get('psfv_serones_2')), num(energia.get('pct_psfv_serones_2'))],
        ['PSFV Los Guiros', num(energia.get('psfv_los_guiros')), num(energia.get('pct_psfv_los_guiros'))],
        ['PSFV Los Cocos', num(energia.get('psfv_los_cocos')), num(energia.get('pct_psfv_los_cocos'))],
        ['PSFV Serones I', num(energia.get('psfv_serones_1')), num(energia.get('pct_psfv_serones_1'))],
        ['PSFV Loma del Cedro', num(energia.get('psfv_loma_cedro')), num(energia.get('pct_psfv_loma_cedro'))],
        [
            'SubTotal Renovables',
            num(energia.get('subtotal_renovables')),
            num(energia.get('pct_subtotal_renovables'))
        ],
        ['Fuel Felton', num(energia.get('fuel_felton')), num(energia.get('pct_fuel_felton'))],
        ['Fuel Moa', num(energia.get('fuel_moa')), num(energia.get('pct_fuel_moa'))],
        [
            'SubTotal Fuel',
            num(energia.get('subtotal_fuel')),
            num(energia.get('pct_subtotal_fuel'))
        ],
        [
            'Total Gen. Distribuida',
            num(energia.get('total_gen_distribuida')),
            '100.00' if to_float(energia.get('total_gen_distribuida')) > 0 else '0.00'
        ],
    ]

    parts.append(table(['Fuente', 'MWh', '%'], energia_rows, empty_text='Sin datos de energía.'))

    # =====================================================================
    # DEMANDA
    # =====================================================================
    parts.append(section('📈 Comportamiento de la Demanda de la Provincia'))

    demanda_rows = [
        [
            'Máxima demanda',
            nested(demanda, 'max_con', 'Mad', 'mw', default=0),
            nested(demanda, 'max_con', 'Dia', 'mw', default=0),
            nested(demanda, 'max_con', 'Pic', 'mw', default=0),
            nested(demanda, 'max_sin', 'Mad', 'mw', default=0),
            nested(demanda, 'max_sin', 'Dia', 'mw', default=0),
            nested(demanda, 'max_sin', 'Pic', 'mw', default=0),
        ],
        [
            'Demanda Pronóstico',
            nested(demanda, 'pronostico_con', 'Mad', default=0),
            nested(demanda, 'pronostico_con', 'Dia', default=0),
            nested(demanda, 'pronostico_con', 'Pic', default=0),
            nested(demanda, 'pronostico_sin', 'Mad', default=0),
            nested(demanda, 'pronostico_sin', 'Dia', default=0),
            nested(demanda, 'pronostico_sin', 'Pic', default=0),
        ],
        [
            'Máxima demanda coincidente',
            '',
            '',
            nested(demanda, 'coincidente_con', 'mw', default=0),
            '',
            '',
            nested(demanda, 'coincidente_sin', 'mw', default=0),
        ],
    ]

    parts.append(
        table(
            [
                'Concepto',
                'Con Níquel Madrugada',
                'Con Níquel Día',
                'Con Níquel Pico',
                'Sin Níquel Madrugada',
                'Sin Níquel Día',
                'Sin Níquel Pico',
            ],
            demanda_rows,
            empty_text='Sin datos de demanda.'
        )
    )

    # =====================================================================
    # INCIDENCIAS EN LAS REDES
    # =====================================================================
    parts.append(section('⚠️ Incidencias en las Redes'))

    headers_incidencias = [
        'Línea o Circuito',
        'Relevadores',
        'Abierto',
        'Cerrado',
        'Tiempo',
        'MW Afect.',
        'Clientes Afect.',
        'Causas',
        'Zonas',
        'Explicación (>5hrs)'
    ]

    def get_incidencia_rows(items):
        rows = []
        for inc in (items or [])[:20]:
            rows.append([
                inc.get('linea', ''),
                inc.get('relevadores', ''),
                inc.get('abierto', ''),
                inc.get('cerrado', ''),
                inc.get('tiempo', ''),
                inc.get('mw_afectados', 0),
                inc.get('clientes_afectados', 0),
                inc.get('causas', ''),
                inc.get('zonas', ''),
                inc.get('explicacion', ''),
            ])
        return rows

    parts.append(subsection('🔴 Transmisión'))
    parts.append(
        table(
            headers_incidencias,
            get_incidencia_rows(context.get('incidencias_transmision')),
            empty_text='Sin incidencias de transmisión registradas.'
        )
    )

    parts.append(subsection('🟠 Subtransmisión'))
    parts.append(
        table(
            headers_incidencias,
            get_incidencia_rows(context.get('incidencias_subtransmision')),
            empty_text='Sin incidencias de subtransmisión registradas.'
        )
    )

    parts.append(subsection('🟡 Primario'))
    parts.append(
        table(
            headers_incidencias,
            get_incidencia_rows(context.get('incidencias_primario')),
            empty_text='Sin incidencias primarias registradas.'
        )
    )

    # =====================================================================
    # INTERRUPCIONES POR MUNICIPIO
    # =====================================================================
    parts.append(section('🏙️ Interrupciones Realizadas por Municipio'))

    interrupciones_headers = [
        'Municipio',
        'Primario',
        'Secund.',
        'Servicio',
        'Cancel.',
        'Tiempo Prom.',
        'Totales',
        'Vol. Primarias',
        'Vol. Secund.',
        'Vol. Servicio'
    ]

    interrupciones_rows = []
    for m in context.get('interrupciones_municipio') or []:
        interrupciones_rows.append([
            m.get('municipio', ''),
            m.get('primario', 0),
            m.get('secundarias', 0),
            m.get('servicio', 0),
            m.get('canceladas', 0),
            m.get('tiempo_promedio', 0),
            m.get('totales', 0),
            m.get('vol_primarias', 0),
            m.get('vol_secundarias', 0),
            m.get('vol_servicio', 0),
        ])

    total_int = context.get('total_interrupciones') or {}
    if interrupciones_rows:
        interrupciones_rows.append([
            'Total',
            total_int.get('primario', 0),
            total_int.get('secundarias', 0),
            total_int.get('servicio', 0),
            total_int.get('canceladas', 0),
            total_int.get('tiempo_promedio', 0),
            total_int.get('totales', 0),
            total_int.get('vol_primarias', 0),
            total_int.get('vol_secundarias', 0),
            total_int.get('vol_servicio', 0),
        ])

    parts.append(
        table(
            interrupciones_headers,
            interrupciones_rows,
            empty_text='Sin interrupciones registradas por municipio.'
        )
    )

    # =====================================================================
    # INTERRUPCIONES POR HORA
    # =====================================================================
    parts.append(section('🕐 Interrupciones por Rango de Hora'))

    horas_headers = ['Municipio', '🌙 Madrugada', '☀️ Mañana', '🌅 Tarde', '🌃 Noche', 'Total']
    horas_rows = []

    for h in context.get('interrupciones_hora') or []:
        horas_rows.append([
            h.get('municipio', ''),
            h.get('madrugada', 0),
            h.get('mania', 0),
            h.get('tarde', 0),
            h.get('noche', 0),
            h.get('total', 0),
        ])

    total_horas = context.get('total_horas') or {}
    if horas_rows:
        horas_rows.append([
            'Total',
            total_horas.get('madrugada', 0),
            total_horas.get('mania', 0),
            total_horas.get('tarde', 0),
            total_horas.get('noche', 0),
            total_horas.get('total', 0),
        ])

    parts.append(
        table(
            horas_headers,
            horas_rows,
            empty_text='Sin datos de interrupciones por hora.'
        )
    )

    # =====================================================================
    # TIU
    # =====================================================================
    parts.append(section('📊 TIU Mensual y Acumulado del Mes'))

    tiu_provincial = context.get('tiu_provincial') or {}
    parts.append(subsection('🏛️ Resultado Provincial'))
    parts.append(
        table(
            ['', 'Mes Plan', 'Mes Real', 'Mes %', 'Acum Plan', 'Acum Real', 'Diferencia', 'Acum %'],
            [
                [
                    'Provincia',
                    num(tiu_provincial.get('mes_plan')),
                    num(tiu_provincial.get('mes_real')),
                    f"{num(tiu_provincial.get('mes_porc'))}%",
                    num(tiu_provincial.get('acum_plan')),
                    num(tiu_provincial.get('acum_real')),
                    num(tiu_provincial.get('diferencia')),
                    f"{num(tiu_provincial.get('porcentaje'))}%",
                ]
            ],
            empty_text='Sin TIU provincial.'
        )
    )

    tiu_unidades = context.get('tiu_unidades') or []
    tiu_rows = []
    for u in tiu_unidades[:20]:
        tiu_rows.append([
            u.get('unidad', ''),
            num(u.get('mes_plan')),
            num(u.get('mes_real')),
            f"{num(u.get('mes_porc'))}%",
            num(u.get('acum_plan')),
            num(u.get('acum_real')),
            num(u.get('diferencia')),
            f"{num(u.get('porcentaje'))}%",
            u.get('ultima', ''),
        ])

    parts.append(subsection('📋 Detalle por Unidad (Top 20)'))
    parts.append(
        table(
            [
                'Unidad',
                'Mes Plan',
                'Mes Real',
                'Mes %',
                'Acum Plan',
                'Acum Real',
                'Diferencia',
                'Acum %',
                'Hasta'
            ],
            tiu_rows,
            empty_text='Sin datos de TIU por unidad.'
        )
    )

    # =====================================================================
    # TRANSFORMADORES DAÑADOS
    # =====================================================================
    transformadores = context.get('transformadores_danados') or []
    parts.append(section(f'⚡ Transformadores Dañados ({len(transformadores)})'))

    transformadores_rows = []
    for t in transformadores[:20]:
        transformadores_rows.append([
            t.get('codigo', ''),
            t.get('capacidad', ''),
            t.get('voltaje', ''),
            t.get('fecha', ''),
            t.get('municipio', ''),
            t.get('tipo_cliente', ''),
            t.get('cliente_afectado', ''),
        ])

    parts.append(
        table(
            ['Código', 'Capacidad', 'Voltaje', 'Fecha', 'Municipio', 'Tipo Cliente', 'Cliente Afectado'],
            transformadores_rows,
            empty_text='Sin transformadores dañados registrados.'
        )
    )

    # =====================================================================
    # DAÑOS A LA PROPIEDAD
    # =====================================================================
    danos = context.get('danos_propiedad') or []
    parts.append(section(f'🔧 Daño a la Propiedad ({len(danos)})'))

    danos_rows = []
    for d in danos[:20]:
        danos_rows.append([
            d.get('informante', ''),
            d.get('id_defecto', ''),
            d.get('queja', ''),
            d.get('fecha', ''),
            d.get('instalacion', ''),
            d.get('pueblo', ''),
            d.get('observaciones', ''),
        ])

    parts.append(
        table(
            ['Informante', 'ID Defecto', 'Queja', 'Fecha', 'Instalación', 'Pueblo', 'Observaciones'],
            danos_rows,
            empty_text='Sin daños a la propiedad registrados.'
        )
    )

    # =====================================================================
    # PARQUES EÓLICOS
    # =====================================================================
    parques = context.get('parques_eolicos') or []
    parts.append(section(f'🌬️ Disponibilidad Parque Eólicos ({len(parques)})'))

    parques_rows = []
    for p in parques[:20]:
        parques_rows.append([
            p.get('parque', ''),
            p.get('maquina', ''),
            p.get('fecha', ''),
            p.get('disponibilidad', ''),
            p.get('ultimo_evento', ''),
            p.get('potencia', ''),
            p.get('observaciones', ''),
        ])

    parts.append(
        table(
            ['Parque Eólico', 'Máquina', 'Fecha', 'Disponibilidad', 'Último Evento', 'Potencia', 'Observaciones'],
            parques_rows,
            empty_text='Sin datos de parques eólicos.'
        )
    )

    parts.append(
        f"<p><b>Porciento Disponibilidad:</b> {e(context.get('porciento_disponibilidad', 0))}%</p>"
    )

    # =====================================================================
    # DETALLES DE AFECTACIONES
    # =====================================================================
    detalles = context.get('detalles_afectaciones') or []
    parts.append(section(f'📋 Detalles de Afectaciones ({len(detalles)})'))

    detalles_rows = []
    for det in detalles[:20]:
        detalles_rows.append([
            det.get('instalacion', ''),
            det.get('voltaje', ''),
            det.get('zonas_afectadas', ''),
            det.get('fecha_inicio', ''),
            det.get('causa', ''),
            det.get('tiempo_afectacion_hhmm', ''),
            det.get('tiempo_afectacion', ''),
            det.get('total_clientes', 0),
            det.get('explicacion', ''),
        ])

    parts.append(
        table(
            [
                'Instalación',
                'Voltaje kV',
                'Zonas Afectadas',
                'Fecha Inicio',
                'Causa',
                'Tiempo (HH:MM)',
                'Tiempo Afectación',
                'Total Clientes',
                'Explicación'
            ],
            detalles_rows,
            empty_text='Sin detalles de afectaciones registrados.'
        )
    )

    # =====================================================================
    # OBSERVACIONES
    # =====================================================================
    parts.append(section('📝 Observaciones'))
    parts.append(f"<p>{e(context.get('observaciones') or 'Sin observaciones.')}</p>")

    # =====================================================================
    # FOOTER
    # =====================================================================
    parts.append(f'''
    <p style="margin-top:20px; font-size:9pt; color:#666;">
        Sistema SIGERE - UNE Holguín | Parte Diario |
        Generado automáticamente el {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}
    </p>
    ''')

    style = '''
    <style>
        body {
            font-family: Calibri, Arial, sans-serif;
            font-size: 11pt;
            color: #222;
        }
        h1 {
            color: #1f3864;
            font-size: 18pt;
            border-bottom: 2px solid #1f3864;
            padding-bottom: 5px;
        }
        h2 {
            font-size: 13pt;
            color: #ffffff;
            background: #2e5395;
            padding: 5px;
            margin-top: 15px;
            margin-bottom: 5px;
        }
        h4 {
            margin-bottom: 3px;
            margin-top: 10px;
            color: #1f3864;
        }
        table {
            border-collapse: collapse;
            width: 100%;
            margin-bottom: 12px;
            font-size: 9pt;
        }
        th, td {
            border: 1px solid #000;
            padding: 4px;
            vertical-align: top;
        }
        th {
            background: #d9e2f3;
        }
    </style>
    '''

    return f'''
<html>
<head>
<meta charset="utf-8">
{style}
</head>
<body>
{''.join(parts)}
</body>
</html>
'''


# =============================================================================
# FUNCIÓN: ENVIAR PARTE DIARIO POR CORREO
# =============================================================================
def enviar_parte_diario():
    """
    Genera y envía por correo el Parte Diario.
    Se programa para las 6:00 AM.
    """
    unique_id = uuid.uuid4().hex[:6]

    try:
        logger.info(f"📋 Iniciando envío Parte Diario [ID:{unique_id}]...")

        fecha_seleccionada = datetime.now().date()

        # Obtener contexto completo del Parte Diario
        context = _get_parte_diario_context(fecha_seleccionada, user=None)

        # Como se ejecuta automático, cambiamos "Usuario" por Scheduler
        if not context.get('despachador') or context.get('despachador') == 'Usuario':
            context['despachador'] = 'Scheduler SIGERE'

        # Generar HTML
        html_content = _generar_html_parte_diario(context, fecha_seleccionada)

        # Nombre del documento adjunto
        doc_filename = f"Parte_Diario_{fecha_seleccionada.strftime('%Y%m%d')}.doc"

        # Resumen para asunto
        total_interrupciones = (context.get('total_interrupciones') or {}).get('totales', 0)
        total_clientes_afectados = sum(
            m.get('clientes_afectados', 0)
            for m in context.get('municipios', [])
        )

        subject = (
            f"📋 Parte Diario - {fecha_seleccionada.strftime('%d/%m/%Y')} | "
            f"{total_interrupciones} interrupciones | "
            f"{total_clientes_afectados:,} clientes afectados [ID:{unique_id}]"
        )

        # Destinatarios
        recipient_list = [
            email.strip()
            for email in os.environ.get('EMAIL_RECIPIENTS_PARTE_DIARIO', '').split(',')
            if email.strip()
        ]

        # Si no hay destinatarios específicos, puedes usar los del cuadro de mando
        if not recipient_list:
            recipient_list = [
                email.strip()
                for email in os.environ.get('EMAIL_RECIPIENTS_CUADRO', '').split(',')
                if email.strip()
            ]

        logger.info(f"📤 Enviando Parte Diario a: {recipient_list}")

        if recipient_list:
            # Detectamos si la variable de bytes se llama doc_bytes o es el html_content
            adjunto_bytes = doc_bytes if 'doc_bytes' in locals() else html_content.encode('utf-8')
        
            num_sent = enviar_correo_smtp(
                subject=subject,
                html_content=html_content,
                recipient_list=recipient_list,
                doc_filename=doc_filename,
                doc_bytes=adjunto_bytes
            )
            logger.info(f"✅ Parte Diario enviado. (Servidor: {num_sent})")
        else:
            logger.warning("⚠️ No hay destinatarios para PARTE DIARIO.")

    except Exception as e:
        logger.error(f"❌ Error en tarea Parte Diario: {e}")
        logger.error(traceback.format_exc())


# =========================================================================
# CONFIGURACIÓN DEL PLANIFICADOR (ACTUALIZADO)
# =========================================================================
sched = BlockingScheduler()

# -------------------------------------------------------------------------
# TAREA 1: Cuadro de Mando - 8:10 AM
# -------------------------------------------------------------------------
@sched.scheduled_job('cron', id='tarea_diaria', day_of_week='mon-sun', hour=8, minute=10)
def job_diario():
    enviar_cuadro_mando()

# -------------------------------------------------------------------------
# TAREA 1b: Cuadro de Mando - Refuerzo 10:10 AM
# -------------------------------------------------------------------------
@sched.scheduled_job('cron', id='tarea_diaria_refuerzo', day_of_week='mon-sun', hour=10, minute=10)
def job_diario_refuerzo():
    enviar_cuadro_mando()

# -------------------------------------------------------------------------
# TAREA 2: Reporte Comparativo - Cada 30 min (8 AM - 4:30 PM)
# -------------------------------------------------------------------------
@sched.scheduled_job('cron', id='tarea_periodica', day_of_week='mon-sun', 
                     hour='8-16', minute='15,45')  # ← Cambiado
def job_periodico_interval():
    enviar_comparativo()

# -------------------------------------------------------------------------
# TAREA 3: Reporte Comparativo - Horarios Extra
# -------------------------------------------------------------------------
@sched.scheduled_job('cron', id='tarea_18', day_of_week='mon-sun', hour=18, minute=0)
def job_18():
    enviar_comparativo()
@sched.scheduled_job('cron', id='tarea_20', day_of_week='mon-sun', hour=20, minute=0)
def job_20():
    enviar_comparativo()
@sched.scheduled_job('cron', id='tarea_22', day_of_week='mon-sun', hour=22, minute=0)
def job_22():
    enviar_comparativo()
@sched.scheduled_job('cron', id='tarea_06', day_of_week='mon-sun', hour=6, minute=0)
def job_06():
    enviar_comparativo()
@sched.scheduled_job('cron', id='tarea_07', day_of_week='mon-sun', hour=7, minute=0)
def job_07():
    enviar_comparativo()

# -------------------------------------------------------------------------
# TAREA RESUMEN APAGÓN - 5 veces al día
# -------------------------------------------------------------------------
# Horarios: 8:00 AM, 10:00 AM, 1:00 PM, 4:00 PM, 9:00 PM
@sched.scheduled_job('cron', id='tarea_resumen_apagon', day_of_week='mon-sun', hour='8,10,13,16,21', minute=0)
def job_resumen_apagon():
    enviar_resumen_apagon()

# -------------------------------------------------------------------------
# TAREA 4: Tiempo Continua - 9:00 AM (Lunes a Viernes)
# -------------------------------------------------------------------------
@sched.scheduled_job('cron', id='tarea_diaria_manana', day_of_week='mon-fri', hour=9, minute=0)
def job_tiempo_continuo():
    enviar_tiempo_continua()

# -------------------------------------------------------------------------
# TAREA 5: Tiempo Continua - 4:45 PM (Lunes a Viernes)
# -------------------------------------------------------------------------
@sched.scheduled_job('cron', id='tarea_tarde_tiempo', day_of_week='mon-fri', hour=16, minute=45)
def job_tiempo_continuo_tiempo():
    try:
        logger.info("🌙 Ejecutando envío vespertino de Tiempo Continua...")
        enviar_tiempo_continua()
        logger.info("✅ Envío vespertino finalizado.")
    except Exception as e:
        logger.error(f"❌ Error en tarea vespertina: {e}")
    

# -------------------------------------------------------------------------
# TAREA 6: Parte CD - 7:00 AM (Diario)
# -------------------------------------------------------------------------
@sched.scheduled_job('cron', id='tarea_parte_cd', day_of_week='mon-sun', hour=7, minute=0)
def job_parte_cd():
    enviar_parte_cd()

# -------------------------------------------------------------------------
# TAREA 7: Cuadro de Mando - Refuerzo 9:25 AM
# -------------------------------------------------------------------------
@sched.scheduled_job('cron', id='tarea_diaria_refuerzo1', day_of_week='mon-sun', hour=9, minute=25)
def job_parte_cd_refuerzo():
    enviar_parte_cd()

# -------------------------------------------------------------------------
# TAREA 8: Parte Diario - 6:05 AM
# -------------------------------------------------------------------------
@sched.scheduled_job(
    'cron',
    id='parte_diario_0605',
    day_of_week='mon-sun',
    hour=6, minute=5,
    max_instances=1,
    coalesce=True,
    misfire_grace_time=300
)
def job_parte_diario_0605():
    enviar_parte_diario()

# =========================================================================
# MAIN
# =========================================================================
if __name__ == "__main__":
    logger.info("🚀 Iniciando Scheduler SIGEDE con APScheduler...")
    logger.info("📋 Tareas programadas:")
    for job in sched.get_jobs():
        logger.info(f"  → {job.id}: {job.trigger}")
    try:
        sched.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("🛑 Scheduler detenido.")