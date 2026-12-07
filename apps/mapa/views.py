import logging
import json
import hashlib
import math
import os
import re
from datetime import datetime, timedelta
from collections import defaultdict
from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods
from django.contrib.auth.decorators import login_required, user_passes_test
from django.views.decorators.csrf import csrf_exempt

from apps.legacy.db_connections import execute_query
from apps.ctos_info import (
    get_circuitos_13,          get_circuitos_33,      get_mapa_nombres_13,       get_mapa_nombres_33,
    get_codigos_circuitos_13,  get_herencia_interna,  get_herencia_manual,       get_mapa_municipio,
    get_indices_busqueda,      get_orden_municipios,  execute_with_retry,        get_mapa_bloques,
    # Helpers útiles que están centralizados en ctos_info.py
    _identificar_municipio,          _sumar_clientes_municipio,         _obtener_mapa_herencia_inversa,
    _buscar_en_herencia_inversa,     _obtener_y_procesar_vinculados,    _limpiar_codigo,
    _buscar_clientes_para_codigo,    _obtener_mapa_clientes,            _obtener_mapa_clientes_ap,
    _obtener_padre_13kv,             _obtener_clientes_subsistema_v2,   _aplicar_herencia_eventos,
    _buscar_nombres_circuitos,       _verificar_integridad_datos,       _get_info_circuito,
    _filtrar_cerrados_por_malla,     _filtrar_abiertos_por_malla,       _procesar_cerrados_base,
)

logger = logging.getLogger(__name__)

COORDENADAS_MUNICIPIOS = {
    'Holguín': {'lat': 20.8877, 'lng': -76.2622}, 'Gibara': {'lat': 21.1058, 'lng': -76.1369},
    'Rafael Freyre': {'lat': 21.1833, 'lng': -75.7000}, 'Banes': {'lat': 20.9667, 'lng': -75.7000},
    'Antilla': {'lat': 20.8500, 'lng': -75.7500}, 'Báguano': {'lat': 20.7667, 'lng': -76.0333},
    'Calixto García': {'lat': 20.8500, 'lng': -76.6000}, 'Cacocum': {'lat': 20.7333, 'lng': -76.4167},
    'Urbano Noris': {'lat': 20.6333, 'lng': -76.1333}, 'Cueto': {'lat': 20.6500, 'lng': -76.4000},
    'Mayarí': {'lat': 20.6500, 'lng': -75.6833}, 'Frank País': {'lat': 20.7167, 'lng': -75.9333},
    'Sagua': {'lat': 20.5833, 'lng': -75.2333}, 'Moa': {'lat': 20.6417, 'lng': -74.9167},
}

def get_jitter(codigo, lat, lng):
    h = int(hashlib.md5(codigo.encode()).hexdigest(), 16)
    angle = (h % 360) * (math.pi / 180)
    radius = 0.015 + ((h >> 8) % 15) * 0.001
    return lat + radius * math.cos(angle), lng + radius * math.sin(angle)

def is_root(user):
    return user.is_authenticated and user.is_superuser


@csrf_exempt
@login_required
@user_passes_test(is_root)
@require_http_methods(["POST"])
def actualizar_coordenadas(request):
    try:
        data = json.loads(request.body)
        from apps.mapa.models import CoordenadasCircuito
        codigo = data.get('nombre')
        latitud = float(data.get('latitud'))
        longitud = float(data.get('longitud'))
        
        if not codigo or latitud is None or longitud is None:
            return JsonResponse({'error': 'Datos incompletos'}, status=400)
        
        nombre_circuito, municipio_circuito = "", ""
        for item in get_circuitos_13():
            if _limpiar_codigo(item['codigo']) == _limpiar_codigo(codigo):
                nombre_circuito = item['circuito']
                municipio_circuito = item['municipio']
                break
                
        coord, created = CoordenadasCircuito.objects.update_or_create(
            codigo=_limpiar_codigo(codigo),
            defaults={'nombre': nombre_circuito, 'municipio': municipio_circuito,
                      'latitud': latitud, 'longitud': longitud, 'actualizado_por': request.user.username}
        )
        return JsonResponse({'success': True, 'message': 'Coordenadas guardadas correctamente'})
    except Exception as e:
        logger.error(f"Error guardando coordenadas: {e}")
        return JsonResponse({'error': str(e)}, status=500)


