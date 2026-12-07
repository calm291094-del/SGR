"""
Vistas del módulo de Administración Web.
CRUD completo para Municipios, Circuitos, Herencias y Bloques.

CAMBIOS (revisión de seguridad):
- [FIX C5] Whitelist de `?orden=` en las 4 listas que usaban order_by() con
  el parámetro GET sin validar (municipios, circuitos, herencias, bloqueos):
  cualquier valor inválido provocaba FieldError → error 500.
- [FIX B4] Helper `accion_confirmada()` (decorators) sustituye las 6 copias
  de la lista ['true','1','yes','si','sí'].
- [FIX A7] Guardas en gestión de usuarios: no autodesactivarse, no degradar
  al último admin activo, staff no puede editar cuentas superusuario.
- [FIX A8] igualar_datos: transacción única + bulk_update (antes N saves).
- [FIX M2] historial_auditoria: fechas tz-aware y estadísticas consistentes
  con los filtros aplicados.
- [FIX M3] historial_auditoria y bloqueos con superuser_required.
- [FIX M4] messages.error en los POST inválidos de las vistas de edición
  (antes re-renderizaban en silencio).
- [FIX M7] desbloquear_todos verifica la confirmación ANTES de contar.
- [FIX C2] Los desbloqueos de axes se auditan en AuditoriaAdministracion.
- [FIX B5] Imports sin usar eliminados; imports agrupados al inicio.
- [FIX B6] `total` tomado de paginator.count (evita query duplicado).
"""
import json
import logging
import re
from datetime import datetime, timedelta
from datetime import timezone as dt_timezone
from urllib.parse import urlparse

from axes.models import AccessAttempt
from axes.utils import reset as axes_reset
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.core.exceptions import ValidationError 
from django.core.paginator import Paginator
from django.core.validators import validate_ipv46_address
from django.db import transaction
from django.db.models import Q, Count, Prefetch
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_POST

from .decorators import admin_required, superuser_required, accion_confirmada
from .models import EventoSeguridad
from .forms import (
    MunicipioForm, MunicipioAliasForm, CircuitoForm,
    HerenciaCircuitoForm, BloqueAsignacionForm,
    UsuarioGruposForm, GrupoMasivoForm,
)
from .models import AuditoriaAdministracion, GrupoPerfil
from .signals import registrar_auditoria
from apps.legacy.models import (
    Municipio, MunicipioAlias, Circuito,
    HerenciaCircuito, BloqueAsignacion,
)


logger = logging.getLogger(__name__)

User = get_user_model()


# ═══════════════════════════════════════════════════════════════════
# HELPERS
# ═══════════════════════════════════════════════════════════════════

# [FIX C5] Whitelists de orden. Antes el valor de ?orden= llegaba directo a
# order_by() y cualquier campo inventado lanzaba FieldError (error 500).
ORDENES_MUNICIPIOS = {
    'orden', '-orden', 'nombre_canonico', '-nombre_canonico',
}
ORDENES_CIRCUITOS = {
    'codigo', '-codigo', 'nombre', '-nombre',
    'municipio__nombre_canonico', '-municipio__nombre_canonico',
}
ORDENES_HERENCIAS = {
    'tipo', '-tipo', 'codigo_padre', '-codigo_padre', 'codigo_hijo', '-codigo_hijo',
}
ORDENES_BLOQUEOS = {
    'attempt_time', '-attempt_time', 'username', '-username',
    'failures_since_start', '-failures_since_start',
}


def _orden_seguro(valor, permitidos, defecto):
    """[FIX C5] Devuelve el valor solo si está en la whitelist; si no, el defecto."""
    return valor if valor in permitidos else defecto


def _invalidar_cache_datos():
    """Invalida la caché de datos estáticos para que los cambios se reflejen."""
    cache.delete('ctos_info_data')
    cache.delete('indices_busqueda')
    logger.info("Caché de datos estáticos invalidada")


def _auditar_desbloqueo(request, objetivo, descripcion):
    """[FIX C2] Los desbloqueos de axes son acciones sensibles: quedan en la
    auditoría (modelo='Desbloqueo') además del log de archivos."""
    try:
        AuditoriaAdministracion.objects.create(
            usuario=request.user if request.user.is_authenticated else None,
            username=request.user.username,
            accion='DELETE',
            modelo='Desbloqueo',
            objeto_id=str(objetivo)[:100],
            objeto_nombre=str(descripcion)[:255],
            cambios_despues=json.dumps({
                'objetivo': objetivo,
                'descripcion': descripcion,
                'origen_ip': request.META.get('REMOTE_ADDR'),
            }),
            ip_address=request.META.get('REMOTE_ADDR'),
            user_agent=request.META.get('HTTP_USER_AGENT', ''),
        )
    except Exception:
        logger.exception("No se pudo auditar el desbloqueo: %s", descripcion)


# ═══════════════════════════════════════════════════════════════════
# DASHBOARD PRINCIPAL
# ═══════════════════════════════════════════════════════════════════
@admin_required
def dashboard_admin(request):
    """Dashboard con estadísticas generales del sistema."""
    context = {
        'title': 'Panel de Administración',
        'total_municipios': Municipio.objects.count(),
        'total_circuitos': Circuito.objects.count(),
        'total_herencias': HerenciaCircuito.objects.count(),
        'total_bloques': BloqueAsignacion.objects.count(),
        'circuitos_13kv': Circuito.objects.filter(voltaje='13kV').count(),
        'circuitos_33kv': Circuito.objects.filter(voltaje='33kV').count(),
        'herencias_13a13': HerenciaCircuito.objects.filter(tipo='13a13').count(),
        'herencias_33a13': HerenciaCircuito.objects.filter(tipo='33a13').count(),
    }

    # [Seguridad frontal (b)] Contadores de EventoSeguridad. Aislado en
    # try/except: si la migración aún no se aplicó, el dashboard NO cae.
    try:
        hace_24h = timezone.now() - timedelta(hours=24)
        eventos_24h = EventoSeguridad.objects.filter(fecha_registro__gte=hace_24h)
        context.update({
            'seg_total_eventos': EventoSeguridad.objects.count(),
            'seg_eventos_24h': eventos_24h.count(),
            'seg_usuarios_24h': eventos_24h.values('username').distinct().count(),
            'seg_top_tipos': eventos_24h.values('tipo').annotate(
                total=Count('id')).order_by('-total')[:5],
            'seg_top_usuarios': eventos_24h.values('username').annotate(
                total=Count('id')).order_by('-total')[:5],
        })
    except Exception:
        logger.exception('No se pudieron calcular los contadores de seguridad')
        context.update({
            'seg_total_eventos': 0, 'seg_eventos_24h': 0, 'seg_usuarios_24h': 0,
            'seg_top_tipos': [], 'seg_top_usuarios': [],
        })

    return render(request, 'administracionweb/dashboard.html', context)


# ═══════════════════════════════════════════════════════════════════
# MUNICIPIOS - CRUD COMPLETO
# ═══════════════════════════════════════════════════════════════════
@admin_required
def municipios_lista(request):
    """Lista de municipios con filtros, búsqueda y paginación."""
    query = request.GET.get('q', '').strip()
    # [FIX C5] orden validado contra whitelist
    orden = _orden_seguro(request.GET.get('orden', 'orden'), ORDENES_MUNICIPIOS, 'orden')

    municipios = Municipio.objects.annotate(
        total_alias=Count('alias'),
        total_circuitos=Count('circuitos')
    ).order_by(orden)

    if query:
        municipios = municipios.filter(
            Q(nombre_canonico__icontains=query) |
            Q(alias__valor__icontains=query)
        ).distinct()

    paginator = Paginator(municipios, 20)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'title': 'Gestión de Municipios',
        'page_obj': page_obj,
        'query': query,
        'orden': orden,
        'total': paginator.count,  # [FIX B6] antes: municipios.count() (query extra)
    }
    return render(request, 'administracionweb/municipios.html', context)


