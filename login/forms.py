"""
Formularios de autenticación para el sistema SigeDe — v4.1
================================================================================
BITÁCORA v4.1 (sobre v4.0):

- CustomUserCreationForm ampliado: añadidos `first_name`, `last_name` y
  `telefono` (los declaraba `add_fieldsets` de admin.py pero no estaban en
  el form → el panel de "Añadir usuario" rompía).
- `last_password_change` se setea a `timezone.now()` al crear el usuario
  (antes quedaba en NULL, lo que rompería cualquier política futura de
  caducidad de contraseña).

BITÁCORA v4.0 (sobre v3.1):
- UserProfileForm: `clean_email` valida unicidad case-insensitive
  excluyendo la propia instancia (antes dos usuarios podían compartir email).
- CustomUserCreationForm: `clean_username`/`clean_email` con __iexact.
- `clean_password1` llama a `validate_password()` (AUTH_PASSWORD_VALIDATORS).
- Autocomplete correcto (username/current-password/new-password).
- LoginForm con error_messages en español garantizadas.
================================================================================
"""

from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm
)
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from captcha.fields import CaptchaField

from .models import User as CustomUser


# =============================================================================
# LOGIN
# =============================================================================

class LoginForm(AuthenticationForm):
    """
    FORMULARIO DE INICIO DE SESIÓN — CAPTCHA condicional.

    El captcha SOLO existe cuando la vista pide show_captcha=True (aparece
    tras N intentos fallidos según CAPTCHA_AFTER_ATTEMPTS).
    """

    username = forms.CharField(
        label=_('Nombre de Usuario'),
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Ingrese su nombre de usuario',
            'autofocus': True,
            'id': 'username',
            'autocomplete': 'username',
        })
    )

    password = forms.CharField(
        label=_('Contraseña'),
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Ingrese su contraseña',
            'id': 'password',
            'autocomplete': 'current-password',
        })
    )

    remember_me = forms.BooleanField(
        label=_('Recordarme en este equipo'),
        required=False,
        initial=False,
        widget=forms.CheckboxInput(attrs={
            'class': 'form-check-input',
            'id': 'remember_me',
        })
    )

    captcha = CaptchaField(
        label=_('Verificación de seguridad'),
        required=False,
    )

    error_messages = {
        'invalid_login': _(
            'Usuario o contraseña incorrectos. Ambos campos distinguen '
            'mayúsculas y minúsculas.'
        ),
        'inactive': _('Esta cuenta está desactivada. Contacte al administrador.'),
    }

    def __init__(self, *args, show_captcha=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.show_captcha = show_captcha

        if show_captcha:
            self.fields['captcha'].required = True
        else:
            self.fields.pop('captcha', None)


# =============================================================================
# CREACIÓN DE USUARIOS (admin)
# =============================================================================

class CustomUserCreationForm(forms.ModelForm):
    """
    FORMULARIO PARA CREAR NUEVOS USUARIOS (admin).

    ✅ v4.1: Meta.fields cubre TODOS los campos que muestra el
    add_fieldsets de admin.py (first_name, last_name, email, nombre_completo,
    telefono, cargo, departamento, role) — antes faltaban first_name,
    last_name y telefono y el admin fallaba al abrir /add/.
    """

    password1 = forms.CharField(
        label=_('Contraseña'),
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Mínimo 8 caracteres',
            'autocomplete': 'new-password',
        }),
        help_text=_('La contraseña debe tener al menos 8 caracteres.')
    )

    password2 = forms.CharField(
        label=_('Confirmar Contraseña'),
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Repita la contraseña',
            'autocomplete': 'new-password',
        }),
    )

    class Meta:
        model = CustomUser
        # ✅ v4.1: unión exacta con los campos mostrados en admin.add_fieldsets
        fields = [
            'username',
            'first_name',
            'last_name',
            'email',
            'nombre_completo',
            'telefono',
            'cargo',
            'departamento',
            'role',
        ]
        widgets = {
            'username': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Nombre de usuario único',
                'autocomplete': 'username',
            }),
            'first_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Primer nombre',
            }),
            'last_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Apellidos',
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
                'placeholder': 'correo@ejemplo.com',
                'autocomplete': 'email',
            }),
            'nombre_completo': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Nombre y apellidos completos',
            }),
            'telefono': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Número de contacto',
                'autocomplete': 'tel',
            }),
            'cargo': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Cargo o puesto',
            }),
            'departamento': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Departamento o área',
            }),
            'role': forms.Select(attrs={'class': 'form-select'}),
        }

    def clean_username(self):
        """El username no debe existir ni siquiera cambiando mayúsculas."""
        username = self.cleaned_data.get('username')
        if username and CustomUser.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError(
                _('Este nombre de usuario ya existe. Elija otro.')
            )
        return username

    def clean_email(self):
        """Email único (case-insensitive) si se proporciona."""
        email = self.cleaned_data.get('email')
        if email and CustomUser.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                _('Este correo electrónico ya está registrado.')
            )
        return email

    def clean_password1(self):
        """
        Mínimo 8 caracteres + validadores de AUTH_PASSWORD_VALIDATORS.
        """
        password1 = self.cleaned_data.get('password1')

        if password1 and len(password1) < 8:
            raise forms.ValidationError(
                _('La contraseña debe tener al menos 8 caracteres.')
            )

        if password1:
            usuario_temporal = CustomUser(
                username=self.cleaned_data.get('username') or '',
                email=self.cleaned_data.get('email') or '',
                nombre_completo=self.cleaned_data.get('nombre_completo') or '',
            )
            try:
                validate_password(password1, user=usuario_temporal)
            except forms.ValidationError as e:
                self.add_error('password1', e)

        return password1

    def clean_password2(self):
        """Confirmación: se ejecuta DESPUÉS de clean_password1."""
        password1 = self.cleaned_data.get('password1')
        password2 = self.cleaned_data.get('password2')

        if password1 and password2 and password1 != password2:
            raise forms.ValidationError(
                _('Las contraseñas no coinciden.')
            )

        return password2

    def save(self, commit=True):
        """
        Guardar usuario con contraseña hasheada.

        ✅ v4.1: setea last_password_change al momento de la creación (antes
        quedaba en NULL, lo que rompería políticas futuras de caducidad).
        """
        user = super().save(commit=False)
        user.set_password(self.cleaned_data['password1'])
        user.last_password_change = timezone.now()

        if commit:
            user.save()
        return user


