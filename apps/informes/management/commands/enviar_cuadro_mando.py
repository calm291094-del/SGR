from django.core.management.base import BaseCommand
from django.core.mail import EmailMessage
from django.template.loader import render_to_string
from django.conf import settings
from datetime import datetime, timedelta
import os

# Importamos la función que ya tiene toda la lógica de negocio
from apps.informes.views import _obtener_datos_cuadro_mando

class Command(BaseCommand):
    help = 'Envía el reporte del Cuadro de Mando de ayer por correo electrónico.'

    def handle(self, *args, **options):
        self.stdout.write("🚀 Iniciando generación de reporte de Cuadro de Mando...")

        # 1. Calcular fecha de ayer (reporte del día anterior)
        fecha_reporte = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')
        
        # 2. Obtener datos reutilizando la lógica de views.py
        try:
            # Llamamos a la función interna (el _ no impide la importación)
            data, total, labels, clientes, tiempos, circuitos = _obtener_datos_cuadro_mando(fecha_reporte)
            self.stdout.write(self.style.SUCCESS(f"✅ Datos obtenidos para el {fecha_reporte}"))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"❌ Error obteniendo datos: {e}"))
            return

        # 3. Renderizar el HTML del correo
        # Usamos el mismo template pero le pasamos 'email_mode=True'
        # Necesitamos agregar este flag al template cuadro_mando.html para ocultar botones/navs
        context_email = {
            'data': data, 
            'total': total,
            'chart_labels': labels,
            'chart_clientes': clientes,
            'chart_tiempos': tiempos,
            'chart_circuitos': circuitos,
            'fecha_reporte': datetime.strptime(fecha_reporte, '%Y-%m-%d'),
            'fecha_seleccionada': datetime.now(),
            'email_mode': True, # Importante para que el template sepa que es un correo
            'user': {'username': 'Sistema Automático'}
        }

        html_content = render_to_string('informes/cuadro_mando.html', context_email)

        # 4. Configurar destinatarios
        recipients_str = os.environ.get('EMAIL_RECIPIENTS_CUADRO', '')
        recipient_list = [email.strip() for email in recipients_str.split(',') if email.strip()]

        if not recipient_list:
            self.stdout.write(self.style.WARNING("⚠️ No hay destinatarios configurados en .env (EMAIL_RECIPIENTS_CUADRO)"))
            return

        # 5. Enviar Correo
        subject = f"📊 Reporte Cuadro de Mando - {fecha_reporte}"
        from_email = settings.DEFAULT_FROM_EMAIL

        try:
            email = EmailMessage(
                subject,
                html_content, # Enviamos el HTML como cuerpo del correo
                from_email,
                recipient_list,
            )
            email.content_subtype = "html" # Indicar que es HTML
            email.send()
            self.stdout.write(self.style.SUCCESS(f"✅ Correo enviado a {len(recipient_list)} destinatarios."))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"❌ Error enviando correo: {e}"))