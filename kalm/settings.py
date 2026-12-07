"""
╔═══════════════════════════════════════════════════════════════════════════════
║
║  ⚡ SIGEDE - SISTEMA DE GESTIÓN ELÉCTRICA UNE HOLGUÍN
║  CONFIGURACIÓN PROFESIONAL Y SEGURIZADA v3.3
║
║  Compatible con:
║  • Django 5.2.10
║  • Python 3.13.5
║  • Windows 10 / Linux / macOS
║
║  Cambios v3.1 (Octubre 2026):
║  ─────────────────────────────────
║  ✅ Migrado de Django 3.2 → 5.2
║  ✅ Migrado de Python 3.8 → 3.13
║  ✅ django-csp 4.0 (nueva API CONTENT_SECURITY_POLICY)
║  ✅ Eliminado django_referrer_policy → SECURE_REFERRER_POLICY nativo
║  ✅ django-formtools actualizado 2.1 → 2.4.1 (compatible Django 5)
║  ✅ setuptools fijado a 78.1.1 (por compatibilidad con formtools)
║  ✅ Todas las dependencias instaladas offline sin conflictos
║
║  Cambios v3.2 (Octubre 2026):
║  ─────────────────────────────────
║  ✅ CSRF_COOKIE_HTTPONLY=False (el núcleo JS lee el token de la cookie
║     para window.fetch; con True los POST por AJAX fallaban sin formulario)
║  ✅ Eliminado SECURE_BROWSER_XSS_FILTER (no-op desde Django 4/5)
║  ✅ Añadido SECURE_CROSS_ORIGIN_OPENER_POLICY (aislamiento de ventanas)
║  ✅ Límites nativos de upload conectados (FILE_UPLOAD/DATA_UPLOAD)
║  ✅ CONTENT_SECURITY_POLICY_REPORT_ONLY (política estricta en modo informe)
║  ✅ FORMS_URLFIELD_ASSUME_HTTPS=False (prepara Django 6 sin cambiar conducta)
║  ✅ Checklist de despliegue Windows/Debian 13 al final del archivo
║
║  Cambios v3.3 (Octubre 2026):
║  ─────────────────────────────────
║  ✅ ELIMINADO overrides.json / AUTH_LEGACY_OVERRIDES (cuenta de emergencia
║     se gestiona con `python manage.py createsuperuser`)
║  ✅ _boot() envuelve TODOS los print() de arranque → en producción con
║     DEBUG=False no ensucian journalctl/systemd
║  ✅ Import `json` retirado (ya no se carga ningún JSON de auth)
║  ✅ AXES_LOCKOUT_CALLABLE ya estaba conectado (errors/locked_out.html)
║
║ =============================================================================
║ 1️⃣1️⃣ LOGGING
║ =============================================================================
║ ⚠️ CORRECCIÓN CRÍTICA: En Python 3.8, los handlers de logging NO aceptan
║ objetos Path, deben ser strings. Se usa str() para convertir.
║
║ 🩹 v3.4 — Windows `PermissionError: [WinError 32]` al rotar django.log
║ ─────────────────────────────────────────────────────────────────────
║ CAUSA: RotatingFileHandler intenta renombrar django.log → django.log.1
║ al llegar a maxBytes, pero en Windows hay OTRO proceso con el archivo
║ abierto (auto-reload de runserver = 2 procesos; antivirus; segunda
║ instancia de manage.py). Windows bloquea el rename y el handler emite
║ un `--- Logging error ---` por CADA log posterior (cascada infinita).
║
║ SOLUCIÓN: usar `concurrent_log_handler.ConcurrentRotatingFileHandler`,
║ que usa portalocker para serializar la rotación entre PROCESOS (no
║ solo entre hilos). Requiere: pip install concurrent-log-handler
║
║ Además se baja la verbosidad de apps.legacy y apps.dashboard para no
║ inundar django.log con 5 líneas INFO por cada consulta SQL.
║
║  Autor: Carlos Andres Lorenzo Marro
║  Versión: 3.3.0-Secure
║  Última Actualización: 2026
║
╚═══════════════════════════════════════════════════════════════════════════════
"""

# =============================================================================
# 📦 SECCIÓN 1: IMPORTACIONES ESTÁNDAR Y DE TERCEROS
# =============================================================================
# Propósito: Cargar todas las librerías necesarias antes de usarlas.
# =============================================================================

# --- Librerías estándar de Python ---
import os                  # Interacción con variables de entorno y sistema operativo
import sys
import mimetypes           # Para registrar tipos MIME de fuentes web
import socket
import logging             # Sistema de logging nativo de Python
from pathlib import Path   # Manejo moderno de rutas de archivos
from datetime import timedelta  # Usado por AXES_COOLOFF_TIME (más abajo). NO eliminar.

# --- Librerías de terceros ---
# Cargar variables de entorno desde .env (requiere: pip install python-dotenv)
# Permite separar configuración sensible (contraseñas, claves) del código
from dotenv import load_dotenv

# --- Imports de Django ---
from django.core.management.utils import get_random_secret_key      # Generador de claves seguras
from django.contrib.messages import constants as message_constants  # Niveles de mensajes flash


# =============================================================================
# 🛡️ COMPATIBILIDAD UTF-8 EN CONSOLA (Windows y Linux)
# =============================================================================
# Fuerza UTF-8 en stdout/stderr para que los emojis (🖥️, ✅, 🔥) no crasheen
# cuando el locale del SO no es UTF-8 (típico en Docker Debian minimal).
try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass


# =============================================================================
# 🔇 HELPER DE MENSAJES DE ARRANQUE — v3.3
# =============================================================================
# Los print() de arranque (SO, .env, certs, parches SSL…) se ejecutaban
# SIEMPRE, incluso con DEBUG=False. En producción eso ensucia journalctl /
# systemd / contenedores. _boot() los silencia cuando DEBUG=False.
# Lo leo de os.environ directamente porque este helper se usa ANTES de que
# se defina la variable DEBUG más abajo.
# =============================================================================
def _boot(msg):
    """Print de arranque: solo visible con DEBUG activo (o sin DEBUG definido)."""
    if os.environ.get('DEBUG', 'True').lower() in ('true', '1', 'yes'):
        print(msg)


# =============================================================================
# 🌍 DETECCIÓN DE SISTEMA OPERATIVO
# =============================================================================
# Detectar si estamos en Windows o Linux
IS_WINDOWS = sys.platform.startswith('win')
IS_LINUX = sys.platform.startswith('linux')
BASE_DIR = Path(__file__).resolve().parent.parent

# Alias para mostrar en logs
OS_NAME = 'Windows' if IS_WINDOWS else ('Linux' if IS_LINUX else 'Unknown')
_boot(f"🖥️  Sistema Operativo detectado: {OS_NAME}")


# =============================================================================
# 🔐 SECCIÓN 3: CARGA DE VARIABLES DE ENTORNO
# =============================================================================
# Propósito: Leer el archivo .env que contiene credenciales y configuración
# sensible. Esto evita tener contraseñas escritas en el código.
# ⚠️ IMPORTANTE: El archivo .env NUNCA debe subirse a Git.
# Agrega ".env" a tu .gitignore
# =============================================================================
env_path = os.path.join(BASE_DIR, '.env')
if os.path.exists(env_path):
    load_dotenv(env_path)
    _boot(f"✅ Archivo .env cargado correctamente desde: {env_path}")
else:
    _boot(f"⚠️ ADVERTENCIA: No se encontró el archivo .env en: {env_path}")
    _boot(f"   El sistema podría no funcionar si faltan contraseñas o IPs.")


# =============================================================================
# 🌍 SECCIÓN 4: DETECCIÓN DEL ENTORNO DE EJECUCIÓN
# =============================================================================
# Propósito: Saber si estamos en desarrollo, staging o producción.
# Esto permite aplicar configuraciones diferentes según el entorno.
# Se lee de la variable DJANGO_ENV del .env. Si no existe, asume 'development'.
# =============================================================================
ENVIRONMENT = os.environ.get('DJANGO_ENV', 'development').lower()


# =============================================================================
# 🔑 SECCIÓN 5: SECRET_KEY - LA CLAVE MÁS IMPORTANTE
# =============================================================================
# Propósito: Clave criptográfica usada por Django para:
#   - Firmar cookies de sesión
#   - Tokens CSRF
#   - Password reset tokens
#   - Cualquier dato que necesite firma criptográfica
# ⚠️ REGLAS DE ORO:
#   1. NUNCA usar la clave por defecto en producción
#   2. NUNCA subirla
#   3. Si se filtra, REGENÉRALA inmediatamente (invalidará todas las sesiones)
# Generar nueva clave: python -c "import secrets; print(secrets.token_urlsafe(50))"
# =============================================================================
SECRET_KEY = os.environ.get(
    'SECRET_KEY',
    'django-insecure-dev-key-change-me-immediately-in-production-sigede-2024'
)

