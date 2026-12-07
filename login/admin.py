"""
CONFIGURACIÓN DEL PANEL DE ADMINISTRACIÓN DE DJANGO — v4.1
================================================================================
BITÁCORA v4.1 (corrección sobre v4.0):

- 🔴 BUG CRÍTICO CORREGIDO: `add_fieldsets` listaba campos (first_name,
  last_name, telefono, cargo, departamento, role) que NO existían en el
  formulario por defecto (`UserCreationForm.Meta.fields = ("username",)`).
  Consecuencia: abrir "Añadir usuario" en /admin/login/user/add/ fallaba
  con FieldError/KeyError. Ahora se declara `add_form = CustomUserCreationForm`
  (que SÍ incluye todos esos campos) y `add_fieldsets` lista `nombre_completo`
  (antes ausente también del form).
- `nombre_completo` añadido al bloque "Información Personal" del add_fieldsets
  (antes solo aparecía en el change form → los usuarios creados por admin
  quedaban sin nombre completo).

BITÁCORA v4.0 (sobre v3.1):
- 🛡️ AUTOPROTECCIÓN EN ACCIONES MASIVAS: deactivate_users excluye al propio
  admin conectado y a superusuarios; remove_admin excluye al propio admin.
- @admin.action (moderno, Django 3.2+).
================================================================================
"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DefaultUserAdmin
from django.utils.translation import gettext_lazy as _

from .forms import CustomUserCreationForm
from .models import User


@admin.register(User)
class CustomUserAdmin(DefaultUserAdmin):
    """
    Administración personalizada del modelo User.

    Hereda toda la funcionalidad de UserAdmin (gestión de contraseñas,
    filter_horizontal de permisos, etc.) y añade personalización SigeDe.
    """

    # ✅ v4.1: formulario de ALTA real (con todos los campos que muestra
    # add_fieldsets). Sin esto, /admin/login/user/add/ rompía.
    add_form = CustomUserCreationForm

    # =========================================================================
    # LISTADO DE USUARIOS
    # =========================================================================
    list_display = (
        'username',
        'email',
        'nombre_completo',
        'cargo',
        'role',
        'is_active',
        'is_staff',
        'last_login',
        'date_joined',
    )

    list_filter = (
        'role',
        'is_active',
        'is_staff',
        'is_superuser',
        'departamento',
    )

    search_fields = (
        'username',
        'email',
        'first_name',
        'last_name',
        'cargo',
    )

    ordering = ('-date_joined',)

    readonly_fields = (
        'uuid',
        'last_login',
        'date_joined',
        'fecha_creacion',
        'ultima_actualizacion',
    )

    # =========================================================================
    # FORMULARIO DE EDICIÓN (change)
    # =========================================================================
    fieldsets = (
        (_('Información de Cuenta'), {
            'fields': ('username', 'password', 'uuid')
        }),
        (_('Información Personal'), {
            'fields': (
                'first_name',
                'last_name',
                'nombre_completo',
                'email',
                'telefono'
            )
        }),
        (_('Información Laboral'), {
            'fields': (
                'cargo',
                'departamento',
                'role'
            )
        }),
        (_('Permisos y Estado'), {
            'fields': (
                'is_active',
                'is_staff',
                'is_superuser',
                'groups',
                'user_permissions',
                'debe_cambiar_password'
            ),
            'classes': ('collapse',),
        }),
        (_('Fechas Importantes'), {
            'fields': (
                'last_login',
                'date_joined',
                'fecha_creacion',
                'ultima_actualizacion'
            ),
            'classes': ('collapse',),
        }),
    )

    # =========================================================================
    # FORMULARIO DE CREACIÓN (add) — ✅ v4.1: incluye TODOS los campos del form
    # =========================================================================
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('username', 'password1', 'password2'),
        }),
        (_('Información Personal'), {
            'fields': (
                'first_name',
                'last_name',
                'nombre_completo',
                'email',
                'telefono'
            )
        }),
        (_('Información Laboral'), {
            'fields': (
                'cargo',
                'departamento',
                'role'
            )
        }),
    )

    list_per_page = 25
    list_max_show_all = 100

    # =========================================================================
    # ACCIONES MASIVAS
    # =========================================================================
    actions = [
        'activate_users',
        'deactivate_users',
        'make_admin',
        'remove_admin',
    ]

    @admin.action(description=_('Activar usuarios seleccionados'))
    def activate_users(self, request, queryset):
        """ACCIÓN: Activar usuarios seleccionados."""
        count = queryset.update(is_active=True)
        self.message_user(request, f'✅ {count} usuario(s) activado(s) exitosamente.')

    @admin.action(description=_('Desactivar usuarios seleccionados'))
    def deactivate_users(self, request, queryset):
        """
        ACCIÓN: Desactivar usuarios seleccionados.

        Autoprotección: JAMÁS desactiva al propio admin conectado ni a
        superusuarios (un clic desafortunado podía dejar al administrador
        fuera del sistema).
        """
        objetivo = queryset.exclude(pk=request.user.pk).exclude(is_superuser=True)
        count = objetivo.update(is_active=False)
        omitidos = queryset.count() - objetivo.count()
        msg = f'❌ {count} usuario(s) desactivado(s).'
        if omitidos:
            msg += (
                f' Se omitieron {omitidos} cuenta(s) protegida(s) '
                f'(su propia cuenta o superusuarios).'
            )
        self.message_user(request, msg)

    @admin.action(description=_('Convertir a administrador'))
    def make_admin(self, request, queryset):
        """ACCIÓN: Convertir usuarios en administradores."""
        count = queryset.update(role='admin', is_staff=True)
        self.message_user(request, f'🔱 {count} usuario(s) convertido(s) en administrador(es).')

    @admin.action(description=_('Remover permisos de administrador'))
    def remove_admin(self, request, queryset):
        """
        ACCIÓN: Quitar permisos de administrador.

        Autoprotección: respeta superusuarios y no degrada al propio admin
        conectado (antes podía degradarse a sí mismo sin querer).
        """
        objetivo = queryset.filter(is_superuser=False).exclude(pk=request.user.pk)
        count = objetivo.update(role='viewer', is_staff=False)
        omitidos = queryset.count() - objetivo.count()
        msg = f'⬇️ Se removieron permisos de admin a {count} usuario(s).'
        if omitidos:
            msg += (
                f' Se omitieron {omitidos} cuenta(s) protegida(s) '
                f'(superusuarios o su propia cuenta).'
            )
        self.message_user(request, msg)