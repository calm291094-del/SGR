# apps/dashboard/management/commands/warm_demanda_cache.py
"""
Precalienta el cache de demanda del dashboard.

Uso manual:
    python manage.py warm_demanda_cache

Uso programado (cron / Task Scheduler):
    */10 * * * * cd /ruta/proyecto && python manage.py warm_demanda_cache
"""
from django.core.management.base import BaseCommand

from apps.dashboard.views import get_datos_demanda


class Command(BaseCommand):
    help = 'Precalienta el cache de demanda (evita timeout en el primer request)'

    def handle(self, *args, **options):
        self.stdout.write('⏳ Ejecutando get_datos_demanda()...')

        r = get_datos_demanda()

        if r.get('_sin_datos'):
            self.stdout.write(self.style.WARNING(
                '⚠️  Demanda NO cacheada (sin datos reales del SP)'
            ))
            self.stdout.write(
                f"   demanda_total = {r.get('demanda_total')}, "
                f"pronostico = {r.get('pronostico')}"
            )
        else:
            self.stdout.write(self.style.SUCCESS(
                f"✅ Demanda cacheada: {r.get('demanda_total')} MW "
                f"(pico {r.get('pico_hoy')} MW, "
                f"pronóstico {r.get('pronostico')} MW)"
            ))