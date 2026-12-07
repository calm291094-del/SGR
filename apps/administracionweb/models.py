# apps/administracionweb/models.py
import json

# [FIX B9] Imports agrupados al inicio del archivo (antes `Group` se importaba
# a mitad de archivo, después de la definición de un modelo).
from django.contrib.auth.models import Group
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.conf import settings
from django.utils import timezone


class AuditoriaAdministracion(models.Model):
    """
    Registro de auditoría para todos los cambios en el módulo de administración web.
    Captura automáticamente: usuario, acción, modelo, cambios detallados, timestamp.

    La captura AUTOMÁTICA de los modelos de datos se conecta en
    apps/administracionweb/signals.py vía post_save/post_delete [FIX C2].
    Los cambios de usuarios/grupos se auditan desde forms.py [FIX M8] y los
    desbloqueos de axes desde views.py (modelo='Desbloqueo').

    NOTA: Usamos TextField + json.dumps/loads en lugar de JSONField para
    compatibilidad con SQLite.
    """

    ACCIONES_CHOICES = [
        ('CREATE', 'Creación'),
        ('UPDATE', 'Modificación'),
        ('DELETE', 'Eliminación'),
        ('DENIED', 'Intento denegado'),
    ]

    MODELOS_CHOICES = [
        ('Municipio', 'Municipio'),
        ('MunicipioAlias', 'Alias de Municipio'),
        ('Circuito', 'Circuito'),
        ('HerenciaCircuito', 'Herencia de Circuito'),
        ('BloqueAsignacion', 'Asignación de Bloque'),
        # [FIX M8] La gestión de cuentas/permisos también deja huella:
        ('Usuario', 'Usuario'),
        ('Grupo', 'Grupo'),
        ('Desbloqueo', 'Desbloqueo (anti-bruteforce)'),
    ]

    # Información básica
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name='Usuario',
        related_name='auditorias_admin'
    )
    username = models.CharField(max_length=150, verbose_name='Username')
    accion = models.CharField(max_length=10, choices=ACCIONES_CHOICES, verbose_name='Acción')
    modelo = models.CharField(max_length=50, choices=MODELOS_CHOICES, verbose_name='Modelo')
    objeto_id = models.CharField(max_length=100, verbose_name='ID del Objeto')
    objeto_nombre = models.CharField(max_length=255, blank=True, verbose_name='Nombre del Objeto')

    # Cambios detallados (TextField + JSON serializado)
    cambios_antes = models.TextField(null=True, blank=True, verbose_name='Valores Anteriores (JSON)')
    cambios_despues = models.TextField(null=True, blank=True, verbose_name='Valores Nuevos (JSON)')
    campos_modificados = models.TextField(null=True, blank=True, verbose_name='Campos Modificados (JSON)')

    # Metadata
    fecha = models.DateTimeField(default=timezone.now, verbose_name='Fecha y Hora')
    ip_address = models.GenericIPAddressField(null=True, blank=True, verbose_name='IP Address')
    user_agent = models.TextField(blank=True, verbose_name='User Agent')

    class Meta:
        verbose_name = 'Registro de Auditoría'
        verbose_name_plural = 'Registros de Auditoría'
        ordering = ['-fecha']
        indexes = [
            models.Index(fields=['-fecha']),
            models.Index(fields=['usuario']),
            models.Index(fields=['modelo']),
            models.Index(fields=['accion']),
        ]

    def __str__(self):
        return f"{self.username} {self.get_accion_display()} {self.modelo} ({self.objeto_nombre})"

    # =========================================================================
    # MÉTODOS HELPER PARA SERIALIZAR/DESERIALIZAR JSON
    # =========================================================================

    def get_cambios_antes_dict(self):
        """Retorna los cambios anteriores como diccionario Python."""
        if not self.cambios_antes:
            return {}
        try:
            return json.loads(self.cambios_antes)
        except (json.JSONDecodeError, TypeError):
            return {}

    def get_cambios_despues_dict(self):
        """Retorna los cambios nuevos como diccionario Python."""
        if not self.cambios_despues:
            return {}
        try:
            return json.loads(self.cambios_despues)
        except (json.JSONDecodeError, TypeError):
            return {}

    def get_campos_modificados_list(self):
        """Retorna la lista de campos modificados."""
        if not self.campos_modificados:
            return []
        try:
            return json.loads(self.campos_modificados)
        except (json.JSONDecodeError, TypeError):
            return []

    def get_cambios_resumen(self):
        """Retorna un resumen legible de los cambios."""
        campos = self.get_campos_modificados_list()
        if not campos:
            return "Sin cambios"

        antes = self.get_cambios_antes_dict()
        despues = self.get_cambios_despues_dict()

        resumen = []
        for campo in campos:
            val_antes = antes.get(campo, 'N/A')
            val_despues = despues.get(campo, 'N/A')
            resumen.append(f"{campo}: '{val_antes}' → '{val_despues}'")

        return '; '.join(resumen)

    # [FIX C1] Este método estaba FUERA de la clase (a nivel de módulo, con el
    # decorador @property flotando): las instancias lanzaban AttributeError y
    # como property de módulo ni siquiera era llamable. Reintegro a la clase.
    @property
    def get_cambios_detallados(self):
        """Retorna la lista detallada de cambios (campo, antes, después)."""
        cambios = []
        antes = self.get_cambios_antes_dict() or {}
        despues = self.get_cambios_despues_dict() or {}

        for campo in self.get_campos_modificados_list():
            cambios.append({
                'campo': campo,
                'antes': antes.get(campo, 'N/A'),
                'despues': despues.get(campo, 'N/A')
            })
        return cambios