@admin_required
def municipio_crear(request):
    """Crear nuevo municipio."""
    if request.method == 'POST':
        form = MunicipioForm(request.POST)
        if form.is_valid():
            municipio = form.save()  # auditoría vía signals [FIX C2]
            _invalidar_cache_datos()
            messages.success(request, f'✅ Municipio "{municipio.nombre_canonico}" creado exitosamente.')
            return redirect('administracionweb:municipios')
        else:
            messages.error(request, '❌ Error: Revise los campos del formulario.')
    else:
        form = MunicipioForm()

    return render(request, 'administracionweb/municipio_form.html', {
        'form': form,
        'title': 'Nuevo Municipio',
        'accion': 'Crear'
    })


@admin_required
def municipio_editar(request, pk):
    """Editar municipio existente."""
    municipio = get_object_or_404(Municipio, pk=pk)

    if request.method == 'POST':
        form = MunicipioForm(request.POST, instance=municipio)
        if form.is_valid():
            form.save()  # auditoría vía signals [FIX C2]
            _invalidar_cache_datos()
            messages.success(request, f'✅ Municipio "{municipio.nombre_canonico}" actualizado.')
            return redirect('administracionweb:municipios')
        else:
            messages.error(request, '❌ Error: Revise los campos del formulario.')
    else:
        form = MunicipioForm(instance=municipio)

    return render(request, 'administracionweb/municipio_form.html', {
        'form': form,
        'municipio': municipio,
        'title': f'Editar Municipio: {municipio.nombre_canonico}',
        'accion': 'Actualizar'
    })


@admin_required
def municipio_eliminar(request, pk):
    """Eliminar municipio con confirmación."""
    municipio = get_object_or_404(Municipio, pk=pk)

    if request.method == 'POST':
        # [FIX B4] helper central en vez de la lista copiada/pegada
        if accion_confirmada(request):
            nombre = municipio.nombre_canonico
            municipio.delete()  # auditoría vía signals [FIX C2]
            _invalidar_cache_datos()
            messages.success(request, f'🗑️ Municipio "{nombre}" eliminado correctamente.')
        else:
            messages.warning(request, '⚠️ Eliminación cancelada.')
        return redirect('administracionweb:municipios')

    return render(request, 'administracionweb/confirmar_eliminar.html', {
        'objeto': municipio,
        'tipo': 'Municipio',
        'redirect_url': 'administracionweb:municipios',
        'mensaje_advertencia': f'¿Está seguro de eliminar el municipio "{municipio.nombre_canonico}"? '
                               f'Esta acción eliminará también todos sus alias y desasociará sus circuitos.'
    })


@admin_required
def municipio_alias_gestionar(request, pk):
    """Gestionar alias de un municipio."""
    municipio = get_object_or_404(Municipio, pk=pk)

    if request.method == 'POST':
        form = MunicipioAliasForm(request.POST)
        if form.is_valid():
            alias = form.save(commit=False)
            alias.municipio = municipio
            alias.save()
            _invalidar_cache_datos()
            messages.success(request, f'✅ Alias "{alias.valor}" agregado.')
            return redirect('administracionweb:municipio_alias', pk=pk)
        else:
            # [FIX M4] antes: re-render en silencio, el usuario no sabía por qué
            messages.error(request, '❌ Error: Revise el tipo y el valor del alias.')
    else:
        form = MunicipioAliasForm()

    aliases = municipio.alias.all().order_by('tipo', 'valor')

    return render(request, 'administracionweb/municipio_alias.html', {
        'municipio': municipio,
        'form': form,
        'aliases': aliases,
        'title': f'Alias de {municipio.nombre_canonico}'
    })


@admin_required
def invalidar_cache(request):
    """Invalidar manualmente la caché del sistema."""
    if request.method == 'POST':
        _invalidar_cache_datos()
        messages.success(request, '🔄 Caché invalidada correctamente. Los cambios ahora están visibles.')
    return redirect('administracionweb:dashboard')


# ═══════════════════════════════════════════════════════════════════
# CIRCUITOS - CRUD COMPLETO
# ═══════════════════════════════════════════════════════════════════
@admin_required
def circuitos_lista(request):
    """Lista de circuitos con filtros avanzados."""
    query = request.GET.get('q', '').strip()
    voltaje = request.GET.get('voltaje', '')
    municipio_id = request.GET.get('municipio', '')
    # [FIX C5] orden validado contra whitelist
    orden = _orden_seguro(request.GET.get('orden', 'codigo'), ORDENES_CIRCUITOS, 'codigo')

    circuitos = Circuito.objects.select_related('municipio').order_by(orden)

    # Filtros
    if query:
        circuitos = circuitos.filter(
            Q(codigo__icontains=query) |
            Q(nombre__icontains=query)
        )
    if voltaje:
        circuitos = circuitos.filter(voltaje=voltaje)
    if municipio_id:
        circuitos = circuitos.filter(municipio_id=municipio_id)

    paginator = Paginator(circuitos, 25)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    # Estadísticas para el sidebar de filtros
    municipios = Municipio.objects.all().order_by('nombre_canonico')

    context = {
        'title': 'Gestión de Circuitos',
        'page_obj': page_obj,
        'query': query,
        'voltaje': voltaje,
        'municipio_id': municipio_id,
        'orden': orden,
        'total': paginator.count,  # [FIX B6]
        'municipios': municipios,
        'total_13kv': Circuito.objects.filter(voltaje='13kV').count(),
        'total_33kv': Circuito.objects.filter(voltaje='33kV').count(),
    }
    return render(request, 'administracionweb/circuitos.html', context)


@admin_required
def circuito_crear(request):
    """Crear nuevo circuito."""
    if request.method == 'POST':
        form = CircuitoForm(request.POST)
        if form.is_valid():
            circuito = form.save()  # auditoría vía signals [FIX C2]
            _invalidar_cache_datos()
            messages.success(request, f'✅ Circuito "{circuito.codigo}" creado exitosamente.')
            return redirect('administracionweb:circuitos')
        else:
            messages.error(request, '❌ Error: Verifique que el código sea único.')
    else:
        form = CircuitoForm()

    return render(request, 'administracionweb/circuito_form.html', {
        'form': form,
        'title': 'Nuevo Circuito',
        'accion': 'Crear'
    })


@admin_required
def circuito_editar(request, pk):
    """Editar circuito existente."""
    circuito = get_object_or_404(Circuito, pk=pk)

    if request.method == 'POST':
        form = CircuitoForm(request.POST, instance=circuito)
        if form.is_valid():
            form.save()  # auditoría vía signals [FIX C2]
            _invalidar_cache_datos()
            messages.success(request, f'✅ Circuito "{circuito.codigo}" actualizado.')
            return redirect('administracionweb:circuitos')
        else:
            # [FIX M4] antes: re-render en silencio
            messages.error(request, '❌ Error: Revise los campos del formulario.')
    else:
        form = CircuitoForm(instance=circuito)

    return render(request, 'administracionweb/circuito_form.html', {
        'form': form,
        'circuito': circuito,
        'title': f'Editar Circuito: {circuito.codigo}',
        'accion': 'Actualizar'
    })


@admin_required
def circuito_eliminar(request, pk):
    """Eliminar circuito con confirmación."""
    circuito = get_object_or_404(Circuito, pk=pk)

    if request.method == 'POST':
        if accion_confirmada(request):  # [FIX B4]
            codigo = circuito.codigo
            circuito.delete()  # auditoría vía signals [FIX C2]
            _invalidar_cache_datos()
            messages.success(request, f'🗑️ Circuito "{codigo}" eliminado.')
        else:
            messages.warning(request, '⚠️ Eliminación cancelada.')
        return redirect('administracionweb:circuitos')

    return render(request, 'administracionweb/confirmar_eliminar.html', {
        'objeto': circuito,
        'tipo': 'Circuito',
        'redirect_url': 'administracionweb:circuitos',
        'mensaje_advertencia': f'¿Está seguro de eliminar el circuito "{circuito.codigo} - {circuito.nombre}"?'
    })


