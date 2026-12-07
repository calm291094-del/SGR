"""
Admin personalizado para gestionar Grupos con módulos.
"""
from django.contrib import admin
from django.contrib.auth.models import Group
from django.contrib.auth.admin import GroupAdmin
from django import forms
from django.utils.html import format_html
from .models import GrupoPerfil


class GrupoPerfilForm(forms.ModelForm):
    """Formulario con checkboxes para seleccionar módulos."""
    
    modulos_seleccionados = forms.MultipleChoiceField(
        label='Módulos a los que da acceso',
        choices=GrupoPerfil.MODULOS_DISPONIBLES,
        required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text='Marca los módulos que este grupo podrá ver',
    )

    class Meta:
        model = GrupoPerfil
        fields = ['descripcion', 'activo']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields['modulos_seleccionados'].initial = self.instance.get_modulos_list()

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.set_modulos_list(self.cleaned_data.get('modulos_seleccionados', []))
        if commit:
            instance.save()
        return instance


class GrupoPerfilInline(admin.StackedInline):
    """Inline para editar GrupoPerfil desde el Group de Django."""
    model = GrupoPerfil
    form = GrupoPerfilForm
    extra = 1
    max_num = 1
    can_delete = False
    verbose_name = 'Acceso a Módulos'
    verbose_name_plural = 'Acceso a Módulos'


# Desregistrar el GroupAdmin por defecto y registrar el nuestro
try:
    admin.site.unregister(Group)
except admin.sites.NotRegistered:
    pass


@admin.register(Group)
class CustomGroupAdmin(GroupAdmin):
    """
    Panel admin para gestionar Grupos + sus módulos de acceso.
    """
    list_display = ('name', 'get_modulos_resumen', 'get_usuarios_count', 'get_activo')
    search_fields = ('name',)
    inlines = [GrupoPerfilInline]

    def get_modulos_resumen(self, obj):
        try:
            perfil = obj.perfil
            modulos = perfil.get_modulos_list()
            if not modulos:
                return format_html('<span style="color:#999;">Sin módulos</span>')
            return format_html(
                '<span style="color:#2563eb;font-weight:bold;">{}</span>',
                ', '.join(modulos)
            )
        except GrupoPerfil.DoesNotExist:
            return format_html('<span style="color:#dc2626;">Sin perfil</span>')
    get_modulos_resumen.short_description = 'Módulos'

    def get_usuarios_count(self, obj):
        return obj.user_set.count()
    get_usuarios_count.short_description = 'Usuarios'

    def get_activo(self, obj):
        try:
            return '✅' if obj.perfil.activo else '❌'
        except GrupoPerfil.DoesNotExist:
            return '—'
    get_activo.short_description = 'Activo'


@admin.register(GrupoPerfil)
class GrupoPerfilAdmin(admin.ModelAdmin):
    """Vista alternativa del GrupoPerfil."""
    list_display = ('grupo', 'descripcion_corta', 'modulos_resumen', 'activo')
    list_filter = ('activo',)
    search_fields = ('grupo__name', 'descripcion')
    form = GrupoPerfilForm

    def descripcion_corta(self, obj):
        return obj.descripcion[:60] if obj.descripcion else '—'
    descripcion_corta.short_description = 'Descripción'

    def modulos_resumen(self, obj):
        modulos = obj.get_modulos_list()
        if not modulos:
            return '—'
        return ', '.join(modulos)
    modulos_resumen.short_description = 'Módulos'