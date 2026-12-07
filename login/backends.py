"""
Backend de autenticación legacy SQL Server — v4.1
================================================================================
BITÁCORA v4.1 (sobre v4.0):

- 🗑️ ELIMINADO el bloque de OVERRIDES locales (AUTH_LEGACY_OVERRIDES y
  overrides.json) por petición del usuario. La cuenta de emergencia se
  gestiona vía `python manage.py createsuperuser` (no depende de SQL Server
  ni de un JSON con hashes). Se retira también el import `hmac` que solo
  servía para comparar los hashes del override.

BITÁCORA v4.0 (sobre v3.1):
- CACHÉ SEGURA: clave = username en minúsculas + hash COMPLETO de la
  contraseña probada (antes truncaba el hash a 16 chars).
- TTL configurable y más prudente (AUTH_LEGACY_CACHE_TTL=120s,
  AUTH_LEGACY_NEG_CACHE_TTL=60s).
- `user_can_authenticate()` RESPETADO (usuarios Django desactivados no
  pasan por el backend legacy).
- `_sync_user` protegido contra la carrera de creación simultánea.
- Errores de infraestructura (pyodbc caído) NO se cachean como fallo de
  credenciales.
- El algoritmo "César" legacy NO se toca (contrato con SQL Server).
================================================================================
"""

import logging

import pyodbc
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.core.cache import cache
from django.db import IntegrityError

from apps.legacy.db_connections import build_connection_string, get_legacy_db_config

logger = logging.getLogger(__name__)
User = get_user_model()


class IntranetUserHashBackend(ModelBackend):
    """Autentica contra SQL Server legacy (SigeRe) y sincroniza el usuario."""

    # Consulta parametrizada (sin concatenación: inmune a inyección SQL)
    SQL_VALIDAR = """
        SELECT
            a.nombreUsuario,
            p.Nombre AS NombreCompleto,
            p.Activo
        FROM personal p
        INNER JOIN Adm_PersonalExtendido a
            ON p.Id_Persona = a.Id_Persona
        WHERE a.nombreUsuario = ?
          AND p.Password = ?
          AND p.Password IS NOT NULL
          AND p.Activo = 1
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or not password:
            return None

        username = username.strip()
        if not username:
            return None

        db_alias = 'sigere'

        try:
            db_conf = get_legacy_db_config(db_alias)
            conn_str = build_connection_string(db_conf)
        except (ValueError, RuntimeError) as e:
            logger.error("Config DB '%s' inválida: %s", db_alias, e)
            return None

        try:
            hashed_password = self._hash_intranetuser(password)

            # ── Caché: clave = username normalizado + hash COMPLETO ─────────
            cache_key = f"legacy_auth_{username.lower()}_{hashed_password}"
            cached_result = cache.get(cache_key)

            if cached_result is not None:
                if cached_result is False:
                    logger.info("⚡ Auth legacy (caché negativa): %s", username)
                    return None
                user = self._sync_user(username=username, nombre_completo=cached_result)
                if user and self.user_can_authenticate(user):
                    logger.info("⚡ Auth legacy (caché positiva): %s", username)
                    return user
                return None

            # ── Validación contra SQL Server ────────────────────────────────
            with pyodbc.connect(conn_str, timeout=3, autocommit=True) as conn:
                cursor = conn.cursor()
                cursor.execute(self.SQL_VALIDAR, (username, hashed_password))
                row = cursor.fetchone()

            if row:
                usuario_legacy = row[0]
                nombre_completo = row[1] or usuario_legacy

                user = self._sync_user(
                    username=usuario_legacy,
                    nombre_completo=nombre_completo,
                )

                if user and self.user_can_authenticate(user):
                    cache.set(
                        cache_key,
                        nombre_completo,
                        timeout=getattr(settings, 'AUTH_LEGACY_CACHE_TTL', 120),
                    )
                    logger.info("✅ Login legacy OK: %s", usuario_legacy)
                    return user

                # Usuario Django inactivo: no autentica (no cachea éxito)
                cache.set(
                    cache_key,
                    False,
                    timeout=getattr(settings, 'AUTH_LEGACY_NEG_CACHE_TTL', 60),
                )
                logger.warning("Usuario legacy válido pero inactivo en Django: %s", username)
                return None

            # ── Fallo real: caché negativa breve (no martillar SQL Server) ──
            cache.set(
                cache_key,
                False,
                timeout=getattr(settings, 'AUTH_LEGACY_NEG_CACHE_TTL', 60),
            )
            logger.info("Backend legacy NO autenticó '%s'", username)
            return None

        except pyodbc.Error as e:
            # Error de infraestructura: NO se cachea como credencial inválida
            logger.error("Error pyodbc: %s", e)
            return None
        except Exception as e:
            # La autenticación jamás debe provocar un 500
            logger.exception("Error inesperado en backend: %s", e)
            return None

    def _hash_intranetuser(self, password):
        """
        ⚠️ ALGORITMO LEGACY (César modificado) — NO MODIFICAR.

        Es el contrato con la columna personal.Password de SQL Server: cada
        carácter se desplaza 2 × posición. Criptográficamente débil (sin sal,
        reversible), pero cambiarlo rompería TODOS los logins legacy.
        Mitigaciones vigentes: rate-limit + axes + captcha en la vista de
        login, TLS hacia el servidor y alcance interno (intranet).
        """
        result = []
        for i, ch in enumerate(password):
            position = i + 1
            transformed = ord(ch) + (2 * position)
            if 0 <= transformed <= 0x10FFFF:
                result.append(chr(transformed))
            else:
                result.append(ch)
        return ''.join(result)

    def _sync_user(self, username, nombre_completo=''):
        """
        Sincroniza el usuario legacy → Django (creándolo si no existe).

        Protegido contra la carrera de creación simultánea (dos peticiones
        con el mismo usuario nuevo provocaban IntegrityError por el UNIQUE
        de username). Jamás lanza excepción.
        """
        nombre = nombre_completo or username
        try:
            try:
                user = User.objects.get(username__iexact=username)
            except User.DoesNotExist:
                try:
                    user = User(
                        username=username,
                        email=f'{username}@sigere.local',
                        nombre_completo=nombre,
                        is_active=True,
                        role='viewer',
                    )
                    user.set_unusable_password()
                    user.save()
                    logger.info("Usuario creado desde legacy: %s", username)
                except IntegrityError:
                    user = User.objects.get(username__iexact=username)

            if nombre_completo and user.nombre_completo != nombre_completo:
                user.nombre_completo = nombre_completo
                user.save(update_fields=['nombre_completo'])
            return user

        except Exception as e:
            logger.exception("Error sincronizando usuario legacy '%s': %s", username, e)
            return None

    def get_user(self, user_id):
        try:
            return User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return None