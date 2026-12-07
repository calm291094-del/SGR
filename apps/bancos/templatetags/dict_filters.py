from django import template

register = template.Library()

@register.filter
def get_item(dictionary, key):
    """
    Permite acceder a un valor de un diccionario usando una variable como clave.
    Uso en template: {{ mi_diccionario|get_item:mi_clave }}
    """
    if isinstance(dictionary, dict):
        return dictionary.get(key)
    return None

@register.filter
def length_is(value, arg):
    """
    Filtro alternativo para verificar la longitud (útil para listas o diccionarios).
    Uso en template: {% if mi_lista|length_is:0 %}
    """
    try:
        return len(value) == int(arg)
    except (ValueError, TypeError):
        return False