# Validación de SECRET_KEY en producción
if ENVIRONMENT == 'production' and 'django-insecure' in SECRET_KEY:
    raise ValueError(
        "🚨 ERROR CRÍTICO: No puedes usar la clave por defecto en producción.\n"
        "   Genera una nueva con: python -c \"import secrets; print(secrets.token_urlsafe(50))\"\n"
        "   Y agrégala al archivo .env como SECRET_KEY=tu-nueva-clave"
    )

# =============================================================================
# 🐛 SECCIÓN 6: MODO DEBUG
# =============================================================================
# Propósito: Controla si Django muestra páginas de error detalladas.
# DEBUG=True  → Muestra stack traces completos, sirve archivos estáticos automáticamente
# DEBUG=False → Muestra páginas de error genéricas (404.html, 500.html)
#
# ⚠️ NUNCA dejes DEBUG=True en producción. Expone:
#   - Variables de entorno
#   - Rutas del servidor
#   - Configuración de base de datos
#   - Stack traces con información sensible
# =============================================================================
DEBUG = os.environ.get('DEBUG', 'True').lower() in ('true', '1', 'yes')

# Advertencia de debug en producción
if DEBUG and ENVIRONMENT == 'production':
    import warnings
    warnings.warn(
        "⚠️ ADVERTENCIA: DEBUG=True en entorno de producción. "
        "Esto expone información sensible y debe desactivarse.",
        RuntimeWarning
    )

# =============================================================================
# 🌐 SECCIÓN 7: HOSTS PERMITIDOS (ALLOWED_HOSTS)
# =============================================================================
# Propósito: Lista de dominios/IPs desde los cuales Django aceptará peticiones.
# Es una protección contra ataques "Host header poisoning".
# Cuando alguien visita el sitio, Django verifica que el header "Host:" de la
# petición HTTP esté en esta lista. Si no está, retorna error 400.
# ⚠️ En producción SIEMPRE debe ser una lista explícita, NUNCA ['*']
# =============================================================================
def get_allowed_hosts():
    """Obtiene lista de hosts permitidos - multiplataforma."""
    if DEBUG:
        return ['*']

    raw_hosts = os.environ.get('ALLOWED_HOSTS', '')
    allowed = []
    if raw_hosts:
        for host in raw_hosts.split(','):
            host = host.strip().lower()
            if host and not host.startswith(('http://', 'https://')):
                allowed.append(host)

    if not allowed:
        allowed = ['localhost', '127.0.0.1']

    return allowed

ALLOWED_HOSTS = get_allowed_hosts()

# IPs internas (usado por Django Debug Toolbar y para identificar requests internos)
INTERNAL_IPS = ['127.0.0.1', '::1']


# =============================================================================
# 📱 SECCIÓN 8: APLICACIONES INSTALADAS (INSTALLED_APPS)
# =============================================================================
# Propósito: Lista de todas las apps Django que están activas en el proyecto.
# Django solo reconoce modelos, comandos manage.py, templates y estáticos
# de las apps que estén en esta lista.
# Se divide en 3 grupos para mejor organización:
#   1. DJANGO_APPS: Apps oficiales de Django
#   2. THIRD_PARTY_APPS: Apps de terceros instaladas con pip
#   3. LOCAL_APPS: Apps creadas por mi para este proyecto
# =============================================================================

# --- Apps oficiales de Django ---
DJANGO_APPS = [
    'django.contrib.admin',          # Panel de administración automático
    'django.contrib.auth',           # Sistema de autenticación (usuarios, permisos)
    'django.contrib.contenttypes',   # Framework de tipos de contenido (base para permisos)
    'django.contrib.sessions',       # Sistema de sesiones (mantener usuario logueado)
    'django.contrib.messages',       # Sistema de mensajes flash (notificaciones temporales)
    'django.contrib.staticfiles',    # Gestión de archivos estáticos (CSS, JS, imágenes)
    'django.contrib.sites',          # Framework de sitios (multi-sitio desde una BD)
    'django.contrib.humanize',       # Filtros de template para humanizar datos (números, fechas)
]

# --- Apps de terceros instaladas con pip ---
THIRD_PARTY_APPS = [
    # Formularios con Bootstrap 5
    'crispy_bootstrap5',
    'crispy_forms',
    'widget_tweaks',                 # 🛡️ v3.1: tweaks de widgets
    'captcha',                         # ✅ simple-captcha (local)

    # 🛡️ v3.1: SEGURIDAD
    'axes',                          # Bloqueo persistente por IP/usuario
    'django_otp',                    # Base 2FA
    'django_otp.plugins.otp_totp',   # TOTP (Google Authenticator)
    'django_otp.plugins.otp_static', # Códigos de respaldo
    'two_factor',                    # UI 2FA completa
    # 'two_factor.plugins.phonenumber',  # ❌ DESACTIVADO: requiere phonenumbers + Twilio
    # 'two_factor.plugins.email',        # ❌ DESACTIVADO: 2FA por email (opcional)
    'csp',                           # Content Security Policy
    'django_permissions_policy',     # Permissions-Policy
]

# --- Apps locales del proyecto ---
LOCAL_APPS = [
    'apps.accionesigere',              # Acciones SIGERE
    'apps.administracionweb',
    'apps.afectaciones',               # Modulo de Afectaciones, alumbrado publico y bancos
    'apps.apagon',                     # Gestión de apagones
    'apps.bancos',
    'apps.clientes',                   # Modulo de Clientes
    'apps.core',                       # Modelos base, auditoría, configuración general
    'apps.dashboard',                  # Dashboard principal del sistema
    'apps.demanda.apps.DemandaConfig', # Gestión de demanda eléctrica
    'apps.desconectivos',
    'apps.funcionamientolinea',
    'apps.generacion',
    'apps.informes',                   # Generación de informes
    'apps.legacy',                     # Módulos heredados de ASP (migración)
    'apps.mapa',                       # Mapa Interactivo GIS
    'apps.switching',                  # Gestión de switching eléctrico
    'apps.tiu',                        # Módulo TIU
    'login',                           # Sistema de autenticación personalizado
]

# Orden de precedencia: Django → Terceros → Locales
# (Si hay conflictos de nombres, gana la primera en la lista)
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS


# =============================================================================
# 🔗 SECCIÓN 9: SITE_ID
# =============================================================================
# Propósito: ID del sitio actual en la tabla django_site.
# Requerido cuando usamos 'django.contrib.sites'.
# Como solo tenemos un sitio, lo déjamos en 1.
# =============================================================================
SITE_ID = 1


