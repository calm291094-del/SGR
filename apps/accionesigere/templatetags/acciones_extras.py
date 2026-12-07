from django import template
from django.urls import reverse
from django.utils.safestring import mark_safe

register = template.Library()

@register.simple_tag
def celda_anual(valor, mes, codigo_fijo, id_modulo):
    """
    Tag para la tabla Anual por Unidades.
    Genera un enlace si hay valor, o un 0 gris si es cero.
    """
    if not valor or int(valor) == 0:
        return mark_safe('<span class="text-muted">0</span>')
    
    # Construir URL para el reporte mensual
    # Ejemplo: /accionesigere/mensuales/?Mes=1&Ueb=HOL&IdMod=5
    url = reverse('accionesigere:mensuales')
    query_params = f"?Mes={mes}&Ueb={codigo_fijo}&IdMod={id_modulo}"
    
    return mark_safe(
        f'<a href="{url}{query_params}" class="fw-bold text-primary" title="Ver detalles del mes {mes}">{valor}</a>'
    )

@register.simple_tag
def celda_anual_modulo(valor, mes, id_ea, id_modulo):
    """
    Tag para la tabla Anual por Módulos.
    Genera un enlace si hay valor, o un 0 gris si es cero.
    """
    if not valor or int(valor) == 0:
        # Si quisieras hacerlo "simple" sin enlace como intentaste en JS, devuelve esto:
        # return mark_safe('<span class="text-muted">0</span>')
        # Pero el código ASP original usaba enlaces, así que lo dejo con enlace:
        return mark_safe('<span class="text-muted">0</span>')
    
    # Construir URL
    url = reverse('accionesigere:mensuales')
    query_params = f"?Mes={mes}&Ueb={id_ea}&IdMod={id_modulo}"
    
    return mark_safe(
        f'<a href="{url}{query_params}" class="fw-bold text-primary" title="Ver detalles del mes {mes}">{valor}</a>'
    )

@register.simple_tag
def celda_estilo_simple(valor):
    """
    Filtro simple (estilo) sin enlaces, como lo intentaste hacer en JS originalmente.
    """
    if not valor or int(valor) == 0:
        return mark_safe('<span class="text-muted">0</span>')
    return mark_safe(f'<span class="fw-bold text-primary">{valor}</span>')