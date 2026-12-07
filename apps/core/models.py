# =============================================================================
# apps/core/models.py
# =============================================================================

from django.db import models
from django.utils.translation import gettext_lazy as _


class AuditLog(models.Model):
    """
    Modelo para registro de auditoría de acciones del sistema.
    
    Registra quién hizo qué, cuándo y desde dónde.
    """
    
    user = models.ForeignKey(
        'login.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name=_('Usuario')
    )
    
    accion = models.CharField(
        _('Acción'),
        max_length=100,
        db_index=True,
        help_text=_('Tipo de acción realizada (LOGIN, LOGOUT, etc.)')
    )
    
    descripcion = models.TextField(
        _('Descripción'),
        blank=True,
        default=''
    )
    
    ip_address = models.GenericIPAddressField(
        _('Dirección IP'),
        null=True,
        blank=True
    )
    
    user_agent = models.TextField(
        _('User Agent'),
        blank=True,
        default=''
    )
    
    fecha_registro = models.DateTimeField(
        _('Fecha de Registro'),
        auto_now_add=True,
        db_index=True
    )
    
    def __str__(self):
        return f"[{self.fecha_registro}] {self.user}: {self.accion}"
    
    class Meta:
        verbose_name = _('Registro de Auditoría')
        verbose_name_plural = _('Registros de Auditoría')
        ordering = ['-fecha_registro']
        indexes = [
            models.Index(fields=['user', 'accion']),
            models.Index(fields=['fecha_registro']),
        ]


class ConfiguracionSistema(models.Model):
    """Modelo para guardar configuraciones globales del sistema."""
    
    clave = models.CharField(
        _('Clave'),
        max_length=100,
        unique=True,
        db_index=True
    )
    
    valor = models.TextField(
        _('Valor'),
        blank=True,
        default=''
    )
    
    descripcion = models.CharField(
        _('Descripción'),
        max_length=255,
        blank=True,
        default=''
    )
    
    actualizado_en = models.DateTimeField(
        _('Actualizado en'),
        auto_now=True
    )
    
    def __str__(self):
        return self.clave
    
    class Meta:
        verbose_name = _('Configuración del Sistema')
        verbose_name_plural = _('Configuraciones del Sistema')