# =============================================================================
# ⚙️ SECCIÓN 10: MIDDLEWARE - CAPAS DE PROCESAMIENTO HTTP
# =============================================================================
# Propósito: Los middlewares son ganchos que procesan CADA petición HTTP
# (request) y CADA respuesta HTTP (response) de forma global.
# 🔄 FLUJO DE EJECUCIÓN:
#   - REQUEST:  Se ejecutan de ARRIBA hacia ABAJO (1 → 7)
#   - RESPONSE: Se ejecutan de ABAJO hacia ARRIBA (7 → 1)
# 📊 ORDEN CRÍTICO (de arriba hacia abajo):
#   1. SecurityMiddleware   → Agrega headers de seguridad
#   2. SessionMiddleware    → Carga la sesión del usuario
#   3. CommonMiddleware     → Redirecciones (APPEND_SLASH, PREPEND_WWW)
#   4. CsrfViewMiddleware   → Protección CSRF (debe ir DESPUÉS de Session)
#   5. AuthMiddleware       → Asocia usuario a la sesión
#   6. MessageMiddleware    → Maneja mensajes flash
#   7. XFrameOptions        → Protección clickjacking
# ⚠️ CAMBIAR EL ORDEN PUEDE ROMPER LA SEGURIDAD O FUNCIONALIDAD
#
# Ciclo de Vida de una Petición HTTP
# Usuario → [Petición HTTP] → MIDDLEWARE (1→7) → VISTA → MIDDLEWARE (7→1) → Respuesta
# =============================================================================
MIDDLEWARE = [
    # -------------------------------------------------------------------------
    # 1️⃣ SecurityMiddleware - PRIMERO SIEMPRE
    # -------------------------------------------------------------------------
    # ¿Qué hace?
    #   - Redirige HTTP → HTTPS (si SECURE_SSL_REDIRECT=True)
    #   - Agrega headers de seguridad: HSTS, X-Content-Type-Options, etc.
    #   - Establece la cookie CSRF con flag Secure
    #   - Previene que el navegador haga sniffing de MIME types
    #
    # ¿Por qué primero?
    #   Porque debe procesar la petición ANTES de que cualquier otro middleware
    #   la vea, para garantizar que todas las peticiones sean seguras.
    # -------------------------------------------------------------------------
    'django.middleware.security.SecurityMiddleware',

    # -------------------------------------------------------------------------
    # 🛡️ v3.1: Headers de seguridad (deben ir temprano)
    # -------------------------------------------------------------------------
    'csp.middleware.CSPMiddleware',
    'django_permissions_policy.PermissionsPolicyMiddleware',

    # -------------------------------------------------------------------------
    # 2️⃣ SessionMiddleware - GESTIÓN DE ESTADO
    # -------------------------------------------------------------------------
    # ¿Qué hace?
    #   - Lee la cookie de sesión (sessionid) de la petición
    #   - Carga los datos de sesión desde la base de datos/cache
    #   - Hace que request.session esté disponible en las vistas
    #   - Guarda los cambios de sesión al final del request
    #
    # ¿Por qué va aquí?
    #   Porque CSRF, Auth y Messages necesitan acceso a la sesión.
    # -------------------------------------------------------------------------
    'django.contrib.sessions.middleware.SessionMiddleware',

    # -------------------------------------------------------------------------
    # Para comprimir respuestas (ahorra ancho de banda)
    # -------------------------------------------------------------------------
    'django.middleware.gzip.GZipMiddleware',

    # -------------------------------------------------------------------------
    # 3️⃣ CommonMiddleware - NORMALIZACIÓN DE URLs
    # -------------------------------------------------------------------------
    # ¿Qué hace?
    #   - APPEND_SLASH: Si la URL no existe pero existe con "/" al final, redirige
    #     Ejemplo: /admin → /admin/ (301 redirect)
    #   - PREPEND_WWW: Si está activo, redirige ejemplo.com → www.ejemplo.com
    #   - Maneja ETags para caché
    #   - Prohíbe IPs en la lista de DISALLOWED_USER_AGENTS
    #
    # ¿Por qué va aquí?
    #   Debe ir después de SessionMiddleware para poder usar sesiones si necesita.
    # -------------------------------------------------------------------------
    'django.middleware.common.CommonMiddleware',

    # -------------------------------------------------------------------------
    # 4️⃣ CsrfViewMiddleware - PROTECCIÓN CSRF (Cross-Site Request Forgery)
    # -------------------------------------------------------------------------
    # ¿Qué hace?
    #   - Genera un token CSRF único por sesión
    #   - Inserta el token en los formularios POST (vía context processor)
    #   - Valida que cada petición POST/PUT/DELETE traiga el token correcto
    #   - Si el token falta o es inválido → retorna error 403 Forbidden
    #
    # ¿Por qué va DESPUÉS de SessionMiddleware?
    #   Porque el token CSRF está ligado a la sesión del usuario.
    #
    # ⚠️ NUNCA pongas este middleware antes de SessionMiddleware
    # -------------------------------------------------------------------------
    'django.middleware.csrf.CsrfViewMiddleware',

    # -------------------------------------------------------------------------
    # 5️⃣ AuthenticationMiddleware - IDENTIDAD DEL USUARIO
    # -------------------------------------------------------------------------
    # ¿Qué hace?
    #   - Lee el user_id de la sesión
    #   - Busca el usuario en la base de datos
    #   - Hace que request.user esté disponible en las vistas
    #   - Si no hay sesión válida → request.user = AnonymousUser
    #
    # ¿Por qué va aquí?
    #   Necesita SessionMiddleware (para leer la sesión) y
    #   CsrfViewMiddleware (por seguridad).
    # -------------------------------------------------------------------------
    'django.contrib.auth.middleware.AuthenticationMiddleware',

    # -------------------------------------------------------------------------
    # 🛡️ v3.1: OTPMiddleware (2FA) - DESPUÉS de Authentication
    # -------------------------------------------------------------------------
    'django_otp.middleware.OTPMiddleware',

    # -------------------------------------------------------------------------
    # 🛡️ v3.1: AxesMiddleware (bloqueo persistente)
    # -------------------------------------------------------------------------
    'axes.middleware.AxesMiddleware',

    # -------------------------------------------------------------------------
    # 6️⃣ AuditMiddleware personalizado
    # -------------------------------------------------------------------------
    'login.middleware.AuditMiddleware',
    'apps.administracionweb.middleware.AuditoriaMiddleware',

    # -------------------------------------------------------------------------
    # 6️⃣ MessageMiddleware - MENSAJES FLASH
    # -------------------------------------------------------------------------
    # ¿Qué hace?
    #   - Maneja mensajes temporales (ej: "Login exitoso", "Error al guardar")
    #   - Los mensajes se guardan en la sesión o en cookies
    #   - Se muestran UNA SOLA VEZ y luego se eliminan
    #   - Hace que {{ messages }} esté disponible en los templates
    #
    # ¿Por qué va aquí?
    #   Necesita AuthMiddleware (para asociar mensajes a usuarios específicos).
    # -------------------------------------------------------------------------
    'django.contrib.messages.middleware.MessageMiddleware',

    # -------------------------------------------------------------------------
    # 7️⃣ XFrameOptionsMiddleware - PROTECCIÓN CLICKJACKING
    # -------------------------------------------------------------------------
    # ¿Qué hace?
    #   - Agrega el header HTTP: X-Frame-Options: DENY
    #   - Previene que tu sitio sea cargado en <iframe> de otros sitios
    #   - Evita ataques de clickjacking (el usuario cree que hace clic en tu
    #     sitio pero en realidad hace clic en un iframe malicioso superpuesto)
    #
    # ¿Por qué va al final?
    #   Solo agrega un header a la respuesta, no necesita procesar el request.
    # -------------------------------------------------------------------------
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]


# =============================================================================
# 🔗 SECCIÓN 11: CONFIGURACIÓN DE URLs PRINCIPAL
# =============================================================================
# Propósito: Indica qué archivo de URLs es el punto de entrada del proyecto.
# Todas las peticiones HTTP empiezan por este archivo y se enrutan desde ahí.
# =============================================================================
ROOT_URLCONF = 'kalm.urls'


# =============================================================================
# 🎨 SECCIÓN 12: TEMPLATES (PLANTILLAS HTML)
# =============================================================================
# Propósito: Configura cómo Django procesa archivos HTML con sintaxis {{ }} y {% %}
# =============================================================================
TEMPLATES = [
    {
        # Backend: motor de plantillas (Django Templates o Jinja2)
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        # DIRS: Carpetas adicionales donde buscar templates (además de app/templates/)
        # Útil para templates globales como base.html, 404.html, 500.html
        'DIRS': [BASE_DIR / 'templates'],
        # APP_DIRS=True: Busca automáticamente en cada app instalada:
        #   - login/templates/
        #   - apps/dashboard/templates/
        #   - etc.
        'APP_DIRS': True,
        # OPTIONS: Configuración avanzada del motor de plantillas
        'OPTIONS': {
            # context_processors: Funciones que inyectan variables en TODOS los templates
            # Ejemplo: {{ user }}, {{ request }}, {{ messages }} están disponibles
            # en cualquier template sin necesidad de pasarlas desde la vista.
            'context_processors': [
                'django.template.context_processors.debug',    # {{ debug }} (solo si DEBUG=True)
                'django.template.context_processors.request',  # {{ request }} (objeto HttpRequest)
                'django.contrib.auth.context_processors.auth', # {{ user }} (usuario autenticado)
                'django.contrib.messages.context_processors.messages', # {{ messages }}
            ],
            # string_if_invalid: Qué mostrar cuando una variable no existe
            # '' (vacío) = no muestra nada (comportamiento por defecto)
            # 'INVALID' = muestra "INVALID" (útil para debugging)
            'string_if_invalid': '',
            # autoescape=True: Escapa automáticamente HTML para prevenir XSS
            # {{ "<script>alert(1)</script>" }} → &lt;script&gt;alert(1)&lt;/script&gt;
            'autoescape': True,
        },
    },
]


# =============================================================================
# 🚀 SECCIÓN 13: WSGI APPLICATION
# =============================================================================
# Propósito: Punto de entrada para servidores WSGI (Gunicorn, uWSGI, etc.)
# en producción. Los servidores web reales (Nginx, Apache) se comunican con
# Django a través de esta aplicación WSGI.
# =============================================================================
WSGI_APPLICATION = 'kalm.wsgi.application'


# =============================================================================
# 📂 SECCIÓN 14: ARCHIVOS ESTÁTICOS (STATIC FILES)
# =============================================================================
# Propósito: Configuración para CSS, JavaScript, imágenes, fuentes, etc.
# En desarrollo: Django los sirve automáticamente desde STATICFILES_DIRS
# En producción: Se ejecuta "python manage.py collectstatic" para copiar
#                todos los estáticos a STATIC_ROOT, y Nginx/Apache los sirve.
# =============================================================================
# Registrar tipos MIME para fuentes web locales (webfonts)
mimetypes.add_type('font/woff2', '.woff2')
mimetypes.add_type('font/woff', '.woff')
mimetypes.add_type('font/ttf', '.ttf')
mimetypes.add_type('font/otf', '.otf')
mimetypes.add_type('font/eot', '.eot')