# =============================================================================
# 🎛️ GRUPO PERFIL — Acceso a módulos por grupo
# =============================================================================

class GrupoPerfil(models.Model):
    """
    Extiende el Group de Django agregando la lista de módulos a los que
    da acceso. Desde /admin/ puedes marcar con checkboxes qué ve cada grupo.
    """
    MODULOS_DISPONIBLES = [
        ('apagon',         'Apagón'),
        ('informes',       'Informes'),
        ('funcionamiento', 'Funcionamiento de Línea'),
        ('generacion',     'Generación'),
        ('desconectivos',  'Desconectivos'),
        ('bancos',         'Bancos de Transformadores'),
        ('clientes',       'Clientes'),
        ('demanda',        'Demanda'),
        ('tiu',            'TIU'),
        ('switching',      'Switching'),
        ('afectaciones',   'Afectaciones'),
        ('mapa',           'Mapa SIGERE'),
        ('legacy',         'Sistema ASP (Legacy)'),
        ('administracion', 'Panel de Administración'),
        ('auditoria',      'Auditoría'),
    ]

    grupo = models.OneToOneField(
        Group,
        on_delete=models.CASCADE,
        related_name='perfil',
        verbose_name='Grupo de Django',
    )
    descripcion = models.CharField(
        max_length=255,
        blank=True,
        verbose_name='Descripción',
    )
    # Lista de módulos guardada como texto separado por comas
    modulos_acceso = models.CharField(
        max_length=500,
        blank=True,
        default='',
        verbose_name='Módulos con acceso',
        help_text=('Lista separada por comas. Ej: apagon,informes,bancos. '
                   'Ojo: 15 módulos ya ocupan ~120 caracteres; si crece el '
                   'catálogo, considera migrar a M2M. [FIX B8]'),
    )
    activo = models.BooleanField(default=True, verbose_name='Activo')
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Perfil de Grupo'
        verbose_name_plural = 'Perfiles de Grupos'
        ordering = ['grupo__name']

    def __str__(self):
        modulos = self.get_modulos_list()
        return f"{self.grupo.name} → {', '.join(modulos) if modulos else 'sin módulos'}"

    def get_modulos_list(self):
        """Retorna la lista de módulos como Python list."""
        if not self.modulos_acceso:
            return []
        return [m.strip() for m in self.modulos_acceso.split(',') if m.strip()]

    def set_modulos_list(self, lista):
        """Guarda la lista de módulos como string."""
        self.modulos_acceso = ','.join(lista)

    def tiene_acceso(self, modulo):
        """Verifica si el grupo da acceso a un módulo."""
        return modulo in self.get_modulos_list()

    def save(self, *args, **kwargs):
        # [FIX B8] Normaliza y filtra módulos desconocidos antes de persistir:
        # antes un valor inválido o con espacios quedaba guardado y
        # silenciosamente no otorgaba acceso a ningún módulo.
        if self.modulos_acceso:
            validos = {m for m, _ in self.MODULOS_DISPONIBLES}
            modulos = [m.strip() for m in self.modulos_acceso.split(',') if m.strip()]
            self.modulos_acceso = ','.join(m for m in modulos if m in validos)
        super().save(*args, **kwargs)


