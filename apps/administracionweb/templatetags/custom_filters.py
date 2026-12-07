from django import template

register = template.Library()

@register.filter(name='get_item')
def get_item(dictionary, key):
    """Permite acceder a un diccionario usando una variable como clave."""
    if dictionary is None:
        return None
    return dictionary.get(key)