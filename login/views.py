"""
Vistas de autenticación para el sistema SigeDe — LOGIN v4.0.1
================================================================================
BITÁCORA v4.0.1 (parche sobre v4.0):

- NUEVO remember_me FUNCIONAL: el checkbox "Recordarme en este equipo" se
  declaraba en el formulario pero NADIE lo consumía (checkbox muerto). Ahora
  login_view y el flujo 2FA lo propagan: sin marcar, la sesión expira al
  CERRAR EL NAVEGADOR (set_expiry(0)); marcada, usa SESSION_COOKIE_AGE
  (set_expiry(None)). Se aplica tras login() en los 2 puntos de entrada
  (_finalizar_login y _confirmar_2fa_y_entrar); la preferencia viaja en la
  sesión pre-2FA (pre_2fa_remember, limpiada por _cancelar_pre_2fa).

BITÁCORA v4.0 (mejora sobre v3.1 — seguridad primero, cero cambios de URLs):

- CORREGIDO (crítico) 2FA: django_otp.login() exige un usuario YA autenticado;
  antes se llamaba ANTES de login() → ValueError/500 justo con el código
  correcto. Ahora: login() primero, otp_login() después (con try/except).
- CORREGIDO (crítico) redirect abierto: next se valida con
  url_has_allowed_host_and_scheme; el viejo startswith('/') dejaba pasar
  '//evil.com' (protocol-relative).
- CORREGIDO backend 2FA: se guarda el backend REAL con que autenticó el
  usuario (getattr(user, 'backend', ...)); antes se forzaba ModelBackend y un
  usuario legacy quedaba mal registrado en la sesión.
- NUEVO límite de intentos del código 2FA por sesión (LOGIN_2FA_MAX_INTENTOS,
  5 por defecto) + ratelimit por IP: el TOTP ya no es fuerza bruta ilimitada.
- NUEVO enrolamiento 2FA (setup_2fa_view + setup_2fa.html): el campo
  two_factor_required del modelo por fin se cumple — quien lo tenga activo
  debe configurar TOTP antes de entrar (sin dependencia de librería QR: se
  usa device.config_url de django-otp).
- NUEVO @never_cache en TODAS las vistas de sesión (navegadores/proxies no
  guardan páginas autenticadas).
- Logout SOLO por POST (@require_POST, Django 5; coherente con base.html
  v3.3.0). GET ahora responde 405 — migrar cualquier enlace GET restante.
- CORREGIDO csrf_failure_view: sin @csrf_protect (el middleware invoca esta
  vista justo cuando CSRF falló; decorarla re-validaba y ocultaba la página
  amable) y sin imports duplicados.
- CORREGIDO doble guardado de last_login: la señal update_last_login de
  Django ya lo hace dentro de login(); el save() manual era una escritura
  extra por login.
- change_password ahora también fija last_password_change (campo existente
  que no se usaba).
- IP centralizada en obtener_ip_cliente() (había 3 copias del mismo código).
- Recreación del formulario con captcha conserva lo tecleado por el usuario
  (antes se recreaba vacío y perdía usuario y contraseña).
- Limpieza de imports muertos (HttpResponse, get_object_or_404, Ratelimited)
  y de ruido de consola.

Integración en settings (si aún no está):
    RATELIMIT_VIEW = 'login.views.ratelimited_response'
    AXES_LOCKOUT_CALLABLE = 'login.views.axes_lockout_response'
    CSRF_FAILURE_VIEW = 'login.views.csrf_failure_view'
    LOGIN_2FA_MAX_INTENTOS = 5          # opcional
================================================================================
"""

import logging
from datetime import datetime, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

# 🛡️ Rate limiting (django-ratelimit) + bloqueo de fuerza bruta (django-axes)
from django_ratelimit.decorators import ratelimit
from axes.helpers import get_client_ip_address
from django_otp.plugins.otp_totp.models import TOTPDevice

from .decorators import admin_required
from .forms import LoginForm, UserProfileForm, CustomPasswordChangeForm
from .models import AuditLog, User

logger = logging.getLogger(__name__)