# URL prefix para archivos estáticos
STATIC_URL = '/static/'

# Directorios adicionales donde buscar static files (RAÍZ DEL PROYECTO)
STATICFILES_DIRS = [
    BASE_DIR / 'static',
]

# Directorio donde collectstatic copiará todos los estáticos (PRODUCCIÓN)
STATIC_ROOT = BASE_DIR / 'staticfiles'

# Finders (buscadores de archivos estáticos - orden importa)
STATICFILES_FINDERS = [
    'django.contrib.staticfiles.finders.FileSystemFinder',     # Busca en STATICFILES_DIRS
    'django.contrib.staticfiles.finders.AppDirectoriesFinder', # Busca en cada app/static/
]


# =============================================================================
# 📤 SECCIÓN 15: MEDIA FILES (ARCHIVOS SUBIDOS POR USUARIOS)
# =============================================================================
# Propósito: Configuración para archivos subidos por usuarios (avatares, PDFs, etc.)
# ⚠️ Diferencia clave:
#   - STATIC: Archivos del sistema (CSS, JS, logos) → No cambian
#   - MEDIA:  Archivos subidos por usuarios → Dinámicos
# En producción, Nginx/Apache debe servir /media/ directamente (NO Django)
# =============================================================================
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'uploads'

# Tamaños máximos de upload (en bytes)
# Default: 16MB (ajustar según necesidades)
MAX_UPLOAD_SIZE = int(os.environ.get('MAX_CONTENT_LENGTH', 16777216))

# Conectar el límite anterior a los ajustes NATIVOS de Django (v3.2).
# Antes MAX_UPLOAD_SIZE existía como variable propia pero Django no la aplicaba.
FILE_UPLOAD_MAX_MEMORY_SIZE = MAX_UPLOAD_SIZE   # bytes en RAM antes de volcar a disco temporal
DATA_UPLOAD_MAX_MEMORY_SIZE = MAX_UPLOAD_SIZE   # tope total del cuerpo de la petición

# Permisos POSIX al guardar archivos subidos (ignorado en Windows, aplicado en Debian).
# Evita archivos con permisos impredecibles cuando el proceso corre como root.
FILE_UPLOAD_PERMISSIONS = 0o644
FILE_UPLOAD_DIRECTORY_PERMISSIONS = 0o755

# Tipos MIME permitidos para uploads (lista blanca)
ALLOWED_UPLOAD_MIME_TYPES = [
    # Imágenes
    'image/jpeg',
    'image/png',
    'image/gif',
    'image/webp',
    'image/svg+xml',

    # Documentos
    'application/pdf',
    'application/msword',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',

    # Hojas de cálculo
    'application/vnd.ms-excel',
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',

    # Archivos comprimidos
    'application/zip',
    'application/x-rar-compressed',

    # Texto
    'text/plain',
    'text/csv',
]

# Extensiones de archivo permitidas (seguridad adicional)
ALLOWED_UPLOAD_EXTENSIONS = {
    '.jpg', '.jpeg', '.png', '.gif', '.webp', '.svg',
    '.pdf', '.doc', '.docx',
    '.xls', '.xlsx',
    '.zip', '.rar',
    '.txt', '.csv',
}


# =============================================================================
# 🗄️ SECCIÓN 16: BASE DE DATOS
# =============================================================================
# Propósito: Configuración de la base de datos principal del proyecto.
# Soporta SQLite (desarrollo), PostgreSQL y MySQL (producción).
# ⚠️ NOTA: Las bases de datos SQL Server legacy se manejan aparte con pyodbc
# =============================================================================
db_engine = os.environ.get('DB_ENGINE', 'sqlite3').lower()

def get_database_config():
    """Configuración de base de datos DEFAULT para Django."""
    config = {}

    if db_engine == 'postgresql':
        config['default'] = {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.environ.get('DB_NAME', 'sigede_django'),
            'USER': os.environ.get('DB_USER', 'postgres'),
            'PASSWORD': os.environ.get('DB_PASSWORD', ''),
            'HOST': os.environ.get('DB_HOST', 'localhost'),
            'PORT': os.environ.get('DB_PORT', '5432'),
            # Opciones recomendadas para PostgreSQL
            'OPTIONS': {
                'connect_timeout': 10,
            },
        }
    elif db_engine == 'mysql':
        config['default'] = {
            'ENGINE': 'django.db.backends.mysql',
            'NAME': os.environ.get('DB_NAME', 'sigede_django'),
            'USER': os.environ.get('DB_USER', 'root'),
            'PASSWORD': os.environ.get('DB_PASSWORD', ''),
            'HOST': os.environ.get('DB_HOST', 'localhost'),
            'PORT': os.environ.get('DB_PORT', '3306'),
            'OPTIONS': {
                'charset': 'utf8mb4',  # Soporte completo de emojis y caracteres Unicode
                'init_command': "SET sql_mode='STRICT_TRANS_TABLES';",  # Modo estricto
            },
        }
    else:
        # SQLite - DEFAULT PARA DESARROLLO
        db_path = BASE_DIR / 'db.sqlite3'
        db_path.parent.mkdir(parents=True, exist_ok=True)

        config['default'] = {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': str(db_path),
            # Opcional: timeout para evitar bloqueos
            'OPTIONS': {
                'timeout': 20,
            }
        }

    return config

DATABASES = get_database_config()


# =============================================================================
# 🔒 SECCIÓN 17: VALIDADORES DE CONTRASEÑA
# =============================================================================
# Propósito: Reglas que deben cumplir las contraseñas cuando un usuario
# cambia o crea su cuenta. Se ejecutan en el orden de la lista.
# =============================================================================
AUTH_PASSWORD_VALIDATORS = [
    # 1. No permitir que la contraseña sea similar al username/email
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
        'OPTIONS': {'max_similarity': 0.7},  # 70% similitud máxima
    },
    # 2. Longitud mínima
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 8},
    },
    # 3. No permitir contraseñas de la lista de las 20,000 más comunes
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    # 4. No permitir contraseñas completamente numéricas (ej: 12345678)
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# =============================================================================
# 👤 SECCIÓN 18: AUTENTICACIÓN Y AUTORIZACIÓN PERSONALIZADA
# =============================================================================

# Modelo de usuario personalizado (en lugar del User por defecto de Django)
AUTH_USER_MODEL = 'login.User'
# URLs de redirección después de login/logout
LOGIN_URL = 'login:login'
LOGIN_REDIRECT_URL = 'dashboard:home'
LOGOUT_REDIRECT_URL = 'login:login'

# Backends de autenticación: Django los prueba en orden hasta que uno funcione
AUTHENTICATION_BACKENDS = [
    # 🛡️ v3.1: Axes SIEMPRE primero (registra intentos fallidos)
    'axes.backends.AxesStandaloneBackend',

    'login.backends.IntranetUserHashBackend',     # Backend legacy SQL Server
    'django.contrib.auth.backends.ModelBackend',  # Backend estándar Django
]


# =============================================================================
# 🌎 SECCIÓN 19: INTERNACIONALIZACIÓN (i18n) Y ZONA HORARIA
# =============================================================================
LANGUAGE_CODE = 'es-es'              # Español España
TIME_ZONE = 'America/Havana'         # Zona horaria Cuba
USE_I18N = True                      # Habilitar internacionalización
USE_TZ = True                        # Usar timezone-aware datetimes

# Idiomas disponibles (para selector de idioma futuro)
LANGUAGES = [
    ('es-es', 'Español'),
    ('en-us', 'English'),
]

# Configuración de locale (formato de fechas, números, etc.)
LOCALE_PATHS = [
    BASE_DIR / 'locale',
]


# =============================================================================
# 🔢 SECCIÓN 20: CAMPOS AUTO-GENERADOS
# =============================================================================
# Propósito: Tipo de campo primario por defecto para modelos nuevos.
# BigAutoField = IntegerField de 64 bits (soporta hasta 9 quintillones de IDs)
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# =============================================================================
# 🎨 SECCIÓN 21: CRISPY FORMS (Bootstrap 5)
# =============================================================================
CRISPY_ALLOWED_TEMPLATE_PACKS = 'bootstrap5'
CRISPY_TEMPLATE_PACK = 'bootstrap5'


# =============================================================================
# 1️⃣ HEADERS DE SEGURIDAD HTTP
# =============================================================================

# NOTA v3.2: SECURE_BROWSER_XSS_FILTER fue eliminado.
# Django dejó de enviar el header X-XSS-Protection en la versión 4.0 (está
# obsoleto en todos los navegadores modernos). Mantener la variable no daña
# (Django 5 la ignora), pero inducía a error, así que se retira.

# Cross-Origin-Opener-Policy (v3.2)
# Aísla la ventana del sistema frente a otras pestañas (mitiga Spectre y
# ataques de "window.opener"). 'same-origin' es seguro aquí: SIGEDE no abre
# ventanas compartidas con otros orígenes.
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'