def obtener_consumos_modbus():
    """
    Lee el data.json generado por la app Modbus y extrae el consumo (P en kW).
    Aplica limpieza robusta de códigos para asegurar match perfecto.
    """
    consumo_map = {}
    
    # Rutas posibles donde el hilo de Modbus puede estar guardando data.json
    posibles_rutas = [
        os.path.join(settings.BASE_DIR, 'data.json'),
        os.path.join(settings.BASE_DIR, 'Modbus', 'data.json'),
        os.path.join(settings.BASE_DIR, '..', 'data.json'),
        os.path.join(settings.BASE_DIR, '..', 'Modbus', 'data.json'),
        os.path.join(settings.BASE_DIR, 'webapps', 'data.json'),
        os.path.join(settings.BASE_DIR, 'webapps', 'Modbus', 'data.json'),
        os.path.join(settings.BASE_DIR, '..', 'webapps', 'data.json'),
        os.path.join(settings.BASE_DIR, '..', 'webapps', 'Modbus', 'data.json'),
        os.path.join(settings.BASE_DIR, 'SWAD', 'webapps', 'data.json'),
        os.path.join(settings.BASE_DIR, 'SWAD', 'webapps', 'Modbus', 'data.json'),
        os.path.join(settings.BASE_DIR, '..', 'SWAD', 'webapps', 'data.json'),
        os.path.join(settings.BASE_DIR, '..', 'SWAD', 'webapps', 'Modbus', 'data.json'),
        'data.json',
        os.path.join(os.getcwd(), 'data.json'),
    ]
    
    file_path = None
    for ruta in posibles_rutas:
        if os.path.exists(ruta):
            file_path = os.path.abspath(ruta)
            logger.info(f"✅ data.json encontrado en: {file_path}")
            break
            
    if not file_path:
        logger.warning(f"⚠️ No se encontró data.json. BASE_DIR={settings.BASE_DIR}, CWD={os.getcwd()}")
        return consumo_map

    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            
        if isinstance(data, list) and len(data) > 0:
            latest_data = data[-1]
            logger.info(f"📊 Leyendo registro más reciente de {len(data)} totales")
            
            # Recorremos las subestaciones
            for substation, circuits in latest_data.items():
                if isinstance(circuits, dict):
                    for circuit_code, measurements in circuits.items():
                        if isinstance(measurements, dict) and 'P' in measurements:
                            # LIMPIEZA ROBUSTA: Quita guiones, espacios y pasa a mayúsculas
                            cod_clean = _limpiar_codigo(str(circuit_code))
                            if cod_clean:
                                try:
                                    val = float(measurements['P'])
                                    consumo_map[cod_clean] = val
                                except (ValueError, TypeError):
                                    consumo_map[cod_clean] = 0.0
        
        logger.info(f"✅ Consumos extraídos: {len(consumo_map)} circuitos")
        
        # Log de muestra para debug
        if consumo_map:
            muestra = list(consumo_map.items())[:10]
            logger.info(f"📋 Muestra de consumos: {muestra}")
        
        # ==========================================================
        # APLICAR HERENCIA 33kV -> 13kV PARA CONSUMO
        # Si la línea de 33kV está en 0 (caída), todos sus hijos de 13kV también están en 0
        # ==========================================================
        herencia_aplicada = 0
        for cod_33_raw, lista_13 in get_herencia_manual().items():
            cod_33_clean = _limpiar_codigo(str(cod_33_raw))
            val_33 = consumo_map.get(cod_33_clean)
            if val_33 is not None and val_33 == 0:
                for cod_13 in lista_13:
                    cod_13_clean = _limpiar_codigo(str(cod_13))
                    if cod_13_clean:
                        consumo_map[cod_13_clean] = 0.0
                        herencia_aplicada += 1
        
        if herencia_aplicada > 0:
            logger.info(f"🔗 Herencia 33kV->13kV aplicada a consumo: {herencia_aplicada} circuitos forzados a 0")
        
        # ==========================================================
        # APLICAR HERENCIA INTERNA 13kV -> 13kV PARA CONSUMO
        # ==========================================================
        herencia_interna = 0
        for cod_padre_raw, lista_hijos in get_herencia_interna().items():
            cod_padre_clean = _limpiar_codigo(str(cod_padre_raw))
            val_padre = consumo_map.get(cod_padre_clean)
            if val_padre is not None and val_padre == 0:
                for cod_hijo in lista_hijos:
                    cod_hijo_clean = _limpiar_codigo(str(cod_hijo))
                    if cod_hijo_clean:
                        consumo_map[cod_hijo_clean] = 0.0
                        herencia_interna += 1
        
        if herencia_interna > 0:
            logger.info(f"🔗 Herencia interna 13kV aplicada a consumo: {herencia_interna} circuitos")
        
    except Exception as e:
        logger.error(f"Error leyendo data.json de Modbus: {e}", exc_info=True)
        
    return consumo_map


