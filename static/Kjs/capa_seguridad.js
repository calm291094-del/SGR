/**
 * ════════════════════════════════════════════════════════════════════════════
 * SIGERE — CAPA DE SEGURIDAD FRONTAL (capa_seguridad.js)
 * Versión: 4.0.0
 * Compatibilidad: navegadores modernos (ES2017+) · Django (CSRF cookie)
 * ════════════════════════════════════════════════════════════════════════════
 *
 * PROPÓSITO Y MODELO DE AMENAZA (léelo antes de tocar el código)
 * ──────────────────────────────────────────────────────────────────────────
 * Ninguna medida de seguridad del LADO DEL CLIENTE es infalible: el usuario
 * tiene control total sobre su navegador y puede desactivar JavaScript,
 * manipular el DOM o usar herramientas externas. Esta capa tiene tres
 * objetivos realistas:
 *
 *   1. DISUADIR el copiado masivo, la inspección casual y el uso no
 *      autorizado de la interfaz (fricción, no blindaje).
 *   2. AUDITAR comportamientos sospechosos y poder reportarlos al backend.
 *   3. NO ROMPER NUNCA la aplicación: cada módulo está aislado en un
 *      try/catch, es desactivable por configuración y nunca destruye el DOM
 *      (la causa histórica de las "pantallas en blanco" de SIGERE).
 *
 * La seguridad REAL debe estar en el servidor (Django). Checklist mínima en
 * settings.py / middleware:
 *   · SECURE_SSL_REDIRECT = True y SECURE_HSTS_SECONDS >= 31536000
 *   · SESSION_COOKIE_SECURE / CSRF_COOKIE_SECURE = True (con HTTPS)
 *   · SESSION_COOKIE_HTTPONLY = True (default) y CSRF_COOKIE_HTTPONLY según
 *     necesidad del frontend
 *   · SECURE_CONTENT_TYPE_NOSNIFF = True
 *   · SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'
 *   · X_FRAME_OPTIONS = 'DENY'  (o CSP frame-ancestors 'none')
 *   · Content-Security-Policy via middleware (django-csp) y cabeceras para
 *     deshabilitar el cacheo de datos sensibles (Cache-Control: no-store).
 *
 * CAMBIOS v4.0.0 RESPECTO DE v3
 * ──────────────────────────────────────────────────────────────────────────
 *   · ARQUITECTURA: módulos independientes + configuración central (CONFIG).
 *   · A PRUEBA DE FALLOS: cada módulo se inicializa en try/catch; si uno
 *     falla, el resto sigue funcionando. Nunca se destruye document.body.
 *   · SIN falsos positivos agresivos: la detección de DevTools es pasiva,
 *     está DESACTIVADA por defecto y ya NO desenfoca la página (borrar el
 *     blur evita bloquear a usuarios con paneles acoplados o zoom).
 *   · SIN teclas dañinas: se dejan de bloquear Ctrl+H / Ctrl+J / Ctrl+W /
 *     Alt+F4 / Ctrl+Tab (rompían la productividad sin aportar seguridad).
 *     Se mantienen: F12, Ctrl+U, Ctrl+S, Ctrl+P y combos de DevTools.
 *   · Portapapeles con LISTA BLANCA: copiar/pegar funciona siempre en
 *     campos de formulario y en elementos [data-allow-copy].
 *   · Delegación de eventos: ya no se re-vinculan listeners a cada imagen
 *     en cada mutación del DOM (antes era O(n) por mutación: cuello de
 *     botella de rendimiento).
 *   · MARCA DE AGUA: branding corregido (SIGERE/UNE, antes decía
 *     "MediTech" por arrastre de otro proyecto) y datos reales del usuario
 *     inyectados por la plantilla en <body data-username ... data-display-name>.
 *   · ANTI-XSS RETIRADO: el antiguo "prevenirXSS()" ALTERABA el valor de los
 *     campos (corrupta datos y no era protección real). La defensa XSS
 *     correcta es el auto-escape de Django + cabeceras CSP. Se expone una
 *     utilidad de sanitización opcional vía API pública.
 *   · AUDITORÍA: anillo en memoria + envío opcional por lotes al backend
 *     (fetch keepalive con CSRF o sendBeacon) — ver CONFIG.auditoria.endpoint.
 *   · API PÚBLICA: window.SigereSecurity (audit, notify, watermark,
 *     setModule, config, destroy, version).
 *
 * INTEGRACIÓN CON LA PLANTILLA (base.html)
 * ──────────────────────────────────────────────────────────────────────────
 *   <body data-username="{{ user.username }}"
 *         data-display-name="{{ user.display_name }}">
 *   Cargar este archivo al final del <body>. Opcional: definir
 *   window.SigereSecurityConfig ANTES de este script para sobreescribir
 *   CONFIG sin editar este archivo.
 * ══════════════════════════════════════════════════════════════════════════ */

