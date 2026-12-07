from django import template

register = template.Library()

@register.filter
def get_item(dictionary, key):
    """
    Permite acceder a un diccionario usando una variable como clave en el template.
    Uso: {{ mi_diccionario|get_item:nombre_variable }}
    """
    if isinstance(dictionary, dict):
        return dictionary.get(key)
    return None