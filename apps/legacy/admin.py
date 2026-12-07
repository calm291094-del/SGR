# apps/legacy/admin.py
"""
Panel de administración para gestionar datos maestros.
"""
from django.contrib import admin
from django.core.cache import cache
from django.utils.html import format_html
from .models import (
    Municipio, MunicipioAlias, Circuito, 
    HerenciaCircuito, BloqueAsignacion
)


def invalidar_cache_action(modeladmin, request, queryset):
    """Acción masiva para invalidar la caché"""
    cache.delete('ctos_info_data')
    modeladmin.message_user(
        request, 
        "🗑️ Caché invalidada. Los cambios se reflejarán inmediatamente."
    )
invalidar_cache_action.short_description = "🔄 Invalidar Caché de Datos"


class MunicipioAliasInline(admin.TabularInline):
    """Inline para editar alias y patrones dentro del Municipio"""
    model = MunicipioAlias
    extra = 1
    min_num = 0
    fields = ('tipo', 'valor')
    verbose_name = "Alias / Patrón"
    verbose_name_plural = "Alias y Patrones de Búsqueda"


@admin.register(Municipio)
class MunicipioAdmin(admin.ModelAdmin):
    list_display = (
        'nombre_canonico', 'orden', 'poblacion', 
        'clientes', 'cant_circuitos', 'ver_circuitos'
    )
    list_editable = ('orden',)
    search_fields = ('nombre_canonico',)
    list_filter = ('orden',)
    inlines = [MunicipioAliasInline]
    actions = [invalidar_cache_action]
    
    fieldsets = (
        ('Información Básica', {
            'fields': ('nombre_canonico', 'orden')
        }),
        ('Estadísticas', {
            'fields': (
                'poblacion', 'clientes', 
                'cp', 'circ', 'cant_circuitos'
            ),
            'classes': ('collapse',)
        }),
    )
    
    def ver_circuitos(self, obj):
        """Link para ver circuitos de este municipio"""
        count = obj.circuitos.count()
        url = f"/admin/legacy/circuito/?municipio__id__exact={obj.id}"
        return format_html('<a href="{}">{} circuitos</a>', url, count)
    ver_circuitos.short_description = "Circuitos"

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        cache.delete('ctos_info_data')
        self.message_user(request, "✅ Municipio guardado. Caché invalidada.")


@admin.register(Circuito)
class CircuitoAdmin(admin.ModelAdmin):
    list_display = ('codigo', 'nombre', 'get_municipio', 'voltaje', 'numero')
    list_filter = ('voltaje', 'municipio')
    search_fields = ('codigo', 'nombre', 'municipio__nombre_canonico')
    list_per_page = 50
    list_select_related = ('municipio',)
    actions = [invalidar_cache_action]
    
    fieldsets = (
        ('Información del Circuito', {
            'fields': ('codigo', 'nombre', 'voltaje', 'numero')
        }),
        ('Ubicación', {
            'fields': ('municipio',)
        }),
    )
    
    def get_municipio(self, obj):
        return obj.municipio.nombre_canonico if obj.municipio else "-"
    get_municipio.short_description = "Municipio"
    get_municipio.admin_order_field = 'municipio__nombre_canonico'

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        cache.delete('ctos_info_data')

    def delete_model(self, request, obj):
        super().delete_model(request, obj)
        cache.delete('ctos_info_data')


@admin.register(HerenciaCircuito)
class HerenciaAdmin(admin.ModelAdmin):
    list_display = ('codigo_padre', 'flecha', 'codigo_hijo', 'tipo')
    list_filter = ('tipo',)
    search_fields = ('codigo_padre', 'codigo_hijo')
    list_per_page = 50
    actions = [invalidar_cache_action]
    
    def flecha(self, obj):
        return format_html('→')
    flecha.short_description = ""

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        cache.delete('ctos_info_data')


@admin.register(BloqueAsignacion)
class BloqueAdmin(admin.ModelAdmin):
    list_display = ('nombre_original', 'codigo', 'bloque')
    list_filter = ('bloque',)
    search_fields = ('nombre_original', 'codigo')
    list_per_page = 50
    actions = [invalidar_cache_action]

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        cache.delete('ctos_info_data')