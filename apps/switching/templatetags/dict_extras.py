# apps/legacy/templatetags/dict_extras.py
"""
Template tags personalizados para manipulación de diccionarios.
Permite acceder a valores de diccionarios usando variables dinámicas.
"""

from django import template

register = template.Library()

@register.filter
def get_item(dictionary, key):
    """
    Obtiene un valor de un diccionario usando una variable como clave.
    
    Uso en template:
        {{ mi_dict|get_item:variable_key }}
    
    Ejemplo:
        {% for col in columns %}
            {{ row|get_item:col }}
        {% endfor %}
    """
    if dictionary is None:
        return None
    
    # Si es un diccionario
    if isinstance(dictionary, dict):
        return dictionary.get(key)
    
    # Si es un objeto (con getattr)
    try:
        return getattr(dictionary, key, None)
    except AttributeError:
        return None
    
    return None


@register.filter
def get_attr(obj, attr):
    """
    Obtiene atributo de un objeto de forma segura.
    """
    if obj is None:
        return None
    
    try:
        return getattr(obj, attr, None)
    except:
        return None


@register.filter
def is_none(value):
    """
    Verifica si un valor es None.
    """
    return value is None


@register.filter
def default_if_empty(value, default=''):
    """
    Retorna default si el valor está vacío o es None.
    """
    if value is None or value == '' or value == '':
        return default
    return value