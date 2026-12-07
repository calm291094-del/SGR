# =============================================================================
# apps/core/admin.py
# =============================================================================

from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from .models import AuditLog, ConfiguracionSistema


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Admin para registros de auditoría."""
    
    list_display = (
        'fecha_registro',
        'user',
        'accion',
        'ip_address',
        'descripcion',
    )
    
    list_filter = (
        'accion',
        'user',
        'fecha_registro',
    )
    
    search_fields = (
        'accion',
        'descripcion',
        'ip_address',
        'user__username',
    )
    
    readonly_fields = (
        'fecha_registro',
        'user',
        'accion',
        'ip_address',
        'user_agent',
    )
    
    list_per_page = 25
    
    def has_add_permission(self, request):
        return False  # No permitir agregar manualmente


@admin.register(ConfiguracionSistema)
class ConfiguracionSistemaAdmin(admin.ModelAdmin):
    """Admin para configuraciones del sistema."""
    
    list_display = ('clave', 'valor', 'descripcion', 'actualizado_en')
    search_fields = ('clave', 'descripcion')
    list_editable = ('valor',)