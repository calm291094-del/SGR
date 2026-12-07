from django import template

register = template.Library()

@register.filter
def lookup(dictionary, key):
    """
    Permite acceder a un diccionario usando una clave variable en la plantilla.
    Uso: {{ mydict|lookup:keyname }}
    """
    if dictionary is None:
        return ''
    return dictionary.get(key, '')