# Preparación para Django 6.0 (v3.2): Django 5.x avisa si los formularios con
# URLField no declaran este ajuste. False = comportamiento actual (acepta
# http:// y https://). Cámbialo a True cuando verifiques que nadie introduce
# URLs http:// en formularios.
FORMS_URLFIELD_ASSUME_HTTPS = False

# X-Frame-Options: DENY
# Previene que tu sitio sea embebido en iframes (anti-clickjacking)
X_FRAME_OPTIONS = 'DENY'

# X-Content-Type-Options: nosniff
# Evita que el navegador "adivine" el tipo MIME (previene ataques de tipo MIME)
SECURE_CONTENT_TYPE_NOSNIFF = True

# Configuración HTTPS/HSTS condicional según entorno
if not DEBUG:
    # PRODUCCIÓN: Forzar HTTPS y HSTS
    SECURE_SSL_REDIRECT = True              # Redirige HTTP → HTTPS (301)
    SECURE_HSTS_SECONDS = 31536000          # 1 año de HSTS
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True   # HSTS aplica a subdominios
    SECURE_HSTS_PRELOAD = True              # Permitir inclusión en lista de preload de HSTS
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')  # Para Nginx/Apache
else:
    # DESARROLLO: Desactivar HTTPS (permitir HTTP local)
    SECURE_SSL_REDIRECT = False
    SECURE_HSTS_SECONDS = 0
    SECURE_HSTS_INCLUDE_SUBDOMAINS = False
    SECURE_HSTS_PRELOAD = False


# =============================================================================
# 2️⃣ SEGURIDAD DE COOKIES
# =============================================================================

# --- Cookie de Sesión ---
SESSION_COOKIE_SECURE = not DEBUG      # Solo enviar por HTTPS en producción
SESSION_COOKIE_HTTPONLY = True         # No accesible via JavaScript (anti-XSS)
SESSION_COOKIE_SAMESITE = 'Lax'        # Protección CSRF (Lax = balance seguridad/UX)
SESSION_COOKIE_NAME = 'sigede_session' # Nombre personalizado (oculta que usas Django)
SESSION_COOKIE_AGE = 86400             # 24 horas en segundos
SESSION_EXPIRE_AT_BROWSER_CLOSE = False # Mantener sesión abierta al cerrar navegador
SESSION_SAVE_EVERY_REQUEST = True       # Renovar sesión en cada petición

# --- Cookie CSRF ---
CSRF_COOKIE_SECURE = not DEBUG
# ⚠️ CORRECCIÓN v3.2 (antes True, y era un bug funcional):
# el núcleo JS de base.html obtiene el token CSRF de esta cookie para añadir
# el header X-CSRFToken a cada window.fetch (sección 10 del núcleo).
# Con HttpOnly=True la cookie era invisible a JS y todo POST por AJAX que no
# tuviera un formulario en el DOM fallaba con 403.
# La protección CSRF de Django NO depende de ocultar la cookie al JS del
# propio origen (un XSS podría leer el token del DOM igualmente); el patrón
# cookie+header es el recomendado en la documentación de Django.
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_NAME = 'csrftoken'
CSRF_COOKIE_AGE = 31449600  # 1 año

# CSRF_TRUSTED_ORIGINS: Dominios permitidos para peticiones POST cross-origin
if DEBUG:
    # En desarrollo, aceptar cualquier origen (⚠️ Solo para desarrollo)
    CSRF_TRUSTED_ORIGINS = [
        'http://localhost:5000',
        'http://127.0.0.1:5000',
    ]
    # Agregar IPs dinámicas si es necesario
    try:
        hostname = socket.gethostname()
        local_ip = socket.gethostbyname(hostname)
        CSRF_TRUSTED_ORIGINS.extend([
            f'http://{local_ip}:5000',
            f'http://{local_ip}',
        ])
    except Exception:
        pass
else:
    # En producción, lista explícita desde .env
    raw_origins = os.environ.get('CSRF_TRUSTED_ORIGINS', '')
    CSRF_TRUSTED_ORIGINS = [o.strip() for o in raw_origins.split(',') if o.strip()]

CSRF_FAILURE_VIEW = 'login.views.csrf_failure_view'


# =============================================================================
# 6️⃣ CORS (Cross-Origin Resource Sharing)
# =============================================================================
# Requiere: pip install django-cors-headers
# =============================================================================
try:
    from corsheaders.defaults import default_headers

    if 'corsheaders.middleware.CorsMiddleware' not in MIDDLEWARE:
        # ⚠️ CorsMiddleware debe ir ANTES de CommonMiddleware
        MIDDLEWARE.insert(2, 'corsheaders.middleware.CorsMiddleware')

    if 'corsheaders' not in INSTALLED_APPS:
        INSTALLED_APPS.insert(0, 'corsheaders')

    CORS_ALLOW_ALL_ORIGINS = DEBUG

    if not DEBUG:
        raw_cors = os.environ.get('CORS_ALLOWED_ORIGINS', '')
        CORS_ALLOWED_ORIGINS = [o.strip() for o in raw_cors.split(',') if o.strip()]

    CORS_ALLOW_CREDENTIALS = True
    CORS_PREFLIGHT_MAX_AGE = 86400

except ImportError:
    pass


# =============================================================================
# 7️⃣ CONFIGURACIÓN DE SESIONES
# =============================================================================
SESSION_ENGINE = 'django.contrib.sessions.backends.db'
SESSION_SERIALIZER = 'django.contrib.sessions.serializers.JSONSerializer'


# =============================================================================
# 8️⃣ RATE LIMITING
# =============================================================================
# ⚠️ Requiere: pip install django-ratelimit
# Las variables RATELIMIT_* no son nativas de Django.
# =============================================================================
RATELIMIT_ENABLE = os.environ.get('RATELIMIT_ENABLE', 'True').lower() in ('true', '1')


# =============================================================================
# 📧 SSL / CERTIFICADOS
# =============================================================================
# El servidor de correo mail.elechol.une.cu usa un certificado de Zimbra
# Collaboration Server (CA propia). Python 3.13 es estricto con la verificación.
# Solución: usar certifi como base + el certificado del servidor (chain).
# =============================================================================

# Certificado base de certifi (CA raíces globales)
try:
    import certifi
    SSL_CERT_FILE = certifi.where()
    os.environ['SSL_CERT_FILE'] = SSL_CERT_FILE
    os.environ['REQUESTS_CA_BUNDLE'] = SSL_CERT_FILE
    _boot(f"🔐 Certificados SSL base (certifi): {SSL_CERT_FILE}")
except ImportError:
    _boot("⚠️  certifi no instalado. Ejecutar: pip install certifi")
    SSL_CERT_FILE = None

# Ruta al certificado del servidor de correo (chain de Zimbra)
EMAIL_SSL_CERT_PATH = BASE_DIR / 'certs' / 'mail_elechol.crt'
if EMAIL_SSL_CERT_PATH.exists():
    _boot(f"🔐 Certificado del servidor de correo: {EMAIL_SSL_CERT_PATH}")
else:
    _boot(f"⚠️  ADVERTENCIA: No se encontró {EMAIL_SSL_CERT_PATH}")
    _boot(f"   Ejecuta: mkdir certs y copia el .pem allí")


# =============================================================================
# 9️⃣ CONFIGURACIÓN DE EMAIL
# =============================================================================
import ssl

if DEBUG:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
else:
    # ✅ Backend personalizado que usa EMAIL_SSL_CONTEXT
    # (soluciona el error CERTIFICATE_VERIFY_FAILED en Python 3.13)
    EMAIL_BACKEND = 'login.email_backend.CustomSSLEmailBackend'

EMAIL_HOST = os.environ.get('EMAIL_HOST', 'mail.elechol.une.cu')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '465'))
EMAIL_USE_SSL = os.environ.get('EMAIL_USE_SSL', 'True').lower() in ('true', '1')
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', 'False').lower() in ('true', '1')

if EMAIL_USE_SSL and EMAIL_USE_TLS:
    raise ValueError("🚨 EMAIL_USE_SSL y EMAIL_USE_TLS no pueden ser True al mismo tiempo.")

# =========================================================================
# 🔐 CONTEXTO SSL PARA EMAIL (Con certificado del servidor Zimbra)
# =========================================================================
# El servidor mail.elechol.une.cu usa un certificado autofirmado por
# "Zimbra Collaboration Server" (no reconocido por las CA globales de certifi).
#
# Solución robusta:
#   1. Partimos del contexto SSL de certifi (CA globales)
#   2. Añadimos el chain del servidor (Zimbra) como CA de confianza
#   3. Mantenemos la verificación estricta (check_hostname + verify)
# =========================================================================