# =============================================================================
# PERFIL DE USUARIO
# =============================================================================

class UserProfileForm(forms.ModelForm):
    """
    FORMULARIO PARA EDITAR PERFIL DE USUARIO.

    clean_email evita el IntegrityError/500 si el correo tecleado ya
    pertenecía a otro usuario.
    """

    class Meta:
        model = CustomUser
        fields = ['first_name', 'last_name', 'email',
                 'nombre_completo', 'cargo', 'departamento', 'telefono']
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
                'autocomplete': 'email',
            }),
            'nombre_completo': forms.TextInput(attrs={'class': 'form-control'}),
            'cargo': forms.TextInput(attrs={'class': 'form-control'}),
            'departamento': forms.TextInput(attrs={'class': 'form-control'}),
            'telefono': forms.TextInput(attrs={
                'class': 'form-control',
                'autocomplete': 'tel',
            }),
        }

    def clean_email(self):
        """Email único (case-insensitive) excluyendo la propia instancia."""
        email = self.cleaned_data.get('email')
        if email:
            qs = CustomUser.objects.filter(email__iexact=email)
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError(
                    _('Este correo electrónico ya está en uso por otro usuario.')
                )
        return email


# =============================================================================
# CAMBIO DE CONTRASEÑA
# =============================================================================

class CustomPasswordChangeForm(PasswordChangeForm):
    """FORMULARIO PARA CAMBIAR CONTRASEÑA CON ESTILOS BOOTSTRAP."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        autocomplete_map = {
            'old_password': 'current-password',
            'new_password1': 'new-password',
            'new_password2': 'new-password',
        }
        for field_name, field in self.fields.items():
            attrs = {'class': 'form-control'}
            if field_name in autocomplete_map:
                attrs['autocomplete'] = autocomplete_map[field_name]
            field.widget.attrs.update(attrs)