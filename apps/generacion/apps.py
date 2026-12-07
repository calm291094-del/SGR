# apps/generacion/apps.py
import logging
from django.apps import AppConfig
from django.conf import settings


logger = logging.getLogger(__name__)


class GeneracionConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.generacion'
    verbose_name = 'Gestión de Generación'

    def ready(self):
        """Chequeos de sanidad al arrancar (no bloqueantes)."""
        try:
            backend = settings.CACHES.get('default', {}).get('BACKEND', '')

            if 'LocMemCache' in backend:
                logger.warning(
                    "⚠️  CACHES usa LocMemCache: cada worker tendrá su propio "
                    "caché y se reinicia en cada guardado con DEBUG=True. "
                    "Recomendado: FileBasedCache (ya configurado) o Redis."
                )
            elif 'FileBasedCache' in backend:
                # ✅ Tu configuración: FileBasedCache
                logger.info(
                    "✅ Cache de Generación: FileBasedCache en %s "
                    "(persiste reinicios; compartido entre procesos).",
                    settings.CACHES['default'].get('LOCATION', '?'),
                )
            else:
                logger.info("Cache de Generación: %s", backend)

        except Exception as e:
            # Nunca romper el arranque por un chequeo de logging
            logger.debug("Chequeo de caché omitido: %s", e)