# ═══════════════════════════════════════════════════════════════════
# HERENCIAS - CRUD COMPLETO
# ═══════════════════════════════════════════════════════════════════
@admin_required
def herencias_lista(request):
    """Lista de herencias con filtros."""
    query = request.GET.get('q', '').strip()
    tipo = request.GET.get('tipo', '')
    # [FIX C5] orden validado contra whitelist
    orden = _orden_seguro(request.GET.get('orden', 'tipo'), ORDENES_HERENCIAS, 'tipo')

    herencias = HerenciaCircuito.objects.order_by(orden)

    if query:
        herencias = herencias.filter(
            Q(codigo_padre__icontains=query) |
            Q(codigo_hijo__icontains=query)
        )
    if tipo:
        herencias = herencias.filter(tipo=tipo)

    paginator = Paginator(herencias, 30)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'title': 'Gestión de Herencias de Circuitos',
        'page_obj': page_obj,
        'query': query,
        'tipo': tipo,
        'orden': orden,
        'total': paginator.count,  # [FIX B6]
        'total_13a13': HerenciaCircuito.objects.filter(tipo='13a13').count(),
        'total_33a13': HerenciaCircuito.objects.filter(tipo='33a13').count(),
    }
    return render(request, 'administracionweb/herencias.html', context)


@admin_required
def herencia_crear(request):
    """Crear nueva herencia."""
    if request.method == 'POST':
        form = HerenciaCircuitoForm(request.POST)
        if form.is_valid():
            herencia = form.save()  # auditoría vía signals [FIX C2]
            _invalidar_cache_datos()
            messages.success(
                request,
                f'✅ Herencia creada: {herencia.codigo_padre} → {herencia.codigo_hijo}'
            )
            return redirect('administracionweb:herencias')
        else:
            messages.error(request, '❌ Error: Verifique los datos.')
    else:
        form = HerenciaCircuitoForm()

    return render(request, 'administracionweb/herencia_form.html', {
        'form': form,
        'title': 'Nueva Herencia',
        'accion': 'Crear'
    })


@admin_required
def herencia_editar(request, pk):
    """Editar herencia existente."""
    herencia = get_object_or_404(HerenciaCircuito, pk=pk)

    if request.method == 'POST':
        form = HerenciaCircuitoForm(request.POST, instance=herencia)
        if form.is_valid():
            form.save()  # auditoría vía signals [FIX C2]
            _invalidar_cache_datos()
            messages.success(request, '✅ Herencia actualizada.')
            return redirect('administracionweb:herencias')
        else:
            # [FIX M4] antes: re-render en silencio
            messages.error(request, '❌ Error: Revise los datos de la herencia.')
    else:
        form = HerenciaCircuitoForm(instance=herencia)

    return render(request, 'administracionweb/herencia_form.html', {
        'form': form,
        'herencia': herencia,
        'title': 'Editar Herencia',
        'accion': 'Actualizar'
    })


@admin_required
def herencia_eliminar(request, pk):
    """Eliminar herencia con confirmación."""
    herencia = get_object_or_404(HerenciaCircuito, pk=pk)

    if request.method == 'POST':
        if accion_confirmada(request):  # [FIX B4]
            herencia.delete()  # auditoría vía signals [FIX C2]
            _invalidar_cache_datos()
            messages.success(request, '🗑️ Herencia eliminada.')
        else:
            messages.warning(request, '⚠️ Eliminación cancelada.')
        return redirect('administracionweb:herencias')

    return render(request, 'administracionweb/confirmar_eliminar.html', {
        'objeto': herencia,
        'tipo': 'Herencia',
        'redirect_url': 'administracionweb:herencias',
        'mensaje_advertencia': f'¿Eliminar la herencia {herencia.codigo_padre} → {herencia.codigo_hijo}?'
    })


# ═══════════════════════════════════════════════════════════════════
# BLOQUES - CRUD COMPLETO
# ═══════════════════════════════════════════════════════════════════
@admin_required
def bloques_lista(request):
    """Lista de asignaciones de bloques."""
    query = request.GET.get('q', '').strip()
    bloque = request.GET.get('bloque', '')

    bloques = BloqueAsignacion.objects.order_by('bloque', 'nombre_original')

    if query:
        bloques = bloques.filter(
            Q(nombre_original__icontains=query) |
            Q(codigo__icontains=query)
        )
    if bloque:
        bloques = bloques.filter(bloque=bloque)

    paginator = Paginator(bloques, 30)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    # Obtener bloques únicos para el filtro
    bloques_unicos = (
        BloqueAsignacion.objects
        .values_list('bloque', flat=True)
        .distinct()
        .order_by('bloque')
    )

    context = {
        'title': 'Gestión de Asignaciones de Bloques',
        'page_obj': page_obj,
        'query': query,
        'bloque': bloque,
        'total': paginator.count,  # [FIX B6]
        'bloques_unicos': bloques_unicos,
    }
    return render(request, 'administracionweb/bloques.html', context)


@admin_required
def bloque_crear(request):
    """Crear nueva asignación de bloque."""
    if request.method == 'POST':
        form = BloqueAsignacionForm(request.POST)
        if form.is_valid():
            form.save()  # auditoría vía signals [FIX C2]
            _invalidar_cache_datos()
            messages.success(request, '✅ Asignación de bloque creada.')
            return redirect('administracionweb:bloques')
        else:
            messages.error(request, '❌ Error: Revise los campos del formulario.')
    else:
        form = BloqueAsignacionForm()

    return render(request, 'administracionweb/bloque_form.html', {
        'form': form,
        'title': 'Nueva Asignación de Bloque',
        'accion': 'Crear'
    })


@admin_required
def bloque_editar(request, pk):
    """Editar asignación de bloque."""
    bloque = get_object_or_404(BloqueAsignacion, pk=pk)

    if request.method == 'POST':
        form = BloqueAsignacionForm(request.POST, instance=bloque)
        if form.is_valid():
            form.save()  # auditoría vía signals [FIX C2]
            _invalidar_cache_datos()
            messages.success(request, '✅ Asignación actualizada.')
            return redirect('administracionweb:bloques')
        else:
            # [FIX M4] antes: re-render en silencio
            messages.error(request, '❌ Error: Revise los campos del formulario.')
    else:
        form = BloqueAsignacionForm(instance=bloque)

    return render(request, 'administracionweb/bloque_form.html', {
        'form': form,
        'bloque_obj': bloque,
        'title': 'Editar Asignación',
        'accion': 'Actualizar'
    })


@admin_required
def bloque_eliminar(request, pk):
    """Eliminar asignación de bloque."""
    bloque = get_object_or_404(BloqueAsignacion, pk=pk)

    if request.method == 'POST':
        if accion_confirmada(request):  # [FIX B4]
            bloque.delete()  # auditoría vía signals [FIX C2]
            _invalidar_cache_datos()
            messages.success(request, '🗑️ Asignación eliminada.')
        else:
            messages.warning(request, '⚠️ Eliminación cancelada.')
        return redirect('administracionweb:bloques')

    return render(request, 'administracionweb/confirmar_eliminar.html', {
        'objeto': bloque,
        'tipo': 'Asignación de Bloque',
        'redirect_url': 'administracionweb:bloques',
        'mensaje_advertencia': f'¿Eliminar la asignación "{bloque.nombre_original}"?'
    })


# ═══════════════════════════════════════════════════════════════════
# APIs (para autocompletado AJAX)
# ═══════════════════════════════════════════════════════════════════
@admin_required
def api_municipios(request):
    """API para obtener municipios en formato JSON."""
    municipios = list(Municipio.objects.values('id', 'nombre_canonico'))
    return JsonResponse(municipios, safe=False)


@admin_required
def api_circuitos(request):
    """API para obtener circuitos en formato JSON."""
    query = request.GET.get('q', '')
    circuitos = Circuito.objects.filter(
        Q(codigo__icontains=query) | Q(nombre__icontains=query)
    ).values('id', 'codigo', 'nombre', 'voltaje')[:20]
    return JsonResponse(list(circuitos), safe=False)