if EMAIL_USE_SSL or EMAIL_USE_TLS:
    # Contexto SSL base con CA globales de certifi
    try:
        import certifi
        EMAIL_SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        EMAIL_SSL_CONTEXT = ssl.create_default_context()

    # Añadir el certificado del servidor Zimbra (chain)
    cert_path = BASE_DIR / 'certs' / 'mail_elechol.crt'
    if cert_path.exists():
        try:
            EMAIL_SSL_CONTEXT.load_verify_locations(cafile=str(cert_path))
            _boot(f"✅ Certificado Zimbra cargado: {cert_path.name}")
        except Exception as e:
            _boot(f"⚠️ Error cargando certificado Zimbra: {e}")
    else:
        _boot(f"⚠️ Certificado no encontrado en {cert_path}")

    # ✅ CRÍTICO: Desactivar VERIFY_X509_STRICT (nuevo en Python 3.13)
    if hasattr(ssl, 'VERIFY_X509_STRICT'):
        EMAIL_SSL_CONTEXT.verify_flags &= ~ssl.VERIFY_X509_STRICT
        _boot(f"🔓 VERIFY_X509_STRICT desactivado (compatibilidad Python 3.13)")
    else:
        _boot(f"ℹ️  VERIFY_X509_STRICT no existe en este Python (<3.13) — no aplica")

    # Mantener verificación de hostname
    EMAIL_SSL_CONTEXT.check_hostname = True
    EMAIL_SSL_CONTEXT.verify_mode = ssl.CERT_REQUIRED

# =============================================================================
# 🔥 PARCHE GLOBAL SSL — SOLUCIÓN DEFINITIVA AL CERTIFICATE_VERIFY_FAILED
# =============================================================================
# PROBLEMA:
#   Django internamente hace ssl.create_default_context() para crear el
#   contexto SSL del SMTP. Ese contexto NO incluye el certificado Zimbra
#   y además Python 3.13 activa VERIFY_X509_STRICT por defecto.
#   Resultado: CERTIFICATE_VERIFY_FAILED en mail.elechol.une.cu
#
# SOLUCIÓN:
#   Reemplazamos ssl.create_default_context() por nuestra función que
#   devuelve NUESTRO contexto personalizado (con certifi + Zimbra + sin
#   VERIFY_X509_STRICT). Así, TODAS las conexiones SMTP usarán el cert
#   correcto, sin tener que parchear cada backend por separado.
# =============================================================================
import ssl as _ssl_module

# Guardar la función original para no romper otros usos
_original_create_default_context = _ssl_module.create_default_context

def _patched_create_default_context(*args, **kwargs):
    """
    Versión parcheada de ssl.create_default_context().

    - Si se llama SIN argumentos (como hace Django para el SMTP),
      devuelve nuestro EMAIL_SSL_CONTEXT con el cert Zimbra cargado.
    - Si se llama CON argumentos (otros usos), delega al original.
    """
    # Sin argumentos: Django quiere el contexto por defecto → usamos el nuestro
    if not args and not kwargs:
        return EMAIL_SSL_CONTEXT
    # Con argumentos: uso específico → respetamos la llamada original
    return _original_create_default_context(*args, **kwargs)

# Salvaguarda: garantizar que EMAIL_SSL_CONTEXT siempre exista
if 'EMAIL_SSL_CONTEXT' not in dir():
    import certifi as _certifi_safe
    EMAIL_SSL_CONTEXT = ssl.create_default_context(cafile=_certifi_safe.where())
    if hasattr(ssl, 'VERIFY_X509_STRICT'):
        EMAIL_SSL_CONTEXT.verify_flags &= ~ssl.VERIFY_X509_STRICT
    _boot("⚠️  EMAIL_SSL_CONTEXT creado por defecto (SSL/TLS desactivados en .env)")

# Aplicar el parche
_ssl_module.create_default_context = _patched_create_default_context
_boot("🔥 Parche SSL global aplicado: ssl.create_default_context() → EMAIL_SSL_CONTEXT")

EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
DEFAULT_FROM_EMAIL = os.environ.get(
    'DEFAULT_FROM_EMAIL',
    EMAIL_HOST_USER or 'no-reply@sigede.local'
)
SERVER_EMAIL = DEFAULT_FROM_EMAIL
EMAIL_SUBJECT_PREFIX = '[SIGEDE] '
EMAIL_TIMEOUT = int(os.environ.get('EMAIL_TIMEOUT', '15'))


# =============================================================================
# 🔟 ADMINISTRACIÓN DE DJANGO
# =============================================================================
# ⚠️ NOTA: ADMIN_HEADER, ADMIN_TITLE, ADMIN_SITE_TITLE NO son settings nativos.
# Se configuran en kalm/urls.py así:
#   admin.site.site_header = 'SIGEDE - Administración'
#   admin.site.site_title = 'Panel de Administración SIGEDE'
#   admin.site.index_title = 'SIGEDE Admin'
# =============================================================================
ADMIN_URL = 'admin/'


# =============================================================================
# 1️⃣1️⃣ LOGGING
# =============================================================================
# ⚠️ CORRECCIÓN CRÍTICA: En Python 3.8, los handlers de logging NO aceptan
# objetos Path, deben ser strings. Se usa str() para convertir.
# =============================================================================
# Crear directorio de logs si no existe (portable)
(BASE_DIR / 'logs').mkdir(parents=True, exist_ok=True)

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {process:d} {thread:d} {message}',
            'style': '{',
        },
        'simple': {
            'format': '{levelname} {message}',
            'style': '{',
        },
        'security': {
            'format': '[SECURITY] %(asctime)s - %(levelname)s - %(module)s - %(message)s',
            'datefmt': '%Y-%m-%d %H:%M:%S',
        },
    },
    'filters': {
        'require_debug_true': {'()': 'django.utils.log.RequireDebugTrue'},
        'require_debug_false': {'()': 'django.utils.log.RequireDebugFalse'},
    },
    'handlers': {
        'console': {
            'level': 'INFO',
            'class': 'logging.StreamHandler',
            'formatter': 'simple'
        },
        # ✅ v3.4: Rotación segura en Windows multiproceso
        'file': {
            'level': 'INFO',
            'class': 'concurrent_log_handler.ConcurrentRotatingFileHandler',
            'filename': str(BASE_DIR / 'logs' / 'django.log'),
            'maxBytes': 10 * 1024 * 1024,
            'backupCount': 5,
            'formatter': 'verbose',
            'encoding': 'utf-8',
            # Abre el archivo solo cuando hay que escribir (evita archivos
            # vacíos al arrancar y reduce los locks momentáneos)
            'delay': True,
        },
        'error_file': {
            'level': 'ERROR',
            'class': 'concurrent_log_handler.ConcurrentRotatingFileHandler',
            'filename': str(BASE_DIR / 'logs' / 'errors.log'),
            'maxBytes': 10 * 1024 * 1024,
            'backupCount': 5,
            'formatter': 'security',
            'encoding': 'utf-8',
            'delay': True,
        },
        'security_file': {
            'level': 'WARNING',
            'class': 'concurrent_log_handler.ConcurrentRotatingFileHandler',
            'filename': str(BASE_DIR / 'logs' / 'security.log'),
            'maxBytes': 50 * 1024 * 1024,
            'backupCount': 10,
            'formatter': 'security',
            'encoding': 'utf-8',
            'delay': True,
        },
        'mail_admins': {
            'level': 'ERROR',
            'class': 'django.utils.log.AdminEmailHandler',
            'filters': ['require_debug_false'],
        },
    },
    'loggers': {
        'django': {
            'handlers': ['console', 'file'],
            'level': 'INFO',
            'propagate': True,
        },
        'kalm': {
            'handlers': ['console', 'file'],
            'level': 'DEBUG' if DEBUG else 'INFO',
            'propagate': False,
        },
        'security': {
            'handlers': ['security_file', 'console'],
            'level': 'WARNING',
            'propagate': False,
        },
        'django.request': {
            'handlers': ['mail_admins', 'error_file'],
            'level': 'ERROR',
            'propagate': True,
        },
        'django.security': {
            'handlers': ['security_file'],
            'level': 'WARNING',
            'propagate': False,
        },
        'apps.dashboard': {
            'handlers': ['console', 'file'],
            # 🔇 v3.4: era DEBUG/INFO → inundaba django.log con cada tarea paralela
            'level': 'DEBUG' if DEBUG else 'WARNING',
            'propagate': False,
        },
        'apps.legacy': {
            'handlers': ['console', 'file'],
            # 🔇 v3.4: era INFO → 5 líneas por CADA consulta SQL Server
            'level': 'DEBUG' if DEBUG else 'WARNING',
            'propagate': False,
        },
        # ✅ Añadido para que los logs de apps/generacion/views.py se vean
        'apps.generacion': {
            'handlers': ['console', 'file'],
            'level': 'DEBUG' if DEBUG else 'INFO',
            'propagate': False,
        },
        # 🔇 Silenciar el propio concurrent_log_handler (emite WARNING al rotar)
        'concurrent_log_handler': {
            'handlers': ['console'],
            'level': 'ERROR',
            'propagate': False,
        },
    },
}