# Intentos máximos de código 2FA por sesión antes de cancelar la pre-autenticación
MAX_INTENTOS_2FA = getattr(settings, 'LOGIN_2FA_MAX_INTENTOS', 5)

# Claves de sesión de la pre-autenticación 2FA
KEYS_PRE_2FA = ('pre_2fa_user_id', 'pre_2fa_backend', 'pre_2fa_setup', 'pre_2fa_intentos', 'pre_2fa_remember')


# =============================================================================
# UTILIDADES COMUNES
# =============================================================================

def obtener_ip_cliente(request):
    """
    IP real del cliente, centralizada (había 3 copias de este código).

    ⚠️ X-Forwarded-For SOLO es fiable detrás de un proxy de confianza (nginx
    en Debian). Si el servidor recibe conexiones directas, un cliente puede
    suplantarlo: en ese caso configure AXES_IP_REQUEST_HEADER y confirme que
    SECURE_PROXY_SSL_HEADER coincide con su topología (ver settings.py).
    """
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    if xff:
        primera = xff.split(',')[0].strip()
        if primera:
            return primera
    return request.META.get('REMOTE_ADDR', '0.0.0.0')


def _cancelar_pre_2fa(request):
    """Limpia todas las claves de pre-autenticación 2FA de la sesión."""
    for clave in KEYS_PRE_2FA:
        request.session.pop(clave, None)


def _cargar_pre_2fa(request):
    """
    Devuelve (user, es_setup) desde la sesión de pre-autenticación 2FA.
    user es None si no hay sesión válida o el usuario fue desactivado/borrado.
    """
    user_id = request.session.get('pre_2fa_user_id')
    if not user_id:
        return None, False
    try:
        user = User.objects.get(pk=user_id, is_active=True)
    except User.DoesNotExist:
        return None, False
    return user, bool(request.session.get('pre_2fa_setup'))


def _registrar_login_exitoso(request, user, ip_address, via_2fa=False):
    """Auditoría + mensaje + log del login exitoso (un único punto, sin duplicados)."""
    if user.username != 'root':
        try:
            AuditLog.objects.create(
                user=user,
                action='login',
                path='/auth/login/',
                ip_address=ip_address,
                user_agent=(request.META.get('HTTP_USER_AGENT', '') or '')[:255]
            )
        except Exception as e:
            logger.error(f"Error AuditLog login: {e}")

    logger.info(
        "Login exitoso%s: %s desde IP: %s",
        ' (2FA)' if via_2fa else '', user.username, ip_address
    )
    messages.success(
        request,
        f'¡Bienvenido(a), {user.display_name}! Ha iniciado sesión correctamente.'
    )


def _finalizar_login(request, user, ip_address, remember_me=False):
    """login() + auditoría + política de expiración según remember_me.

    v4.0.1: el checkbox "Recordarme" deja de ser decorativo. Sin marcar, la
    sesión expira al CERRAR EL NAVEGADOR (set_expiry(0), cookie de sesión);
    marcada, mantiene SESSION_COOKIE_AGE (set_expiry(None)). Se ejecuta TRAS
    login(): cycle_key() conserva el atributo _session_expiry y Django lo
    respetará al guardar la sesión en la respuesta.
    La señal update_last_login de Django ya actualiza last_login dentro de
    login(); NO se vuelve a guardar manualmente."""
    login(request, user)
    request.session.set_expiry(None if remember_me else 0)
    _registrar_login_exitoso(request, user, ip_address)


def _redirigir_destino(request):
    """
    Redirect post-login con validación estricta del parámetro next.
    Rechaza URLs absolutas, protocol-relative ('//evil.com') y esquemas raros.
    """
    next_url = request.POST.get('next') or request.GET.get('next') or ''
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure()
    ):
        return redirect(next_url)
    return redirect('dashboard:home')


