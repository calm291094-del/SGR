from django.core.management.base import BaseCommand
from apps.apagon.notificaciones_msg import procesar_cierres


class Command(BaseCommand):
    help = 'Detecta circuitos cerrados recientes y envía un mensaje (msg.exe) a las PCs configuradas'

    def handle(self, *args, **options):
        enviados = procesar_cierres()

        if enviados:
            self.stdout.write(self.style.SUCCESS(
                f'✅ {enviados} cierre(s) notificado(s)'
            ))
        else:
            self.stdout.write('Sin cierres nuevos para notificar.')