# =============================================================================
# 1️⃣3️⃣ CONFIGURACIONES ADICIONALES
# =============================================================================
ADMINS = []

# =============================================================================
# RUTA A BASE DE DATOS ACCESS (LEGADO)
# =============================================================================
# Portable: usa BASE_DIR del proyecto, no una ruta absoluta
# En .env puedes sobrescribirla con ACCESS_DB_PATH=/ruta/absoluta
ACCESS_DB_PATH = os.environ.get(
    'ACCESS_DB_PATH',
    str(BASE_DIR / 'BaseDatos' / 'Une.accdb')
)

# Protección contra fuerza bruta en login
MAX_LOGIN_ATTEMPTS = int(os.environ.get('MAX_LOGIN_ATTEMPTS', '5'))
LOCKOUT_DURATION_MINUTES = int(os.environ.get('LOCKOUT_DURATION_MINUTES', '15'))

# Algoritmos de hash de contraseñas (del más fuerte al más débil)
PASSWORD_HASHERS = [
    # 🥇 Argon2id — El más fuerte (ganador OWASP 2024)
    'django.contrib.auth.hashers.Argon2PasswordHasher',

    # 🥈 PBKDF2 — Fallback nativo Django
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher',

    # Solo para verificar hashes antiguos
    'django.contrib.auth.hashers.BCryptSHA256PasswordHasher',
]

# Mensajes flash
MESSAGE_TAGS = {
    message_constants.DEBUG: 'debug',
    message_constants.INFO: 'info',
    message_constants.SUCCESS: 'success',
    message_constants.WARNING: 'warning',
    message_constants.ERROR: 'danger',
}
MESSAGE_STORAGE = 'django.contrib.messages.storage.session.SessionStorage'

# Formato de fecha/hora (Cuba)
DATE_FORMAT = 'd/m/Y'
TIME_FORMAT = 'H:i:s'
DATETIME_FORMAT = 'd/m/Y H:i:s'
FIRST_DAY_OF_WEEK = 1

# Formato de números
USE_THOUSAND_SEPARATOR = True
THOUSAND_SEPARATOR = ','
DECIMAL_SEPARATOR = '.'


# =============================================================================
# 🎯 VARIABLES PERSONALIZADAS DEL PROYECTO
# =============================================================================
PROJECT_NAME = 'SIGEDE - Sistema de Gestión Eléctrica'
PROJECT_VERSION = '3.3.0'
SUPPORT_EMAIL = 'klorenzo29@nauta.cu'
ADMIN_EMAIL = 'klorenzo29@nauta.cu'


# =============================================================================
# 📄 OVERRIDES DE AUTENTICACIÓN — ❌ ELIMINADO EN v3.3
# =============================================================================
# Se quitó overrides.json (y la carga con json.load) por petición del usuario.
# Ya NO existe AUTH_LEGACY_OVERRIDES ni el bloque try/except que lo leía.
#
# 🔑 Si algún día te quedas bloqueado fuera del sistema (porque SQL Server
#    legacy está caído o la cuenta personal está inactiva), la vía LIMPIA es:
#
#        python manage.py createsuperuser
#
#    Ese comando crea un superusuario Django DIRECTO en la BD local (SQLite/
#    Postgres/MySQL). Autentica por ModelBackend, NO toca SQL Server, y sirve
#    para entrar al admin y reconfigurar el sistema. Recuerda borrarlo luego:
#
#        python manage.py shell -c "from login.models import User; \
#            User.objects.filter(username='emergencia').delete()"
# =============================================================================


# =============================================================================
# 1️⃣2️⃣ CACHE - CONFIGURACIÓN ÚNICA Y DEFINITIVA (v3.4)
# =============================================================================
# Backend elegido: FileBasedCache (persistente en disco).
#
# ¿Por qué este y no LocMemCache ni Redis?
#   ✅ Cero dependencias externas (no requiere servicio corriendo)
#   ✅ SOBREVIVE A LOS REINICIOS del StatReloader en desarrollo
#      (LocMemCache borra todo cada vez que guardas un .py → siempre 60s la 1ª vez)
#   ✅ Comparte caché entre procesos (útil si algún día usas waitress/gunicorn)
#   ✅ Persiste entre arranques del server → el dashboard SIEMPRE vuela
#      después de la primera carga del día
#
# ⚠️ Requisitos:
#   1. La carpeta BASE_DIR/cache_files debe existir (se crea abajo automáticamente).
#   2. En producción, asegúrate de que esa carpeta persista entre deploys.
#
# 🔧 Si necesitas LIMPIAR el caché manualmente:
#   → Borra la carpeta:        rmdir /s /q cache_files
#   → O ejecuta:               python manage.py clear_cache
# =============================================================================

# Crear la carpeta de caché si no existe (portable Windows/Linux)
_CACHE_DIR = BASE_DIR / 'cache_files'
_CACHE_DIR.mkdir(parents=True, exist_ok=True)

CACHES = {
    'default': {
        'BACKEND': 'apps.core.cache_backends.SafeFileBasedCache',
        'LOCATION': str(_CACHE_DIR),
        'TIMEOUT': 86400,                   # 24h por defecto (se invalida al CRUD)
        'OPTIONS': {
            'MAX_ENTRIES': 10000,           # ~10k entradas
            'CULL_FREQUENCY': 3,            # Al llenarse, elimina 1/3
        },
    }
}


# Configuración de ejecución paralela (ThreadPoolExecutor)
PARALLEL_EXECUTOR_CONFIG = {
    'MAX_WORKERS': 10,
    'DEFAULT_TIMEOUT': 15,
    'CACHE_TIMEOUT': 300,
    'ENABLE_LOGGING': True,
}


# =============================================================================
# 🛡️ CONFIGURACIÓN DE SEGURIDAD AVANZADA — v3.1
# =============================================================================

# -----------------------------------------------------------------------------
# 🚫 DJANGO-AXES — Bloqueo persistente (v6 API moderna)
# -----------------------------------------------------------------------------
AXES_LOCKOUT_CALLABLE = 'login.views.axes_lockout_response'
AXES_ENABLED = True
AXES_FAILURE_LIMIT = int(os.environ.get('AXES_FAILURE_LIMIT', '5'))
AXES_COOLOFF_TIME = timedelta(minutes=int(os.environ.get('AXES_COOLOFF_MINUTES', '15')))
AXES_RESET_ON_SUCCESS = True
AXES_ENABLE_ADMIN = True
AXES_HTTP_RESPONSE_CODE = 429

# 🆕 v6: Controla QUÉ combinación se bloquea.
# ["ip_address", "username"] = bloquea la combinación IP + usuario
# (el usuario puede entrar desde otra IP, y la IP puede usarse por otro usuario)
# Opciones: ["username"], ["ip_address"], ["username", "ip_address"], ["user_agent"]
AXES_LOCKOUT_PARAMETERS = ["ip_address", "username"]

# 🆕 v6: Orden de precedencia para obtener la IP real (detrás de proxies)
# Reemplaza al viejo AXES_META_PRECEDENCE_ORDER
AXES_IPWARE_META_PRECEDENCE_ORDER = [
    'HTTP_X_FORWARDED_FOR',
    'X_FORWARDED_FOR',
    'REMOTE_ADDR',
]

# 🆕 v6: Método de extracción de IP (ipware = librería django-ipware)
# Si no tienes django-ipware instalado, Axes usa su propio extractor
# AXES_IPWARE_PROXY_COUNT = 0            # Nº de proxies delante
# AXES_IPWARE_PROXY_ORDER = 'left-most'  # Qué IP tomar del X-Forwarded-For

# -----------------------------------------------------------------------------
# ⏱️ DJANGO-RATELIMIT
# -----------------------------------------------------------------------------
RATELIMIT_USE_CACHE = 'default'
RATELIMIT_VIEW = 'login.views.ratelimited_response'
# ⚠️ NO definir RATELIMIT_IP_META_KEY. Por defecto usa REMOTE_ADDR,
# que funciona tanto en dev como detrás de proxy.
# Solo descomentar si estamos 100% detrás de Nginx con X-Forwarded-For:
# RATELIMIT_IP_META_KEY = 'HTTP_X_FORWARDED_FOR'

# =============================================================================
# 📜 CONTENT SECURITY POLICY (CSP) — django-csp 4.0+
# =============================================================================
from csp.constants import SELF, NONE