@login_required
def mapa_view(request):
    return render(request, 'mapa/mapa.html', {'es_root': request.user.is_superuser})


@login_required
@require_http_methods(["GET"])
def gis_api_view(request):
    try:
        # =========================================================================
        # 1. PREPARAR CÓDIGOS ESTÁTICOS 13kV
        # =========================================================================
        codigos_estaticos_13 = set()
        mapa_datos_estaticos = {}
        
        for item in get_circuitos_13():
            cod = str(item.get('codigo', '')).strip().upper()
            if cod:
                cod_limpio = _limpiar_codigo(cod)
                codigos_estaticos_13.add(cod_limpio)
                mapa_datos_estaticos[cod_limpio] = {
                    'nombre': item.get('circuito'),
                    'municipio': item.get('municipio'),
                    'codigo_original': item.get('codigo')
                }
                # Alias sin H para búsquedas flexibles
                if cod_limpio.startswith('H') and len(cod_limpio) > 1:
                    mapa_datos_estaticos[cod_limpio[1:]] = mapa_datos_estaticos[cod_limpio]
        
        if not codigos_estaticos_13:
            return JsonResponse({'type': 'FeatureCollection', 'features': []})
        
        # =========================================================================
        # 2. INCLUIR CÓDIGOS 33kV PADRES EN LA BÚSQUEDA (CLAVE PARA HERENCIA)
        # =========================================================================
        codigos_a_buscar_db = set(codigos_estaticos_13)
        for padre in get_herencia_manual().keys():
            codigos_a_buscar_db.add(_limpiar_codigo(str(padre)))
        
        # =========================================================================
        # 3. CONSULTAR EVENTOS (Incluye 13kV + 33kV padres)
        # =========================================================================
        codigos_sql = ", ".join([f"'{c}'" for c in codigos_a_buscar_db])
        q = f"""
            SELECT Desconectivo, HoraFecha, Accion
            FROM dbo.manipulaciones WITH (NOLOCK)
            WHERE Desconectivo IN ({codigos_sql})
            AND Accion IN (1, 2)
            AND (Anulada IS NULL OR Anulada = 0)
            AND HoraFecha >= DATEADD(day, -7, GETDATE())
            ORDER BY Desconectivo, HoraFecha ASC
        """
        eventos_por_desc = defaultdict(list)
        for row in (execute_query('sigere', q) or []):
            desc = _limpiar_codigo(row.get('Desconectivo', ''))
            if desc:
                eventos_por_desc[desc].append(row)

        # =========================================================================
        # 4. Y  5. centraLIZADA
        # =========================================================================
        eventos_por_desc = _aplicar_herencia_eventos(
            eventos_por_desc, include_33kv=False
        )

        # =========================================================================
        # 6. OBTENER CLIENTES Y CONSUMOS
        # =========================================================================
        mapa_clientes = _obtener_clientes_subsistema_v2(list(codigos_estaticos_13))
        consumo_map = obtener_consumos_modbus()
        
        # =========================================================================
        # 7. PROCESAR CIRCUITOS Y CONSTRUIR GEOJSON
        # =========================================================================
        now = datetime.now()
        features = []
        stats = {'success': 0, 'danger': 0, 'secondary': 0}
        
        for cod_limpio in codigos_estaticos_13:
            info_base = mapa_datos_estaticos.get(cod_limpio)
            if not info_base:
                continue
            
            municipio = info_base['municipio']
            if municipio == 'Fpais':
                municipio = 'Frank País'
            
            # Coordenadas
            try:
                from apps.mapa.models import CoordenadasCircuito
                coord_pers = CoordenadasCircuito.objects.get(codigo=cod_limpio)
                lat_jitter, lng_jitter = coord_pers.latitud, coord_pers.longitud
            except CoordenadasCircuito.DoesNotExist:
                coords_mun = COORDENADAS_MUNICIPIOS.get(municipio, {'lat': 20.88, 'lng': -76.26})
                lat_jitter, lng_jitter = get_jitter(cod_limpio, coords_mun['lat'], coords_mun['lng'])
            
            eventos = eventos_por_desc.get(cod_limpio, [])
            clientes_val = mapa_clientes.get(cod_limpio, 0)
            
            # CONSUMO
            consumo_kw = consumo_map.get(cod_limpio, 0.0)
            
            # =========================================================================
            # LÓGICA DE ESTADO (CON HERENCIA APLICADA)
            # =========================================================================
            eventos.sort(key=lambda x: x['HoraFecha'])
            ultima_apertura = None
            ultimo_cierre = None
            
            # Buscar el último 1 (apertura)
            for ev in reversed(eventos):
                if ev.get('Accion') == 1:
                    ultima_apertura = ev['HoraFecha']
                    break
            
            # Si hay apertura, buscar cierre posterior
            if ultima_apertura:
                for ev in eventos:
                    if ev.get('Accion') == 2 and ev['HoraFecha'] > ultima_apertura:
                        ultimo_cierre = ev['HoraFecha']
                        break
            
            if ultima_apertura:
                if ultimo_cierre:
                    # CON CORRIENTE
                    delta = now - ultimo_cierre
                    uh = int(delta.total_seconds()) // 3600
                    um = (int(delta.total_seconds()) % 3600) // 60
                    us = int(delta.total_seconds()) % 60
                    tiempo_mostrar = f"{uh:02d}:{um:02d}:{us:02d}"
                    estado = 'Con Corriente'
                    estado_class = 'success'
                    stats['success'] += 1
                else:
                    # SIN CORRIENTE
                    delta = now - ultima_apertura
                    h = int(delta.total_seconds()) // 3600
                    m = (int(delta.total_seconds()) % 3600) // 60
                    s = int(delta.total_seconds()) % 60
                    tiempo_mostrar = f"{h:02d}:{m:02d}:{s:02d}"
                    estado = 'Sin Corriente'
                    estado_class = 'danger'
                    consumo_kw = 0.0  # Si está abierto, forzar consumo a 0
                    stats['danger'] += 1
            else:
                # SIN DATOS DE EVENTOS
                estado = 'Con Corriente'
                estado_class = 'secondary'
                tiempo_mostrar = "00:00:00"
                stats['secondary'] += 1
            
            # Redondear consumo
            consumo_kw = round(float(consumo_kw), 1)
            
            features.append({
                "type": "Feature",
                "properties": {
                    "codigo": info_base['codigo_original'],
                    "nombre": info_base['nombre'],
                    "municipio": municipio,
                    "estado": estado,
                    "estado_class": estado_class,
                    "tiempo": tiempo_mostrar,
                    "clientes": clientes_val,
                    "consumo_kw": consumo_kw
                },
                "geometry": {"type": "Point", "coordinates": [lng_jitter, lat_jitter]}
            })
        
        logger.info(f"✅ Mapa generado: {len(features)} circuitos | 🟢{stats['success']} 🔴{stats['danger']} ⚪{stats['secondary']}")
        
        return JsonResponse({'type': 'FeatureCollection', 'features': features})
        
    except Exception as e:
        logger.error(f"Error en GIS API: {e}", exc_info=True)
        return JsonResponse({'type': 'FeatureCollection', 'features': [], 'error': str(e)}, status=200)