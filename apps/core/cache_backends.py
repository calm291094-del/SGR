"""
apps/core/cache_backends.py
Backend de cache para FileBasedCache tolerante a bloqueos de archivo en Windows.
"""
import logging
import os

from django.core.cache.backends.filebased import FileBasedCache

logger = logging.getLogger(__name__)


class SafeFileBasedCache(FileBasedCache):
    """
    FileBasedCache que sobrevive cuando otro proceso/thread tiene el
    archivo de cache abierto (PermissionError [WinError 32] en Windows).

    Django internamente llama `os.remove()` al detectar una entrada
    expirada. En Linux borrar un archivo abierto funciona; en Windows
    lanza PermissionError y mata el thread del ParallelExecutor.

    Este backend intercepta ese error: si no se puede borrar, el archivo
    queda huérfano (se limpia en una próxima pasada) y la operación
    sigue como si fuera un cache MISS — sin crash.
    """

    def _delete(self, fname):
        try:
            os.remove(fname)
        except FileNotFoundError:
            # Otro proceso ya lo borró — no es un error
            pass
        except PermissionError:
            # Windows: archivo en uso. Tratamos como MISS silencioso.
            logger.debug(
                "FileBasedCache: archivo en uso, no se pudo borrar: %s", fname
            )
        except OSError as e:
            # Cualquier otro error de I/O (disco lleno, permisos, etc.)
            logger.warning("FileBasedCache: error borrando %s: %s", fname, e)