# ═══════════════════════════════════════════════════════════════════
# NORMALIZACIÓN DE DATOS
# ═══════════════════════════════════════════════════════════════════
@admin_required
def igualar_datos(request):
    """Vista para normalizar datos y verificar integridad."""
    resultados = None

    if request.method == 'POST':
        accion = request.POST.get('accion')

        if accion == 'normalizar_municipios':
            from apps.ctos_info import get_municipio_normalizado

            mapping = get_municipio_normalizado()
            a_actualizar = []

            # [FIX A8] Una sola transacción + bulk_update. Antes: un save() por
            # circuito (N updates, cada uno reescribiendo TODOS los campos) y
            # sin atomicidad — un fallo a mitad dejaba datos a medio normalizar.
            with transaction.atomic():
                for circ in Circuito.objects.select_related('municipio'):
                    if not circ.municipio:
                        continue
                    objetivo = mapping.get(circ.municipio.nombre_canonico)
                    if objetivo and objetivo != circ.municipio.nombre_canonico:
                        mun_norm, _ = Municipio.objects.get_or_create(
                            nombre_canonico=objetivo
                        )
                        circ.municipio = mun_norm
                        a_actualizar.append(circ)
                Circuito.objects.bulk_update(a_actualizar, ['municipio'])

            normalizados = len(a_actualizar)
            _invalidar_cache_datos()
            messages.success(request, f'✅ {normalizados} circuitos normalizados correctamente.')
            resultados = {'normalizados': normalizados}

        elif accion == 'verificar_integridad':
            from apps.ctos_info import _verificar_integridad_datos
            duplicados = _verificar_integridad_datos()
            resultados = {'duplicados': duplicados}

    return render(request, 'administracionweb/igualar_datos.html', {
        'title': 'Igualar/Normalizar Datos',
        'resultados': resultados
    })


# ═══════════════════════════════════════════════════════════════════
# HISTORIAL DE AUDITORÍA
# ═══════════════════════════════════════════════════════════════════
@superuser_required  # [FIX M3] el detalle de auditoría (usuarios/IPs/cambios)
def historial_auditoria(request):  #      no debe verlo cualquier is_staff
    """
    Vista para mostrar el historial de auditoría del módulo de administración.
    Incluye filtros por usuario, acción, modelo y fecha.
    """
    # Filtros
    usuario_filtro = request.GET.get('usuario', '')
    accion_filtro = request.GET.get('accion', '')
    modelo_filtro = request.GET.get('modelo', '')
    fecha_desde = request.GET.get('fecha_desde', '')
    fecha_hasta = request.GET.get('fecha_hasta', '')
    busqueda = request.GET.get('q', '')

    # QuerySet base
    auditorias = AuditoriaAdministracion.objects.select_related('usuario')

    # Aplicar filtros
    if usuario_filtro:
        auditorias = auditorias.filter(username__icontains=usuario_filtro)

    if accion_filtro:
        auditorias = auditorias.filter(accion=accion_filtro)

    if modelo_filtro:
        auditorias = auditorias.filter(modelo=modelo_filtro)

    if fecha_desde:
        try:
            # [FIX M2] tz-aware: antes datetime.strptime devolvía naive y con
            # USE_TZ=True Django emitía RuntimeWarning y el filtro era ambiguo.
            fecha_desde_dt = timezone.make_aware(
                datetime.strptime(fecha_desde, '%Y-%m-%d')
            )
            auditorias = auditorias.filter(fecha__gte=fecha_desde_dt)
        except ValueError:
            pass

    if fecha_hasta:
        try:
            fecha_hasta_dt = timezone.make_aware(
                datetime.strptime(fecha_hasta, '%Y-%m-%d') + timedelta(days=1)
            )
            auditorias = auditorias.filter(fecha__lt=fecha_hasta_dt)
        except ValueError:
            pass

    if busqueda:
        auditorias = auditorias.filter(
            Q(objeto_nombre__icontains=busqueda) |
            Q(username__icontains=busqueda) |
            Q(objeto_id__icontains=busqueda)
        )

    # [FIX M2] Estadísticas sobre el MISMO queryset filtrado. Antes,
    # usuarios_unicos se calculaba sin filtros y no coincidía con la lista.
    total_registros = auditorias.count()
    total_creaciones = auditorias.filter(accion='CREATE').count()
    total_modificaciones = auditorias.filter(accion='UPDATE').count()
    total_eliminaciones = auditorias.filter(accion='DELETE').count()
    usuarios_unicos = auditorias.values_list('username', flat=True).distinct().count()

    # Paginación
    paginator = Paginator(auditorias, 50)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'title': 'Historial de Auditoría',
        'page_obj': page_obj,
        'total_registros': total_registros,
        'total_creaciones': total_creaciones,
        'total_modificaciones': total_modificaciones,
        'total_eliminaciones': total_eliminaciones,
        'usuarios_unicos': usuarios_unicos,
        'filtros': {
            'usuario': usuario_filtro,
            'accion': accion_filtro,
            'modelo': modelo_filtro,
            'fecha_desde': fecha_desde,
            'fecha_hasta': fecha_hasta,
            'q': busqueda,
        }
    }

    return render(request, 'administracionweb/historial_auditoria.html', context)


# ═══════════════════════════════════════════════════════════════════
# 🚫 GESTIÓN DE BLOQUEOS (django-axes)
# ═══════════════════════════════════════════════════════════════════
# Estas vistas permiten ver los usuarios/IPs bloqueados por intentos
# fallidos de login y desbloquearlos manualmente.
# [FIX M3] Requieren superusuario (antes bastaba is_staff).
# [FIX C2] Todo desbloqueo queda registrado en AuditoriaAdministracion.
# ═══════════════════════════════════════════════════════════════════