CONTENT_SECURITY_POLICY = {
    "DIRECTIVES": {
        "default-src": [SELF],
        "script-src": [
            SELF,
            "'unsafe-inline'",
            "'unsafe-eval'",
            "https://www.google.com",
            "https://www.gstatic.com",
            "https://recaptcha.net",
        ],
        "style-src": [SELF, "'unsafe-inline'"],
        "img-src": [SELF, "data:", "blob:"],
        "font-src": [SELF, "data:"],
        "connect-src": [
            SELF,
            "https://www.google.com",
            "https://recaptcha.net",
        ],
        "frame-src": [
            SELF,
            "https://www.google.com",
            "https://recaptcha.net",
        ],
        "frame-ancestors": [NONE],
        "form-action": [SELF],
        "base-uri": [SELF],
        "object-src": [NONE],
    }
}

if not DEBUG:
    CONTENT_SECURITY_POLICY["DIRECTIVES"]["upgrade-insecure-requests"] = True

# -----------------------------------------------------------------------------
# 🧪 CSP EN MODO INFORME (v3.2) — camino de migración para quitar unsafe-inline
# -----------------------------------------------------------------------------
# Esta política NO bloquea nada: solo envía el header
# Content-Security-Policy-Report-Only y el navegador registra en consola las
# violaciones que ocurrirían si estuviera activa. Úsala para descubrir qué
# scripts/estilos inline habría que externalizar (núcleo JS → archivo estático,
# onclick → addEventListener). Cuando la consola quede limpia en todas las
# páginas, mueve estas directivas a CONTENT_SECURITY_POLICY y elimina
# 'unsafe-inline'/'unsafe-eval' de script-src.
#
# En desarrollo (DEBUG=True) no ensuciar la consola.
# En producción (DEBUG=False) sí queda activa para detectar problemas
# antes de pasar la política estricta a enforcing.
if not DEBUG:
    CONTENT_SECURITY_POLICY_REPORT_ONLY = {
        "DIRECTIVES": {
            "default-src": [SELF],
            "script-src": [SELF, "https://www.google.com", "https://www.gstatic.com", "https://recaptcha.net"],
            "style-src": [SELF],
            "object-src": [NONE],
            "base-uri": [SELF],
            "frame-ancestors": [NONE],
        }
    }

# -----------------------------------------------------------------------------
# 🔗 REFERRER POLICY (Nativo de Django 3.0+)
# -----------------------------------------------------------------------------
# Django lo aplica vía SecurityMiddleware automáticamente.
# NO usar REFERRER_POLICY (es del paquete externo eliminado).
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'

# -----------------------------------------------------------------------------
# 🎛️ PERMISSIONS POLICY
# -----------------------------------------------------------------------------
PERMISSIONS_POLICY = {
    'accelerometer': [],
    'autoplay': ['self'],
    'camera': [],
    'display-capture': [],
    'encrypted-media': ['self'],
    'fullscreen': ['self'],
    'geolocation': [],
    'gyroscope': [],
    'microphone': [],
    'midi': [],
    'payment': [],
    'picture-in-picture': ['self'],
    'publickey-credentials-get': ['self'],
    'usb': [],
    'xr-spatial-tracking': [],
}

# -----------------------------------------------------------------------------
# 🎯 2FA
# -----------------------------------------------------------------------------
OTP_TOTP_ISSUER = os.environ.get('OTP_TOTP_ISSUER', 'SIGEDE-UNE-Holguin')

# -----------------------------------------------------------------------------
# 🤖 CAPTCHA
# -----------------------------------------------------------------------------
RECAPTCHA_PUBLIC_KEY = os.environ.get('RECAPTCHA_PUBLIC_KEY', '')
RECAPTCHA_PRIVATE_KEY = os.environ.get('RECAPTCHA_PRIVATE_KEY', '')
RECAPTCHA_REQUIRED_SCORE = float(os.environ.get('RECAPTCHA_REQUIRED_SCORE', '0.5'))


# =============================================================================
# 🎯 2FA — Solo TOTP (sin SMS/email) — v3.1
# =============================================================================
# Obliga a django-two-factor-auth a NO cargar el plugin SMS/email.
# Sin esto, intenta importar 'phonenumbers' y crashea.
TWO_FACTOR_PLUGINS = (
    'two_factor.plugins.totp',
)


# =============================================================================
# 🤖 CAPTCHA LOCAL (django-simple-captcha) — v3.1
# =============================================================================
CAPTCHA_AFTER_ATTEMPTS = 3

# Tamaño y características de la imagen
CAPTCHA_IMAGE_SIZE = (200, 60)
CAPTCHA_LENGTH = 5
CAPTCHA_TIMEOUT = 5  # minutos

# Colores (formato HTML)
CAPTCHA_BACKGROUND_COLOR = '#f0f4f8'
CAPTCHA_FOREGROUND_COLOR = '#003366'

# Fuente
CAPTCHA_FONT_SIZE = 30
CAPTCHA_LETTER_ROTATION = (-30, 30)

# Ruido visual
CAPTCHA_NOISE_FUNCTIONS = (
    'captcha.helpers.noise_arcs',
    'captcha.helpers.noise_dots',
)

# Generador del desafío
CAPTCHA_CHALLENGE_FUNCT = 'captcha.helpers.random_char_challenge'

# 🧪 En DEBUG, acepta "PASSED" para pruebas. En producción valida la imagen.
CAPTCHA_TEST_MODE = DEBUG




DB_FALLBACK_HOST = os.environ.get('DB_FALLBACK_HOST', 'titan')
DB_FALLBACK_NAME = os.environ.get('DB_FALLBACK_NAME', 'sigere')
DB_FALLBACK_USER = os.environ.get('DB_FALLBACK_USER', '')
DB_FALLBACK_PASSWORD = os.environ.get('DB_FALLBACK_PASSWORD', '')

# =============================================================================
# 🖥️ DIAGNÓSTICO MULTIPLATAFORMA (para debug)
# =============================================================================
if DEBUG:
    print("=" * 60)
    print(f"⚙️  CONFIGURACIÓN SIGEDE")
    print("=" * 60)
    print(f"  🖥️  SO:               {OS_NAME}")
    print(f"  📁 BASE_DIR:          {BASE_DIR}")
    print(f"  🐍 Python:            {sys.version.split()[0]}")
    print(f"  🎯 Entorno:           {ENVIRONMENT}")
    print(f"  🔧 Debug:             {DEBUG}")
    print(f"  🗄️  BD Engine:        {db_engine}")
    print(f"  📊 Access DB:         {ACCESS_DB_PATH}")
    print("=" * 60)

# =============================================================================
# 🚀 CHECKLIST DE DESPLIEGUE — WINDOWS (desarrollo) y DEBIAN 13 (producción)
# =============================================================================
# Este archivo es 100% multiplataforma: todas las rutas usan Path(BASE_DIR),
# los logs y la caché se crean solos y no hay rutas absolutas de ningún SO.
#
# ── WINDOWS (desarrollo) ────────────────────────────────────────────────
#   1. py -3.13 -m venv .venv  &&  .venv\Scripts\activate
#   2. pip install -r requirements.txt
#   3. .env con DJANGO_ENV=development y DEBUG=True (ALLOWED_HOSTS=['*'] auto)
#   4. python manage.py migrate && python manage.py runserver 0.0.0.0:5000
#
# ── DEBIAN 13 (producción) ──────────────────────────────────────────────
#   1. sudo apt install python3.13 python3.13-venv libpq-dev nginx
#   2. python3.13 -m venv /opt/sigede/.venv
#      /opt/sigede/.venv/bin/pip install -r requirements.txt
#   3. /opt/sigede/.env con:
#        DJANGO_ENV=production   DEBUG=False
#        SECRET_KEY=<python -c "import secrets; print(secrets.token_urlsafe(50))">
#        ALLOWED_HOSTS=sigede.elechol.une.cu
#        CSRF_TRUSTED_ORIGINS=https://sigede.elechol.une.cu
#   4. python manage.py migrate && python manage.py collectstatic --noinput
#   5. Gunicorn (crea /etc/systemd/system/sigede.service):
#        ExecStart=/opt/sigede/.venv/bin/gunicorn kalm.wsgi:application \
#            --bind unix:/run/sigede.sock --workers 3 --timeout 120
#   6. Nginx: servir /static/ desde STATIC_ROOT (staticfiles/) y /media/;
#      pasar el resto al socket de Gunicorn con
#      proxy_set_header X-Forwarded-Proto https;  (requerido por
#      SECURE_PROXY_SSL_HEADER y por django-axes para ver la IP real).
#   7. Permisos: chown -R www-data:www-data /opt/sigede/{logs,cache_files,
#      staticfiles,uploads}  (FILE_UPLOAD_PERMISSIONS ya deja los archivos 0644).
#   8. CERTIFICADOS: mkdir certs y copia allí el chain mail_elechol.crt
#      (BASE_DIR/certs/ funciona igual en ambos SO).
#
# ⚠️ Recuerda: las cookies Secure (SESSION/CSRF_COOKIE_SECURE) solo se envían
#    por HTTPS; si pruebas producción con http:// el login no mantendrá sesión.
# =============================================================================