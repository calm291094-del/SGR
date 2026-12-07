"""
Modelo personalizado de Usuario para el módulo de autenticación login/ — v4.0
================================================================================
Modelo User que hereda de AbstractUser de Django e incluye campos adicionales
específicos del sistema SigeDe:

Campos heredados de AbstractUser:
- username (único, obligatorio) · password (hash seguro) · email
- first_name, last_name · is_active, is_staff, is_superuser
- last_login, date_joined

Campos agregados específicos para SigeDe:
- nombre_completo, cargo, departamento, teléfono
- role personalizado (admin, editor, viewer) · uuid (identificador para APIs)
- Campos de auditoría (fechas) · debe_cambiar_password (forzar cambio)
- v3.1: 2FA (two_factor_enabled / two_factor_required / last_password_change)

BITÁCORA v4.0 — SIN CAMBIOS DE ESQUEMA (no requiere migraciones):
- Nota sobre índices: el índice idx_user_username es REDUNDANTE (username ya
  es UNIQUE y Django crea su índice único automáticamente). Se conserva para
  no forzar una migración; si desean limpiarlo más adelante:
      python manage.py makemigrations login   # tras quitar el índice
  El resto (email, role, is_active) sí aportan: email no está indexado por
  defecto y role/is_active se filtran con frecuencia.
- last_password_change ya se ESCRIBE desde change_password_view (v4.0):
  permite futuras políticas de caducidad de contraseña.
- AuditLog: recomendación operativa — la tabla crece sin límite; programar
  purga periódica (p. ej. management command + cron: borrar registros > 1
  año) o archivado mensual.
================================================================================
"""

import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _


class User(AbstractUser):
    """
    Modelo de usuario personalizado para el sistema SigeDe.

    Este modelo extiende AbstractUser de Django para agregar
    funcionalidades específicas del negocio.
    """

    # =========================================================================
    # CAMPOS DE INFORMACIÓN PERSONAL EXTENDIDA
    # =========================================================================

    nombre_completo = models.CharField(
        _('Nombre Completo'),
        max_length=200,
        blank=True,
        default='',
        help_text=_('Nombre y apellidos completos del usuario')
    )

    cargo = models.CharField(
        _('Cargo / Puesto'),
        max_length=150,
        blank=True,
        default='',
        help_text=_('Cargo o puesto que ocupa en la organización')
    )

    departamento = models.CharField(
        _('Departamento'),
        max_length=150,
        blank=True,
        default='',
        help_text=_('Departamento o área de trabajo')
    )

    telefono = models.CharField(
        _('Teléfono'),
        max_length=20,
        blank=True,
        default='',
        help_text=_('Número de contacto telefónico')
    )

    # =========================================================================
    # SISTEMA DE ROLES PERSONALIZADO
    # =========================================================================

    ROLE_CHOICES = (
        ('admin', _('Administrador')),      # Acceso total
        ('editor', _('Editor')),            # Puede crear/editar
        ('viewer', _('Visualizador')),      # Solo lectura
    )

    role = models.CharField(
        _('Rol'),
        max_length=20,
        choices=ROLE_CHOICES,
        default='viewer',
        help_text=_('Rol de acceso del usuario en el sistema')
    )

    # =========================================================================
    # IDENTIFICADOR ÚNICO (útil para APIs públicas)
    # =========================================================================

    uuid = models.UUIDField(
        default=uuid.uuid4,
        editable=False,
        unique=True,
        help_text=_('Identificador único universal (UUID)')
    )

    # =========================================================================
    # CAMPOS DE AUDITORÍA
    # =========================================================================

    fecha_creacion = models.DateTimeField(
        _('Fecha de Creación'),
        auto_now_add=True,
        help_text=_('Fecha y hora en que se creó el registro')
    )

    ultima_actualizacion = models.DateTimeField(
        _('Última Actualización'),
        auto_now=True,
        help_text=_('Fecha y hora de la última modificación')
    )

    # =========================================================================
    # CAMPO PARA FORZAR CAMBIO DE CONTRASEÑA
    # =========================================================================

    debe_cambiar_password = models.BooleanField(
        _('Debe Cambiar Contraseña'),
        default=False,
        help_text=_('Si es True, el usuario deberá cambiar su contraseña en el próximo login')
    )

    # =========================================================================
    # 🛡️ 2FA (Two-Factor Authentication) — operativos desde views v4.0
    # =========================================================================
    two_factor_enabled = models.BooleanField(
        _('2FA Habilitado'),
        default=False,
        help_text=_('Si es True, requiere código TOTP en el login')
    )

    two_factor_required = models.BooleanField(
        _('2FA Obligatorio'),
        default=False,
        help_text=_('Fuerza al usuario a configurar 2FA en el próximo login '
                    '(redirige a /auth/setup-2fa/ antes de entrar)')
    )

    last_password_change = models.DateTimeField(
        _('Último cambio de contraseña'),
        null=True,
        blank=True,
        help_text=_('Escrito por change_password_view; base para políticas de '
                    'caducidad de contraseña')
    )

    # =========================================================================
    # PROPIEDADES ÚTILES (helpers para verificar permisos fácilmente)
    # =========================================================================

    @property
    def is_admin(self):
        """Verifica si el usuario tiene rol de administrador"""
        return self.role == 'admin' or self.is_superuser

    @property
    def can_edit(self):
        """Verifica si el usuario puede editar contenido"""
        return self.role in ['admin', 'editor'] or self.is_staff

    @property
    def can_view_archivos(self):
        """Verifica si puede ver la sección de archivos"""
        return self.is_admin

    @property
    def display_name(self):
        """Retorna el nombre para mostrar (prioriza nombre_completo)"""
        if self.nombre_completo:
            return self.nombre_completo
        if self.first_name:
            return f"{self.first_name} {self.last_name or ''}".strip()
        return self.username

    # =========================================================================
    # MÉTODOS DEL MODELO
    # =========================================================================

    def __str__(self):
        """Representación en string del usuario"""
        return self.display_name or self.username

    def get_full_name(self):
        """Retorna el nombre completo formateado"""
        return self.display_name

    def to_dict(self):
        """Serializar usuario a diccionario (útil para APIs JSON)"""
        return {
            'id': self.id,
            'uuid': str(self.uuid),
            'username': self.username,
            'email': self.email or '',
            'nombre_completo': self.nombre_completo,
            'cargo': self.cargo,
            'departamento': self.departamento,
            'role': self.role,
            'is_active': self.is_active,
            'is_admin': self.is_admin,
            'can_edit': self.can_edit,
            'date_joined': self.date_joined.isoformat() if self.date_joined else None,
            'last_login': self.last_login.isoformat() if self.last_login else None,
        }

    class Meta:
        """Metadatos del modelo"""
        verbose_name = _('Usuario')
        verbose_name_plural = _('Usuarios')
        ordering = ['-date_joined']

        # Índices para optimizar búsquedas frecuentes.
        # NOTA v4.0: idx_user_username es redundante (username ya es UNIQUE);
        # se conserva para evitar migraciones (ver docstring del módulo).
        indexes = [
            models.Index(fields=['username'], name='idx_user_username'),
            models.Index(fields=['email'], name='idx_user_email'),
            models.Index(fields=['role'], name='idx_user_role'),
            models.Index(fields=['is_active'], name='idx_user_active'),
        ]


