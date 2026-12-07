import logging
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from apps.legacy.db_connections import execute_query

from apps.ctos_info import (
    get_circuitos_13,
    get_circuitos_33,
    _obtener_clientes_subsistema_v2,
    _limpiar_codigo,
    _obtener_mapa_clientes_ap,
)

logger = logging.getLogger(__name__)

# =========================================================================
# VISTA: Home del Módulo Clientes
# =========================================================================
@login_required
def clientes_home(request):
    return render(request, 'clientes/home.html')

# =========================================================================
# VISTA: Clientes por Circuito y Banco
# =========================================================================
@login_required
def clientes_circuito_banco(request):
    municipio = request.GET.get('Municipio', '%')
    circuito = request.GET.get('Voltaje', '%')
    
    municipios = execute_query('sigere', "SELECT nombre FROM EstructurasAdministrativas WHERE tipo=3 ORDER BY nombre")
    circuitos = execute_query('sigere_report', "SELECT nombre FROM HO_ListadoCircySub WHERE clasif IN ('U', 'K', 'J', 'X') ORDER BY nombre")
    
    datos = []
    if municipio != '%' or circuito != '%':
        query = f"EXEC dbo.WebHO_ClientesxCirc '{municipio}', '{circuito}'"
        try:
            datos = execute_query('sigere_report', query)
        except Exception as e:
            logger.error(f"Error en ClientesxCirc: {e}")

    context = {
        'municipios': municipios,
        'circuitos': circuitos,
        'datos': datos,
    }
    return render(request, 'clientes/circuito_banco.html', context)

# =========================================================================
# VISTA: Buscar Clientes
# =========================================================================
@login_required
def clientes_buscar(request):
    obe = request.GET.get('Obe', '%')
    tipo = request.GET.get('tipo', '%')
    ruta = request.GET.get('Ruta', '%')
    bco = request.GET.get('Bco', '%')
    codcli = request.GET.get('Codigo', '%')
    mes = request.GET.get('Mes', '%')

    unidades = execute_query('websigere', "EXEC dbo.Webcmg_GetEstObes")
    
    rutas = []
    bancos = []
    clientes = []
    
    # Solo mostrar filtros dependientes si se seleccionó una unidad específica
    if obe and obe != '%':
        rutas = execute_query('websigere', f"EXEC dbo.Webcmg_GetClientesRuta '{obe}'")
        bancos = execute_query('websigere', f"EXEC dbo.Webcmg_GetClientesBco '{obe}', '{ruta}'")
        
        query_buscar = f"EXEC dbo.Webcmg_BuscarClientes '{bco}', '{obe}', '{ruta}', '{codcli}', '{mes}', '{tipo}'"
        try:
            clientes = execute_query('websigere', query_buscar)
        except Exception as e:
            logger.error(f"Error en BuscarClientes: {e}")

    context = {
        'unidades': unidades,
        'rutas': rutas,
        'bancos': bancos,
        'clientes': clientes,
        'obe': obe,
        'tipo': tipo,
        'ruta': ruta,
        'bco': bco,
        'codcli': codcli,
        'mes': mes,
    }
    return render(request, 'clientes/buscar.html', context)

# =========================================================================
# VISTA: Clientes por Lugar Habitado
# =========================================================================
@login_required
def clientes_lugar_habitado(request):
    municipio = request.GET.get('Municipio', '%')
    lugar = request.GET.get('LugarHabitado', '%')
    
    municipios = execute_query('sigere', "SELECT nombre FROM EstructurasAdministrativas WHERE tipo=3 ORDER BY nombre")
    lugares = execute_query('sigere', "SELECT DISTINCT barriopueblo FROM bancotransformadores WHERE barriopueblo IS NOT NULL ORDER BY barriopueblo")
    
    datos = []
    if municipio != '%' or lugar != '%':
        query = f"EXEC dbo.WebHO_ClientesxBarrio '{municipio}', '{lugar}'"
        try:
            datos = execute_query('sigere_report', query)
        except Exception as e:
            logger.error(f"Error en ClientesxBarrio: {e}")

    context = {
        'municipios': municipios,
        'lugares': lugares,
        'datos': datos,
    }
    return render(request, 'clientes/lugar_habitado.html', context)

# =========================================================================
# VISTA: Resumen de Clientes por Municipio
# =========================================================================
@login_required
def clientes_resumen_municipio(request):
    datos = []
    try:
        datos = execute_query('websigere', "EXEC dbo.Compara_Clientes")
    except Exception as e:
        logger.error(f"Error en Compara_Clientes: {e}")
        
    return render(request, 'clientes/resumen_municipio.html', {'datos': datos})

# =========================================================================
# VISTA: Resumen de Clientes Provincial
# =========================================================================
@login_required
def clientes_resumen_provincial(request):
    datos = []
    try:
        datos = execute_query('websigere', "EXEC dbo.Compara_ClientesProv")
    except Exception as e:
        logger.error(f"Error en Compara_ClientesProv: {e}")
        
    return render(request, 'clientes/resumen_provincial.html', {'datos': datos})