@superuser_required
def bloqueos_lista(request):
    """
    Vista para ver todos los usuarios/IPs bloqueados por django-axes.
    Incluye filtros por usuario, IP, y estadísticas generales.
    """
    from django.conf import settings

    # Filtros
    usuario_filtro = request.GET.get('usuario', '').strip()
    ip_filtro = request.GET.get('ip', '').strip()
    solo_activos = request.GET.get('solo_activos', '1') == '1'
    # [FIX C5] orden validado contra whitelist
    orden = _orden_seguro(
        request.GET.get('orden', '-attempt_time'), ORDENES_BLOQUEOS, '-attempt_time'
    )

    # QuerySet base
    intentos = AccessAttempt.objects.all()

    # Aplicar filtros
    if usuario_filtro:
        intentos = intentos.filter(username__icontains=usuario_filtro)
    if ip_filtro:
        intentos = intentos.filter(ip_address__icontains=ip_filtro)
    if solo_activos:
        # Solo los que aún están dentro del periodo de bloqueo
        # Axes considera bloqueado si failures_since_start >= AXES_FAILURE_LIMIT
        limit = getattr(settings, 'AXES_FAILURE_LIMIT', 5)
        intentos = intentos.filter(failures_since_start__gte=limit)

    intentos = intentos.order_by(orden)

    # Paginación
    paginator = Paginator(intentos, 30)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    # ═══════════════════════════════════════════════════════════
    # ESTADÍSTICAS
    # ═══════════════════════════════════════════════════════════
    limit = getattr(settings, 'AXES_FAILURE_LIMIT', 5)
    cooloff = getattr(settings, 'AXES_COOLOFF_TIME', timedelta(minutes=15))

    # Últimas 24 horas
    hace_24h = timezone.now() - timedelta(hours=24)

    total_bloqueados = AccessAttempt.objects.filter(
        failures_since_start__gte=limit
    ).count()

    total_usuarios_unicos = AccessAttempt.objects.filter(
        failures_since_start__gte=limit
    ).values('username').distinct().count()

    total_ips_unicas = AccessAttempt.objects.filter(
        failures_since_start__gte=limit
    ).values('ip_address').distinct().count()

    bloqueados_24h = AccessAttempt.objects.filter(
        failures_since_start__gte=limit,
        attempt_time__gte=hace_24h
    ).count()

    total_historial = AccessAttempt.objects.count()

    # IPs y usuarios con más fallos (Top 5)
    top_ips = AccessAttempt.objects.filter(
        failures_since_start__gte=limit
    ).values('ip_address').annotate(
        total=Count('id')  # [FIX B5] antes: models.Count (import extra)
    ).order_by('-total')[:5]

    top_usuarios = AccessAttempt.objects.filter(
        failures_since_start__gte=limit
    ).values('username').annotate(
        total=Count('id')
    ).order_by('-total')[:5]

    context = {
        'title': 'Usuarios y IPs Bloqueados',
        'page_obj': page_obj,
        'total_bloqueados': total_bloqueados,
        'total_usuarios_unicos': total_usuarios_unicos,
        'total_ips_unicas': total_ips_unicas,
        'bloqueados_24h': bloqueados_24h,
        'total_historial': total_historial,
        'top_ips': top_ips,
        'top_usuarios': top_usuarios,
        'axes_limit': limit,
        'axes_cooloff_minutes': int(cooloff.total_seconds() // 60),
        'filtros': {
            'usuario': usuario_filtro,
            'ip': ip_filtro,
            'solo_activos': solo_activos,
            'orden': orden,
        },
    }

    return render(request, 'administracionweb/bloqueos.html', context)


@superuser_required
@require_POST
def desbloquear_por_usuario(request):
    """Desbloquea TODOS los intentos fallidos de un usuario específico."""
    username = request.POST.get('username', '').strip()

    if not username:
        messages.error(request, '❌ Usuario no especificado.')
        return redirect('administracionweb:bloqueos')

    try:
        count_antes = AccessAttempt.objects.filter(username=username).count()

        if count_antes == 0:
            messages.warning(request, f'⚠️ No había bloqueos para el usuario "{username}".')
        else:
            axes_reset(username=username)
            messages.success(
                request,
                f'✅ Usuario "{username}" desbloqueado correctamente '
                f'({count_antes} registro(s) eliminados).'
            )
            logger.info(
                "Desbloqueo manual de usuario '%s' por %s",
                username, request.user.username
            )
            _auditar_desbloqueo(
                request,
                objetivo=username,
                descripcion=f'Usuario "{username}" ({count_antes} registro(s) eliminados)',
            )
    except Exception as e:
        logger.error("Error desbloqueando usuario %s: %s", username, e)
        messages.error(request, f'❌ Error al desbloquear: {e}')

    return redirect('administracionweb:bloqueos')


@superuser_required
@require_POST
def desbloquear_por_ip(request):
    """Desbloquea TODOS los intentos fallidos desde una IP específica."""
    ip_address = request.POST.get('ip_address', '').strip()

    if not ip_address:
        messages.error(request, '❌ IP no especificada.')
        return redirect('administracionweb:bloqueos')

    try:
        count_antes = AccessAttempt.objects.filter(ip_address=ip_address).count()

        if count_antes == 0:
            messages.warning(request, f'⚠️ No había bloqueos para la IP "{ip_address}".')
        else:
            axes_reset(ip=ip_address)
            messages.success(
                request,
                f'✅ IP "{ip_address}" desbloqueada correctamente '
                f'({count_antes} registro(s) eliminados).'
            )
            logger.info(
                "Desbloqueo manual de IP '%s' por %s",
                ip_address, request.user.username
            )
            _auditar_desbloqueo(
                request,
                objetivo=ip_address,
                descripcion=f'IP "{ip_address}" ({count_antes} registro(s) eliminados)',
            )
    except Exception as e:
        logger.error("Error desbloqueando IP %s: %s", ip_address, e)
        messages.error(request, f'❌ Error al desbloquear: {e}')

    return redirect('administracionweb:bloqueos')


@superuser_required
@require_POST
def desbloquear_por_combinacion(request):
    """Desbloquea un registro específico (combinación usuario + IP)."""
    username = request.POST.get('username', '').strip()
    ip_address = request.POST.get('ip_address', '').strip()

    if not username or not ip_address:
        messages.error(request, '❌ Usuario e IP son obligatorios.')
        return redirect('administracionweb:bloqueos')

    try:
        qs = AccessAttempt.objects.filter(username=username, ip_address=ip_address)
        count = qs.count()

        if count == 0:
            messages.warning(
                request,
                f'⚠️ No se encontró bloqueo para "{username}" desde "{ip_address}".'
            )
        else:
            qs.delete()
            messages.success(
                request,
                f'✅ Desbloqueado: "{username}" desde "{ip_address}" '
                f'({count} registro(s) eliminados).'
            )
            logger.info(
                "Desbloqueo manual de combinación '%s' + '%s' por %s",
                username, ip_address, request.user.username
            )
            _auditar_desbloqueo(
                request,
                objetivo=f'{username}@{ip_address}',
                descripcion=f'"{username}" desde "{ip_address}" ({count} registro(s))',
            )
    except Exception as e:
        logger.error("Error desbloqueando combinación: %s", e)
        messages.error(request, f'❌ Error al desbloquear: {e}')

    return redirect('administracionweb:bloqueos')


@superuser_required
@require_POST
def desbloquear_todos(request):
    """
    Desbloquea TODOS los intentos fallidos del sistema.
    ⚠️ Acción crítica: usar solo cuando sea necesario.
    """
    # [FIX M7] La confirmación se verifica ANTES de contar. Antes se hacían
    # los conteos primero y solo después se comprobaba 'confirmado'.
    if not accion_confirmada(request):  # [FIX B4]
        messages.warning(request, '⚠️ Desbloqueo masivo cancelado.')
        return redirect('administracionweb:bloqueos')

    try:
        count_antes = AccessAttempt.objects.count()

        if count_antes == 0:
            messages.info(request, 'ℹ️ No había bloqueos en el sistema.')
        else:
            axes_reset()  # Sin argumentos = borra todos
            messages.success(
                request,
                f'✅ Desbloqueados TODOS los registros ({count_antes} eliminados).'
            )
            logger.warning(
                "DESBLOQUEO MASIVO de %s registros por %s (%s)",
                count_antes, request.user.username, request.META.get('REMOTE_ADDR')
            )
            _auditar_desbloqueo(
                request,
                objetivo='TODOS',
                descripcion=f'Desbloqueo masivo ({count_antes} registro(s) eliminados)',
            )
    except Exception as e:
        logger.error("Error en desbloqueo masivo: %s", e)
        messages.error(request, f'❌ Error al desbloquear: {e}')

    return redirect('administracionweb:bloqueos')


# ═══════════════════════════════════════════════════════════════════
# 👥 GESTIÓN DE USUARIOS Y GRUPOS
# ═══════════════════════════════════════════════════════════════════

@admin_required
def usuarios_lista(request):
    """
    Lista todos los usuarios con búsqueda, filtros y paginación.
    Muestra: username, nombre, email, grupos, estado, último acceso.
    """
    query = request.GET.get('q', '').strip()
    grupo_filtro = request.GET.get('grupo', '').strip()
    activo_filtro = request.GET.get('activo', '').strip()
    orden = request.GET.get('orden', 'username')

    # Orden seguro (whitelist) — esta vista YA lo hacía bien [FIX C5]
    ordenes_validos = ['username', '-username', 'first_name', 'last_name',
                       'last_login', '-last_login']
    if orden not in ordenes_validos:
        orden = 'username'

    usuarios = User.objects.prefetch_related(
        Prefetch('groups', queryset=Group.objects.order_by('name'))
    ).order_by(orden)

    if query:
        usuarios = usuarios.filter(
            Q(username__icontains=query) |
            Q(first_name__icontains=query) |
            Q(last_name__icontains=query) |
            Q(email__icontains=query)
        )

    if grupo_filtro:
        usuarios = usuarios.filter(groups__name=grupo_filtro)

    if activo_filtro in ('0', '1'):
        usuarios = usuarios.filter(is_active=(activo_filtro == '1'))

    usuarios = usuarios.distinct()

    paginator = Paginator(usuarios, 30)
    page_obj = paginator.get_page(request.GET.get('page'))

    grupos = Group.objects.annotate(
        total_usuarios=Count('user')
    ).order_by('name')

    # Stats
    stats = {
        'total': User.objects.count(),
        'activos': User.objects.filter(is_active=True).count(),
        'staff': User.objects.filter(is_staff=True).count(),
        'sin_grupo': User.objects.filter(groups__isnull=True).count(),
    }

    context = {
        'title': 'Gestión de Usuarios y Grupos',
        'page_obj': page_obj,
        'grupos': grupos,
        'query': query,
        'grupo_filtro': grupo_filtro,
        'activo_filtro': activo_filtro,
        'orden': orden,
        'total': paginator.count,  # [FIX B6]
        'stats': stats,
    }
    return render(request, 'administracionweb/usuarios_lista.html', context)


@admin_required
def usuario_grupos_editar(request, pk):
    """
    Edita los grupos y el estado de un usuario.
    Muestra los módulos que heredará según los grupos marcados.
    """
    usuario = get_object_or_404(User, pk=pk)

    # [FIX A7] Un staff NO superusuario no puede tocar cuentas superusuario:
    # podría reasignar los permisos de un superusuario y escalar/destruir accesos.
    if usuario.is_superuser and not request.user.is_superuser:
        # [Auditoría DENIED] Intento de escalada/borrado sobre una cuenta
        # privilegiada: evidencia para revisión del superusuario.
        registrar_auditoria(
            accion='DENIED', modelo='Usuario', objeto_id=usuario.pk,
            objeto_nombre=usuario.username,
            cambios_despues={
                'motivo': 'edicion_de_superusuario_sin_permiso',
                'intentado_por': request.user.get_username(),
            },
        )
        messages.error(
            request,
            '⛔ Solo un superusuario puede editar la cuenta de otro superusuario.'
        )
        return redirect('administracionweb:usuarios_lista')

    if request.method == 'POST':
        form = UsuarioGruposForm(request.POST, usuario=usuario)
        if form.is_valid():
            # [FIX A7] Guarda 1: no permitir que un admin se quite a sí mismo
            # el estado activo/staff (auto-bloqueo del panel).
            if request.user.pk == usuario.pk and (
                    not form.cleaned_data['is_active'] or not form.cleaned_data['is_staff']):
                # [Auditoría DENIED] El intento de auto-bloqueo también es
                # evidencia de seguridad: queda registrado para revisión.
                registrar_auditoria(
                    accion='DENIED', modelo='Usuario', objeto_id=usuario.pk,
                    objeto_nombre=usuario.username,
                    cambios_despues={
                        'motivo': 'autodesactivacion',
                        'intentado': {
                            'is_active': form.cleaned_data['is_active'],
                            'is_staff': form.cleaned_data['is_staff'],
                        },
                    },
                    campos_modificados=['is_active', 'is_staff'],
                )
                messages.error(
                    request,
                    '⛔ No puedes quitarte a ti mismo el estado activo/staff.'
                )
                return redirect('administracionweb:usuarios_lista')

            # [FIX A7] Guarda 2: no degradar al ÚLTIMO administrador activo.
            if usuario.is_staff and not form.cleaned_data['is_staff']:
                hay_otros_admins = User.objects.filter(
                    is_staff=True, is_active=True
                ).exclude(pk=usuario.pk).exists()
                if not hay_otros_admins:
                    # [Auditoría DENIED] Intento de dejar el sistema sin admins.
                    registrar_auditoria(
                        accion='DENIED', modelo='Usuario', objeto_id=usuario.pk,
                        objeto_nombre=usuario.username,
                        cambios_despues={
                            'motivo': 'ultimo_administrador',
                            'intentado': {'is_staff': False},
                        },
                        campos_modificados=['is_staff'],
                    )
                    messages.error(
                        request,
                        '⛔ No puedes degradar al último administrador activo del sistema.'
                    )
                    return redirect('administracionweb:usuarios_lista')

            # [FIX M8] form.save() registra la auditoría del CAMBIO de permisos
            # (snapshot antes/después de is_active/is_staff/grupos, en forms.py)
            form.save()
            messages.success(
                request,
                f'✅ Permisos actualizados para el usuario "{usuario.username}".'
            )
            return redirect('administracionweb:usuarios_lista')
        else:
            messages.error(request, '❌ Corrige los errores del formulario.')
    else:
        form = UsuarioGruposForm(usuario=usuario)

    # Todos los grupos con su lista de módulos (para mostrar en la UI)
    grupos_con_modulos = []
    for g in Group.objects.order_by('name'):
        try:
            perfil = g.perfil
            modulos = perfil.get_modulos_list()
            activo = perfil.activo
        except Exception:
            modulos = []
            activo = False

        grupos_con_modulos.append({
            'grupo': g,
            'modulos': modulos,
            'activo': activo,
            'asignado': g in usuario.groups.all(),
        })

    # Módulos efectivos del usuario (unión de todos sus grupos activos)
    modulos_efectivos = set()
    for g in usuario.groups.all():
        try:
            perfil = g.perfil
            if perfil.activo:
                modulos_efectivos.update(perfil.get_modulos_list())
        except Exception:
            continue

    # Nombres legibles de los módulos
    dicc_modulos = dict(GrupoPerfil.MODULOS_DISPONIBLES)
    modulos_efectivos_display = [
        dicc_modulos.get(m, m) for m in sorted(modulos_efectivos)
    ]

    context = {
        'title': f'Editar permisos: {usuario.username}',
        'usuario_obj': usuario,
        'form': form,
        'grupos_con_modulos': grupos_con_modulos,
        'modulos_efectivos': modulos_efectivos_display,
    }
    return render(request, 'administracionweb/usuario_grupos_editar.html', context)


@admin_required
def usuarios_accion_masiva(request):
    """
    Aplica un grupo a varios usuarios a la vez.
    La aplicación es atómica y auditada dentro del formulario [FIX M5 / M8].
    """
    if request.method == 'POST':
        form = GrupoMasivoForm(request.POST)
        if form.is_valid():
            contador = form.aplicar()
            grupo = form.cleaned_data['grupo']
            accion = form.cleaned_data['accion']
            verbo = 'agregados a' if accion == 'add' else 'removidos de'
            messages.success(
                request,
                f'✅ {contador} usuario(s) {verbo} al grupo "{grupo.name}".'
            )
            return redirect('administracionweb:usuarios_lista')
        else:
            messages.error(request, '❌ Revisa el formulario de acción masiva.')
    else:
        form = GrupoMasivoForm()

    context = {
        'title': 'Acción masiva sobre usuarios',
        'form': form,
    }
    return render(request, 'administracionweb/usuarios_accion_masiva.html', context)


@admin_required
def usuario_detalle_ajax(request, pk):
    """
    Endpoint JSON para consultar rápido los grupos y módulos de un usuario.
    """
    usuario = get_object_or_404(User, pk=pk)

    modulos = set()
    grupos_info = []
    for g in usuario.groups.all():
        modulos_grupo = []
        activo = False
        try:
            perfil = g.perfil
            modulos_grupo = perfil.get_modulos_list()
            activo = perfil.activo
            if activo:
                modulos.update(modulos_grupo)
        except Exception:
            pass
        grupos_info.append({
            'nombre': g.name,
            'modulos': modulos_grupo,
            'activo': activo,
        })

    data = {
        'id': usuario.pk,
        'username': usuario.username,
        'nombre_completo': usuario.get_full_name() or usuario.username,
        'email': usuario.email,
        'is_active': usuario.is_active,
        'is_staff': usuario.is_staff,
        'is_superuser': usuario.is_superuser,
        'grupos': grupos_info,
        'modulos_efectivos': sorted(modulos),
        'ultimo_acceso': usuario.last_login.strftime('%d/%m/%Y %H:%M') if usuario.last_login else None,
    }
    return JsonResponse(data)


# ═══════════════════════════════════════════════════════════════════
# 🛡️ CONSULTA DE EVENTOS DE SEGURIDAD FRONTAL  (a)
# ═══════════════════════════════════════════════════════════════════
@superuser_required  # [M3] como historial_auditoria: muestra IPs y usuarios
def eventos_seguridad(request):
    """
    Consulta de EventoSeguridad con filtros por tipo, usuario, fechas y
    búsqueda libre. Estadísticas sobre el MISMO queryset filtrado
    (patrón [FIX M2] de historial_auditoria).
    """
    usuario_filtro = request.GET.get('usuario', '').strip()
    tipo_filtro = request.GET.get('tipo', '')
    fecha_desde = request.GET.get('fecha_desde', '')
    fecha_hasta = request.GET.get('fecha_hasta', '')
    busqueda = request.GET.get('q', '').strip()

    eventos = EventoSeguridad.objects.select_related('usuario')

    if usuario_filtro:
        eventos = eventos.filter(username__icontains=usuario_filtro)
    if tipo_filtro:
        eventos = eventos.filter(tipo=tipo_filtro)
    if fecha_desde:
        try:
            eventos = eventos.filter(fecha_evento__gte=timezone.make_aware(
                datetime.strptime(fecha_desde, '%Y-%m-%d')))
        except ValueError:
            pass
    if fecha_hasta:
        try:
            eventos = eventos.filter(fecha_evento__lt=timezone.make_aware(
                datetime.strptime(fecha_hasta, '%Y-%m-%d') + timedelta(days=1)))
        except ValueError:
            pass
    if busqueda:
        eventos = eventos.filter(
            Q(detalle__icontains=busqueda) |
            Q(pagina__icontains=busqueda) |
            Q(username__icontains=busqueda)
        )

    total_eventos = eventos.count()
    hace_24h = timezone.now() - timedelta(hours=24)
    eventos_24h = eventos.filter(fecha_registro__gte=hace_24h).count()
    usuarios_unicos = eventos.values_list('username', flat=True).distinct().count()

    tipos_disponibles = (
        EventoSeguridad.objects.values_list('tipo', flat=True)
        .distinct().order_by('tipo')
    )

    paginator = Paginator(eventos, 50)
    page_obj = paginator.get_page(request.GET.get('page'))

    context = {
        'title': 'Eventos de Seguridad (Capa Frontal)',
        'page_obj': page_obj,
        'total_eventos': total_eventos,
        'eventos_24h': eventos_24h,
        'usuarios_unicos': usuarios_unicos,
        'tipos_disponibles': tipos_disponibles,
        'filtros': {
            'usuario': usuario_filtro, 'tipo': tipo_filtro,
            'fecha_desde': fecha_desde, 'fecha_hasta': fecha_hasta,
            'q': busqueda,
        },
    }
    return render(request, 'administracionweb/eventos_seguridad.html', context)


# ═══════════════════════════════════════════════════════════════════
# ENDPOINT DE AUDITORÍA FRONTAL — POST /seguridad/auditoria/ [FIX M6]
# Recibe los lotes de eventos de capa_seguridad.js con validación
# completa del lado servidor.
# ═══════════════════════════════════════════════════════════════════

# Límites duros (defensa ante clientes maliciosos o buggy)
MAX_BYTES_LOTE = 256 * 1024      # 256 KB de body como máximo
MAX_EVENTOS_LOTE = 200           # coincide con auditoria.maxRegistros del JS
MAX_EVENTOS_POR_MINUTO = 600     # rate limit aproximado por usuario
LONGITUD_TIPO = 50               # coincide con EventoSeguridad.tipo
LONGITUD_DETALLE = 300           # coincide con EventoSeguridad.detalle
LONGITUD_PAGINA = 500            # coincide con EventoSeguridad.pagina

# Formato exigido a cada evento: MAYÚSCULAS, dígitos y guion bajo.
# Se valida el FORMATO y no una lista cerrada para no acoplar las
# versiones del JS y del backend (un tipo nuevo no se pierde).
_RE_TIPO = re.compile(r'^[A-Z][A-Z0-9_]{2,49}$')
# Caracteres de control (incluye U+2028/U+2029, problemáticos en logs/JS):
# se sustituyen por espacio para evitar inyección en visores de logs.
_RE_CONTROL = re.compile(r'[\x00-\x1f\x7f\u2028\u2029]')


def _texto_seguro(valor, longitud_max):
    """Convierte a texto plano seguro: sin caracteres de control, sin
    bordes y recortado. Nunca lanza excepción."""
    if valor is None:
        return ''
    if not isinstance(valor, str):
        valor = str(valor)
    return _RE_CONTROL.sub(' ', valor).strip()[:longitud_max]


def _pagina_valida(valor, host_actual):
    """Solo se guardan URLs de la propia aplicación. Si el navegador envía
    una URL de otro origen (no debería pasar nunca: window.location.href
    es de la página donde corre el JS), se conserva únicamente la ruta."""
    texto = _texto_seguro(valor, LONGITUD_PAGINA)
    if not texto:
        return ''
    try:
        partes = urlparse(texto)
    except ValueError:
        return ''
    if partes.scheme and partes.scheme not in ('http', 'https'):
        return ''
    if partes.netloc and partes.netloc.lower() != str(host_actual).lower():
        return partes.path[:LONGITUD_PAGINA]
    return texto


def _fecha_evento_valida(valor, ahora):
    """Convierte el 'ts' ISO-8601 del cliente en datetime aware confiable.
    new Date().toISOString() del JS siempre envía UTC ('Z'). Si el valor es
    inválido se usa la hora del servidor; si el reloj del cliente va adelantado,
    se acota a 'ahora' para no escribir fechas futuras."""
    if isinstance(valor, str) and valor:
        try:
            fecha = parse_datetime(valor)
        except (TypeError, ValueError):
            fecha = None
        if fecha is not None:
            if timezone.is_naive(fecha):
                # Sin zona horaria explícita: se asume UTC (convención del JS)
                fecha = timezone.make_aware(fecha, dt_timezone.utc)
            return min(fecha, ahora)
    return ahora


def _cliente_ip(request):
    """IP del cliente validada (GenericIPAddressField rechazaría basura).
    OJO: X-Forwarded-For es suplantable; úsalo solo si hay proxy de
    confianza delante. Si no hay proxy, llega REMOTE_ADDR directamente."""
    candidatos = []
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    if xff:
        candidatos.append(xff.split(',')[0].strip())
    candidatos.append(request.META.get('REMOTE_ADDR'))
    for ip in candidatos:
        if ip:
            try:
                validate_ipv46_address(ip)
                return ip
            except ValidationError:
                continue
    return None


def _consumir_cupo_volumen(user_pk, coste):
    """Rate limit por minuto con la caché configurada. Aproximado por
    diseño (carreras de ±1 evento son irrelevantes aquí). Si la caché
    falla, NO bloqueamos la auditoría (es best-effort)."""
    try:
        minuto = timezone.now().strftime('%Y%m%d%H%M')
        clave = f'audseg-{user_pk}-{minuto}'
        actual = cache.get(clave)
        if actual is None:
            # cache.add() es atómico: evita el doble conteo del arranque
            cache.add(clave, coste, 70)
            return coste <= MAX_EVENTOS_POR_MINUTO
        if actual + coste > MAX_EVENTOS_POR_MINUTO:
            return False
        cache.incr(clave, coste)
        return True
    except Exception:
        return True


@login_required
@require_POST
def registrar_eventos_seguridad(request):
    """
    POST /seguridad/auditoria/ — ingesta de lotes de capa_seguridad.js.

    Transportes aceptados (ambos quedan protegidos por CsrfViewMiddleware;
    NO hay csrf_exempt en esta vista):
      a) fetch JSON + header X-CSRFToken          (ruta normal del JS)
      b) sendBeacon urlencoded: 'csrfmiddlewaretoken=...&eventos=...'
         (ruta de respaldo parcheada en el JS — sin cabeceras propias)

    Validaciones aplicadas, en orden:
      1. Solo POST (405) y sesión autenticada (login_required → 302).
      2. CSRF validado por el middleware estándar ANTES de llegar aquí.
      3. Content-Type solo application/json o urlencoded (415).
      4. Tamaño del body ≤ MAX_BYTES_LOTE (413), no vacío (400).
      5. Estructura: {'eventos': [...]} lista no vacía (400).
      6. Máximo MAX_EVENTOS_LOTE eventos por lote (400).
      7. Rate limit por usuario y minuto (429).
      8. Por evento: 'tipo' con formato ^[A-Z][A-Z0-9_]{2,49}$ (se descarta
         el evento inválido, no se rechaza el lote completo), 'detalle' y
         'pagina' saneados, 'pagina' solo del propio origen, 'ts' ISO-8601
         acotado.
      9. El campo 'usuario' del payload se IGNORA: la identidad la decide
         el servidor (request.user). El navegador no acredita identidades.
    """
    # 4) Tamaño antes de parsear: no procesamos basura grande
    try:
        longitud = int(request.META.get('CONTENT_LENGTH') or 0)
    except (TypeError, ValueError):
        longitud = 0
    if longitud > MAX_BYTES_LOTE:
        return JsonResponse({'ok': False, 'error': 'lote_demasiado_grande'}, status=413)
    if longitud <= 0:
        return JsonResponse({'ok': False, 'error': 'body_vacio'}, status=400)

    # 3) Dos transportes, nada más
    tipo_contenido = (request.content_type or '').split(';')[0].strip().lower()
    if tipo_contenido == 'application/json':
        try:
            datos = json.loads(request.body.decode('utf-8'))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return JsonResponse({'ok': False, 'error': 'json_invalido'}, status=400)
    elif tipo_contenido == 'application/x-www-form-urlencoded':
        crudo = request.POST.get('eventos', '')
        try:
            datos = json.loads(crudo)
        except json.JSONDecodeError:
            return JsonResponse({'ok': False, 'error': 'eventos_invalidos'}, status=400)
    else:
        return JsonResponse({'ok': False, 'error': 'content_type_no_soportado'}, status=415)

    # 5) Estructura: se acepta {'eventos': [...]} (formato oficial del JS)
    #    o directamente [...] (tolerancia con versiones antiguas del respaldo)
    if isinstance(datos, dict):
        eventos_crudos = datos.get('eventos')
    elif isinstance(datos, list):
        eventos_crudos = datos
    else:
        eventos_crudos = None
    if not isinstance(eventos_crudos, list) or not eventos_crudos:
        return JsonResponse({'ok': False, 'error': 'eventos_invalidos'}, status=400)

    # 6) Techo por lote (el cliente legítimo nunca supera maxRegistros=200)
    if len(eventos_crudos) > MAX_EVENTOS_LOTE:
        return JsonResponse({'ok': False, 'error': 'demasiados_eventos'}, status=400)

    # 7) Rate limit
    if not _consumir_cupo_volumen(request.user.pk, len(eventos_crudos)):
        return JsonResponse({'ok': False, 'error': 'limite_de_volumen'}, status=429)

    # Contexto del servidor (lo único confiable)
    usuario = request.user
    ahora = timezone.now()
    host_actual = request.get_host()
    ip = _cliente_ip(request)
    user_agent = _texto_seguro(request.META.get('HTTP_USER_AGENT', ''), 500)
    sesion_key = (request.session.session_key or '')[:64]

    # 8) Validación evento a evento: un evento malformado se descarta;
    #    el resto del lote se conserva (los lotes reales son homogéneos,
    #    pero un atacante no debe poder tumbar la ingesta con 1 registro)
    instancias = []
    descartados = 0
    for evento in eventos_crudos:
        if not isinstance(evento, dict):
            descartados += 1
            continue
        tipo = _texto_seguro(evento.get('tipo'), LONGITUD_TIPO)
        if not _RE_TIPO.match(tipo):
            descartados += 1
            continue
        # NOTA [FIX M6]: evento.get('usuario') se ignora a propósito.
        instancias.append(EventoSeguridad(
            usuario=usuario,
            username=usuario.get_username(),
            tipo=tipo,
            detalle=_texto_seguro(evento.get('detalle'), LONGITUD_DETALLE),
            pagina=_pagina_valida(evento.get('pagina'), host_actual),
            fecha_evento=_fecha_evento_valida(evento.get('ts'), ahora),
            sesion_key=sesion_key,
            ip_address=ip,
            user_agent=user_agent,
        ))

    if instancias:
        try:
            with transaction.atomic():
                EventoSeguridad.objects.bulk_create(instancias, batch_size=100)
        except Exception:
            logger.exception('No se pudo persistir el lote de auditoría frontal')
            return JsonResponse({'ok': False, 'error': 'error_de_persistencia'}, status=500)

    return JsonResponse({
        'ok': True,
        'aceptados': len(instancias),
        'descartados': descartados,
    })


# ═══════════════════════════════════════════════════════════════════
# 🛡️ CONSULTA DE EVENTOS DE SEGURIDAD FRONTAL  (a)
# Plantilla gemela de historial_auditoria, para los lotes del
# capa_seguridad.js (intentos de copia/impresión/DevTools...).
# ═══════════════════════════════════════════════════════════════════
@superuser_required  # [M3] como historial_auditoria: muestra IPs y usuarios
def eventos_seguridad(request):
    """
    Consulta de EventoSeguridad con filtros por tipo, usuario, fechas y
    búsqueda libre (detalle/página/username). Estadísticas sobre el MISMO
    queryset filtrado (patrón [FIX M2] de historial_auditoria).
    """
    usuario_filtro = request.GET.get('usuario', '').strip()
    tipo_filtro = request.GET.get('tipo', '')
    fecha_desde = request.GET.get('fecha_desde', '')
    fecha_hasta = request.GET.get('fecha_hasta', '')
    busqueda = request.GET.get('q', '').strip()

    eventos = EventoSeguridad.objects.select_related('usuario')

    if usuario_filtro:
        eventos = eventos.filter(username__icontains=usuario_filtro)

    if tipo_filtro:
        eventos = eventos.filter(tipo=tipo_filtro)

    if fecha_desde:
        try:
            eventos = eventos.filter(fecha_evento__gte=timezone.make_aware(
                datetime.strptime(fecha_desde, '%Y-%m-%d')))
        except ValueError:
            pass

    if fecha_hasta:
        try:
            eventos = eventos.filter(fecha_evento__lt=timezone.make_aware(
                datetime.strptime(fecha_hasta, '%Y-%m-%d') + timedelta(days=1)))
        except ValueError:
            pass

    if busqueda:
        eventos = eventos.filter(
            Q(detalle__icontains=busqueda) |
            Q(pagina__icontains=busqueda) |
            Q(username__icontains=busqueda)
        )

    # Estadísticas sobre el queryset filtrado (coherentes con la lista)
    total_eventos = eventos.count()
    hace_24h = timezone.now() - timedelta(hours=24)
    eventos_24h = eventos.filter(fecha_registro__gte=hace_24h).count()
    usuarios_unicos = eventos.values_list('username', flat=True).distinct().count()

    # Tipos presentes en la BD (el select se llena con lo real, no con la lista fija)
    tipos_disponibles = (
        EventoSeguridad.objects.values_list('tipo', flat=True)
        .distinct().order_by('tipo')
    )

    paginator = Paginator(eventos, 50)
    page_obj = paginator.get_page(request.GET.get('page'))

    context = {
        'title': 'Eventos de Seguridad (Capa Frontal)',
        'page_obj': page_obj,
        'total_eventos': total_eventos,
        'eventos_24h': eventos_24h,
        'usuarios_unicos': usuarios_unicos,
        'tipos_disponibles': tipos_disponibles,
        'filtros': {
            'usuario': usuario_filtro,
            'tipo': tipo_filtro,
            'fecha_desde': fecha_desde,
            'fecha_hasta': fecha_hasta,
            'q': busqueda,
        },
    }
    return render(request, 'administracionweb/eventos_seguridad.html', context)