class AuditLog(models.Model):
    """
    Registro de auditoría de usuarios.
    Guarda logins, logouts y navegación (escritura diferida vía worker del
    middleware v4.0).

    Nota operativa: esta tabla crece indefinidamente; programe una purga
    periódica (registros > 1 año) o archivado mensual.
    """
    # Tipos de acciones
    ACTION_CHOICES = (
        ('login', 'Inicio de Sesión'),
        ('logout', 'Cierre de Sesión'),
        ('view', 'Visita de Página'),
        ('failed_login', 'Intento Fallido'),
    )

    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        verbose_name=_('Usuario'),
        related_name='audit_logs'
    )
    action = models.CharField(
        _('Acción'),
        max_length=20,
        choices=ACTION_CHOICES
    )
    path = models.CharField(
        _('Ruta URL'),
        max_length=255,
        blank=True,
        help_text=_('URL visitada (ej: /dashboard/home)')
    )
    ip_address = models.GenericIPAddressField(
        _('Dirección IP'),
        null=True,
        blank=True
    )
    user_agent = models.TextField(
        _('Navegador / Dispositivo'),
        blank=True,
        help_text=_('Info del navegador o móvil usado')
    )
    timestamp = models.DateTimeField(
        _('Fecha y Hora'),
        auto_now_add=True
    )

    class Meta:
        verbose_name = _('Registro de Auditoría')
        verbose_name_plural = _('Registros de Auditoría')
        ordering = ['-timestamp']
        get_latest_by = 'timestamp'
        indexes = [
            models.Index(fields=['user']),
            models.Index(fields=['timestamp']),
            models.Index(fields=['action']),
        ]

    def __str__(self):
        user_str = self.user.username if self.user else 'Anonymous'
        return f"{user_str} - {self.action} ({self.timestamp})"
