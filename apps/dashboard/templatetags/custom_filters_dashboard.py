from django import template

# Registrar la librería de filtros
register = template.Library()

@register.filter
def get_item(dictionary, key):
    """
    Permite acceder a un diccionario usando una variable como clave.
    Ejemplo de uso: {{ my_dict|get_item:key_name }}
    """
    # Si el diccionario es None, retornamos string vacío
    if dictionary is None:
        return ""
    
    # Intentamos obtener el valor. Si no existe la clave, retorna vacío.
    return dictionary.get(key, "")

@register.filter
def split_string(value, arg):
    """
    Divide una cadena de texto en una lista.
    Uso: {{ "A,B,C"|split_string:"," }}
    """
    if value is None:
        return []
    return str(value).split(arg)