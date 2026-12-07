/**
 * =============================================================================
 * JAVASCRIPT PRINCIPAL - PROYECTO SIGEDE
 * =============================================================================
 * 
 * Funcionalidades:
 * - Toggle sidebar
 * - Modo oscuro
 * - Utilidades generales
 * - Manejo de formularios
 * - Animaciones
 * 
 * Ubicación: SigeDe/static/js/main.js
 * Se carga automáticamente desde templates/base.html
 */

// ===========================================================================
// INICIALIZACIÓN AL CARGAR DOM
// ===========================================================================

document.addEventListener('DOMContentLoaded', function() {
    console.log('✅ SigeDe System Loaded');
    
    // Inicializar componentes
    initDarkMode();
    initSidebar();
    initTooltips();
    initFormValidation();
});

// ===========================================================================
// MODO OSCURO
// ===========================================================================

function initDarkMode() {
    // Cargar preferencia guardada
    const savedMode = localStorage.getItem('darkMode');
    
    if (savedMode === 'true') {
        document.body.classList.add('dark-mode');
        updateDarkModeIcon(true);
    }
}

function toggleDarkMode() {
    const isDark = document.body.classList.toggle('dark-mode');
    
    // Guardar preferencia
    localStorage.setItem('darkMode', isDark);
    
    // Actualizar icono
    updateDarkModeIcon(isDark);
    
    // Disparar evento personalizado
    window.dispatchEvent(new CustomEvent('darkModeChanged', { detail: isDark }));
}

function updateDarkModeIcon(isDark) {
    const icon = document.getElementById('darkModeIcon');
    if (icon) {
        icon.className = isDark ? 'fas fa-sun' : 'fas fa-moon';
    }
}

// ===========================================================================
// SIDEBAR
// ===========================================================================

function initSidebar() {
    // Recuperar estado guardado
    const sidebarCollapsed = localStorage.getItem('sidebarCollapsed') === 'true';
    
    if (sidebarCollapsed && window.innerWidth > 768) {
        toggleSidebar(false); // Sin animación
    }
}

function toggleSidebar(animate = true) {
    const sidebar = document.getElementById('sidebar');
    const mainWrapper = document.getElementById('mainWrapper');
    
    if (!sidebar || !mainWrapper) return;
    
    const isCollapsed = sidebar.classList.toggle('collapsed');
    mainWrapper.classList.toggle('expanded');
    
    // Guardar estado
    localStorage.setItem('sidebarCollapsed', isCollapsed);
    
    // Disparar evento
    window.dispatchEvent(new CustomEvent('sidebarToggled', { detail: isCollapsed }));
}

// ===========================================================================
// TOOLTIPS (usando Bootstrap o custom)
// ===========================================================================

function initTooltips() {
    // Si usas Bootstrap 5 tooltips
    if (typeof bootstrap !== 'undefined') {
        const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
        tooltipTriggerList.map(function (tooltipTriggerEl) {
            return new bootstrap.Tooltip(tooltipTriggerEl);
        });
    }
}

// ===========================================================================
// VALIDACIÓN DE FORMULARIOS
// ===========================================================================

function initFormValidation() {
    // Agregar validación visual a todos los formularios
    const forms = document.querySelectorAll('form[data-validate]');
    
    forms.forEach(form => {
        form.addEventListener('submit', function(e) {
            if (!validateForm(form)) {
                e.preventDefault();
                e.stopPropagation();
            }
        });
    });
}

function validateForm(form) {
    let isValid = true;
    const inputs = form.querySelectorAll('[required]');
    
    inputs.forEach(input => {
        removeValidationError(input);
        
        if (!input.value.trim()) {
            showValidationError(input, 'Este campo es obligatorio');
            isValid = false;
        } else if (input.type === 'email' && !isValidEmail(input.value)) {
            showValidationError(input, 'Ingrese un email válido');
            isValid = false;
        }
    });
    
    return isValid;
}

function showValidationError(input, message) {
    input.classList.add('is-invalid');
    
    const errorDiv = document.createElement('div');
    errorDiv.className = 'invalid-feedback';
    errorDiv.textContent = message;
    
    input.parentNode.appendChild(errorDiv);
}

function removeValidationError(input) {
    input.classList.remove('is-invalid');
    const feedback = input.parentNode.querySelector('.invalid-feedback');
    if (feedback) feedback.remove();
}

