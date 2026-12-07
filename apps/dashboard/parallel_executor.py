"""
==============================================================================
EJECUTOR PARALELO DE QUERIES - DASHBOARD SIGERE
==============================================================================
✅ Ejecuta múltiples funciones en paralelo usando ThreadPoolExecutor
✅ Manejo robusto de errores (un fallo no afecta a los demás)
✅ Integración con el sistema de cache existente
✅ Logging detallado para debugging
==============================================================================
"""
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError
from functools import wraps
from django.core.cache import cache
import time

logger = logging.getLogger(__name__)


# =============================================================================
# CONFIGURACIÓN GLOBAL
# =============================================================================
MAX_WORKERS = 8  # Número máximo de hilos concurrentes
DEFAULT_TIMEOUT = 15  # Timeout por defecto en segundos
CACHE_TIMEOUT = 300  # 5 minutos de cache por defecto


# =============================================================================
# DECORADOR: Ejecutar función en paralelo con cache
# =============================================================================
def parallel_with_cache(cache_key_prefix, timeout=CACHE_TIMEOUT, query_timeout=DEFAULT_TIMEOUT):
    """
    Decorador para ejecutar funciones en paralelo con cache.
    
    Uso:
        @parallel_with_cache('stats_apagon', timeout=300, query_timeout=10)
        def get_stats_apagon():
            # ... lógica ...
            return data
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            # Generar clave de cache única
            import hashlib
            _args_repr = str(args) + str(sorted(kwargs.items()))
            _args_hash = hashlib.md5(_args_repr.encode('utf-8')).hexdigest()[:12]
            cache_key = f"{cache_key_prefix}_{_args_hash}"
            
            # 1. Intentar obtener del cache
            cached_result = cache.get(cache_key)
            if cached_result is not None:
                logger.debug(f"✅ Cache HIT: {cache_key}")
                return cached_result
            
            # 2. Ejecutar la función
            logger.debug(f"🔄 Cache MISS: {cache_key}")
            try:
                result = func(*args, **kwargs)
                # 3. Guardar en cache
                if result is not None:
                    cache.set(cache_key, result, timeout)
                return result
            except Exception as e:
                logger.error(f"❌ Error en {func.__name__}: {e}")
                return None
        
        wrapper._query_timeout = query_timeout
        wrapper._cache_key_prefix = cache_key_prefix
        return wrapper
    return decorator


# =============================================================================
# EJECUTOR PARALELO PRINCIPAL
# =============================================================================
class ParallelExecutor:
    """
    Ejecuta múltiples funciones en paralelo y recolecta resultados.
    """
    
    def __init__(self, max_workers=MAX_WORKERS, default_timeout=DEFAULT_TIMEOUT):
        self.max_workers = max_workers
        self.default_timeout = default_timeout
        self.tasks = {}
        self.results = {}
        self.errors = {}
    
    def add_task(self, name, func, *args, **kwargs):
        """
        Agrega una tarea al pool de ejecución.
        
        Args:
            name: Nombre identificador de la tarea
            func: Función a ejecutar
            *args, **kwargs: Argumentos de la función
        """
        timeout = getattr(func, '_query_timeout', self.default_timeout)
        self.tasks[name] = {
            'func': func,
            'args': args,
            'kwargs': kwargs,
            'timeout': timeout
        }
        return self
    
    def execute_all(self):
        """
        Ejecuta todas las tareas en paralelo y retorna los resultados.
        
        Returns:
            dict: {nombre_tarea: resultado}
        """
        start_time = time.time()
        logger.debug(f"🚀 Iniciando ejecución paralela de {len(self.tasks)} tareas")
        
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # Enviar todas las tareas al pool
            future_to_name = {}
            for name, task in self.tasks.items():
                future = executor.submit(
                    self._safe_execute,
                    name,
                    task['func'],
                    task['args'],
                    task['kwargs'],
                    task['timeout']
                )
                future_to_name[future] = name
            
            # Recolectar resultados a medida que se completan
            for future in as_completed(future_to_name):
                name = future_to_name[future]
                try:
                    result = future.result(timeout=self.default_timeout + 5)
                    self.results[name] = result
                    logger.debug(f"✅ Tarea completada: {name}")
                except TimeoutError:
                    logger.error(f"⏱️ Timeout en tarea: {name}")
                    self.errors[name] = 'timeout'
                    self.results[name] = None
                except Exception as e:
                    logger.error(f"❌ Error en tarea {name}: {e}")
                    self.errors[name] = str(e)
                    self.results[name] = None
        
        elapsed = time.time() - start_time
        logger.debug(f"🏁 Ejecución paralela completada en {elapsed:.2f}s")
        logger.debug(f"📊 Resultados: {len(self.results)} | Errores: {len(self.errors)}")
        
        return self.results
    
    def _safe_execute(self, name, func, args, kwargs, timeout):
        """Ejecuta con timeout real usando ThreadPoolExecutor anidado."""
        try:
            import concurrent.futures as _cf
            start = time.time()
            with _cf.ThreadPoolExecutor(max_workers=1) as inner:
                fut = inner.submit(func, *args, **kwargs)
                try:
                    result = fut.result(timeout=timeout)
                    elapsed = time.time() - start
                    logger.debug(f"⏱️ {name} ejecutado en {elapsed:.2f}s")
                    return result
                except _cf.TimeoutError:
                    logger.warning(f"⏱️ Timeout REAL en {name} ({timeout}s)")
                    return None
        except Exception as e:
            logger.error(f"❌ Error en {name}: {e}", exc_info=True)
            return None
    
    def get_result(self, name, default=None):
        """Obtiene el resultado de una tarea específica."""
        return self.results.get(name, default)
    
    def has_error(self, name):
        """Verifica si una tarea tuvo error."""
        return name in self.errors


# =============================================================================
# FUNCIÓN HELPER: Ejecutar funciones en paralelo (API simple)
# =============================================================================
def execute_parallel(tasks_dict, max_workers=MAX_WORKERS, timeout=DEFAULT_TIMEOUT):
    """
    Función simple para ejecutar múltiples funciones en paralelo.
    
    Args:
        tasks_dict: Diccionario {nombre: (funcion, args, kwargs)}
        max_workers: Número máximo de hilos
        timeout: Timeout por defecto
    
    Returns:
        dict: {nombre: resultado}
    
    Ejemplo:
        results = execute_parallel({
            'quejas': (get_estadisticas_quejas, (), {}),
            'interrupciones': (get_interrupciones_dia, (), {}),
        })
        quejas_data = results['quejas']
    """
    executor = ParallelExecutor(max_workers, timeout)
    
    for name, task_data in tasks_dict.items():
        if isinstance(task_data, tuple):
            func = task_data[0]
            args = task_data[1] if len(task_data) > 1 else ()
            kwargs = task_data[2] if len(task_data) > 2 else {}
        else:
            func = task_data
            args = ()
            kwargs = {}
        
        executor.add_task(name, func, *args, **kwargs)
    
    return executor.execute_all()


# =============================================================================
# DECORADOR: Timeout para funciones individuales
# =============================================================================
def with_timeout(seconds=DEFAULT_TIMEOUT):
    """
    Decorador para agregar timeout a una función.
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            import signal
            
            def timeout_handler(signum, frame):
                raise TimeoutError(f"Timeout en {func.__name__}")
            
            # Solo funciona en Unix/Linux
            try:
                old_handler = signal.signal(signal.SIGALRM, timeout_handler)
                signal.alarm(seconds)
                try:
                    result = func(*args, **kwargs)
                    signal.alarm(0)  # Cancelar alarma
                    return result
                finally:
                    signal.signal(signal.SIGALRM, old_handler)
            except (AttributeError, ValueError):
                # Windows no soporta SIGALRM, ejecutar sin timeout
                return func(*args, **kwargs)
        
        return wrapper
    return decorator