def _bloqueo_sesion_vigente(request):
    """
    Verifica el bloqueo por intentos fallidos guardado en sesión.
    Devuelve (bloqueado, minutos_restantes); resetea contadores si expiró o
    si los datos están corruptos.
    """
    block_until = request.session.get('block_until')
    if not block_until:
        return False, 0

    try:
        block_time = datetime.fromisoformat(block_until)
        if timezone.now() < block_time:
            restante = block_time - timezone.now()
            minutos = int(restante.total_seconds() / 60) + 1
            logger.warning(
                "Intento de acceso durante bloqueo - IP: %s", obtener_ip_cliente(request)
            )
            return True, minutos
        # Bloqueo expirado → resetear contadores
        logger.info("Bloqueo expirado, reseteando contadores")
        request.session['failed_attempts'] = 0
        request.session.pop('block_until', None)
    except (ValueError, TypeError) as e:
        logger.error(f"Datos de bloqueo corruptos: {e}")
        request.session['failed_attempts'] = 0
        request.session.pop('block_until', None)
    return False, 0


# =============================================================================
# 🛡️ VISTAS DE ERROR DE SEGURIDAD
# =============================================================================

def ratelimited_response(request, exception=None):
    """Vista 429 cuando se excede el rate limit (conectar vía RATELIMIT_VIEW)."""
    logger.warning("🚫 Rate limit excedido - IP: %s", get_client_ip_address(request))
    return render(
        request,
        'errors/ratelimited.html',
        {'title': 'Demasiadas peticiones', 'no_sidebar': True},
        status=429
    )


