"""
Formularios para validación de datos en el módulo de administración web.

CAMBIOS (revisión de seguridad):
- [FIX M8] UsuarioGruposForm.save() y GrupoMasivoForm.aplicar() registran
  ahora auditoría de los cambios de permisos (antes NO dejaban rastro: un
  admin podía reasignar módulos/estados sin que quedara evidencia).
- [FIX M5] GrupoMasivoForm.aplicar() es atómica y opera en lote (antes,
  un fallo a mitad dejaba grupos aplicados parcialmente).
- [FIX B5] Eliminado import sin usar (Permission).
"""
import json
import logging

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import transaction

from .middleware import get_current_request, get_current_user
from apps.legacy.models import (
    Municipio, MunicipioAlias, Circuito, HerenciaCircuito, BloqueAsignacion,
)

logger = logging.getLogger(__name__)

User = get_user_model()


class MunicipioForm(forms.ModelForm):
    """Formulario para crear/editar Municipios."""
    class Meta:
        model = Municipio
        fields = ['nombre_canonico', 'orden', 'poblacion', 'cp', 'circ', 'clientes', 'cant_circuitos']
        widgets = {
            'nombre_canonico': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej: Holguín',
                'required': True
            }),
            'orden': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': '0',
                'min': '0'
            }),
            'poblacion': forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
            'cp': forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
            'circ': forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
            'clientes': forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
            'cant_circuitos': forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
        }


class MunicipioAliasForm(forms.ModelForm):
    """Formulario para Alias de Municipios."""
    class Meta:
        model = MunicipioAlias
        fields = ['tipo', 'valor']
        widgets = {
            'tipo': forms.Select(attrs={'class': 'form-select'}),
            'valor': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej: HOLGUIN, FPAIS, etc.'
            }),
        }


class CircuitoForm(forms.ModelForm):
    """Formulario para Circuitos."""
    class Meta:
        model = Circuito
        fields = ['codigo', 'nombre', 'municipio', 'voltaje', 'numero']
        widgets = {
            'codigo': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej: H1035, 4035',
                'required': True
            }),
            'nombre': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej: Cto Birán',
                'required': True
            }),
            'municipio': forms.Select(attrs={'class': 'form-select'}),
            'voltaje': forms.Select(attrs={'class': 'form-select'}),
            'numero': forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
        }


class HerenciaCircuitoForm(forms.ModelForm):
    """Formulario para Herencias de Circuitos."""
    class Meta:
        model = HerenciaCircuito
        fields = ['codigo_padre', 'codigo_hijo', 'tipo']
        widgets = {
            'codigo_padre': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Código padre (fuente)',
                'required': True
            }),
            'codigo_hijo': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Código hijo (destino)',
                'required': True
            }),
            'tipo': forms.Select(attrs={'class': 'form-select'}),
        }


class BloqueAsignacionForm(forms.ModelForm):
    """Formulario para Asignaciones de Bloques."""
    class Meta:
        model = BloqueAsignacion
        fields = ['nombre_original', 'codigo', 'bloque']
        widgets = {
            'nombre_original': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Nombre del circuito',
                'required': True
            }),
            'codigo': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej: H1035',
                'required': True
            }),
            'bloque': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej: Bloque 1',
                'required': True
            }),
        }


# =============================================================================
# 👥 USUARIOS Y GRUPOS (con auditoría)
# =============================================================================

def _registrar_auditoria_permisos(modelo, objeto_nombre, objeto_id, antes, despues):
    """
    [FIX M8] Deja huella de auditoría de la gestión de usuarios/grupos.

    Usa el request del hilo (AuditoriaMiddleware) para atribuir usuario/IP.
    Jamás rompe la operación principal: si la auditoría falla, solo se
    registra en el log de archivos (la operación de permisos ya se ejecutó).
    """
    try:
        from .models import AuditoriaAdministracion  # import perezoso: evita ciclos

        user = get_current_user()
        request = get_current_request()

        AuditoriaAdministracion.objects.create(
            usuario=user if (user and user.is_authenticated) else None,
            username=getattr(user, 'username', 'sistema'),
            accion='UPDATE',
            modelo=modelo,
            objeto_id=str(objeto_id),
            objeto_nombre=str(objeto_nombre)[:255],
            cambios_antes=json.dumps(antes) if antes else None,
            cambios_despues=json.dumps(despues) if despues else None,
            campos_modificados=json.dumps(list((despues or {}).keys())),
            ip_address=request.META.get('REMOTE_ADDR') if request else None,
            user_agent=(request.META.get('HTTP_USER_AGENT', '') if request else ''),
        )
    except Exception:
        logger.exception("No se pudo registrar la auditoría de permisos (%s/%s)",
                         modelo, objeto_nombre)