# [FIX B8] Auto-crear el perfil al crear un Group nuevo. Antes, los grupos sin
# perfil solo se soportaban con try/except dispersos en las vistas.
@receiver(post_save, sender=Group, dispatch_uid='grupoperfil_autocrear')
def crear_perfil_de_grupo(sender, instance, created, **kwargs):
    if created:
        GrupoPerfil.objects.get_or_create(grupo=instance)






# =============================================================================
# 🛡️ EVENTO DE SEGURIDAD FRONTAL — lotes recibidos de capa_seguridad.js
#    Endpoint: POST /seguridad/auditoria/  (views.registrar_eventos_seguridad)
# =============================================================================

class EventoSeguridad(models.Model):
    """
    Eventos de seguridad reportados por la capa frontal (capa_seguridad.js):
    intentos de copiado, impresión, DevTools, etc. NO es lo mismo que
    AuditoriaAdministracion (que registra cambios de datos en el servidor).

    Garantías impuestas por la vista que llena esta tabla:
    - La identidad SIEMPRE la decide el servidor (request.user); el campo
      'usuario' del payload del navegador se ignora por diseño [FIX M6].
    - 'tipo', 'detalle' y 'pagina' llegan saneados (sin caracteres de
      control y con longitud acotada).
    - 'pagina' solo guarda URLs de la propia aplicación.
    - fecha_evento = reloj del navegador (validado y acotado);
      fecha_registro = hora real de llegada al servidor.
    """
    TIPOS_CONOCIDOS = [
        # Informativo (para filtrar en el admin); la vista valida el FORMATO
        # del tipo, no esta lista, para no acoplar versiones del JS/backend.
        ('SECURITY_INIT', 'Capa activada'),
        ('DEVTOOLS_KEY', 'Tecla de DevTools'),
        ('SAVE_PAGE', 'Guardado de página'),
        ('PRINT', 'Impresión'),
        ('VIEW_SOURCE', 'Ver código fuente'),
        ('PRINTSCREEN', 'Captura de pantalla'),
        ('COPY', 'Copia bloqueada'),
        ('CUT', 'Corte bloqueado'),
        ('PASTE', 'Pegado bloqueado'),
        ('CONTEXTMENU', 'Menú contextual bloqueado'),
        ('IMG_DRAG', 'Arrastre de imagen'),
        ('WATERMARK', 'Marca de agua aplicada'),
        ('FRAME_EMBED', 'Página embebida en frame'),
        ('TAB_HIDDEN', 'Pestaña perdió visibilidad'),
        ('INIT_FAIL', 'Fallo de módulo de seguridad'),
        ('MODULE_TOGGLE', 'Módulo conmutado'),
    ]

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, verbose_name='Usuario',
        related_name='eventos_seguridad',
    )
    username = models.CharField(max_length=150, verbose_name='Username')
    tipo = models.CharField(max_length=50, verbose_name='Tipo de evento')
    detalle = models.CharField(max_length=300, blank=True, default='', verbose_name='Detalle')
    pagina = models.CharField(max_length=500, blank=True, default='', verbose_name='Página')
    fecha_evento = models.DateTimeField(default=timezone.now, verbose_name='Fecha del evento (navegador)')
    fecha_registro = models.DateTimeField(auto_now_add=True, verbose_name='Fecha de recepción')
    sesion_key = models.CharField(max_length=64, blank=True, default='', verbose_name='Sesión')
    ip_address = models.GenericIPAddressField(null=True, blank=True, verbose_name='IP Address')
    user_agent = models.TextField(blank=True, default='', verbose_name='User Agent')

    class Meta:
        verbose_name = 'Evento de Seguridad'
        verbose_name_plural = 'Eventos de Seguridad'
        ordering = ['-fecha_evento']
        indexes = [
            models.Index(fields=['-fecha_evento']),
            models.Index(fields=['tipo']),
            models.Index(fields=['usuario']),
        ]

    def __str__(self):
        return f"{self.username} · {self.tipo} · {self.fecha_evento:%d/%m/%Y %H:%M}"