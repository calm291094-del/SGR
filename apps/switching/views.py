from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
import logging
from datetime import datetime

# Importamos la conexión
from apps.legacy.db_connections import execute_query

logger = logging.getLogger(__name__)

# =============================================================================
# VISTA: Bancos Abiertos
# =============================================================================
@login_required
def bancos_abiertos(request):
    context = {
        'title': 'Bancos Abiertos - Switching',
        'data': [],
        'error': None,
        'timestamp': datetime.now().strftime('%d/%m/%Y %H:%M')
    }
    
    try:
        # ⚡ CORRECCIÓN CRÍTICA: Usar 'websigere' en lugar de 'switching'
        # El archivo ASP incluía WebSigere.asp
        query = "EXEC dbo.Web_SW_Listado_Bancos"
        data = execute_query('websigere', query)
        
        if data:
            context['data'] = data
            context['total'] = len(data)
            logger.info(f"✅ Bancos cargados: {len(data)} registros")
        
    except Exception as e:
        logger.error(f"❌ Error bancos: {e}")
        context['error'] = f"Error al cargar bancos: {str(e)[:100]}"
    
    return render(request, 'switching/bancos.html', context)

# =============================================================================
# VISTA: Desconectivos Anormales
# =============================================================================
@login_required
def desconectivos_anormales(request):
    context = {
        'title': 'Desconectivos Anormales - Switching',
        'data': [],
        'error': None,
        'timestamp': datetime.now().strftime('%d/%m/%Y %H:%M')
    }
    
    try:
        # ⚡ CORRECCIÓN CRÍTICA: Usar 'websigere'
        query = "EXEC dbo.Web_SW_Listado_Desconectivos"
        data = execute_query('websigere', query)
        
        if data:
            context['data'] = data
            context['total'] = len(data)
            logger.info(f"✅ Desconectivos cargados: {len(data)} registros")
            
    except Exception as e:
        logger.error(f"❌ Error desconectivos: {e}")
        context['error'] = f"Error al cargar desconectivos: {str(e)[:100]}"
        
    return render(request, 'switching/desconectivos.html', context)


# =============================================================================
# VISTA: Hoja Switching (con filtros)
# =============================================================================
@login_required
def listado_switching(request):
    """
    Hoja de switching con filtros de búsqueda.
    SP: dbo.Web_SW_Listado(Puesto, Usuario, Fecha1, Fecha2, Cerrado, Abierto, Arrastre, Desconectivo)
    """
    context = {
        'title': 'Hoja Switching',
        'data': [],
        'filters': {
            'puesto': request.GET.get('Puesto', '-1'),
            'usuario': request.GET.get('Usuario', '-1'),
            'fecha1': request.GET.get('Fecha1', datetime.now().strftime('%d/%m/%Y')),
            'fecha2': request.GET.get('Fecha2', datetime.now().strftime('%d/%m/%Y')),
            'bloque': request.GET.get('Bloque', '0'),
            'bco': request.GET.get('Bco', '%'),
        },
        'error': None,
        'timestamp': datetime.now().strftime('%d/%m/%Y %H:%M')
    }
    
    try:
        f = context['filters']
        # Construir parámetros para el SP
        params = [
            f['puesto'], f['usuario'], f['fecha1'], f['fecha2'],
            '1' if f['bloque'] == '1' else '0',  # Cerrado
            '1' if f['bloque'] == '2' else '0',  # Abierto
            '1' if f['bloque'] == '3' else '0',  # Arrastre
            f['bco']
        ]
        
        query = "EXEC dbo.Web_SW_Listado ?, ?, ?, ?, ?, ?, ?, ?"
        data = execute_query('websigere', query, params)
        
        if data:
            context['data'] = data
            context['total'] = len(data)
        logger.info(f"✅ Listado: {len(data) if data else 0} registros con filtros")
    except Exception as e:
        logger.error(f"❌ Error listado: {e}")
        context['error'] = str(e)[:200]
    
    return render(request, 'switching/listado.html', context)


# =============================================================================
# VISTA: Problemas de Malla
# =============================================================================
@login_required
def malla_switching(request):
    context = {
        'title': 'Problemas de Malla - Switching',
        'data': [],
        'active_errors': 0,
        'error': None,
        'timestamp': datetime.now().strftime('%d/%m/%Y %H:%M'),
        'auto_refresh': 300
    }
    
    try:
        # ⚡ CORRECCIÓN CRÍTICA: Usar 'websigere'
        query = "EXEC dbo.Web_SW_Listado_Malla"
        data = execute_query('websigere', query)
        
        if data is None:
            pass
        else:
            context['data'] = data
            # Sumamos las cantidades donde sea > 0
            context['active_errors'] = sum(1 for r in data if r.get('Cantidad', 0) > 0)
            logger.info(f"✅ Malla cargada. Errores activos: {context['active_errors']}")
            
    except Exception as e:
        logger.error(f"❌ Error malla: {e}")
        context['error'] = f"Error al cargar malla: {str(e)[:100]}"
        context['active_errors'] = 0
    
    return render(request, 'switching/malla.html', context)

# =============================================================================
# API: Refresh
# =============================================================================
@login_required
def api_refresh(request):
    try:
        # Usar websigere para todos
        bancos = execute_query('websigere', "EXEC dbo.Web_SW_Listado_Bancos") or []
        desconectivos = execute_query('websigere', "EXEC dbo.Web_SW_Listado_Desconectivos") or []
        malla = execute_query('websigere', "EXEC dbo.Web_SW_Listado_Malla") or []
            
        return JsonResponse({
            'success': True,
            'timestamp': datetime.now().isoformat(),
            'counts': {
                'bancos': len(bancos),
                'desconectivos': len(desconectivos),
                'malla_errors': sum(1 for r in malla if r.get('Cantidad', 0) > 0)
            }
        })
    except Exception as e:
        logger.error(f"Error API refresh: {e}")
        return JsonResponse({'success': False, 'error': str(e)[:100]}, status=500)