class UsuarioGruposForm(forms.Form):
    """
    Formulario para asignar grupos y ajustar el estado de una cuenta.
    Los permisos de módulos se derivan automáticamente de los grupos.
    """
    grupos = forms.ModelMultipleChoiceField(
        queryset=Group.objects.all().order_by('name'),
        required=False,
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'grupo-checkbox'}),
        label='Grupos asignados',
    )

    is_active = forms.BooleanField(
        required=False,
        initial=True,
        label='Usuario activo',
    )

    is_staff = forms.BooleanField(
        required=False,
        label='Acceso al Admin de Django',
    )

    def __init__(self, *args, **kwargs):
        self.usuario = kwargs.pop('usuario', None)
        super().__init__(*args, **kwargs)

        if self.usuario:
            self.fields['grupos'].initial = self.usuario.groups.all()
            self.fields['is_active'].initial = self.usuario.is_active
            self.fields['is_staff'].initial = self.usuario.is_staff

    def save(self):
        if not self.usuario:
            return None

        # Snapshot ANTES del cambio (para la auditoría [FIX M8])
        antes = {
            'grupos': sorted(self.usuario.groups.values_list('name', flat=True)),
            'is_active': self.usuario.is_active,
            'is_staff': self.usuario.is_staff,
        }

        self.usuario.groups.set(self.cleaned_data['grupos'])
        self.usuario.is_active = self.cleaned_data['is_active']
        self.usuario.is_staff = self.cleaned_data['is_staff']
        self.usuario.save()

        # [FIX M8] Auditoría del cambio de permisos (antes: sin rastro alguno)
        despues = {
            'grupos': sorted(self.usuario.groups.values_list('name', flat=True)),
            'is_active': self.usuario.is_active,
            'is_staff': self.usuario.is_staff,
        }
        _registrar_auditoria_permisos(
            modelo='Usuario',
            objeto_nombre=self.usuario.username,
            objeto_id=self.usuario.pk,
            antes=antes,
            despues=despues,
        )
        return self.usuario


class GrupoMasivoForm(forms.Form):
    """
    Para aplicar un grupo a VARIOS usuarios a la vez (acción masiva).
    """
    usuarios = forms.ModelMultipleChoiceField(
        queryset=User.objects.all().order_by('username'),
        required=True,
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'usuario-checkbox'}),
        label='Usuarios',
    )
    grupo = forms.ModelChoiceField(
        queryset=Group.objects.all().order_by('name'),
        required=True,
        label='Grupo',
    )
    accion = forms.ChoiceField(
        choices=[
            ('add', '➕ Agregar al grupo'),
            ('remove', '➖ Quitar del grupo'),
        ],
        initial='add',
        label='Acción',
    )

    def aplicar(self):
        """
        [FIX M5] Aplicación ATÓMICA y EN LOTE: antes se recorría usuario a
        usuario (u.groups.add) sin transacción — un fallo a mitad dejaba la
        asignación parcialmente aplicada.
        [FIX M8] Registra auditoría de la operación masiva.
        """
        usuarios = list(self.cleaned_data['usuarios'])
        grupo = self.cleaned_data['grupo']
        accion = self.cleaned_data['accion']

        with transaction.atomic():
            if accion == 'add':
                grupo.user_set.add(*usuarios)
            else:
                grupo.user_set.remove(*usuarios)

        _registrar_auditoria_permisos(
            modelo='Grupo',
            objeto_nombre=grupo.name,
            objeto_id=grupo.pk,
            antes=None,
            despues={
                'accion': accion,
                'grupo': grupo.name,
                'usuarios': [u.username for u in usuarios],
            },
        )
        return len(usuarios)