(function () {
    'use strict';

    /* Guardia anti doble-inicialización (p. ej. módulos que reinyectan el
       script tras navegaciones AJAX). */
    if (window.SigereSecurity) return;

    /* ══════════════════════════════════════════════════════════════════════
       0. CONFIGURACIÓN CENTRAL
       Cada módulo se puede activar/desactivar aquí o en tiempo de ejecución
       mediante window.SigereSecurity.setModule('nombre', true|false).
       ══════════════════════════════════════════════════════════════════════ */
    var CONFIG = {
        debug: false, // true → trazas console.debug de la capa de seguridad

        /* Política de teclado: combinaciones disuasorias. NO bloquear teclas
           de navegación del sistema (H, J, W, T, N, R, F5, Alt+F4, Ctrl+Tab):
           rompen la UX y se sortean trivialmente. */
        teclado: {
            activo: true,
            bloquearDevtools: true,  // F12 y Ctrl/Cmd+Shift+I/J/C/K/E
            bloquearGuardar: true,   // Ctrl+S / Cmd+S
            bloquearImprimir: true,  // Ctrl+P / Cmd+P
            bloquearVerFuente: true  // Ctrl+U / Cmd+Opt+U
        },

        /* Portapapeles y selección: lista blanca de zonas siempre permitidas. */
        portapapeles: {
            activo: true,
            bloquearCopiado: true,
            bloquearCortado: true,
            bloquearPegado: true, // solo fuera de campos de formulario
            permitirSel: 'input, textarea, select, [contenteditable="true"], [data-allow-copy], [data-allow-copy] *'
        },

        /* Menú contextual: bloqueado fuera de la lista blanca. */
        contexto: { activo: true },

        /* Imágenes: sin arrastre (el menú contextual lo cubre el módulo de contexto). */
        imagenes: { activo: true },

        /* Marca de agua disuasoria con identidad del usuario conectado. */
        marca: {
            activo: true,
            marca: 'SIGERE - UNE Holguin',
            linea2: 'Documento de uso interno',
            opacidadTile: 0.05,      // alpha del texto dentro del tile
            opacidadCapa: 0.9,       // opacidad de la capa completa
            rotacion: -22,           // grados
            anchoTile: 320,
            altoTile: 200,
            zindex: 8000             // DEBAJO de toasts/alertas (no estorba avisos)
        },

        /* Defensa anti-clickjacking (frames cross-origin). */
        frames: { activo: true },

        /* Detección PASIVA de DevTools (heurística de tamaño de ventana).
           DESACTIVADA por defecto: genera falsos positivos y no protege nada
           real. Si se activa, solo registra auditoría y emite un evento
           document 'sigere:devtools' — sin desenfocar ni bloquear la UI. */
        devtools: { activo: false, umbralPx: 160, intervaloMs: 1500 },

        /* Auditoría de eventos. Para enviarla al backend define:
             window.SigereSecurityConfig = {
               auditoria: { endpoint: '/seguridad/auditoria/' }
             };
           La vista Django debe aceptar POST con X-CSRFToken (o marcarse
           csrf_exempt si se usa sendBeacon como respaldo). */
        auditoria: {
            endpoint: null,          // ej. '/seguridad/auditoria/'
            maxRegistros: 200,       // anillo en memoria
            loteMinimo: 5,           // envía cuando acumula N eventos
            cookieCsrf: 'csrftoken'
        },

        /* Registro de cambios de visibilidad de pestaña (por defecto OFF:
           era ruido de auditoría, no evidencia de capturas). */
        visibilidad: { activo: false, cooldownSeg: 30 },

        /* Aviso visual: usa showToast() del núcleo si existe; si no, toasts
           propios minimalistas. alert() solo como último recurso opt-in. */
        avisos: { duracionMs: 3200, usarAlertComoFallback: false, minIntervaloMs: 4000 }
    };

    /* Mezcla con overrides externos (window.SigereSecurityConfig) — un nivel. */
    (function mezclarOverrides() {
        var extra = window.SigereSecurityConfig;
        if (!extra || typeof extra !== 'object') return;
        Object.keys(extra).forEach(function (k) {
            if (k === 'auditoria' || k === 'marca' || k === 'devtools' || k === 'visibilidad' ||
                k === 'teclado' || k === 'portapapeles' || k === 'contexto' || k === 'imagenes' || k === 'avisos') {
                Object.assign(CONFIG[k], extra[k]);
            } else {
                CONFIG[k] = extra[k];
            }
        });
    }());

    /* ══════════════════════════════════════════════════════════════════════
       1. UTILIDADES INTERNAS
       ══════════════════════════════════════════════════════════════════════ */
    var abortables = []; // listeners registrables vía AbortController
    var moduloActivo = {
        teclado: true, portapapeles: true, contexto: true, imagenes: true,
        marca: true, frames: true, devtools: true, auditoria: true, visibilidad: true
    };

    function debugLog() {
        if (!CONFIG.debug) return;
        try { console.debug.apply(console, ['[SigereSecurity]'].concat([].slice.call(arguments))); } catch (e) { /* noop */ }
    }

    /** addEventListener con alta gestionable (para destroy()). */
    function on(target, tipo, handler, opciones) {
        var opts = opciones || {};
        target.addEventListener(tipo, handler, opts);
        abortables.push({ target: target, tipo: tipo, handler: handler, opciones: opts });
    }

    /** ¿El objetivo pertenece a la lista blanca (campos editables, etc.)? */
    function enListaBlanca(target, selector) {
        if (!target || !target.closest) return false;
        try { return !!target.closest(selector); } catch (e) { return false; }
    }

    /* ══════════════════════════════════════════════════════════════════════
       2. MÓDULO DE AVISOS (toasts no intrusivos, nunca bloqueantes)
       ══════════════════════════════════════════════════════════════════════ */
    var ultimoAviso = 0;

    function avisar(mensaje) {
        var ahora = Date.now();
        if (ahora - ultimoAviso < CONFIG.avisos.minIntervaloMs) { debugLog('aviso suprimido:', mensaje); return; }
        ultimoAviso = ahora;

        if (typeof window.showToast === 'function') {
            window.showToast(mensaje, 'warning', CONFIG.avisos.duracionMs);
            return;
        }
        if (CONFIG.avisos.usarAlertComoFallback) { window.alert(mensaje); return; }

        // Toast minimalista de respaldo (autocontenido y reversible)
        var t = document.createElement('div');
        t.textContent = mensaje;
        t.setAttribute('role', 'status');
        t.style.cssText = 'position:fixed;bottom:24px;left:50%;transform:translateX(-50%);' +
            'background:#1e293b;color:#fff;padding:12px 18px;border-radius:10px;' +
            'font:600 14px/1.4 system-ui,sans-serif;z-index:2147483000;box-shadow:0 8px 24px rgba(0,0,0,.35);' +
            'opacity:0;transition:opacity .25s ease;max-width:90vw;text-align:center;';
        document.body.appendChild(t);
        requestAnimationFrame(function () { t.style.opacity = '1'; });
        setTimeout(function () {
            t.style.opacity = '0';
            setTimeout(function () { t.remove(); }, 300);
        }, CONFIG.avisos.duracionMs);
    }

    /* ══════════════════════════════════════════════════════════════════════
       3. MÓDULO DE AUDITORÍA (anillo en memoria + envío por lotes opcional)
       ══════════════════════════════════════════════════════════════════════ */
    var registros = [];
    var pendientesEnvio = 0;

    function usuarioActual() {
        var b = document.body;
        return (b && b.dataset && b.dataset.username) ? b.dataset.username : 'anon';
    }

    function registrar(tipo, detalle) {
        if (!moduloActivo.auditoria) return;
        var r = {
            ts: new Date().toISOString(),
            usuario: usuarioActual(),
            tipo: tipo,
            detalle: detalle || '',
            pagina: window.location.href
        };
        registros.push(r);
        if (registros.length > CONFIG.auditoria.maxRegistros) registros.shift();
        pendientesEnvio++;
        debugLog('AUDIT', tipo, detalle);

        if (CONFIG.auditoria.endpoint && pendientesEnvio >= CONFIG.auditoria.loteMinimo) {
            enviarLote();
        }
    }

    function csrfToken() {
        var nombre = CONFIG.auditoria.cookieCsrf;
        if (!document.cookie) return null;
        var c = document.cookie.split(';').filter(function (x) {
            return x.trim().indexOf(nombre + '=') === 0;
        })[0];
        return c ? decodeURIComponent(c.trim().substring(nombre.length + 1)) : null;
    }

    function enviarLote() {
        if (!CONFIG.auditoria.endpoint || registros.length === 0) return;
        var token = csrfToken();

        /* [FIX M6] Sin token CSRF no se envía NADA: Django respondería 403 y
           el lote se perdería. Se conserva en el anillo y se reintentará. */
        if (!token) { return; }

        var lote = registros.slice();
        registros.length = 0;
        pendientesEnvio = 0;
        try {
            if (window.fetch) {
                window.fetch(CONFIG.auditoria.endpoint, {
                    method: 'POST',
                    keepalive: true,
                    credentials: 'same-origin',
                    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': token },
                    body: JSON.stringify({ eventos: lote })
                }).catch(function () { /* auditoría best-effort */ });
            } else if (navigator.sendBeacon) {
                /* [FIX M6] sendBeacon no permite cabeceras: el token viaja en
                   el CUERPO como 'csrfmiddlewaretoken' urlencoded. */
                var cuerpo = new URLSearchParams();
                cuerpo.append('csrfmiddlewaretoken', token);
                cuerpo.append('eventos', JSON.stringify({ eventos: lote }));
                navigator.sendBeacon(CONFIG.auditoria.endpoint, cuerpo);
            }
        } catch (e) { debugLog('fallo envío de auditoría', e); }
    }

    // Volcar el lote pendiente al abandonar la página (solo si hay endpoint)
    on(window, 'pagehide', function () {
        if (CONFIG.auditoria.endpoint && registros.length > 0) enviarLote();
    });

    /* ══════════════════════════════════════════════════════════════════════
       4. MÓDULO DE TECLADO (política disuasoria, respetando la UX)
       ══════════════════════════════════════════════════════════════════════ */
    function instalarTeclado() {
        var esMac = /Mac|iPod|iPhone|iPad/.test(navigator.platform || '');

        on(document, 'keydown', function (e) {
            if (!moduloActivo.teclado) return;

            var k = (e.key || '').toLowerCase();
            var cmd = e.metaKey; // Cmd en macOS = equivalente de Ctrl

            // 4.1 DevTools: F12 y combinaciones Ctrl/Cmd+Shift
            if (CONFIG.teclado.bloquearDevtools) {
                if (k === 'f12') { e.preventDefault(); avisar('Las herramientas de desarrollador están deshabilitadas'); registrar('DEVTOOLS_KEY', 'F12'); return; }
                if ((e.ctrlKey || cmd) && e.shiftKey && ['i', 'j', 'c', 'k', 'e'].indexOf(k) !== -1) {
                    e.preventDefault(); avisar('Las herramientas de desarrollador están deshabilitadas'); registrar('DEVTOOLS_KEY', 'Ctrl+Shift+' + k.toUpperCase()); return;
                }
            }

            // 4.2 Guardar página
            if (CONFIG.teclado.bloquearGuardar && (e.ctrlKey || cmd) && k === 's') {
                e.preventDefault(); avisar('No se permite guardar esta página'); registrar('SAVE_PAGE', 'Ctrl+S'); return;
            }

            // 4.3 Imprimir (el CSS @media print ya protege las páginas marcadas)
            if (CONFIG.teclado.bloquearImprimir && (e.ctrlKey || cmd) && k === 'p') {
                e.preventDefault(); avisar('La impresión está deshabilitada'); registrar('PRINT', 'Ctrl+P'); return;
            }

            // 4.4 Ver código fuente
            if (CONFIG.teclado.bloquearVerFuente && ((e.ctrlKey && k === 'u') || (esMac && cmd && e.altKey && k === 'u'))) {
                e.preventDefault(); avisar('La vista de código fuente está deshabilitada'); registrar('VIEW_SOURCE', 'Ctrl+U'); return;
            }

            // 4.5 PrintScreen: no se puede impedir a nivel de SO (solo auditar)
            if (k === 'printscreen') {
                registrar('PRINTSCREEN', 'Intento de captura de pantalla (no bloqueable desde el navegador)');
                avisar('La captura de pantalla está registrada por auditoría');
            }
        });
    }

    /* ══════════════════════════════════════════════════════════════════════
       5. MÓDULO DE PORTAPAPELES Y SELECCIÓN (con lista blanca)
       ══════════════════════════════════════════════════════════════════════ */
    function instalarPortapapeles() {
        var SEL = CONFIG.portapapeles.permitirSel;

        // 5.1 Selección: regla declarativa (CSS) en lugar de recorrer elementos
        var estilo = document.createElement('style');
        estilo.id = 'sigere-protect-style';
        estilo.textContent =
            'html.sigere-protect body{-webkit-user-select:none;user-select:none;}' +
            'html.sigere-protect ' + SEL + '{-webkit-user-select:text;user-select:text;}' +
            '@media print{#sigere-watermark{display:none !important;}}';
        document.head.appendChild(estilo);
        document.documentElement.classList.add('sigere-protect');

        // 5.2 Copiar
        on(document, 'copy', function (e) {
            if (!moduloActivo.portapapeles || !CONFIG.portapapeles.bloquearCopiado) return;
            if (enListaBlanca(e.target, SEL)) return; // campos editables: siempre OK
            e.preventDefault();
            avisar('La copia de contenido está deshabilitada');
            registrar('COPY', 'Intento de copia fuera de campos permitidos');
        });

        // 5.3 Cortar
        on(document, 'cut', function (e) {
            if (!moduloActivo.portapapeles || !CONFIG.portapapeles.bloquearCortado) return;
            if (enListaBlanca(e.target, SEL)) return;
            e.preventDefault();
            avisar('El cortado de contenido está deshabilitado');
            registrar('CUT', 'Intento de corte fuera de campos permitidos');
        });

        // 5.4 Pegar: permitido en campos de formulario (UX), bloqueado en el resto
        on(document, 'paste', function (e) {
            if (!moduloActivo.portapapeles || !CONFIG.portapapeles.bloquearPegado) return;
            if (enListaBlanca(e.target, SEL)) return;
            e.preventDefault();
            avisar('El pegado de contenido está deshabilitado fuera de los formularios');
            registrar('PASTE', 'Intento de pegado fuera de campos permitidos');
        });
    }

    /* ══════════════════════════════════════════════════════════════════════
       6. MÓDULO DE MENÚ CONTEXTUAL E IMÁGENES (delegación de eventos)
       ══════════════════════════════════════════════════════════════════════ */
    function instalarContexto() {
        var SEL = CONFIG.portapapeles.permitirSel;

        on(document, 'contextmenu', function (e) {
            if (!moduloActivo.contexto) return;
            if (enListaBlanca(e.target, SEL)) return; // formularios: menú normal
            e.preventDefault();
            avisar('El menú contextual está deshabilitado');
            registrar('CONTEXTMENU', 'Clic derecho bloqueado en ' + (e.target.tagName || 'desconocido'));
        });
    }

    function instalarImagenes() {
        // Delegación: cubre imágenes presentes Y futuras sin re-vincular nada.
        on(document, 'dragstart', function (e) {
            if (!moduloActivo.imagenes) return;
            if (e.target && e.target.tagName === 'IMG') {
                e.preventDefault();
                registrar('IMG_DRAG', 'Intento de arrastre de imagen');
            }
        });
    }

    /* ══════════════════════════════════════════════════════════════════════
       7. MÓDULO DE MARCA DE AGUA (identidad del usuario sobre el contenido)
       ══════════════════════════════════════════════════════════════════════
       · Datos reales del usuario desde <body data-username / data-display-name>
         (inyectados por la plantilla; antes se leía localStorage('session'),
         que no existe en una app Django con sesiones por cookie).
       · Tile generado en canvas y repetido como background (barato de pintar).
       · Oculto en impresión vía la regla @media print del estilo inyectado.
       ══════════════════════════════════════════════════════════════════════ */
    var capaMarca = null;

    function crearMarcaAgua() {
        if (!moduloActivo.marca || !CONFIG.marca.activo) return;
        if (capaMarca) return; // ya creada

        var b = document.body;
        var usuario = (b && b.dataset && b.dataset.username) || 'Invitado';
        var nombre = (b && b.dataset && b.dataset.displayName) || '';
        var fecha = new Date().toLocaleString('es-ES');

        // 7.1 Tile del patrón
        var canvas = document.createElement('canvas');
        canvas.width = CONFIG.marca.anchoTile;
        canvas.height = CONFIG.marca.altoTile;
        var ctx = canvas.getContext('2d');
        if (!ctx) return;

        ctx.translate(CONFIG.marca.anchoTile / 2, CONFIG.marca.altoTile / 2);
        ctx.rotate(CONFIG.marca.rotacion * Math.PI / 180);
        ctx.font = '600 13px Arial, sans-serif';
        ctx.textAlign = 'center';
        ctx.fillStyle = 'rgba(0, 51, 102, ' + CONFIG.marca.opacidadTile + ')';

        var y0 = -CONFIG.marca.altoTile * 0.22;
        ctx.fillText(CONFIG.marca.marca, 0, y0);
        ctx.fillText('Usuario: ' + usuario, 0, y0 + 20);
        if (nombre) ctx.fillText(nombre, 0, y0 + 38);
        ctx.fillText(fecha, 0, y0 + (nombre ? 56 : 38));

        // 7.2 Capa fija no interactiva
        capaMarca = document.createElement('div');
        capaMarca.id = 'sigere-watermark';
        capaMarca.setAttribute('aria-hidden', 'true');
        capaMarca.style.cssText =
            'position:fixed;top:0;left:0;width:100%;height:100%;' +
            'pointer-events:none;z-index:' + CONFIG.marca.zindex + ';' +
            'background-image:url(' + canvas.toDataURL('image/png') + ');' +
            'background-repeat:repeat;opacity:' + CONFIG.marca.opacidadCapa + ';';
        document.body.appendChild(capaMarca);

        registrar('WATERMARK', 'Marca de agua aplicada');
    }

    function regenerarMarcaAgua() {
        if (capaMarca) { capaMarca.remove(); capaMarca = null; }
        crearMarcaAgua();
    }

    /* ══════════════════════════════════════════════════════════════════════
       8. MÓDULO ANTI-CLICKJACKING (frames cross-origin)
       ══════════════════════════════════════════════════════════════════════
       · Mismo origen (p. ej. el wrapper legacy ASP en iframe): se PERMITE.
       · Origen distinto: se intenta salir del frame y, si el sandbox lo
         impide, se muestra un panel de bloqueo SIN destruir document.body
         (la versión antigua hacía body.innerHTML = '...': catastrófico si
         algún navegador/reportería provocaba un falso positivo).
       · El muro definitivo es el servidor: X-Frame-Options / CSP.
       ══════════════════════════════════════════════════════════════════════ */
    function instalarFrames() {
        if (window.top === window.self) return; // no hay frame: nada que hacer

        var mismoOrigen = false;
        try {
            mismoOrigen = (window.top.location.hostname === window.self.location.hostname);
        } catch (e) {
            mismoOrigen = false; // cross-origin: lectura bloqueada
        }
        if (mismoOrigen) return;

        registrar('FRAME_EMBED', 'Página embebida desde otro origen');

        try {
            window.top.location.replace(window.self.location);
            return; // logramos salir del frame
        } catch (e) { /* sandbox lo impide → panel de bloqueo */ }

        var panel = document.createElement('div');
        panel.setAttribute('role', 'alertdialog');
        panel.setAttribute('aria-label', 'Acceso no autorizado');
        panel.style.cssText = 'position:fixed;inset:0;z-index:2147483000;display:flex;' +
            'align-items:center;justify-content:center;background:#0f172a;color:#fff;' +
            'font-family:system-ui,sans-serif;text-align:center;padding:24px;';

        var caja = document.createElement('div');
        var h1 = document.createElement('h1');
        h1.textContent = 'Acceso no autorizado';
        h1.style.cssText = 'color:#ef4444;margin:0 0 12px;';
        var p = document.createElement('p');
        p.textContent = 'Este sitio no puede ser cargado dentro de otro dominio.';
        p.style.margin = '0 0 16px';
        var a = document.createElement('a');
        a.href = window.self.location.href;
        a.textContent = 'Ir al sitio oficial';
        a.style.cssText = 'color:#38bdf8;text-decoration:underline;';

        caja.appendChild(h1);
        caja.appendChild(p);
        caja.appendChild(a);
        panel.appendChild(caja);
        document.documentElement.appendChild(panel);
    }

    /* ══════════════════════════════════════════════════════════════════════
       9. MÓDULO DE DETECCIÓN PASIVA DE DEVTOOLS (opcional, OFF por defecto)
       ══════════════════════════════════════════════════════════════════════
       Heurística de tamaño de ventana: SOLO registra auditoría y emite el
       evento document 'sigere:devtools'. Nada de blur ni bloqueos: la heurística
       falla con zoom, paneles acoplados o teclados virtuales.
       ══════════════════════════════════════════════════════════════════════ */
    var devtoolsAbiertos = false;

    function instalarDevtools() {
        if (typeof setInterval === 'undefined') return;
        setInterval(function () {
            if (!moduloActivo.devtools || !CONFIG.devtools.activo) return;
            var difW = window.outerWidth - window.innerWidth;
            var difH = window.outerHeight - window.innerHeight;
            var umbral = CONFIG.devtools.umbralPx;
            var abierto = (difW > umbral || difH > umbral);

            if (abierto !== devtoolsAbiertos) {
                devtoolsAbiertos = abierto;
                registrar(abierto ? 'DEVTOOLS_OPEN' : 'DEVTOOLS_CLOSE',
                          'Heurística de ventana (difW=' + difW + ', difH=' + difH + ')');
                try {
                    document.dispatchEvent(new CustomEvent('sigere:devtools', { detail: { open: abierto } }));
                } catch (e) { /* navegadores sin CustomEvent */ }
            }
        }, CONFIG.devtools.intervaloMs);
    }

    /* ══════════════════════════════════════════════════════════════════════
       10. MÓDULO DE VISIBILIDAD DE PESTAÑA (auditoría opcional, OFF por defecto)
       ══════════════════════════════════════════════════════════════════════ */
    function instalarVisibilidad() {
        var ultimoRegistro = 0;
        on(document, 'visibilitychange', function () {
            if (!moduloActivo.visibilidad || !CONFIG.visibilidad.activo) return;
            if (!document.hidden) return;
            var ahora = Date.now();
            if (ahora - ultimoRegistro < CONFIG.visibilidad.cooldownSeg * 1000) return;
            ultimoRegistro = ahora;
            registrar('TAB_HIDDEN', 'La pestaña perdió visibilidad');
        });
    }

    /* ══════════════════════════════════════════════════════════════════════
       11. INICIALIZACIÓN (tolerante a fallos: un módulo roto no tumba la app)
       ══════════════════════════════════════════════════════════════════════ */
    function iniciarModulo(nombre, fn) {
        try {
            fn();
            debugLog('módulo iniciado:', nombre);
        } catch (e) {
            // Jamás propagar: la seguridad no puede romper la operación
            try { console.warn('[SigereSecurity] Módulo "' + nombre + '" no pudo iniciarse:', e); } catch (e2) { /* noop */ }
            registrar('INIT_FAIL', 'Módulo ' + nombre + ': ' + (e && e.message ? e.message : 'error'));
        }
    }

    function iniciarProtecciones() {
        if (!document.body) {
            // Script cargado antes de <body>: reintentar al DOMContentLoaded
            document.addEventListener('DOMContentLoaded', iniciarProtecciones, { once: true });
            return;
        }

        iniciarModulo('auditoria',   function () { registrar('SECURITY_INIT', 'Capa de protección v4.0.0 activada'); });
        iniciarModulo('teclado',     instalarTeclado);
        iniciarModulo('portapapeles', instalarPortapapeles);
        iniciarModulo('contexto',    instalarContexto);
        iniciarModulo('imagenes',    instalarImagenes);
        iniciarModulo('marca',       crearMarcaAgua);
        iniciarModulo('frames',      instalarFrames);
        iniciarModulo('devtools',    instalarDevtools);
        iniciarModulo('visibilidad', instalarVisibilidad);

        console.log('%c SIGERE Security v4.0.0 ',
            'color:#0d9488;font-weight:bold;background:#ecfdf5;padding:4px 8px;border-radius:4px;');
        console.log('%cUso interno autorizado. La actividad puede ser auditada.',
            'color:#b45309;font-size:12px;');
    }

    /* ══════════════════════════════════════════════════════════════════════
       12. API PÚBLICA (window.SigereSecurity)
       ══════════════════════════════════════════════════════════════════════ */
    var API = {
        version: '4.0.0',
        config: CONFIG, // solo lectura por convención; usar setModule() en runtime

        /** Registra un evento de auditoría desde el exterior. */
        auditar: function (tipo, detalle) { registrar(tipo, detalle); return true; },

        /** Entradas de auditoría en memoria (copia). */
        auditoria: function () { return registros.slice(); },

        /** Aviso visual (usa el mismo canal que los módulos). */
        avisar: avisar,

        /** Marca de agua: regenerar (p. ej. tras login AJAX). */
        regenerarMarca: regenerarMarcaAgua,

        /** Activa/desactiva un módulo en caliente.
            Módulos: teclado, portapapeles, contexto, imagenes, marca,
                      frames, devtools, auditoria, visibilidad. */
        setModule: function (nombre, activo) {
            if (Object.prototype.hasOwnProperty.call(moduloActivo, nombre)) {
                moduloActivo[nombre] = !!activo;
                if (nombre === 'marca' && !activo && capaMarca) {
                    capaMarca.remove(); capaMarca = null;
                }
                registrar('MODULE_TOGGLE', nombre + '=' + !!activo);
                return true;
            }
            return false;
        },

        /** Elimina todos los listeners, estilos y capas creados (testing). */
        destroy: function () {
            abortables.forEach(function (r) {
                try { r.target.removeEventListener(r.tipo, r.handler, r.opciones); } catch (e) { /* noop */ }
            });
            abortables.length = 0;
            var estilo = document.getElementById('sigere-protect-style');
            if (estilo) estilo.remove();
            document.documentElement.classList.remove('sigere-protect');
            if (capaMarca) { capaMarca.remove(); capaMarca = null; }
            delete window.SigereSecurity;
        }
    };
    window.SigereSecurity = API;

    /* ══════════════════════════════════════════════════════════════════════
       13. ARRANQUE
       El script se carga al final del <body>: normalmente el DOM ya existe.
       Si se carga en <head> (o de forma diferida antes de tiempo) se espera
       al DOMContentLoaded sin romper nada.
       ══════════════════════════════════════════════════════════════════════ */
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', iniciarProtecciones, { once: true });
    } else {
        iniciarProtecciones();
    }

}());
