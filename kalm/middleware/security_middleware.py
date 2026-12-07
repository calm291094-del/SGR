# kalm/middleware/security_middleware.py
"""
Middleware de Seguridad Personalizado para SigeDe

Funcionalidades:
- Detección de patrones de ataque básicos
- Rate limiting global
- Logging de peticiones sospechosas
- Headers de seguridad adicionales
"""

import time
import logging
import hashlib
from django.http import JsonResponse
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger('security')


class SecurityMiddleware:
    """
    Middleware que añade capas de seguridad adicionales.
    
    Debe agregarse AL FINAL de MIDDLEWARE (después de todos los demás).
    """
    
    def __init__(self, get_response):
        self.get_response = get_response
        
    def __call__(self, request):
        # ──────────────────────────────────
        # 1. Verificar IP bloqueada
        # ──────────────────────────────────
        client_ip = self._get_client_ip(request)
        
        if self._is_ip_blocked(client_ip):
            logger.warning(f"🚫 IP bloqueada intentando acceder: {client_ip}")
            return JsonResponse(
                {'error': 'Acceso denegado temporalmente.', 'retry_after': 3600},
                status=403,
                headers={'Retry-After': '3600'}
            )
        
        # ──────────────────────────────────
        # 2. Rate limiting básico (por IP)
        # ──────────────────────────────────
        if self._should_rate_limit(request):
            return self._rate_limit_response(client_ip)
        
        # ──────────────────────────────────
        # 3. Medir tiempo de respuesta
        # ──────────────────────────
        start_time = time.time()
        
        response = self.get_response(request)
        
        # ──────────────────────────────────
        # 4. Añadir headers de seguridad
        # ──────────────────────────
        response = self._add_security_headers(response, request)
        
        # ──────────────────────────
        5. Medir tiempo de proceso
        # ──────────────────────────
        process_time = (time.time() - start_time) * 1000
        response['X-Process-Time'] = f'{process_time:.2f}ms'
        response['X-Request-ID'] = hashlib.sha256(
            f"{client_ip}{request.path}{time.time()}".encode()
        ).hexdigest()[:12]
        
        # ──────────────────────────
        # 6. Log de peticiones sospechosas (solo warning)
        # ──────────────────────────
        self._log_suspicious_request(request, client_ip)
        
        return response
    
    def _get_client_ip(self, request):
        """Obtener IP real considerando proxies"""
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0].strip()
        else:
            ip = request.META.get('REMOTE_ADDR', '0.0.0.0')
        return ip
    
    def _is_ip_blocked(self, ip):
        """Verificar si IP está en lista negra"""
        blocked_key = f'blocked_ip_{ip}'
        return cache.get(blocked_key, False)
    
    def _should_rate_limit(self, request):
        """Determinar si debe aplicar rate limit"""
        # No limitar: archivos estáticos, media, favicon
        skip_paths = ['/static/', '/media/', '/favicon.ico']
        return not any(request.path.startswith(p) for p in skip_paths)
    
    def _rate_limit_response(self, ip):
        """Respuesta cuando se excede el rate limit"""
        logger.warning(f"⚠️ Rate limit excedido para IP: {ip}")
        return JsonResponse({
            'error': 'Demasiadas peticiones. Espere unos segundos.',
            'detail': 'Ha excedido el límite de peticiones permitidas.'
        }, status=429)
    
    def _add_security_headers(self, response, request):
        """Añadir headers de seguridad HTTP"""
        response['X-Content-Type-Options'] = 'nosniff'
        response['X-XSS-Protection'] = '1; mode=block'
        response['X-Frame-Options'] = 'DENY'
        response['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        response['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=(), fullscreen=()'
        response['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains; preload'
        
        # Header anti-fingerprinting (opcional, puede romper funcionalidad legítima)
        # response['X-Content-DPR'] = '1'
        # response['X-UA-Compatible'] = 'IE=edge'
        
        return response
    
    def _log_suspicious_request(self, request, ip):
        """Detectar patrones de ataque potencial"""
        suspicious_patterns = [
            '<script',           # XSS attempt
            '../',                # Path traversal
            'union select',      # SQL injection
            '/etc/passwd',       # File disclosure
            '<!DOCTYPE',         # HTML injection
            'javascript:',        # JS injection
            'base64:',           # Potential encoded attack
        ]
        
        # Verificar en URL, query string, y body POST
        check_strings = [
            request.path.lower(),
            str(request.GET).lower(),
            request.body.decode('utf-8', errors='ignore').lower()[:500] if hasattr(request, 'body') and request.body else ''
        ]
        
        for pattern in suspicious_patterns:
            for s in check_strings:
                if pattern.lower() in s:
                    logger.warning(
                        f"🔍 Patrón sospechoso detectado de {ip}: "
                        f"{request.method} {request.path} | Pattern: {pattern}"
                    )
                    break  # Solo loggear una vez por patrón encontrado