# apps/dashboard/utils.py
from django.core.cache import cache
from functools import wraps
import hashlib
import logging

logger = logging.getLogger(__name__)


def cached_query(key_prefix, timeout=300):
    """Decorador para cachear resultados de consultas SQL."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            _repr = str(args) + str(sorted(kwargs.items()))
            _hash = hashlib.md5(_repr.encode('utf-8')).hexdigest()[:12]
            cache_key = f"{key_prefix}_{_hash}"

            result = cache.get(cache_key)
            if result is not None:
                logger.debug(f"✅ Cache HIT: {cache_key}")
                return result

            logger.debug(f"🔄 Cache MISS: {cache_key}")
            result = func(*args, **kwargs)
            cache.set(cache_key, result, timeout)
            return result
        return wrapper
    return decorator


def get_cached_or_fetch(cache_key, fetch_func, timeout=300):
    """Obtiene datos del cache o ejecuta la función."""
    result = cache.get(cache_key)
    if result is not None:
        return result
    result = fetch_func()
    cache.set(cache_key, result, timeout)
    return result


def safe_cached_call(cache_key, fetch_func, ttl=300, stale_ttl=86400, default=None):
    """
    Ejecuta fetch_func() con caché tolerante a fallos (stale-while-revalidate).

    Comportamiento:
      1. Si hay valor fresco en caché (< ttl) → lo devuelve sin llamar a fetch_func.
      2. Si no hay fresco → ejecuta fetch_func():
         a. Si retorna valor → lo cachea como fresco Y como stale (stale_ttl).
         b. Si falla (excepción) → devuelve el último valor stale cacheado.
         c. Si nunca hubo valor → devuelve `default`.

    Args:
        cache_key: clave única para este dato
        fetch_func: callable sin argumentos que retorna el dato fresco
        ttl: segundos que el valor se considera "fresco"
        stale_ttl: segundos que el valor se mantiene como fallback (stale)
        default: valor a devolver si no hay caché y fetch_func falla
    """
    # 1. Intentar fresco
    fresh = cache.get(cache_key)
    if fresh is not None:
        return fresh

    # 2. Intentar fresco desde la fuente
    try:
        value = fetch_func()
        if value is not None:
            cache.set(cache_key, value, ttl)
            cache.set(f'{cache_key}__stale', value, stale_ttl)
            return value
    except Exception as e:
        logger.warning(f"⚠️ fetch falló en '{cache_key}': {str(e)[:150]}")

    # 3. Fallback: usar stale
    stale = cache.get(f'{cache_key}__stale')
    if stale is not None:
        logger.info(f"♻️  Usando stale cache: {cache_key}")
        return stale

    # 4. Sin datos
    return default