def axes_lockout_response(request, credentials=None, *args, **kwargs):
    """
    Respuesta 429 de django-axes cuando bloquea a un usuario/IP
    (conectar vía AXES_LOCKOUT_CALLABLE).
    """
    ip = get_client_ip_address(request)
    logger.warning(f"🔒 Axes bloqueó - IP: {ip}")

    cooloff_minutes = 15
    if hasattr(settings, 'AXES_COOLOFF_TIME') and settings.AXES_COOLOFF_TIME:
        cooloff_minutes = int(settings.AXES_COOLOFF_TIME.total_seconds() // 60)

    return render(
        request,
        'errors/locked_out.html',
        {
            'title': 'Cuenta bloqueada temporalmente',
            'no_sidebar': True,
            'cooloff_minutes': cooloff_minutes,
        },
        status=429
    )


# =============================================================================
# 🎯 VISTA DE LOGIN
# =============================================================================

@ratelimit(key='ip', rate='10/m', method='POST', block=True)
@ratelimit(key='post:username', rate='5/m', method='POST', block=True)
@require_http_methods(["GET", "POST"])
@never_cache
def login_view(request):
    """
    Inicio de sesión con defensa en profundidad:
      1. django-ratelimit (10/min por IP, 5/min por usuario en POST).
      2. django-axes (bloqueo por credenciales/IP, ver settings).
      3. Bloqueo temporal por sesión tras MAX_LOGIN_ATTEMPTS fallos.
      4. CAPTCHA tras CAPTCHA_AFTER_ATTEMPTS fallos.
      5. 2FA TOTP obligatorio si el usuario lo tiene habilitado o requerido.

    Nota: el bloqueo por sesión es la última capa (el atacante puede renovar
    la cookie); las capas 1-2 son las realmente disuasorias.
    """
    if request.user.is_authenticated:
        logger.info("Usuario %s ya autenticado, redirigiendo", request.user.username)
        return redirect('dashboard:home')

    # ── ¿Sesión bloqueada por intentos previos? ────────────────────────────
    bloqueado, minutos = _bloqueo_sesion_vigente(request)
    if bloqueado:
        messages.error(
            request,
            f'⚠️ Su cuenta ha sido bloqueada temporalmente por seguridad. '
            f'Espere {minutos} minuto(s) antes de intentar nuevamente.'
        )
        return render(request, 'login/login.html', {
            'form': LoginForm(),
            'blocked': True,
            'block_time_remaining': minutos,
        })

    max_attempts = getattr(settings, 'MAX_LOGIN_ATTEMPTS', 5)
    lockout_minutes = getattr(settings, 'LOCKOUT_DURATION_MINUTES', 15)
    captcha_desde = getattr(settings, 'CAPTCHA_AFTER_ATTEMPTS', 3)

    # ¿Mostrar captcha en ESTA respuesta? (según fallos acumulados en sesión)
    failed_attempts = request.session.get('failed_attempts', 0)
    show_captcha = failed_attempts >= captcha_desde

    if request.method == 'POST':
        form = LoginForm(request=request, data=request.POST, show_captcha=show_captcha)

        if form.is_valid():
            user = form.get_user()

            if not user.is_active:
                logger.warning("Intento de login con cuenta inactiva: %s", user.username)
                messages.warning(
                    request,
                    'Su cuenta ha sido desactivada. Contacte al administrador.'
                )
                return render(request, 'login/login.html', {'form': form})

            # Reset de contadores de seguridad tras credenciales correctas
            request.session['failed_attempts'] = 0
            request.session.pop('block_until', None)

            # v4.0.1: el checkbox "Recordarme" DEJA de ser decorativo. Si el
            # flujo continúa por 2FA viaja en la sesión pre-2FA; si hay login
            # directo, _finalizar_login aplica la expiración correspondiente.
            remember_me = bool(form.cleaned_data.get('remember_me'))

            ip_address = obtener_ip_cliente(request)

            # 🛡️ Pre-autenticación 2FA: se guarda el backend REAL con el que
            # autenticó (authenticate() lo deja en user.backend). Forzar
            # ModelBackend registraba mal a los usuarios legacy.
            backend_real = getattr(
                user, 'backend', 'django.contrib.auth.backends.ModelBackend'
            )

            # 2FA obligatorio pendiente de ENROLAMIENTO (campo two_factor_required)
            if user.two_factor_required and not user.two_factor_enabled:
                request.session['pre_2fa_user_id'] = user.id
                request.session['pre_2fa_backend'] = backend_real
                request.session['pre_2fa_setup'] = True
                request.session['pre_2fa_intentos'] = 0
                request.session['pre_2fa_remember'] = remember_me
                logger.info("🔐 2FA obligatorio sin configurar para %s — enrolamiento", user.username)
                return redirect('login:setup_2fa')

            # 2FA habilitado: verificar código ANTES de autenticar la sesión
            if user.two_factor_enabled:
                request.session['pre_2fa_user_id'] = user.id
                request.session['pre_2fa_backend'] = backend_real
                request.session['pre_2fa_setup'] = False
                request.session['pre_2fa_intentos'] = 0
                request.session['pre_2fa_remember'] = remember_me
                logger.info("🔐 2FA requerido para %s — redirigiendo", user.username)
                return redirect('login:verify_2fa')

            # Login directo (sin 2FA)
            _finalizar_login(request, user, ip_address, remember_me=remember_me)
            return _redirigir_destino(request)

        else:
            # Login fallido: incrementar contador de la sesión
            failed_attempts += 1
            request.session['failed_attempts'] = failed_attempts

            new_show_captcha = failed_attempts >= captcha_desde

            # El captcha aparece a partir de ahora: revalidar el form CON los
            # datos enviados para conservar usuario/contraseña en pantalla
            # (antes se recreaba vacío y el usuario lo perdía todo).
            if new_show_captcha and not show_captcha:
                form = LoginForm(request=request, data=request.POST, show_captcha=True)
            show_captcha = new_show_captcha

            logger.warning(
                "Login fallido intento #%s - IP: %s",
                failed_attempts, obtener_ip_cliente(request)
            )

            if failed_attempts >= max_attempts:
                block_time = timezone.now() + timedelta(minutes=lockout_minutes)
                request.session['block_until'] = block_time.isoformat()
                logger.warning(
                    "Cuenta bloqueada por %s min - IP: %s",
                    lockout_minutes, obtener_ip_cliente(request)
                )
                messages.error(
                    request,
                    f'⚠️ Demasiados intentos fallidos. Su cuenta ha sido bloqueada '
                    f'por {lockout_minutes} minutos por seguridad.'
                )
            else:
                restantes = max_attempts - failed_attempts
                messages.warning(
                    request,
                    f'❌ Usuario o contraseña incorrectos. '
                    f'Intentos restantes: {restantes}'
                )
    else:
        form = LoginForm(request=request, show_captcha=show_captcha)

    return render(request, 'login/login.html', {
        'form': form,
        'title': 'Login - Sistema SigeDe',
        'show_captcha': show_captcha,
    })


# =============================================================================
# 🛡️ 2FA — CONFIRMACIÓN COMÚN
# =============================================================================

def _confirmar_2fa_y_entrar(request, user, device, ip_address):
    """
    Autentica la sesión tras un código TOTP correcto y persiste el dispositivo
    OTP. ORDEN CRÍTICO (corregido en v4.0):
        1. login() de Django  → autentica y rota la sesión.
        2. django_otp.login() → exige usuario autenticado; marca el dispositivo
           en la sesión (lo que espera OTPMiddleware). Antes se llamaba con un
           usuario anónimo → ValueError/500 exactamente con el código correcto.
    """
    # Consumir la pre-autenticación
    backend_real = request.session.pop('pre_2fa_backend',
                                       'django.contrib.auth.backends.ModelBackend')
    # v4.0.1: recuperar la preferencia remember_me elegida en el login
    # (pop ANTES de _cancelar_pre_2fa, que limpiaría la clave)
    remember_me = bool(request.session.pop('pre_2fa_remember', False))
    _cancelar_pre_2fa(request)

    user.backend = backend_real
    login(request, user)
    request.session.set_expiry(None if remember_me else 0)

    try:
        from django_otp import login as otp_login
        otp_login(request, device)
    except Exception:
        # No bloquear el acceso por un fallo de persistencia OTP: si el
        # proyecto usa OTPMiddleware, la próxima petición pedirá el código
        # de nuevo en lugar de dejar la sesión a medias.
        logger.exception("No se pudo persistir el dispositivo OTP en la sesión")

    _registrar_login_exitoso(request, user, ip_address, via_2fa=True)
    return _redirigir_destino(request)


# =============================================================================
# 🛡️ 2FA — VERIFICACIÓN DEL CÓDIGO
# =============================================================================

@ratelimit(key='ip', rate='10/m', method='POST', block=True)
@require_http_methods(["GET", "POST"])
@never_cache
def verify_2fa_view(request):
    """
    Verifica el código TOTP tras credenciales correctas.

    v4.0: límite de intentos por sesión (LOGIN_2FA_MAX_INTENTOS) + ratelimit
    por IP. Sin estos límites un código de 6 dígitos es fuerza bruta viable.
    """
    user, es_setup = _cargar_pre_2fa(request)
    if user is None:
        _cancelar_pre_2fa(request)
        messages.error(request, 'Sesión expirada. Inicie sesión nuevamente.')
        return redirect('login:login')

    if not user.two_factor_enabled:
        # Ya no requiere 2FA (o le toca enrolarse): mandar al flujo correcto
        if es_setup or user.two_factor_required:
            return redirect('login:setup_2fa')
        _cancelar_pre_2fa(request)
        return redirect('login:login')

    if request.method == 'POST':
        intentos = request.session.get('pre_2fa_intentos', 0)

        if intentos >= MAX_INTENTOS_2FA:
            _cancelar_pre_2fa(request)
            logger.warning("2FA: límite de intentos agotado para %s", user.username)
            messages.error(
                request,
                'Demasiados códigos incorrectos. Por seguridad debe iniciar '
                'sesión de nuevo.'
            )
            return redirect('login:login')

        token = (request.POST.get('token') or '').strip()
        device = TOTPDevice.objects.filter(user=user, confirmed=True).first()

        if not device:
            _cancelar_pre_2fa(request)
            messages.error(request, 'No hay dispositivo 2FA configurado.')
            return redirect('login:login')

        if token and device.verify_token(token):
            return _confirmar_2fa_y_entrar(request, user, device, obtener_ip_cliente(request))

        # Código incorrecto: contar el intento
        intentos += 1
        request.session['pre_2fa_intentos'] = intentos
        logger.warning("2FA fallido para %s (intento %s/%s)",
                       user.username, intentos, MAX_INTENTOS_2FA)
        restantes = MAX_INTENTOS_2FA - intentos
        if restantes > 0:
            messages.error(request, f'❌ Código 2FA incorrecto. Intentos restantes: {restantes}')
        else:
            messages.error(request, '❌ Código 2FA incorrecto. Debe iniciar sesión de nuevo.')

    return render(request, 'login/verify_2fa.html', {
        'title': 'Verificación 2FA',
        'intentos_restantes': MAX_INTENTOS_2FA - request.session.get('pre_2fa_intentos', 0),
    })


# =============================================================================
# 🛡️ 2FA — ENROLAMIENTO (two_factor_required)
# =============================================================================

@ratelimit(key='ip', rate='10/m', method='POST', block=True)
@require_http_methods(["GET", "POST"])
@never_cache
def setup_2fa_view(request):
    """
    Configura el primer dispositivo TOTP cuando el usuario tiene
    two_factor_required=True y aún no tiene 2FA.

    Flujo: credenciales correctas → setup_2fa (esta vista) → código correcto
    → dispositivo confirmado + two_factor_enabled=True → sesión iniciada.
    No requiere librería QR: django-otp expone device.config_url (otpauth://)
    que la app autenticadora puede escanear o teclear manualmente.
    """
    user, es_setup = _cargar_pre_2fa(request)
    if user is None:
        _cancelar_pre_2fa(request)
        messages.error(request, 'Sesión expirada. Inicie sesión nuevamente.')
        return redirect('login:login')
    if not es_setup:
        # Llegó aquí con credenciales correctas pero sin enrolamiento pendiente
        return redirect('login:verify_2fa')

    # Reutilizar dispositivo pendiente si existe (evita secretos huérfanos)
    device = TOTPDevice.objects.filter(user=user, confirmed=False).first()
    if device is None:
        device = TOTPDevice.objects.create(user=user, name='SIGERE', confirmed=False)

    if request.method == 'POST':
        if request.POST.get('accion') == 'cancelar':
            _cancelar_pre_2fa(request)
            device.delete()  # no dejar secretos sin confirmar
            messages.info(request, 'Configuración 2FA cancelada. Inicie sesión nuevamente.')
            return redirect('login:login')

        intentos = request.session.get('pre_2fa_intentos', 0)
        if intentos >= MAX_INTENTOS_2FA:
            _cancelar_pre_2fa(request)
            device.delete()
            logger.warning("2FA setup: límite de intentos agotado para %s", user.username)
            messages.error(request, 'Demasiados intentos. Inicie sesión de nuevo.')
            return redirect('login:login')

        token = (request.POST.get('token') or '').strip()
        if token and device.verify_token(token):
            device.confirmed = True
            device.save(update_fields=['confirmed'])
            user.two_factor_enabled = True
            user.two_factor_required = False
            user.save(update_fields=['two_factor_enabled', 'two_factor_required'])
            logger.info("🔐 2FA configurado y confirmado para %s", user.username)
            return _confirmar_2fa_y_entrar(request, user, device, obtener_ip_cliente(request))

        intentos += 1
        request.session['pre_2fa_intentos'] = intentos
        logger.warning("2FA setup fallido para %s (intento %s/%s)",
                       user.username, intentos, MAX_INTENTOS_2FA)
        messages.error(
            request,
            f'❌ Código incorrecto. Verifique la hora del dispositivo e intente de nuevo. '
            f'Intentos restantes: {MAX_INTENTOS_2FA - intentos}'
        )

    return render(request, 'login/setup_2fa.html', {
        'title': 'Configurar verificación en dos pasos',
        'config_url': device.config_url,
        'usuario': user,
    })


# =============================================================================
# CERRAR SESIÓN (solo POST — Django 5 / OWASP)
# =============================================================================

@require_POST
@login_required
@never_cache
def logout_view(request):
    """
    Cerrar sesión del usuario actual.

    Solo acepta POST con CSRF (coherente con base.html v3.3.0): un logout por
    GET puede ser disparado por prefetch/precarga de enlaces o por un <img>
    malicioso. Las peticiones GET reciben 405.
    """
    username = request.user.username

    if username != 'root':
        try:
            AuditLog.objects.create(
                user=request.user,
                action='logout',
                path='/auth/logout/',
                ip_address=obtener_ip_cliente(request),
                user_agent=(request.META.get('HTTP_USER_AGENT', '') or '')[:255]
            )
        except Exception as e:
            logger.error(f"Error AuditLog logout: {e}")

    logout(request)
    logger.info("Logout exitoso: %s", username)
    messages.info(request, 'Ha cerrado su sesión correctamente. ¡Hasta pronto!')
    return redirect('login:login')


# =============================================================================
# PERFIL
# =============================================================================

@require_http_methods(["GET", "POST"])
@login_required
@never_cache
def profile_view(request):
    """Vista y edición de la información personal básica del usuario."""
    user = request.user

    if request.method == 'POST':
        form = UserProfileForm(request.POST, instance=user)
        if form.is_valid():
            form.save()
            logger.info("Perfil actualizado: %s", user.username)
            messages.success(request, '✅ Su perfil ha sido actualizado correctamente.')
            return redirect('login:profile')
        logger.warning("Error actualizando perfil de %s: %s", user.username, form.errors)
    else:
        form = UserProfileForm(instance=user)

    return render(request, 'login/profile.html', {
        'user': user,
        'form': form,
        'title': 'Mi Perfil',
    })


# =============================================================================
# CAMBIO DE CONTRASEÑA
# =============================================================================

@require_http_methods(["GET", "POST"])
@login_required
@never_cache
def change_password_view(request):
    """
    Cambio de contraseña: valida la actual, aplica AUTH_PASSWORD_VALIDATORS,
    mantiene la sesión activa y registra last_password_change (v4.0: antes el
    campo existía y nunca se escribía).
    """
    user = request.user

    if request.method == 'POST':
        form = CustomPasswordChangeForm(user=user, data=request.POST)
        if form.is_valid():
            form.save()
            update_session_auth_hash(request, user)  # no cerrar la sesión actual

            user.debe_cambiar_password = False
            user.last_password_change = timezone.now()
            user.save(update_fields=['debe_cambiar_password', 'last_password_change'])

            logger.info("Contraseña cambiada exitosamente: %s", user.username)
            messages.success(request, '✅ Su contraseña ha sido cambiada exitosamente.')
            return redirect('login:profile')
        logger.warning("Error cambiando contraseña de %s", user.username)
    else:
        form = CustomPasswordChangeForm(user=user)

    return render(request, 'login/change_password.html', {
        'form': form,
        'title': 'Cambiar Contraseña',
    })


# =============================================================================
# ERROR CSRF PERSONALIZADO
# =============================================================================

def csrf_failure_view(request, reason=""):
    """
    Página amable para fallos de CSRF (conectar vía CSRF_FAILURE_VIEW).

    v4.0: SIN @csrf_protect — el middleware llama a esta vista precisamente
    cuando la validación CSRF falló; decorarla re-ejecutaba la validación y
    podía sustituir esta página por el 403 genérico de Django. Aquí solo se
    informa al usuario y se registra el intento.
    """
    logger.warning(
        "🚫 CSRF Failure - IP: %s | Reason: %s | Path: %s | Referer: %s",
        obtener_ip_cliente(request),
        reason,
        request.path,
        request.META.get('HTTP_REFERER', 'N/A')
    )
    return render(
        request,
        'errors/csrf_failure.html',
        {
            'reason': reason,
            'title': 'Error de Seguridad - CSRF',
            'no_sidebar': True,
        },
        status=403
    )


# =============================================================================
# PANEL DE AUDITORÍA (solo administradores)
# =============================================================================

@admin_required
@require_GET
@never_cache
def auditoria_view(request):
    """
    Panel de auditoría visible solo para administradores (solo lectura:
    navegación y filtros por GET; se evita que POSTs suelten ruido en el
    propio registro de auditoría).
    """
    accion_filter = request.GET.get('accion', '')
    search_user = request.GET.get('usuario', '')

    logs_qs = AuditLog.objects.select_related('user').all()

    if accion_filter:
        logs_qs = logs_qs.filter(action=accion_filter)
    if search_user:
        logs_qs = logs_qs.filter(user__username__icontains=search_user)

    logs_qs = logs_qs.order_by('-timestamp')

    paginator = Paginator(logs_qs, 50)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'auditor.html', {
        'page_obj': page_obj,
        'accion_filter': accion_filter,
        'search_user': search_user,
        'title': 'Auditoría del Sistema',
    })