# =========================================================================
# VISTA: Comparación TIU vs SIGECO
# =========================================================================
@login_required
def clientes_tiu_sigeco(request):
    municipios_param = request.GET.get('Municipios', '%')
    tipo = request.GET.get('Tipo', '%')
    
    municipios_list = execute_query('sigere', "SELECT nombre as municipios FROM estructurasadministrativas WHERE tipo=3 ORDER BY nombre")
    tipos_list = execute_query('sigere', "SELECT DISTINCT codigo as Tipo FROM bancotransformadores WHERE codigo IS NOT NULL ORDER BY codigo")
    
    datos = []
    if municipios_param != '%' or tipo != '%':
        query = f"EXEC dbo.Webho_ClienteTIUSIGECO '{municipios_param}', '{tipo}'"
        try:
            datos = execute_query('sigere_report', query)
        except Exception as e:
            logger.error(f"Error en ClienteTIUSIGECO: {e}")

    context = {
        'municipios_list': municipios_list,
        'tipos_list': tipos_list,
        'datos': datos,
    }
    return render(request, 'clientes/tiu_sigeco.html', context)



# =========================================================================
# VISTA: LISTADO DE INTERRUPTORES CON CLIENTES REALES
# =========================================================================
@login_required
def interruptores_clientes(request):
    """
    Muestra todos los interruptores de 13kV y 33kV con la cantidad real 
    de clientes obtenida del subsistema (con fallback AP si quedan en 0).
    """
    # =========================================================================
    # 1. OBTENER TODOS LOS CÓDIGOS DE INTERRUPTORES
    # =========================================================================
    todos_los_circuitos = []
    codigos_para_buscar = []

    # Circuitos 13kV
    for item in get_circuitos_13():
        codigo = str(item.get('codigo', '')).strip().upper()
        if codigo:
            codigo_limpio = _limpiar_codigo(codigo)
            todos_los_circuitos.append({
                'codigo': codigo,
                'codigo_limpio': codigo_limpio,
                'nombre': item.get('circuito', ''),
                'municipio': item.get('municipio', ''),
                'tipo': '13kV',
                'no': item.get('no', 0),
            })
            codigos_para_buscar.append(codigo_limpio)

    # Circuitos 33kV
    for item in get_circuitos_33():
        codigo = str(item.get('codigo', '')).strip().upper()
        if codigo:
            codigo_limpio = _limpiar_codigo(codigo)
            todos_los_circuitos.append({
                'codigo': codigo,
                'codigo_limpio': codigo_limpio,
                'nombre': item.get('circuito', ''),
                'municipio': item.get('municipio', ''),
                'tipo': '33kV',
                'no': item.get('no', 0),
            })
            codigos_para_buscar.append(codigo_limpio)

    # =========================================================================
    # 2. OBTENER CLIENTES REALES (patrón unificado: subsistema + fallback AP)
    # =========================================================================
    mapa_clientes = {}
    if codigos_para_buscar:
        try:
            mapa_clientes = _obtener_clientes_subsistema_v2(codigos_para_buscar)

            # Fallback: buscar en ap_circuitos los códigos que quedaron en 0
            faltantes = [c for c, v in mapa_clientes.items() if v == 0]
            if faltantes:
                ap = _obtener_mapa_clientes_ap(faltantes)
                for k, v in ap.items():
                    if v > 0 and not mapa_clientes.get(k):
                        mapa_clientes[k] = v

            logger.info(f"✅ Clientes obtenidos para {len(mapa_clientes)} interruptores")
        except Exception as e:
            logger.error(f"Error obteniendo clientes: {e}")
            mapa_clientes = {}

    # =========================================================================
    # 3. ASIGNAR CLIENTES A CADA INTERRUPTOR
    # =========================================================================
    total_clientes_13kv = 0
    total_clientes_33kv = 0
    total_interruptores = len(todos_los_circuitos)
    interruptores_sin_clientes = 0

    for circuito in todos_los_circuitos:
        codigo_limpio = circuito['codigo_limpio']
        clientes = mapa_clientes.get(codigo_limpio, 0)
        circuito['clientes'] = clientes

        if clientes == 0:
            interruptores_sin_clientes += 1

        if circuito['tipo'] == '13kV':
            total_clientes_13kv += clientes
        else:
            total_clientes_33kv += clientes

    # =========================================================================
    # 4. ORDENAR Y AGRUPAR POR MUNICIPIO
    # =========================================================================
    todos_los_circuitos.sort(key=lambda x: (x['municipio'], x['tipo'], x['codigo']))

    municipios_dict = {}
    for circuito in todos_los_circuitos:
        mun = circuito['municipio']
        if mun not in municipios_dict:
            municipios_dict[mun] = {
                'municipio': mun,
                'circuitos_13kv': [],
                'circuitos_33kv': [],
                'total_clientes_mun': 0,
            }

        if circuito['tipo'] == '13kV':
            municipios_dict[mun]['circuitos_13kv'].append(circuito)
        else:
            municipios_dict[mun]['circuitos_33kv'].append(circuito)

        municipios_dict[mun]['total_clientes_mun'] += circuito['clientes']

    municipios_lista = sorted(municipios_dict.values(), key=lambda x: x['municipio'])

    context = {
        'title': 'Interruptores con Clientes Reales',
        'todos_los_circuitos': todos_los_circuitos,
        'municipios': municipios_lista,
        'total_interruptores': total_interruptores,
        'total_clientes_13kv': total_clientes_13kv,
        'total_clientes_33kv': total_clientes_33kv,
        'total_clientes': total_clientes_13kv + total_clientes_33kv,
        'interruptores_sin_clientes': interruptores_sin_clientes,
    }

    return render(request, 'clientes/interruptores_clientes.html', context)