function isValidEmail(email) {
    return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
}

// ===========================================================================
// UTILIDADES GENERALES
// ===========================================================================

/**
 * Mostrar notificación toast
 */
function showToast(message, type = 'info', duration = 3000) {
    const toast = document.createElement('div');
    toast.className = `toast-notification toast-${type}`;
    toast.innerHTML = `
        
        ${message}
    `;
    
    // Estilos inline para el toast
    Object.assign(toast.style, {
        position: 'fixed',
        bottom: '20px',
        right: '20px',
        background: getToastBackground(type),
        color: '#fff',
        padding: '16px 24px',
        borderRadius: '12px',
        boxShadow: '0 10px 30px rgba(0,0,0,0.2)',
        zIndex: '9999',
        display: 'flex',
        alignItems: 'center',
        gap: '12px',
        fontSize: '0.95rem',
        fontWeight: '500',
        animation: 'slideIn 0.3s ease',
        maxWidth: '400px'
    });
    
    document.body.appendChild(toast);
    
    setTimeout(() => {
        toast.style.animation = 'slideOut 0.3s ease forwards';
        setTimeout(() => toast.remove(), 300);
    }, duration);
}

function getToastIcon(type) {
    const icons = {
        success: 'fa-check-circle',
        error: 'fa-times-circle',
        warning: 'fa-exclamation-triangle',
        info: 'fa-info-circle'
    };
    return icons[type] || icons.info;
}

function getToastBackground(type) {
    const colors = {
        success: '#10b981',
        error: '#ef4444',
        warning: '#f59e0b',
        info: '#3b82f6'
    };
    return colors[type] || colors.info;
}

/**
 * Formatear fecha
 */
function formatDate(date, format = 'DD/MM/YYYY') {
    const d = new Date(date);
    const day = String(d.getDate()).padStart(2, '0');
    const month = String(d.getMonth() + 1).padStart(2, '0');
    const year = d.getFullYear();
    
    return format
        .replace('DD', day)
        .replace('MM', month)
        .replace('YYYY', year);
}

/**
 * Copiar al portapapeles
 */
async function copyToClipboard(text) {
    try {
        await navigator.clipboard.writeText(text);
        showToast('¡Copiado al portapapeles!', 'success');
    } catch (err) {
        showToast('Error al copiar', 'error');
    }
}

/**
 * Debounce para búsquedas
 */
function debounce(func, wait) {
    let timeout;
    return function executedFunction(...args) {
        const later = () => {
            clearTimeout(timeout);
            func(...args);
        };
        clearTimeout(timeout);
        timeout = setTimeout(later, wait);
    };
}

/**
 * Confirmar acción (más bonito que confirm())
 */
function confirmAction(message, callback) {
    const modal = document.createElement('div');
    modal.className = 'modal-overlay';
    modal.innerHTML = `
        

            
⚠️

            
Confirmar Acción

            

${message}

            

                


                


            

        

    `;
    
    Object.assign(modal.style, {
        position: 'fixed',
        top: '0',
        left: '0',
        right: '0',
        bottom: '0',
        background: 'rgba(0,0,0,0.5)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: '10000'
    });
    
    document.body.appendChild(modal);
    
    modal.querySelector('.btn-cancel').onclick = () => modal.remove();
    modal.querySelector('.btn-confirm').onclick = () => {
        callback();
        modal.remove();
    };
    
    modal.onclick = (e) => {
        if (e.target === modal) modal.remove();
    };
}

// ===========================================================================
// AJAX HELPERS
// ===========================================================================

async function fetchData(url, options = {}) {
    try {
        const response = await fetch(url, {
            headers: {
                'X-Requested-With': 'XMLHttpRequest',
                ...options.headers
            },
            ...options
        });
        
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        
        return await response.json();
    } catch (error) {
        console.error('Fetch error:', error);
        showToast('Error de conexión', 'error');
        throw error;
    }
}

// ===========================================================================
// EXPORTAR FUNCIONES (para uso global)
// ===========================================================================

window.SigeDe = {
    toggleDarkMode,
    toggleSidebar,
    showToast,
    formatDate,
    copyToClipboard,
    debounce,
    confirmAction,
    fetchData,
    validateForm
};

console.log('🚀 SigeDe JS Functions Ready');