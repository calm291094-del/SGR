import csv
import logging
import re
import json
import logging
from datetime import datetime, timedelta, date
from collections import defaultdict

from django.shortcuts import render
from django.http import HttpResponse
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.core.mail import get_connection, EmailMultiAlternatives, EmailMessage
from django.template.loader import render_to_string
from django.utils.html import escape
from django.conf import settings
from io import BytesIO  # Para manejar el Excel en memoria

from apps.legacy.db_connections import execute_query

from apps.ctos_info import (
    # Getters
    get_circuitos_13, get_circuitos_33,
    get_mapa_nombres_13, get_mapa_nombres_33,
    get_codigos_circuitos_13, get_herencia_interna,
    get_herencia_manual, get_mapa_municipio,
    get_indices_busqueda, get_orden_municipios,
    get_mapa_bloques, get_circuitos_abiertos_cerrados,
    # Helpers compartidos
    execute_with_retry,
    _identificar_municipio, _sumar_clientes_municipio,
    _obtener_mapa_herencia_inversa, _buscar_en_herencia_inversa,
    _obtener_y_procesar_vinculados, _limpiar_codigo,
    _buscar_clientes_para_codigo, _obtener_mapa_clientes,
    _obtener_mapa_clientes_ap, _obtener_padre_13kv,
    _obtener_clientes_subsistema_v2, _aplicar_herencia_eventos,
    _buscar_nombres_circuitos, _verificar_integridad_datos,
    _get_info_circuito, _filtrar_cerrados_por_malla,
    _filtrar_abiertos_por_malla, _procesar_cerrados_base,
    _emparejar_eventos_para_reporte, get_codigos_33kv,
    _obtener_zona_afectada,
    _obtener_consumo_circuitos,
    # Ahora centralizadas
    _obtener_datos_cuadro_mando,
    _calcular_fecha_reporte,
    _obtener_datos_tiempo_continua,
    _armar_evento_tc,
    _obtener_curva_deficit,
    _obtener_curva_med_instantanea,
    _get_circuitos13_context,
    _get_resumen_apagon_context,
    _get_parte_cd_context,
    _get_parte_diario_context,
    _get_nota_deficit_context,
    _get_nota_deficit_tc_context,
    _obtener_datos_nota_deficit,
    _fmt_hm,
    # Helpers específicos de informes
    _obtener_interrupciones_por_hora,
    _obtener_interrupciones_municipio,
    _obtener_incidencias_redes,
    _obtener_tiu_plan,
    _obtener_potencia_disponible_gea,
    _obtener_potencia_disponible_geb,
    _obtener_consumo_diesel_real,
    _obtener_sin_niquel,
    _obtener_demanda_comportamiento,
    _obtener_kpis_gee,
    _obtener_transformadores_danados,
    _obtener_danos_propiedad,
    _obtener_parques_eolicos,
    _obtener_detalles_afectaciones,
    _detectar_duplicados_criticos,
    _etiqueta_fecha_reporte,
)

logger = logging.getLogger(__name__)


def _parse_fecha(request, default_today=True):
    """
    Extrae 'fecha' de request.GET/POST y devuelve un date.
    Si no viene o es inválida, devuelve hoy (o None si default_today=False).
    """
    fecha_str = request.GET.get('fecha') or request.POST.get('fecha')
    if fecha_str:
        try:
            return datetime.strptime(str(fecha_str), '%Y-%m-%d').date()
        except (ValueError, TypeError):
            pass
    return date.today() if default_today else None


def _parse_modo(request):
    """Extrae 'modo' (diario|general) con default seguro."""
    modo = (request.GET.get('modo') or request.POST.get('modo') or 'diario').strip().lower()
    return modo if modo in ('diario', 'general') else 'diario'


# =========================================================================
# VISTA: EXPORTAR CUADRO DE MANDO A EXCEL
# =========================================================================
@login_required
def exportar_cuadro_mando_excel(request):
    """
    Exporta el Cuadro de Mando a Excel (.xlsx) con formato de tabla,
    siguiendo el mismo estilo visual de exportar_parte_diario_excel.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from datetime import datetime, timedelta, date

    #=====================================================================
    # 1. Fecha y modo
    #=====================================================================
    modo = request.GET.get('modo', 'diario').strip().lower()
    if modo not in ('diario', 'general'):
        modo = 'diario'

    fecha_seleccionada = _parse_fecha(request)
    fecha_reporte = _calcular_fecha_reporte(fecha_seleccionada, modo)
    etiqueta = _etiqueta_fecha_reporte(fecha_seleccionada, modo)

    #=====================================================================
    # 2. Obtener datos
    #=====================================================================
    try:
        data, total, *_ = _obtener_datos_cuadro_mando(
            fecha_reporte.strftime('%Y-%m-%d'), modo=modo
        )
        if not isinstance(data, list):
            data = []
        if not isinstance(total, dict):
            total = {}
    except Exception as e:
        logger.exception('Error exportando Cuadro de Mando a Excel')
        return HttpResponse(
            f"❌ Error al generar el Excel del Cuadro de Mando: {e}",
            status=500
        )

    #=====================================================================
    # 3. Libro de Excel
    #=====================================================================
    wb = Workbook()
    ws = wb.active
    ws.title = 'Cuadro de Mando'

    #=====================================================================
    # 4. Estilos
    #=====================================================================
    header_font = Font(bold=True, color='FFFFFF')
    header_fill = PatternFill(
        start_color='2E5395',
        end_color='2E5395',
        fill_type='solid'
    )

    section_fill = PatternFill(
        start_color='1F3864',
        end_color='1F3864',
        fill_type='solid'
    )

    subtitle_fill = PatternFill(
        start_color='D9E2F3',
        end_color='D9E2F3',
        fill_type='solid'
    )

    total_fill = PatternFill(
        start_color='E7F1FF',
        end_color='E7F1FF',
        fill_type='solid'
    )

    header_alignment = Alignment(
        horizontal='center',
        vertical='center',
        wrap_text=True
    )

    cell_alignment = Alignment(
        horizontal='center',
        vertical='center',
        wrap_text=True
    )

    left_alignment = Alignment(
        horizontal='left',
        vertical='center',
        wrap_text=True
    )

    thin_side = Side(style='thin')

    border = Border(
        left=thin_side,
        right=thin_side,
        top=thin_side,
        bottom=thin_side
    )

    row_num = 1
    max_cols = 8

    #=====================================================================
    # 5. Funciones auxiliares
    #=====================================================================
    def write_title(text, cols=None, fill=None, font=None):
        nonlocal row_num

        cols = cols or max_cols
        fill = fill or section_fill
        font = font or Font(bold=True, color='FFFFFF', size=12)

        ws.merge_cells(
            start_row=row_num,
            start_column=1,
            end_row=row_num,
            end_column=cols
        )

        cell = ws.cell(row=row_num, column=1, value=text)
        cell.font = font
        cell.fill = fill
        cell.alignment = Alignment(horizontal='center', vertical='center')

        row_num += 1

    def write_blank():
        nonlocal row_num
        row_num += 1

    def write_headers(headers):
        nonlocal row_num

        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=row_num, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = border

        row_num += 1

    def write_row(values, bold=False, fill=None, left_first=True):
        nonlocal row_num

        for col, value in enumerate(values, 1):
            cell = ws.cell(row=row_num, column=col)

            if value is None:
                cell.value = ''
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                cell.value = value
            else:
                cell.value = str(value)

            cell.border = border

            if col == 1 and left_first:
                cell.alignment = left_alignment
            else:
                cell.alignment = cell_alignment

            if bold:
                cell.font = Font(bold=True)

            if fill:
                cell.fill = fill

        row_num += 1

    def write_empty_row(cols, text):
        nonlocal row_num

        ws.merge_cells(
            start_row=row_num,
            start_column=1,
            end_row=row_num,
            end_column=cols
        )

        cell = ws.cell(row=row_num, column=1, value=text)
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = border

        row_num += 1

    def write_table(headers, rows, empty_text='Sin datos', left_first=True):
        write_headers(headers)

        if rows:
            for row in rows:
                write_row(row, left_first=left_first)
        else:
            write_empty_row(len(headers), empty_text)

        write_blank()

    #=====================================================================
    # 6. Totales seguros desde la data
    #=====================================================================
    total_pob = sum((row.get('poblacion') or 0) for row in data)
    total_cli = sum((row.get('clientes') or 0) for row in data)
    total_cp = sum((row.get('cp') or 0) for row in data)
    total_circ = sum((row.get('circ') or 0) for row in data)
    total_cli_af = sum((row.get('clientes_afectados') or 0) for row in data)
    total_cir_af = sum((row.get('circuitos_afectados') or 0) for row in data)

    tiempo_total = total.get('tiempo_str', '00:00:00')

    #=====================================================================
    # 7. Cabecera del reporte
    #=====================================================================
    write_title(
        '📊 CUADRO DE MANDO - Circuitos 13kV',
        max_cols,
        section_fill,
        Font(bold=True, size=14, color='FFFFFF')
    )

    write_title(
        f"Fecha: {fecha_reporte.strftime('%d/%m/%Y')} | "
        f"Modo: {'Diario (Ayer)' if modo == 'diario' else 'General'} | "
        f"Usuario: {request.user.username}",
        max_cols,
        subtitle_fill,
        Font(bold=True, size=11, color='1F3864')
    )

    write_title(
        f"Fecha: {fecha_reporte.strftime('%d/%m/%Y')} | "
        f"Modo: {'Diario' if modo == 'diario' else 'General'} | "
        f"Usuario: {request.user.username}",
        max_cols,
        subtitle_fill,
        Font(bold=True, size=11, color='1F3864')
    )

    write_blank()

    #=====================================================================
    # 8. KPIs principales
    #=====================================================================
    write_title('📊 Indicadores Principales')

    write_table(
        [
            'Clientes Afectados',
            'Circuitos Afectados',
            'Promedio Tiempo',
            'Municipios Monitoreados'
        ],
        [
            [
                total_cli_af,
                total_cir_af,
                tiempo_total,
                len(data)
            ]
        ],
        empty_text='Sin indicadores.',
        left_first=False
    )

    #=====================================================================
    # 9. Resumen general por municipio
    #=====================================================================
    write_title('🏙️ Resumen General por Municipio')

    resumen_headers = [
        'Municipio',
        'Población',
        'Clientes',
        'CP',
        'Circ',
        'Clientes Afectados',
        'Circuitos Afectados',
        'Tiempo Prom.'
    ]

    resumen_rows = []

    for row in data:
        resumen_rows.append([
            row.get('municipio', ''),
            row.get('poblacion', 0),
            row.get('clientes', 0),
            row.get('cp', 0),
            row.get('circ', 0),
            row.get('clientes_afectados', 0),
            row.get('circuitos_afectados', 0),
            row.get('tiempo', '00:00:00'),
        ])

    write_headers(resumen_headers)

    if resumen_rows:
        for r in resumen_rows:
            write_row(r, left_first=True)

        write_row(
            [
                'TOTAL PROVINCIA',
                total_pob,
                total_cli,
                total_cp,
                total_circ,
                total_cli_af,
                total_cir_af,
                tiempo_total,
            ],
            bold=True,
            fill=total_fill,
            left_first=True
        )
    else:
        write_empty_row(
            len(resumen_headers),
            'Sin afectaciones registradas para la fecha seleccionada.'
        )

    write_blank()

    #=====================================================================
    # 10. Detalle de circuitos afectados
    #=====================================================================
    write_title('⚡ Detalle de Eventos por Circuito')

    detalle_headers = [
        'Municipio',
        'Código',
        'Nombre del Circuito',
        'Tiempo',
        'Clientes',
        'Estado'
    ]

    detalle_rows = []

    for row in data:
        municipio = row.get('municipio', '')

        if row.get('circuitos_afectados', 0) > 0:
            for det in row.get('lista_estatica_completa', []):
                if det.get('intervalos'):
                    tiempo_seg = det.get('tiempo_seg', 0)

                    if tiempo_seg >= 3600:
                        estado = 'Alto'
                    elif tiempo_seg >= 1800:
                        estado = 'Medio'
                    else:
                        estado = 'Bajo'

                    detalle_rows.append([
                        municipio,
                        det.get('codigo', ''),
                        det.get('nombre', ''),
                        det.get('tiempo_str', ''),
                        det.get('clientes', 0),
                        estado,
                    ])

    write_table(
        detalle_headers,
        detalle_rows,
        empty_text='Sin circuitos afectados.'
    )

    #=====================================================================
    # 11. Detalle de intervalos
    #=====================================================================
    write_title('🕐 Detalle de Intervalos')

    intervalos_headers = [
        'Municipio',
        'Código',
        'Circuito',
        'Inicio',
        'Fin',
        'Duración',
        'Estado',
        'Heredado de'
    ]

    intervalos_rows = []

    for row in data:
        municipio = row.get('municipio', '')

        if row.get('circuitos_afectados', 0) > 0:
            for det in row.get('lista_estatica_completa', []):
                if det.get('intervalos'):

                    for inter in det.get('intervalos', []):

                        inicio_raw = inter.get('inicio_raw')
                        fin_raw = inter.get('fin_raw')

                        inicio_str = (
                            inicio_raw.strftime('%d/%m/%Y %H:%M')
                            if hasattr(inicio_raw, 'strftime')
                            else str(inicio_raw or '')
                        )

                        fin_str = (
                            fin_raw.strftime('%d/%m/%Y %H:%M')
                            if hasattr(fin_raw, 'strftime')
                            else str(fin_raw or '')
                        )

                        if inter.get('estado') == 'Abierto':
                            fin_str = 'Aún abierto'

                        intervalos_rows.append([
                            municipio,
                            det.get('codigo', ''),
                            det.get('nombre', ''),
                            inicio_str,
                            fin_str,
                            inter.get('duracion_str', ''),
                            inter.get('estado', ''),
                            inter.get('heredado_de') or '',
                        ])

    write_table(
        intervalos_headers,
        intervalos_rows,
        empty_text='Sin intervalos registrados.'
    )

    #=====================================================================
    # 12. Ajustes de columnas
    #=====================================================================
    ws.column_dimensions['A'].width = 22
    ws.column_dimensions['B'].width = 14
    ws.column_dimensions['C'].width = 35
    ws.column_dimensions['D'].width = 18
    ws.column_dimensions['E'].width = 14
    ws.column_dimensions['F'].width = 20
    ws.column_dimensions['G'].width = 20
    ws.column_dimensions['H'].width = 20

    #=====================================================================
    # 13. Respuesta Excel
    #=====================================================================
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )

    response['Content-Disposition'] = (
        f'attachment; filename="Cuadro_Mando_'
        f'{fecha_reporte.strftime("%Y%m%d")}_{modo}.xlsx"'
    )

    wb.save(response)

    return response


#=========================================================================
# VISTA: CUADRO DE MANDO
#=========================================================================
@login_required
def cuadro_mando(request):
    """
    Vista principal del Cuadro de Mando para circuitos 13kV.
    Regla de fechas (unificada — ver ctos_info._calcular_fecha_reporte):
    Por defecto la fecha seleccionada es HOY, por lo que modo=diario
    muestra AYER (día cerrado).
    """
    # 1. Validar modo
    modo = request.GET.get('modo', 'diario').strip().lower()
    if modo not in ('diario', 'general'):
        modo = 'diario'

    #=====================================================================
    # 2. Fecha seleccionada / fecha de reporte
    #=====================================================================
    fecha_str = request.GET.get('fecha') or request.POST.get('fecha')
    if fecha_str:
        try:
            fecha_seleccionada = datetime.strptime(fecha_str, '%Y-%m-%d').date()
        except ValueError:
            fecha_seleccionada = date.today()
    else:
        fecha_seleccionada = date.today()

    fecha_reporte = fecha_seleccionada - timedelta(days=1)

    # 3. Fecha real del reporte (aquí está el fix)
    fecha_reporte = _calcular_fecha_reporte(fecha_seleccionada, modo)
    etiqueta = _etiqueta_fecha_reporte(fecha_seleccionada, modo)

    # 4. Valores por defecto
    data = []
    labels = '[]'
    clientes = '[]'
    tiempos = '[]'
    circuitos = '[]'
    error_cuadro = None

    total = {
        'pob': 0, 'cli': 0, 'cp': 0, 'circ': 0, 'cant': 0,
        'cli_af': 0, 'cir_af': 0, 'cant_circuitos_total': 0,
        'tiempo_str': '00:00:00', 'rescatados_nivel5': 0,
        'no_identificados_final': 0, 'etiqueta_fecha': etiqueta,
    }

    # 5. Obtener datos
    try:
        (
            data_obtenida,
            total_obtenido,
            labels_obtenido,
            clientes_obtenido,
            tiempos_obtenido,
            circuitos_obtenido,
        ) = _obtener_datos_cuadro_mando(
            fecha_reporte.strftime('%Y-%m-%d'),
            modo=modo,
        )

        if isinstance(data_obtenida, list):
            data = data_obtenida

        if isinstance(total_obtenido, dict):
            total.update(total_obtenido)

        labels = labels_obtenido if isinstance(labels_obtenido, str) else '[]'
        clientes = clientes_obtenido if isinstance(clientes_obtenido, str) else '[]'
        tiempos = tiempos_obtenido if isinstance(tiempos_obtenido, str) else '[]'
        circuitos = circuitos_obtenido if isinstance(circuitos_obtenido, str) else '[]'
    except Exception:
        logger.exception('Error generando Cuadro de Mando')
        error_cuadro = (
            'No se pudo generar el Cuadro de Mando. '
            'Revisa los logs del servidor.'
        )

    # 6. Detectar duplicados (solo autorizados)
    duplicados_encontrados = []
    usuarios_autorizados = {'root', 'parrainfante', 'carlosl'}

    if request.user.username in usuarios_autorizados:
        try:
            duplicados_obtenidos = _detectar_duplicados_criticos()
            if isinstance(duplicados_obtenidos, list):
                duplicados_encontrados = duplicados_obtenidos
        except Exception:
            logger.exception('Error detectando duplicados')
            duplicados_encontrados = []

    context = {
        'title': 'Cuadro de Mando',
        'modo': modo,
        'fecha_reporte': fecha_reporte,
        'fecha_seleccionada': fecha_seleccionada,
        'etiqueta_fecha': etiqueta,
        'data': data,
        'total': total,
        'chart_labels': labels,
        'chart_clientes': clientes,
        'chart_tiempos': tiempos,
        'chart_circuitos': circuitos,
        'duplicados_bd': duplicados_encontrados,
        'usuario_actual': request.user.username,
        'error_cuadro': error_cuadro,
        'today': date.today(),
    }

    return render(request, 'informes/cuadro_mando.html', context)



#=========================================================================
# VISTA: CIRCUITOS 13 (HTML PRINCIPAL)
#=========================================================================
@login_required
def circuitos13(request):
    """Vista principal HTML."""
    fecha_seleccionada = _parse_fecha(request)
    context = _get_circuitos13_context(fecha_seleccionada)
    return render(request, 'informes/circuitos13.html', context)


#=========================================================================
# VISTA: EXPORTAR CIRCUITOS 13 A EXCEL
#=========================================================================
@login_required
def exportar_circuitos13_excel(request):
    """Exporta el informe de Circuitos 13 a Excel con formato."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    # ⚠️ FIX: `fecha_seleccionada` nunca se definía → NameError en cada llamada
    fecha_seleccionada = _parse_fecha(request)
    context = _get_circuitos13_context(fecha_seleccionada)

    wb = Workbook()
    ws = wb.active
    ws.title = 'Circuitos 13'

    # Estilos
    header_font = Font(bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='2E5395', end_color='2E5395', fill_type='solid')
    section_fill = PatternFill(start_color='1F3864', end_color='1F3864', fill_type='solid')
    subtitle_fill = PatternFill(start_color='D9E2F3', end_color='D9E2F3', fill_type='solid')
    danger_fill = PatternFill(start_color='F8D7DA', end_color='F8D7DA', fill_type='solid')
    success_fill = PatternFill(start_color='D4EDDA', end_color='D4EDDA', fill_type='solid')
    header_alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    cell_alignment = Alignment(horizontal='center', vertical='center')
    left_alignment = Alignment(horizontal='left', vertical='center')
    thin_side = Side(style='thin')
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    row_num = 1
    max_cols = 8

    # Cabecera
    ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=max_cols)
    cell = ws.cell(row=row_num, column=1, value='⚡ INFORME CIRCUITOS 13 - UEB Despacho Eléctrico Holguín')
    cell.font = Font(bold=True, size=14, color='FFFFFF')
    cell.fill = section_fill
    cell.alignment = Alignment(horizontal='center')
    row_num += 1

    ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=max_cols)
    cell = ws.cell(row=row_num, column=1,
                   value=f"Fecha: {context['fecha_seleccionada'].strftime('%d/%m/%Y')} | "
                         f"Total: {context['total']} circuitos | "
                         f"Afectados: {context['total_afectados']}")
    cell.font = Font(bold=True, size=11, color='1F3864')
    cell.fill = subtitle_fill
    cell.alignment = Alignment(horizontal='center')
    row_num += 2

    # Headers
    headers = ['No', 'Circuito', 'Tiempo', 'Municipio', 'Clientes', 'Código', 'Afectados', 'Energizada']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=row_num, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cell.border = border
    row_num += 1

    # Datos
    for item in context['data']:
        values = [
            item['no'], item['circuito'], item['tiempo'] or '---',
            item['municipio'], item['clientes'], item['codigo'],
            item['afectados'], item['energizada']
        ]
        for col, value in enumerate(values, 1):
            cell = ws.cell(row=row_num, column=col, value=value)
            cell.border = border
            cell.alignment = left_alignment if col == 2 else cell_alignment
            if item['afectados'] == 'SI':
                cell.fill = danger_fill
            elif item['afectados'] == 'NO':
                cell.fill = success_fill
        row_num += 1

    # Totales
    row_num += 1
    ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=max_cols)
    cell = ws.cell(row=row_num, column=1,
                   value=f"Total Circuitos: {context['total']} | "
                         f"Afectados: {context['total_afectados']} | "
                         f"Clientes Afectados: {context['total_clientes_afectados']:,}")
    cell.font = Font(bold=True, size=11)
    cell.alignment = Alignment(horizontal='left')

    # Ajustar anchos
    widths = [6, 35, 10, 18, 10, 12, 12, 12]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    # Respuesta
    fecha_file = context['fecha_seleccionada'].strftime('%Y%m%d')
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="Circuitos13_{fecha_file}.xlsx"'
    wb.save(response)
    return response


#=========================================================================
# VISTA: ENVIAR CIRCUITOS 13 POR CORREO
#=========================================================================
@login_required
def enviar_circuitos13_email(request):
    """Envía el informe de Circuitos 13 por correo con Excel adjunto."""
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)

    try:
        data = json.loads(request.body)
        email_user = data.get('email_user', '').strip()
        email_password = data.get('email_password', '').strip()
        destinatarios_raw = data.get('destinatarios', '')
        fecha_payload = data.get('fecha')

        if not email_user or not email_password:
            return JsonResponse({'error': 'Usuario y contraseña son obligatorios'}, status=400)

        if isinstance(destinatarios_raw, str):
            destinatarios = [d.strip() for d in destinatarios_raw.split(',') if d.strip()]
        elif isinstance(destinatarios_raw, list):
            destinatarios = [str(d).strip() for d in destinatarios_raw if str(d).strip()]
        else:
            destinatarios = []

        if not destinatarios:
            if request.user.email:
                destinatarios = [request.user.email]
            else:
                return JsonResponse({'error': 'No hay destinatarios válidos.'}, status=400)

        # ⚠️ FIX: `fecha_seleccionada` nunca se definía → NameError en cada envío.
        # Ahora se toma del payload del modal; si no viene, hoy.
        if fecha_payload:
            try:
                fecha_seleccionada = datetime.strptime(fecha_payload, '%Y-%m-%d').date()
            except (ValueError, TypeError):
                fecha_seleccionada = date.today()
        else:
            fecha_seleccionada = date.today()

        context = _get_circuitos13_context(fecha_seleccionada)

        # Generar Excel en memoria
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from io import BytesIO

        wb = Workbook()
        ws = wb.active
        ws.title = 'Circuitos 13'

        header_font = Font(bold=True, color='FFFFFF')
        header_fill = PatternFill(start_color='2E5395', end_color='2E5395', fill_type='solid')
        border = Border(left=Side(style='thin'), right=Side(style='thin'),
                        top=Side(style='thin'), bottom=Side(style='thin'))

        ws.merge_cells('A1:H1')
        ws['A1'] = f"⚡ Circuitos 13 - {context['fecha_seleccionada'].strftime('%d/%m/%Y')}"
        ws['A1'].font = Font(bold=True, size=12)

        headers = ['No', 'Circuito', 'Tiempo', 'Municipio', 'Clientes', 'Código', 'Afectados', 'Energizada']
        for col, h in enumerate(headers, 1):
            cell = ws.cell(row=3, column=col, value=h)
            cell.font = header_font
            cell.fill = header_fill
            cell.border = border
            cell.alignment = Alignment(horizontal='center')

        for r, item in enumerate(context['data'], 4):
            values = [item['no'], item['circuito'], item['tiempo'] or '---',
                      item['municipio'], item['clientes'], item['codigo'],
                      item['afectados'], item['energizada']]
            for col, val in enumerate(values, 1):
                cell = ws.cell(row=r, column=col, value=val)
                cell.border = border

        excel_buffer = BytesIO()
        wb.save(excel_buffer)
        excel_buffer.seek(0)
        excel_data = excel_buffer.getvalue()
        excel_filename = f"Circuitos13_{context['fecha_seleccionada'].strftime('%Y%m%d')}.xlsx"

        html_content = f"""
        <html><body style="font-family: Arial; color: #333;">
            <h2 style="color: #2E5395;">⚡ Informe Circuitos 13</h2>
            <p><strong>Fecha:</strong> {context['fecha_seleccionada'].strftime('%d/%m/%Y')}</p>
            <p><strong>Total Circuitos:</strong> {context['total']} | 
               <strong style="color:red">Afectados:</strong> {context['total_afectados']} | 
               <strong>Clientes Afectados:</strong> {context['total_clientes_afectados']:,}</p>
            <p>Se adjunta el informe completo en Excel.</p>
            <hr><p style="font-size: 12px; color: #666;">SIGERE - UNE Holguín</p>
        </body></html>
        """

        subject = f"⚡ Circuitos 13 - {context['fecha_seleccionada'].strftime('%d/%m/%Y')}"

        connection = get_connection(
            backend='django.core.mail.backends.smtp.EmailBackend',
            host=settings.EMAIL_HOST,
            port=settings.EMAIL_PORT,
            username=email_user,
            password=email_password,
            use_tls=settings.EMAIL_USE_TLS,
            fail_silently=False,
        )

        email = EmailMessage(
            subject=subject,
            body=html_content,
            from_email=email_user,
            to=destinatarios,
            connection=connection
        )
        email.content_subtype = "html"
        email.attach(excel_filename, excel_data,
                     'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        email.send()

        return JsonResponse({
            'success': True,
            'message': f'Correo enviado correctamente a {", ".join(destinatarios)}'
        })
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Datos JSON inválidos'}, status=400)
    except Exception as e:
        logger.exception('Error enviando Circuitos 13 por correo')
        return JsonResponse({'error': f'Error al enviar: {str(e)}'}, status=500)





# =========================================================================
# VISTAS descargar_cuadro_mando
# =========================================================================
@login_required
def descargar_cuadro_mando(request):
    """Vista para descargar en Excel (CSV)"""
    fecha_seleccionada_str = request.GET.get('fecha')
    if fecha_seleccionada_str:
        try:
            fecha_seleccionada = datetime.strptime(fecha_seleccionada_str, '%Y-%m-%d').date()
        except ValueError:
            fecha_seleccionada = date.today()
    else:
        fecha_seleccionada = date.today()
    
    fecha_reporte = fecha_seleccionada
    data, total, *_ = _obtener_datos_cuadro_mando(fecha_reporte.strftime('%Y-%m-%d'))

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="Cuadro_Mando_{fecha_reporte.strftime("%Y%m%d")}.csv"'
    response.write('\ufeff')

    writer = csv.writer(response, delimiter=';')
    writer.writerow(['Municipios', 'Población', 'CP', 'Circ', 'Clientes', 'Clientes Afectados Ayer', 'Cantidad de Circuitos', 'Circuitos Afectados Ayer', 'Tiempo Ayer'])
    
    for row in data:
        writer.writerow([row['municipio'], row['poblacion'], row['cp'], row['circ'], row['clientes'], row['clientes_afectados'], row['cantidad_circuitos'], row['circuitos_afectados'], row['tiempo']])
        
    writer.writerow(['Total Provincia', total['pob'], total['cant'], total['cant'], total['cli'], total['cli_af'], total['cant'], total['cir_af'], total['tiempo_str']])
    
    # NUEVO: Agregar fila con estadísticas de detección
    writer.writerow([])
    writer.writerow(['ESTADÍSTICAS DE DETECCIÓN'])
    writer.writerow(['Eventos rescatados por Herencia Inversa (Nivel 5)', total['rescatados_nivel5']])
    writer.writerow(['Eventos que quedaron sin identificar', total['no_identificados_final']])
    
    return response


# =========================================================================
# VISTA: Tiempo Continua Ctos 13
# =========================================================================
@login_required
def tiempo_continua_13(request):
    from apps.ctos_info import _calcular_fecha_reporte

    fecha_seleccionada = _parse_fecha(request)
    
    # Si es como el modo general, usamos la fecha seleccionada directamente.
    # (Si usas modo='diario', te mostrará el día anterior).
    fecha_reporte = fecha_seleccionada 

    datos, promedios = _obtener_datos_tiempo_continua(fecha_reporte)
    datos_json = json.dumps(datos, default=str)
    
    from datetime import datetime as dt
    fecha_reporte_dt = dt.combine(fecha_seleccionada, dt.min.time())
    
    context = {
        'title': 'Tiempo Continua Ctos 13',
        'fecha_seleccionada': fecha_reporte_dt,
        'datos': datos,
        'datos_json': datos_json,
        'promedios': promedios,
        'total_registros': promedios['count_general']
    }
    return render(request, 'informes/tiempo_continua_13.html', context)



# =========================================================================
# VISTA: Descargar Tiempo Continua (DOC)
# =========================================================================
@login_required
def descargar_tiempo_continua(request):
    fecha_str = request.GET.get('fecha')
    if fecha_str:
        try:
            fecha_seleccionada = datetime.strptime(fecha_str, '%Y-%m-%d').date()
        except ValueError:
            fecha_seleccionada = date.today() - timedelta(days=1)
    else:
        fecha_seleccionada = date.today() - timedelta(days=1)
        
    datos, promedios = _obtener_datos_tiempo_continua(fecha_seleccionada)
    
    html_content = f"""
    <html xmlns:o='urn:schemas-microsoft-com:office:office' xmlns:w='urn:schemas-microsoft-com:office:word' xmlns='http://www.w3.org/TR/REC-html40'>
    <head>
    <meta charset="utf-8">
    <title>Tiempo Continuo Ctos 13</title>
    <style>
    body {{ font-family: 'Calibri', 'Arial', sans-serif; font-size: 11pt; color: #333; }}
    h2 {{ color: #0d6efd; font-size: 16pt; margin-bottom: 5px; }}
    p {{ font-size: 10pt; color: #666; margin-top: 0; }}
    table {{ border-collapse: collapse; width: 100%; margin-top: 20px; }}
    th {{ background-color: #f8f9fa; border: 1px solid #dee2e6; padding: 10px; text-align: center; font-weight: bold; color: #495057; }}
    td {{ border: 1px solid #dee2e6; padding: 10px; text-align: center; vertical-align: middle; }}
    .footer {{ margin-top: 30px; font-size: 9pt; color: #888; text-align: right; }}
    .cruce {{ color: #d97706; font-size: 9pt; font-weight: bold; }}
    .stats-box {{ background: #f0f0f0; padding: 15px; margin-bottom: 20px; border-radius: 5px; border-left: 4px solid #0d6efd; }}
    </style>
    </head>
    <body>
    <h2>⏱️ Tiempo Continuo Ctos 13</h2>
    <p>Fecha del reporte: {fecha_seleccionada.strftime('%d/%m/%Y')} | Generado por SIGERE</p>
    
    <div class="stats-box">
        <strong>📊 Promedio General:</strong> {promedios['general']} ({promedios['count_general']} eventos)<br>
        <strong>📊 Promedio ≥ 3 horas:</strong> {promedios['3h']} ({promedios['count_3h']} eventos)<br>
        <strong>📊 Promedio ≥ 6 horas:</strong> {promedios['6h']} ({promedios['count_6h']} eventos)
    </div>

    <table>
    <thead>
    <tr>
    <th>Desconectivo</th>
    <th>Circuito</th>
    <th>Hora Abierto</th>
    <th>Hora Cerrado</th>
    <th>Tiempo Continuo</th>
    </tr>
    </thead>
    <tbody>
    """
    if not datos:
        html_content += "<tr><td colspan='5' style='text-align: center; padding: 20px; color: #888;'>No se encontraron registros para esta fecha.</td></tr>"
    else:
        for reg in datos:
            cruce_text = "<br><span class='cruce'>(Cruce de día)</span>" if reg.get('es_cruce') else ""
            hora_cerrado = reg.get('hora_cerrado', '--:--')
            fecha_cerrado = reg.get('fecha_cerrado', '--/--')
            if hora_cerrado == '---':
                hora_cerrado = 'Aún Abierto'
                fecha_cerrado = ''
                
            html_content += f"""
            <tr>
            <td><strong>{reg.get('desconectivo', '---')}</strong></td>
            <td>{reg.get('circuito', '---')}</td>
            <td>{reg.get('hora_abierto', '--:--')}<br><span style='font-size:9pt; color:#666;'>{reg.get('fecha_abierto', '--/--')}</span></td>
            <td>{hora_cerrado}<br><span style='font-size:9pt; color:#666;'>{fecha_cerrado}</span>{cruce_text}</td>
            <td><strong>{reg.get('tiempo_str', '00:00:00')}</strong></td>
            </tr>
            """
            
    html_content += f"""
    </tbody>
    </table>
    <div class="footer">
    Sistema SIGERE - UNE Holguín | Generado automáticamente el {datetime.now().strftime('%d/%m/%Y a las %H:%M')}
    </div>
    </body>
    </html>
    """
    response = HttpResponse(html_content, content_type='application/msword')
    response['Content-Disposition'] = f'attachment; filename="Tiempo_Continua_Ctos13_{fecha_seleccionada.strftime("%Y%m%d")}.doc"'
    return response









# =========================================================================
# VISTA PRINCIPAL: RESUMEN APAGÓN (HTML)
# =========================================================================
@login_required
def resumen_apagon(request):
    context = _get_resumen_apagon_context()
    return render(request, 'informes/resumen_apagon.html', context)

# =========================================================================
# VISTA: EXPORTAR RESUMEN APAGÓN A EXCEL
# =========================================================================
@login_required
def exportar_resumen_apagon_excel(request):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    
    context = _get_resumen_apagon_context()
    data = context['data']
    kpi = context['kpi']
    
    wb = Workbook()
    ws = wb.active
    ws.title = 'Resumen Apagón'
    
    # Estilos
    header_font = Font(bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='2E5395', end_color='2E5395', fill_type='solid')
    danger_fill = PatternFill(start_color='F8D7DA', end_color='F8D7DA', fill_type='solid')
    success_fill = PatternFill(start_color='D4EDDA', end_color='D4EDDA', fill_type='solid')
    border = Border(left=Side(style='thin'), right=Side(style='thin'), top=Side(style='thin'), bottom=Side(style='thin'))
    
    # Cabecera
    ws.merge_cells('A1:I1')
    ws['A1'] = '📊 RESUMEN APAGÓN - UEB Despacho Eléctrico Holguín'
    ws['A1'].font = Font(bold=True, size=14, color='FFFFFF')
    ws['A1'].fill = header_fill
    ws['A1'].alignment = Alignment(horizontal='center')
    
    ws.merge_cells('A2:I2')
    ws['A2'] = f"Generado: {context['fecha_actual']}"
    ws['A2'].alignment = Alignment(horizontal='center')
    
    # Tabla de Datos
    row = 4
    headers = ['Código', 'Interruptor', 'Municipio', 'F. Apertura', 'H. Apertura', 'F. Cierre', 'H. Cierre', 'Duración Apagón', 'Estado', 'Clientes']
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=row, column=col, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.border = border
        cell.alignment = Alignment(horizontal='center')
        
    for r, item in enumerate(data, row + 1):
        values = [
            item['codigo'], item['interruptor'], item['municipio'],
            item['fecha_apertura'], item['hora_apertura'],
            item['fecha_cierre'], item['hora_cierre'],
            item['duracion_str'], item['estado'], item['clientes']
        ]
        for col, val in enumerate(values, 1):
            cell = ws.cell(row=r, column=col, value=val)
            cell.border = border
            if 'Sin Corriente' in str(item['estado']):
                cell.fill = danger_fill
            elif 'Con Corriente' in str(item['estado']):
                cell.fill = success_fill
                
    # Ajustar anchos
    widths = [12, 25, 15, 12, 12, 12, 12, 15, 18, 10]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[chr(64+i)].width = w
        
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename="Resumen_Apagon_{datetime.now().strftime("%Y%m%d_%H%M")}.xlsx"'
    wb.save(response)
    return response

# =========================================================================
# VISTA: ENVIAR RESUMEN APAGÓN POR CORREO
# =========================================================================
@login_required
def enviar_resumen_apagon_email(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)
        
    try:
        data = json.loads(request.body)
        email_user = data.get('email_user', '').strip()
        email_password = data.get('email_password', '').strip()
        destinatarios_raw = data.get('destinatarios', '')
        
        if not email_user or not email_password:
            return JsonResponse({'error': 'Usuario y contraseña son obligatorios'}, status=400)
            
        destinatarios = [d.strip() for d in destinatarios_raw.split(',') if d.strip()]
        if not destinatarios:
            return JsonResponse({'error': 'No hay destinatarios válidos'}, status=400)
            
        context = _get_resumen_apagon_context()
        
        # 1. Generar Excel en memoria para adjuntar
        from openpyxl import Workbook
        from io import BytesIO
        wb = Workbook()
        ws = wb.active
        ws.title = 'Resumen'
        headers = ['Código', 'Interruptor', 'Municipio', 'Apertura', 'Cierre', 'Duración', 'Estado', 'Clientes']
        ws.append(headers)
        for item in context['data']:
            ws.append([
                item['codigo'], item['interruptor'], item['municipio'],
                f"{item['fecha_apertura']} {item['hora_apertura']}",
                f"{item['fecha_cierre']} {item['hora_cierre']}",
                item['duracion_str'], item['estado'], item['clientes']
            ])
            
        excel_buffer = BytesIO()
        wb.save(excel_buffer)
        excel_buffer.seek(0)
        excel_filename = f"Resumen_Apagon_{datetime.now().strftime('%Y%m%d')}.xlsx"
        
        # 2. HTML del Correo
        html_content = f"""
        <html><body style="font-family: Arial; color: #333;">
            <h2 style="color: #2E5395;">⚠️ Resumen Apagón - {context['fecha_actual']}</h2>
            <p><b>Total Circuitos:</b> {context['kpi']['total_circuitos']} | 
               <b style="color:red">Sin Corriente:</b> {context['kpi']['sin_corriente_count']} | 
               <b style="color:green">Con Corriente:</b> {context['kpi']['con_corriente_count']}</p>
            <p><b>Clientes Afectados:</b> {context['kpi']['clientes_sin_corriente']}</p>
            <p>Se adjunta el reporte completo en Excel.</p>
            <hr><p style="font-size: 12px; color: #666;">SIGERE - UNE Holguín</p>
        </body></html>
        """
        
        # 3. Enviar
        connection = get_connection(
            backend='django.core.mail.backends.smtp.EmailBackend',
            host=settings.EMAIL_HOST, port=settings.EMAIL_PORT,
            username=email_user, password=email_password,
            use_tls=settings.EMAIL_USE_TLS, fail_silently=False,
        )
        
        email = EmailMessage(
            subject=f"⚠️ Resumen Apagón - {context['fecha_actual']}",
            body=html_content,
            from_email=email_user,
            to=destinatarios,
            connection=connection
        )
        email.content_subtype = "html"
        email.attach(excel_filename, excel_buffer.getvalue(), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        email.send()
        
        return JsonResponse({'success': True, 'message': f'Correo enviado a {", ".join(destinatarios)}'})
        
    except Exception as e:
        logger.exception('Error enviando Resumen Apagón')
        return JsonResponse({'error': str(e)}, status=500)
    

# =========================================================================
# VISTA PRINCIPAL: PARTE CD (VERSIÓN CON FILTRO DE DURACIÓN > 10 MIN)
# =========================================================================
@login_required
def parte_cd(request):
    """Vista principal HTML del Parte CD."""
    from apps.ctos_info import _calcular_fecha_reporte

    fecha_seleccionada = _parse_fecha(request)
    modo = _parse_modo(request)
    fecha_reporte = _calcular_fecha_reporte(fecha_seleccionada, modo)

    context = _get_parte_cd_context(fecha_reporte, modo=modo)
    return render(request, 'informes/parte_cd.html', context)


# =========================================================================
# VISTA: ENVIAR PARTE CD POR CORREO
# =========================================================================
@login_required
def enviar_parte_cd_email(request):
    """
    Genera el Parte CD y lo envía por correo.
    (Versión reescrita: no depende de HttpResponse.context, que no existe.)
    """
    from django.core.mail import EmailMultiAlternatives
    from django.template.loader import render_to_string
    from django.conf import settings
    from datetime import datetime, date

    if request.method != 'POST':
        return HttpResponse("Método no permitido", status=405)

    # Parsear fecha y modo de POST/GET
    fecha_seleccionada = _parse_fecha(request)
    modo = _parse_modo(request)

    # Contexto directo (sin pasar por parte_cd())
    context = _get_parte_cd_context(fecha_seleccionada, modo=modo)

    # Destinatarios
    destinatarios_str = request.POST.get('destinatarios', '').strip()
    if destinatarios_str:
        destinatarios = [d.strip() for d in destinatarios_str.split(',') if d.strip()]
    else:
        destinatarios = [request.user.email] if request.user.email else []

    if not destinatarios:
        return HttpResponse(
            "⚠️ No hay destinatarios válidos. Configura tu email o especifica destinatarios.",
            status=400,
        )

    html_content = render_to_string('informes/parte_cd_email.html', context)

    target_date = context.get('target_date', date.today())
    etiqueta_modo = context.get('etiqueta_modo', 'Diario')
    asunto = f"📊 Parte CD - {etiqueta_modo} - {target_date.strftime('%d/%m/%Y')}"

    text_content = (
        f"Parte CD del {target_date.strftime('%d/%m/%Y')} ({etiqueta_modo}). "
        f"Abre el correo en un cliente que soporte HTML para ver el reporte completo."
    )

    try:
        email = EmailMultiAlternatives(
            subject=asunto,
            body=text_content,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=destinatarios,
        )
        email.attach_alternative(html_content, "text/html")
        email.send()

        return HttpResponse(f"""
        <div style="font-family: Arial; padding: 30px; text-align: center;">
            <h2 style="color: #10b981;">✅ Correo enviado exitosamente</h2>
            <p>Destinatarios: <strong>{', '.join(destinatarios)}</strong></p>
            <p>Fecha del reporte: <strong>{target_date.strftime('%d/%m/%Y')}</strong></p>
            <p>Modo: <strong>{etiqueta_modo}</strong></p>
            <a href="{request.META.get('HTTP_REFERER', '/')}"
               style="display: inline-block; margin-top: 20px; padding: 10px 20px;
                      background: #2563eb; color: white; text-decoration: none; border-radius: 6px;">
               ← Volver al Parte CD
            </a>
        </div>
        """)
    except Exception as e:
        logger.error(f"Error enviando correo Parte CD: {e}")
        return HttpResponse(f"❌ Error al enviar correo: {str(e)}", status=500)



# =============================================================================
# VISTA: TIEMPO DE AFECTACIÓN Y SERVICIO (MÓDULO INFORMES)
# =============================================================================
@login_required
def tiempo_afectacion_servicio(request):
    """
    Tiempo de Afectación y Servicio por Subestación.
    CORREGIDO: Itera sobre el catálogo único de 13kV para evitar duplicados 
    cuando un circuito hereda de múltiples circuitos de 33kV.
    """
    # ─────────────────────────────────────────────────────────────
    # 1. Fecha + modo
    # ─────────────────────────────────────────────────────────────
    fecha_seleccionada = _parse_fecha(request)
    modo = _parse_modo(request)
    fecha_reporte = _calcular_fecha_reporte(fecha_seleccionada, modo)
    
    target_date_start = datetime.combine(fecha_reporte, datetime.min.time())
    target_date_end = datetime.combine(fecha_reporte, datetime.max.time())
    ahora = datetime.now()

    buscar_desconectivo = request.GET.get('desconectivo', '').strip()

    # ─────────────────────────────────────────────────────────────
    # 2. Mapa de 33kV y relación inversa (Hijo 13kV -> Padres 33kV)
    # ─────────────────────────────────────────────────────────────
    mapa_33 = {
        _limpiar_codigo(c.get('codigo', '')): {
            'codigo': c.get('codigo', ''),
            'nombre': c.get('circuito', ''),
            'municipio': c.get('municipio', ''),
        }
        for c in get_circuitos_33() if c.get('codigo')
    }

    # Diccionario para saber de qué 33kV hereda cada 13kV
    mapa_padres = defaultdict(list)
    for padre_33, hijos_13 in get_herencia_manual().items():
        p_limpio = _limpiar_codigo(padre_33)
        for hijo in hijos_13:
            h_limpio = _limpiar_codigo(hijo)
            mapa_padres[h_limpio].append(p_limpio)

    # ─────────────────────────────────────────────────────────────
    # 3. Construir la lista ÚNICA de filas basándonos en el catálogo 13kV
    # ─────────────────────────────────────────────────────────────
    filas = []
    codigos_interes = set()

    for c13 in get_circuitos_13():
        cod_13 = _limpiar_codigo(c13.get('codigo', ''))
        if not cod_13:
            continue

        # Agregar a códigos para la consulta SQL
        codigos_interes.add(cod_13)
        if cod_13.startswith('H') and len(cod_13) > 1:
            codigos_interes.add(cod_13[1:])
        else:
            codigos_interes.add(f"H{cod_13}")

        # Buscar sus padres 33kV
        padres = mapa_padres.get(cod_13, [])
        subs_33 = []
        nombres_33 = []
        codigos_33 = []

        for p_limpio in padres:
            info_33 = mapa_33.get(p_limpio)
            if info_33:
                if info_33.get('municipio') not in subs_33:
                    subs_33.append(info_33.get('municipio', '—'))
                if info_33.get('nombre') not in nombres_33:
                    nombres_33.append(info_33.get('nombre', '—'))
                if info_33.get('codigo') not in codigos_33:
                    codigos_33.append(info_33.get('codigo', p_limpio))
            
            # Agregar padres al SQL
            codigos_interes.add(p_limpio)
            if p_limpio.startswith('H') and len(p_limpio) > 1:
                codigos_interes.add(p_limpio[1:])
            else:
                codigos_interes.add(f"H{p_limpio}")

        filas.append({
            'subestacion': ", ".join(subs_33) if subs_33 else '—',
            'nombre_33': ", ".join(nombres_33) if nombres_33 else '—',
            'circuito_33': ", ".join(codigos_33) if codigos_33 else '—',
            'circuito_13': c13.get('codigo', ''),
            'circuito_p': c13.get('circuito', '—'),
        })

    # Ordenar para que salgan agrupados por Subestación (como antes)
    filas.sort(key=lambda x: (x['subestacion'], x['nombre_33'], x['circuito_13']))

    # ─────────────────────────────────────────────────────────────
    # 4. Eventos de manipulaciones (Optimizado)
    # ─────────────────────────────────────────────────────────────
    eventos_manipulaciones = {}
    ids_bloques_relevantes = set()
    
    try:
        query_start = (fecha_reporte - timedelta(days=7)).strftime('%Y-%m-%d')
        query_end = (fecha_reporte + timedelta(days=1)).strftime('%Y-%m-%d')
        
        if codigos_interes:
            codigos_sql = ",".join([f"'{c}'" for c in codigos_interes])
            filtro_in = f"AND m.Desconectivo IN ({codigos_sql})"
        else:
            filtro_in = ""

        query_manip = f"""
            SELECT m.Desconectivo, m.HoraFecha, m.Accion, m.Anulada, b.Id_Bloque
            FROM dbo.BloquesManip b WITH (NOLOCK)
            INNER JOIN dbo.manipulaciones m WITH (NOLOCK) ON b.Id_Bloque = m.Id_Bloque
            WHERE b.Tipo = 13
              AND m.Accion IN (1, 2)
              AND (m.Anulada IS NULL OR m.Anulada = 0)
              AND m.Desconectivo NOT LIKE 'MB%%'
              {filtro_in}
              AND CAST(m.HoraFecha AS DATE) >= '{query_start}'
              AND CAST(m.HoraFecha AS DATE) <= '{query_end}'
            ORDER BY m.Desconectivo, m.HoraFecha ASC
        """
        for row in (execute_query('sigere', query_manip) or []):
            desc = _limpiar_codigo(row.get('Desconectivo', ''))
            if desc:
                eventos_manipulaciones.setdefault(desc, []).append(row)
                if row.get('Id_Bloque'):
                    ids_bloques_relevantes.add(row['Id_Bloque'])
    except Exception as e:
        logger.error(f"Error manipulaciones: {e}")

    # ─────────────────────────────────────────────────────────────
    # 5. Bloques excluidos (Optimizado y CORREGIDO)
    # ─────────────────────────────────────────────────────────────
    bloques_excluidos = set()
    if ids_bloques_relevantes:
        try:
            bloques_str = ",".join(f"'{b}'" for b in ids_bloques_relevantes)
            q = f"""
                SELECT DISTINCT Id_Bloque
                FROM dbo.LineasSwitching WITH (NOLOCK)
                WHERE Id_Bloque IN ({bloques_str})
                  AND Relevador IN ('Bloqueo', 'Comprobado')
            """
            for r in (execute_query('sigere', q) or []):
                if r.get('Id_Bloque'):
                    bloques_excluidos.add(r['Id_Bloque'])
        except Exception as e:
            logger.error(f"Error LineasSwitching: {e}")

    def _debe_excluir(desc, anulada, id_bloque):
        desc_limpio = _limpiar_codigo(desc)
        if len(desc_limpio) >= 2 and desc_limpio[1] == 'B':
            return True
        if anulada and str(anulada).lower() in ('true', '1', 'yes'):
            return True
        if id_bloque and id_bloque in bloques_excluidos:
            return True
        return False

    # ─────────────────────────────────────────────────────────────
    # 6. Función de cálculo de tiempo (Lógica Parte CD)
    # ─────────────────────────────────────────────────────────────
    eventos_manipulaciones = _aplicar_herencia_eventos(eventos_manipulaciones)

    def _calcular_tiempo(codigo_13):
        cod_limpio = _limpiar_codigo(codigo_13)
        evs = eventos_manipulaciones.get(cod_limpio, [])
        
        evs_validos = [ev for ev in evs if not _debe_excluir(ev.get('Desconectivo'), ev.get('Anulada'), ev.get('Id_Bloque'))]
        if not evs_validos:
            return '00:00:00', '24:00:00', 0, 86400

        bloques = defaultdict(list)
        for ev in evs_validos:
            bl = ev.get('Id_Bloque')
            clave = f"{bl}__{cod_limpio}" if bl is not None else f"__sb__{cod_limpio}"
            bloques[clave].append(ev)

        intervalos = []
        for evs_bloque in bloques.values():
            evs_ord = sorted(evs_bloque, key=lambda x: x.get('HoraFecha') or datetime.min)
            ultima_ap = None
            for ev in evs_ord:
                ac = int(ev.get('Accion', 0))
                hf = ev.get('HoraFecha')
                if not isinstance(hf, datetime):
                    continue
                
                if ac == 1:
                    ultima_ap = hf
                elif ac == 2 and ultima_ap is not None:
                    if hf > ultima_ap:
                        intervalos.append((ultima_ap, hf))
                    ultima_ap = None
            
            if ultima_ap is not None:
                intervalos.append((ultima_ap, None))

        validos_dia = []
        for ini, fin in intervalos:
            start_calc = max(ini, target_date_start)
            if fin:
                end_calc = min(fin, target_date_end)
            else:
                end_calc = min(ahora, target_date_end) if target_date_start.date() == ahora.date() else target_date_end
            
            if end_calc > start_calc:
                validos_dia.append((start_calc, end_calc))

        if not validos_dia:
            return '00:00:00', '24:00:00', 0, 86400

        validos_dia.sort(key=lambda x: x[0])
        unidos = [validos_dia[0]]
        for ini, fin in validos_dia[1:]:
            prev_ini, prev_fin = unidos[-1]
            if ini <= prev_fin:
                unidos[-1] = (prev_ini, max(prev_fin, fin))
            else:
                unidos.append((ini, fin))

        seg_afect = sum((fin - ini).total_seconds() for ini, fin in unidos)
        seg_afect = min(seg_afect, 86400)
        seg_serv = 86400 - seg_afect

        def fmt(s):
            h, m, ss = int(s // 3600), int((s % 3600) // 60), int(s % 60)
            return f"{h:02d}:{m:02d}:{ss:02d}"

        return fmt(seg_afect), fmt(seg_serv), seg_afect, seg_serv

    # ─────────────────────────────────────────────────────────────
    # 7. Construir tabla final
    # ─────────────────────────────────────────────────────────────
    tabla_final = []
    total_afect = 0
    total_serv = 0
    sub_anterior = None
    nombre_33_anterior = None

    for fila in filas:
        if buscar_desconectivo:
            if (buscar_desconectivo.upper() not in fila['circuito_13'].upper()
                    and buscar_desconectivo.upper() not in fila['circuito_33'].upper()
                    and buscar_desconectivo.upper() not in fila['circuito_p'].upper()):
                continue

        t_afect, t_serv, seg_af, seg_se = _calcular_tiempo(fila['circuito_13'])

        mostrar_sub = (fila['subestacion'] != sub_anterior)
        mostrar_n33 = (fila['nombre_33'] != nombre_33_anterior) if fila['nombre_33'] else False

        tabla_final.append({
            'subestacion': fila['subestacion'] if mostrar_sub else '',
            'nombre_33': fila['nombre_33'] if mostrar_n33 else '',
            'circuito_33': fila['circuito_33'],
            'circuito_13': fila['circuito_13'],
            'circuito_p': fila['circuito_p'],
            'tiempo_afectacion': t_afect,
            'tiempo_servicio': t_serv,
            'afect_seg': seg_af,
            'serv_seg': seg_se,
            'tiene_afectacion': seg_af > 0,
        })
        
        sub_anterior = fila['subestacion']
        nombre_33_anterior = fila['nombre_33']
        total_afect += seg_af
        total_serv += seg_se

    def fmt(s):
        return f"{int(s // 3600):02d}:{int((s % 3600) // 60):02d}:{int(s % 60):02d}"

    n = len(tabla_final)
    con_afect = sum(1 for r in tabla_final if r['tiene_afectacion'])

    context = {
        'title': 'Tiempo de Afectación y Servicio',
        'modo': modo,
        'fecha_seleccionada': fecha_reporte,
        'buscar_desconectivo': buscar_desconectivo,
        'data': tabla_final,
        'total_registros': n,
        'circuitos_con_afectacion': con_afect,
        'circuitos_sin_afectacion': n - con_afect,
        'porcentaje_afectacion': round(con_afect / n * 100, 1) if n else 0,
        'total_afectacion': fmt(total_afect),
        'total_servicio': fmt(total_serv),
        'promedio_afectacion': fmt(int(total_afect / con_afect)) if con_afect else '00:00:00',
        'promedio_servicio': fmt(int(total_serv / n)) if n else '00:00:00',
    }
    return render(request, 'informes/tiempo_afectacion_servicio.html', context)





# =============================================================================
# VISTA: EXPORTAR TIEMPO AFECTACIÓN Y SERVICIO A WORD
# =============================================================================
@login_required
def exportar_tiempo_afectacion_word(request):
    """
    Genera un documento Word (.doc) con el informe de Tiempo de Afectación y Servicio.
    Replica EXACTAMENTE la lógica de tiempo_afectacion_servicio.
    """
    from datetime import datetime, timedelta, date
    import re
    from apps.informes.datos_estaticos import DATOS_SUBESTACIONES
       
    # =========================================================================
    # 2. PARÁMETROS DEL REQUEST
    # =========================================================================
    fecha_str = request.GET.get('fecha')
    buscar_desconectivo = request.GET.get('desconectivo', '').strip()
    
    if fecha_str:
        try:
            fecha_seleccionada = datetime.strptime(fecha_str, '%Y-%m-%d').date()
        except ValueError:
            fecha_seleccionada = date.today()
    else:
        fecha_seleccionada = date.today()
    
    target_date_start = datetime.combine(fecha_seleccionada, datetime.min.time())
    target_date_end = datetime.combine(fecha_seleccionada, datetime.max.time())
    
    # =========================================================================
    # 3. OBTENER EVENTOS DE MANIPULACIONES (MISMA LÓGICA QUE tiempo_afectacion_servicio)
    # =========================================================================
    eventos_manipulaciones = {}
    
    try:
        query_start = (fecha_seleccionada - timedelta(days=7)).strftime('%Y-%m-%d')
        query_end = (fecha_seleccionada + timedelta(days=1)).strftime('%Y-%m-%d')
        
        query_manip = f"""
            SELECT 
                m.Desconectivo, 
                m.HoraFecha, 
                m.Accion,
                m.Anulada,
                b.Id_Bloque
            FROM dbo.BloquesManip b WITH (NOLOCK)
            INNER JOIN dbo.manipulaciones m WITH (NOLOCK) ON b.Id_Bloque = m.Id_Bloque
            WHERE b.Tipo = 13
            AND m.Accion IN (1, 2)
            AND CAST(m.HoraFecha AS DATE) >= '{query_start}'
            AND CAST(m.HoraFecha AS DATE) <= '{query_end}'
            AND (m.Anulada IS NULL OR m.Anulada = 0)
            ORDER BY m.Desconectivo, m.HoraFecha ASC
        """
        
        res_manip = execute_query('sigere', query_manip)
        
        for row in res_manip:
            desc = str(row.get('Desconectivo', '')).strip().upper()
            if desc:
                if desc not in eventos_manipulaciones:
                    eventos_manipulaciones[desc] = []
                eventos_manipulaciones[desc].append(row)
                
    except Exception as e:
        logger.error(f"Error obteniendo manipulaciones: {e}")
    
    # =========================================================================
    # 4. OBTENER DATOS DE LINEAS SWITCHING
    # =========================================================================
    bloques_excluidos = set()
    
    try:
        query_switching = """
            SELECT DISTINCT Id_Bloque
            FROM dbo.LineasSwitching WITH (NOLOCK)
            WHERE Relevador IN ('Bloqueo', 'Comprobado')
        """
        res_switching = execute_query('sigere', query_switching)
        
        for row in res_switching:
            id_bloque = row.get('Id_Bloque')
            if id_bloque:
                bloques_excluidos.add(id_bloque)
                
    except Exception as e:
        logger.error(f"Error obteniendo LineasSwitching: {e}")
    
    # =========================================================================
    # 5. FUNCIONES AUXILIARES (COPIADAS DE tiempo_afectacion_servicio)
    # =========================================================================
    def _debe_excluir(desconectivo, anulada, id_bloque):
        desc_limpio = _limpiar_codigo(desconectivo)
        if len(desc_limpio) >= 2 and desc_limpio[1] == 'B':
            return True
        if anulada and str(anulada).lower() in ('true', '1', 'yes'):
            return True
        if id_bloque and id_bloque in bloques_excluidos:
            return True
        return False
    
    def _calcular_tiempo_circuito(circuito_13, circuito_33):
        circuitos_a_buscar = set()
        if circuito_13:
            circuitos_a_buscar.add(_limpiar_codigo(circuito_13))
        if circuito_33:
            circuitos_a_buscar.add(_limpiar_codigo(circuito_33))
        
        eventos_validos = []
        for circ in circuitos_a_buscar:
            if circ in eventos_manipulaciones:
                for ev in eventos_manipulaciones[circ]:
                    if not _debe_excluir(ev.get('Desconectivo'), ev.get('Anulada'), ev.get('Id_Bloque')):
                        eventos_validos.append(ev)
        
        if not eventos_validos:
            return '00:00:00', '24:00:00', 0, 86400
        
        eventos_validos.sort(key=lambda x: x.get('HoraFecha'))
        tiempo_afectacion_seg = 0
        pila_abiertos = []
        
        for ev in eventos_validos:
            accion = int(ev.get('Accion', 0))
            hora = ev.get('HoraFecha')
            
            if not isinstance(hora, datetime):
                try:
                    hora = datetime.strptime(str(hora), '%Y-%m-%d %H:%M:%S.%f')
                except:
                    try:
                        hora = datetime.strptime(str(hora), '%Y-%m-%d %H:%M:%S')
                    except:
                        continue
            
            if accion == 1:
                pila_abiertos.append(hora)
            elif accion == 2 and pila_abiertos:
                inicio = pila_abiertos.pop()
                inicio_calc = max(inicio, target_date_start)
                fin_calc = min(hora, target_date_end)
                if fin_calc > inicio_calc:
                    duracion = (fin_calc - inicio_calc).total_seconds()
                    tiempo_afectacion_seg += int(duracion)
        
        while pila_abiertos:
            inicio = pila_abiertos.pop()
            if inicio <= target_date_end:
                inicio_calc = max(inicio, target_date_start)
                fin_calc = target_date_end
                if fin_calc > inicio_calc:
                    duracion = (fin_calc - inicio_calc).total_seconds()
                    tiempo_afectacion_seg += int(duracion)
        
        tiempo_afectacion_seg = min(tiempo_afectacion_seg, 86400)
        tiempo_servicio_seg = 86400 - tiempo_afectacion_seg
        
        def format_hms(segundos):
            h = int(segundos // 3600)
            m = int((segundos % 3600) // 60)
            s = int(segundos % 60)
            return f"{h:02d}:{m:02d}:{s:02d}"
        
        return (
            format_hms(tiempo_afectacion_seg),
            format_hms(tiempo_servicio_seg),
            tiempo_afectacion_seg,
            tiempo_servicio_seg
        )
    
    # =========================================================================
    # 6. CONSTRUIR TABLA FINAL (MISMA LÓGICA)
    # =========================================================================
    tabla_final = []
    total_afectacion_seg = 0
    total_servicio_seg = 0
    subestacion_anterior = None
    nombre_33_anterior = None
    
    for item in DATOS_SUBESTACIONES:
        if buscar_desconectivo:
            if (buscar_desconectivo.upper() not in item['circuito_13'].upper() and
                buscar_desconectivo.upper() not in item['circuito_33'].upper() and
                buscar_desconectivo.upper() not in item['circuito_p'].upper()):
                continue
        
        tiempo_afectacion, tiempo_servicio, afect_seg, serv_seg = _calcular_tiempo_circuito(
            item['circuito_13'],
            item['circuito_33']
        )
        
        mostrar_subestacion = (item['subestacion'] != subestacion_anterior)
        mostrar_nombre_33 = (item['nombre_33'] != nombre_33_anterior) if item['nombre_33'] else False
        
        tabla_final.append({
            'subestacion': item['subestacion'] if mostrar_subestacion else '',
            'nombre_33': item['nombre_33'] if mostrar_nombre_33 else '',
            'circuito_33': item['circuito_33'],
            'circuito_13': item['circuito_13'],
            'circuito_p': item['circuito_p'],
            'tiempo_afectacion': tiempo_afectacion,
            'tiempo_servicio': tiempo_servicio,
            'afect_seg': afect_seg,
            'serv_seg': serv_seg,
            'tiene_afectacion': afect_seg > 0,
        })
        
        subestacion_anterior = item['subestacion']
        nombre_33_anterior = item['nombre_33']
        total_afectacion_seg += afect_seg
        total_servicio_seg += serv_seg
    
    # =========================================================================
    # 7. CALCULAR ESTADÍSTICAS
    # =========================================================================
    def format_hms(segundos):
        h = int(segundos // 3600)
        m = int((segundos % 3600) // 60)
        s = int(segundos % 60)
        return f"{h:02d}:{m:02d}:{s:02d}"
    
    total_registros = len(tabla_final)
    circuitos_con_afectacion = sum(1 for item in tabla_final if item['tiene_afectacion'])
    promedio_afectacion = total_afectacion_seg / total_registros if total_registros > 0 else 0
    promedio_servicio = total_servicio_seg / total_registros if total_registros > 0 else 0
    
    # =========================================================================
    # 8. GENERAR HTML PARA WORD
    # =========================================================================
    html_content = f"""
    <html xmlns:o='urn:schemas-microsoft-com:office:office'
          xmlns:w='urn:schemas-microsoft-com:office:word'
          xmlns='http://www.w3.org/TR/REC-html40'>
    <head>
        <meta charset="utf-8">
        <title>Tiempo de Afectación y Servicio</title>
        <style>
            body {{ font-family: 'Calibri', 'Arial', sans-serif; font-size: 11pt; color: #333; margin: 2cm; }}
            h1 {{ color: #6366f1; font-size: 20pt; border-bottom: 3px solid #6366f1; padding-bottom: 10px; margin-bottom: 20px; }}
            h2 {{ color: #4f46e5; font-size: 14pt; margin-top: 20px; margin-bottom: 10px; }}
            .header-info {{ background: #eef2ff; padding: 15px; border-left: 4px solid #6366f1; margin-bottom: 20px; }}
            .stats-box {{ background: #f8fafc; padding: 15px; margin: 15px 0; border-radius: 5px; border: 1px solid #e2e8f0; }}
            table {{ border-collapse: collapse; width: 100%; margin-top: 20px; font-size: 10pt; }}
            th {{ background-color: #6366f1; color: white; padding: 10px; text-align: center; font-weight: bold; border: 1px solid #4f46e5; }}
            td {{ border: 1px solid #e2e8f0; padding: 8px; text-align: center; vertical-align: middle; }}
            .afectado {{ background-color: #fee2e2; color: #991b1b; font-weight: bold; }}
            .ok {{ background-color: #d1fae5; color: #065f46; }}
            .footer {{ margin-top: 30px; font-size: 9pt; color: #888; text-align: right; border-top: 1px solid #e2e8f0; padding-top: 10px; }}
        </style>
    </head>
    <body>
        <h1>⏱️ Tiempo de Afectación y Servicio</h1>
        
        <div class="header-info">
            <strong>Fecha del reporte:</strong> {fecha_seleccionada.strftime('%d/%m/%Y')}<br>
            <strong>Generado por:</strong> SIGERE - UNE Holguín<br>
            <strong>Fecha de generación:</strong> {datetime.now().strftime('%d/%m/%Y a las %H:%M')}
        </div>

        <div class="stats-box">
            <h2>📊 Estadísticas</h2>
            <table style="width: 60%; margin: 10px 0;">
                <tr>
                    <td style="background: #eef2ff; font-weight: bold;">Total Circuitos:</td>
                    <td style="font-size: 14pt; color: #6366f1; font-weight: bold;">{total_registros}</td>
                </tr>
                <tr>
                    <td style="background: #fee2e2; font-weight: bold;">Con Afectación:</td>
                    <td style="font-size: 14pt; color: #dc2626; font-weight: bold;">{circuitos_con_afectacion}</td>
                </tr>
                <tr>
                    <td style="background: #fef3c7; font-weight: bold;">Promedio Afectación:</td>
                    <td style="font-size: 14pt; color: #d97706; font-weight: bold;">{format_hms(int(promedio_afectacion))}</td>
                </tr>
                <tr>
                    <td style="background: #d1fae5; font-weight: bold;">Promedio Servicio:</td>
                    <td style="font-size: 14pt; color: #059669; font-weight: bold;">{format_hms(int(promedio_servicio))}</td>
                </tr>
            </table>
        </div>

        <h2>📋 Detalle por Subestación y Circuito</h2>
        <p style="font-size: 10pt; color: #666;">{total_registros} registros</p>
        
        <table>
        <thead>
        <tr>
            <th>Subestación</th>
            <th>Nombre 33</th>
            <th>Circuito 33</th>
            <th>Circuito 13</th>
            <th>Circuito P</th>
            <th>Tiempo Afectación</th>
            <th>Tiempo con Servicio</th>
            <th>Estado</th>
        </tr>
        </thead>
        <tbody>
    """
    
    # Agregar filas de datos
    if not tabla_final:
        html_content += """
        <tr>
            <td colspan='8' style='text-align: center; padding: 20px; color: #888;'>
                No se encontraron registros para esta fecha.
            </td>
        </tr>
        """
    else:
        for item in tabla_final:
            clase_fila = 'afectado' if item.get('tiene_afectacion') else 'ok'
            estado = 'Afectado' if item.get('tiene_afectacion') else 'OK'
            
            html_content += f"""
            <tr class="{clase_fila}">
                <td style="text-align: left; font-weight: bold;">{item.get('subestacion', '')}</td>
                <td>{item.get('nombre_33', '')}</td>
                <td>{item.get('circuito_33', '')}</td>
                <td>{item.get('circuito_13', '—')}</td>
                <td style="text-align: left;">{item.get('circuito_p', '—')}</td>
                <td style="font-weight: bold;">{item.get('tiempo_afectacion', '00:00:00')}</td>
                <td style="font-weight: bold;">{item.get('tiempo_servicio', '24:00:00')}</td>
                <td>{estado}</td>
            </tr>
            """
    
    html_content += f"""
        </tbody>
        <tfoot>
            <tr style="background-color: #e0e7ff; font-weight: bold;">
                <td colspan="5" style="text-align: right; font-size: 12pt;">TOTALES:</td>
                <td style="font-size: 12pt;">{format_hms(total_afectacion_seg)}</td>
                <td style="font-size: 12pt;">{format_hms(total_servicio_seg)}</td>
                <td></td>
            </tr>
        </tfoot>
        </table>
        
        <div class="footer">
            <p>Sistema SIGERE - UNE Holguín | Informe generado automáticamente</p>
            <p>Total de circuitos: {total_registros} | Con afectación: {circuitos_con_afectacion} | 
               Tiempo total afectación: {format_hms(total_afectacion_seg)}</p>
        </div>
    </body>
    </html>
    """
    
    # =========================================================================
    # 9. CREAR RESPUESTA HTTP
    # =========================================================================
    response = HttpResponse(html_content, content_type='application/msword')
    response['Content-Disposition'] = f'attachment; filename="Tiempo_Afectacion_Servicio_{fecha_seleccionada.strftime("%Y%m%d")}.doc"'
    
    return response











# =========================================================================
# VISTA: PARTE DIARIO (WEB) - VERSIÓN COMPLETA
# =========================================================================
@login_required
def parte_diario(request):
    """
    Genera el Parte Diario.

    Regla unificada:
      - modo=diario (default) → reporta el DÍA ANTERIOR
      - modo=general          → reporta el día seleccionado
    """
    from apps.ctos_info import _calcular_fecha_reporte

    fecha_seleccionada = _parse_fecha(request)
    modo = _parse_modo(request)
    fecha_reporte = _calcular_fecha_reporte(fecha_seleccionada, modo)

    context = _get_parte_diario_context(fecha_reporte, user=request.user)
    context['modo'] = modo
    context['fecha_seleccionada'] = fecha_seleccionada
    return render(request, 'informes/parte_diario.html', context)


# =========================================================================
# VISTA: EXPORTAR PARTE DIARIO A WORD
# =========================================================================
@login_required
def exportar_parte_diario_word(request):
    """
    Genera un documento Word (.doc) con el Parte Diario completo.
    Usa HTML válido con tablas. No depende de una plantilla Markdown.
    """
    from django.utils.html import escape

    # =========================================================================
    # 1. Fecha seleccionada
    # =========================================================================
    fecha_seleccionada = _parse_fecha(request)
    modo = _parse_modo(request)
    fecha_reporte = _calcular_fecha_reporte(fecha_seleccionada, modo)
    context = _get_parte_diario_context(fecha_reporte, user=request.user)

    # =========================================================================
    # 2. Contexto completo del Parte Diario
    # =========================================================================
    context = _get_parte_diario_context(fecha_seleccionada, user=request.user)

    # =========================================================================
    # 3. Funciones auxiliares para escapar/formatear
    # =========================================================================
    def txt(value):
        """Escapa texto para HTML."""
        return escape('' if value is None else str(value))

    def to_float(value):
        """Convierte a float de forma segura."""
        try:
            return float(value or 0)
        except Exception:
            return 0.0

    def num(value, decimals=2):
        """Formatea números de forma segura."""
        try:
            return format(float(value or 0), f'.{decimals}f')
        except Exception:
            return '0.00' if decimals == 2 else '0'

    def nested(d, *keys, default=''):
        """
        Obtiene un valor anidado desde diccionarios.
        Ejemplo:
            nested(demanda, 'max_con', 'Mad', 'mw', default=0)
        """
        cur = d
        for key in keys:
            if not isinstance(cur, dict):
                return default
            cur = cur.get(key)
        return default if cur is None else cur

    def table(headers, rows, empty_text='Sin datos'):
        """Genera una tabla HTML simple."""
        html = ['<table><thead><tr>']
        for h in headers:
            html.append(f'<th>{txt(h)}</th>')
        html.append('</tr></thead><tbody>')

        if rows:
            for row in rows:
                html.append('<tr>')
                for cell in row:
                    html.append(f'<td>{txt(cell)}</td>')
                html.append('</tr>')
        else:
            html.append(
                f'<tr><td colspan="{len(headers)}">{txt(empty_text)}</td></tr>'
            )

        html.append('</tbody></table>')
        return ''.join(html)

    def section(title):
        return f'<div class="section">{txt(title)}</div>'

    def subsection(title):
        return f'<div class="subsection">{txt(title)}</div>'

    # =========================================================================
    # 4. Datos principales
    # =========================================================================
    energia = context.get('energia') or {}
    demanda = context.get('demanda_data') or {}

    potencia_gea = to_float(context.get('potencia_gea'))
    potencia_geb = to_float(context.get('potencia_geb'))
    potencia_total = to_float(context.get('potencia_total'))

    pct_gea = (potencia_gea / potencia_total * 100) if potencia_total > 0 else 0.0
    pct_geb = (potencia_geb / potencia_total * 100) if potencia_total > 0 else 0.0

    # =========================================================================
    # 5. Construcción del HTML para Word
    # =========================================================================
    parts = []

    parts.append('''
<html xmlns:o="urn:schemas-microsoft-com:office:office"
      xmlns:w="urn:schemas-microsoft-com:office:word"
      xmlns="http://www.w3.org/TR/REC-html40">
<head>
<meta charset="utf-8">
<title>Parte Diario - UEB Despacho Eléctrico Holguín</title>
<style>
    @page {
        size: landscape;
        margin: 0.7cm;
    }
    body {
        font-family: Calibri, Arial, sans-serif;
        font-size: 11pt;
        color: #222;
    }
    h1 {
        font-size: 16pt;
        color: #1f3864;
        margin-bottom: 2px;
    }
    .subtitle {
        font-size: 10pt;
        color: #444;
        margin-bottom: 12px;
    }
    .section {
        font-size: 12pt;
        font-weight: bold;
        color: #ffffff;
        background: #2e5395;
        padding: 4px;
        margin-top: 14px;
        margin-bottom: 4px;
    }
    .subsection {
        font-weight: bold;
        margin-top: 8px;
        margin-bottom: 3px;
        color: #1f3864;
    }
    table {
        border-collapse: collapse;
        width: 100%;
        margin-top: 3px;
        margin-bottom: 10px;
    }
    th, td {
        border: 1pt solid #000000;
        padding: 3px;
        font-size: 9pt;
        vertical-align: top;
    }
    th {
        background: #d9e2f3;
    }
    .footer {
        margin-top: 20px;
        font-size: 8pt;
        color: #666;
        text-align: right;
    }
</style>
</head>
<body>
''')

    # Cabecera
    parts.append(f'''
<h1>📋 PARTE DIARIO</h1>
<div class="subtitle">
    <b>UEB Despacho Eléctrico Holguín</b><br>
    Fecha: {txt(fecha_seleccionada.strftime('%d/%m/%Y'))}<br>
    Despachador: {txt(context.get('despachador'))}
</div>
''')

    # =====================================================================
    # Resumen de Disponibilidad en Generación
    # =====================================================================
    parts.append(section('⚡ Resumen de Disponibilidad en Generación'))
    parts.append(
        table(
            ['Unidad', 'E/L', 'Causa'],
            [
                ['Felton 1', context.get('felton1_estado', ''), ''],
                ['Felton 2', context.get('felton2_estado', ''), ''],
            ],
            empty_text='Sin datos de disponibilidad de generación.'
        )
    )

    # =====================================================================
    # Generación Distribuida
    # =====================================================================
    parts.append(section('🔋 Generación Distribuida'))
    parts.append(
        table(
            ['Generación Distribuida', 'MW', '%'],
            [
                ['Potencia disponible GEA', num(potencia_gea), num(pct_gea)],
                ['Potencia disponible GEB', num(potencia_geb), num(pct_geb)],
                ['Potencia disponible total', num(potencia_total), '100.00' if potencia_total > 0 else '0.00'],
            ],
            empty_text='Sin datos de generación distribuida.'
        )
    )

    # =====================================================================
    # Plan de Consumo DIESEL
    # =====================================================================
    parts.append(section('⛽ Plan de Consumo DIESEL'))
    parts.append(
        table(
            ['Concepto', 'Valor'],
            [
                ['Plan de consumo DIESEL del día', num(context.get('plan_diesel'))],
                ['Consumo real DIESEL del día', num(context.get('consumo_diesel_real'))],
            ],
            empty_text='Sin datos de consumo DIESEL.'
        )
    )

    # =====================================================================
    # Consumo de Fuel
    # =====================================================================
    parts.append(section('⛽ Consumo de Fuel'))
    parts.append(
        table(
            ['Concepto', 'Valor'],
            [
                ['Fuel Felton', num(energia.get('fuel_felton'))],
                ['Fuel Moa', num(energia.get('fuel_moa'))],
            ],
            empty_text='Sin datos de consumo de Fuel.'
        )
    )

    # =====================================================================
    # Indicadores
    # =====================================================================
    parts.append(section('📊 Indicadores'))
    parts.append(
        table(
            ['Indicador', 'Valor'],
            [
                ['Confiabilidad acumulada', context.get('confiabilidad', '')],
                ['Sin Níquel', num(context.get('sin_niquel'))],
            ],
            empty_text='Sin indicadores.'
        )
    )

    # =====================================================================
    # Energía Entregada
    # =====================================================================
    parts.append(section('🔋 Energía Entregada'))

    # --- Generación de Emergencia ---
    parts.append(subsection('Generación de Emergencia'))
    parts.append(
        table(
            ['Fuente', 'MWh', '%'],
            [
                ['GEA', num(energia.get('gea_mwh')), num(energia.get('pct_gea'))],
                ['GEB', num(energia.get('geb_mwh')), num(energia.get('pct_geb'))],
                ['SubTotal', num(energia.get('subtotal_gea_geb')), num(energia.get('pct_subtotal'))],
            ],
            empty_text='Sin datos de GEA/GEB.'
        )
    )

    # --- Fuentes Renovables ---
    parts.append(subsection('Fuentes Renovables'))
    renovables_rows = [
        ['P. Eolico', num(energia.get('p_eolico')), num(energia.get('pct_p_eolico'))],
        ['PCHE Moa', num(energia.get('pche_moa')), num(energia.get('pct_pche_moa'))],
        ['PCHE Mayarí', num(energia.get('pche_mayari')), num(energia.get('pct_pche_mayari'))],
        ['PSFV Yuraguanal', num(energia.get('psfv_yuraguanal')), num(energia.get('pct_psfv_yuraguanal'))],
        ['PSFV Miramar', num(energia.get('psfv_miramar')), num(energia.get('pct_psfv_miramar'))],
        ['PSFV Corua', num(energia.get('psfv_corua')), num(energia.get('pct_psfv_corua'))],
        ['PSFV Providencia', num(energia.get('psfv_providencia')), num(energia.get('pct_psfv_providencia'))],
        ['PSFV Pilón', num(energia.get('psfv_pilon')), num(energia.get('pct_psfv_pilon'))],
        ['PSFV Caridad', num(energia.get('psfv_caridad')), num(energia.get('pct_psfv_caridad'))],
        ['PSFV Cueto', num(energia.get('psfv_cueto')), num(energia.get('pct_psfv_cueto'))],
        ['PSFV Cocal', num(energia.get('psfv_cocal')), num(energia.get('pct_psfv_cocal'))],
        ['PSFV Serones II', num(energia.get('psfv_serones_2')), num(energia.get('pct_psfv_serones_2'))],
        ['PSFV Los Guiros', num(energia.get('psfv_los_guiros')), num(energia.get('pct_psfv_los_guiros'))],
        ['PSFV Los Cocos', num(energia.get('psfv_los_cocos')), num(energia.get('pct_psfv_los_cocos'))],
        ['PSFV Serones I', num(energia.get('psfv_serones_1')), num(energia.get('pct_psfv_serones_1'))],
        ['PSFV Loma del Cedro', num(energia.get('psfv_loma_cedro')), num(energia.get('pct_psfv_loma_cedro'))],
        ['SubTotal Renovables', num(energia.get('subtotal_renovables')), num(energia.get('pct_subtotal_renovables'))],
    ]
    parts.append(table(['Fuente', 'MWh', '%'], renovables_rows, empty_text='Sin fuentes renovables.'))

    # --- Fuel ---
    parts.append(subsection('Fuel'))
    fuel_rows = [
        ['Fuel Felton', num(energia.get('fuel_felton')), num(energia.get('pct_fuel_felton'))],
        ['Fuel Moa', num(energia.get('fuel_moa')), num(energia.get('pct_fuel_moa'))],
        ['SubTotal Fuel', num(energia.get('subtotal_fuel')), num(energia.get('pct_subtotal_fuel'))],
    ]
    parts.append(table(['Fuente', 'MWh', '%'], fuel_rows, empty_text='Sin datos de Fuel.'))

    # --- Total ---
    total_gen = to_float(energia.get('total_gen_distribuida'))
    parts.append(
        table(
            ['Fuente', 'MWh', '%'],
            [
                [
                    'Total Gen. Distribuida',
                    num(total_gen),
                    '100.00' if total_gen > 0 else '0.00'
                ]
            ],
            empty_text='Sin total de generación distribuida.'
        )
    )

    # =====================================================================
    # Comportamiento de la Demanda de la Provincia
    # =====================================================================
    parts.append(section('📈 Comportamiento de la Demanda de la Provincia'))

    demanda_html = f'''
<table>
<thead>
    <tr>
        <th rowspan="2">Concepto</th>
        <th colspan="6">Con Níquel</th>
        <th colspan="6">Sin Níquel</th>
    </tr>
    <tr>
        <th>Madrugada MW</th><th>Hora</th>
        <th>Día MW</th><th>Hora</th>
        <th>Pico MW</th><th>Hora</th>
        <th>Madrugada MW</th><th>Hora</th>
        <th>Día MW</th><th>Hora</th>
        <th>Pico MW</th><th>Hora</th>
    </tr>
</thead>
<tbody>
    <tr>
        <td>Máxima demanda de la Provincia</td>
        <td>{num(nested(demanda, 'max_con', 'Mad', 'mw', default=0), 0)}</td>
        <td>{txt(nested(demanda, 'max_con', 'Mad', 'hora', default='--:--'))}</td>
        <td>{num(nested(demanda, 'max_con', 'Dia', 'mw', default=0), 0)}</td>
        <td>{txt(nested(demanda, 'max_con', 'Dia', 'hora', default='--:--'))}</td>
        <td>{num(nested(demanda, 'max_con', 'Pic', 'mw', default=0), 0)}</td>
        <td>{txt(nested(demanda, 'max_con', 'Pic', 'hora', default='--:--'))}</td>
        <td>{num(nested(demanda, 'max_sin', 'Mad', 'mw', default=0), 0)}</td>
        <td>{txt(nested(demanda, 'max_sin', 'Mad', 'hora', default='--:--'))}</td>
        <td>{num(nested(demanda, 'max_sin', 'Dia', 'mw', default=0), 0)}</td>
        <td>{txt(nested(demanda, 'max_sin', 'Dia', 'hora', default='--:--'))}</td>
        <td>{num(nested(demanda, 'max_sin', 'Pic', 'mw', default=0), 0)}</td>
        <td>{txt(nested(demanda, 'max_sin', 'Pic', 'hora', default='--:--'))}</td>
    </tr>
    <tr>
        <td>Demanda Pronóstico</td>
        <td>{num(nested(demanda, 'pronostico_con', 'Mad', default=0), 0)}</td><td></td>
        <td>{num(nested(demanda, 'pronostico_con', 'Dia', default=0), 0)}</td><td></td>
        <td>{num(nested(demanda, 'pronostico_con', 'Pic', default=0), 0)}</td><td></td>
        <td>{num(nested(demanda, 'pronostico_sin', 'Mad', default=0), 0)}</td><td></td>
        <td>{num(nested(demanda, 'pronostico_sin', 'Dia', default=0), 0)}</td><td></td>
        <td>{num(nested(demanda, 'pronostico_sin', 'Pic', default=0), 0)}</td><td></td>
    </tr>
    <tr>
        <td>Máxima demanda coincidente</td>
        <td></td><td></td>
        <td></td><td></td>
        <td>{num(nested(demanda, 'coincidente_con', 'mw', default=0), 0)}</td>
        <td>{txt(nested(demanda, 'coincidente_con', 'hora', default='--:--'))}</td>
        <td></td><td></td>
        <td></td><td></td>
        <td>{num(nested(demanda, 'coincidente_sin', 'mw', default=0), 0)}</td>
        <td>{txt(nested(demanda, 'coincidente_sin', 'hora', default='--:--'))}</td>
    </tr>
</tbody>
</table>
'''
    parts.append(demanda_html)

    # =====================================================================
    # Cobertura / Disponibilidad / Índice consumo
    # =====================================================================
    parts.append(
        table(
            ['Cobertura comb.', 'Disponibilidad', 'Índice de consumo'],
            [
                [
                    context.get('cobertura_comb', ''),
                    context.get('disponibilidad', ''),
                    context.get('indice_consumo', '')
                ]
            ],
            empty_text='Sin indicadores de cobertura.'
        )
    )

    # =====================================================================
    # Incidencias en las Redes
    # =====================================================================
    parts.append(section('⚠️ Incidencias en las Redes'))

    incidencias_headers = [
        'Línea o Circuito',
        'Relevadores',
        'Abierto',
        'Cerrado',
        'Tiempo',
        'MW Afect.',
        'Clientes Afect.',
        'Causas',
        'Zonas',
        'Explicación (>5hrs)'
    ]

    def incidencia_rows(items):
        rows = []
        for inc in items or []:
            rows.append([
                inc.get('linea', ''),
                inc.get('relevadores', ''),
                inc.get('abierto', ''),
                inc.get('cerrado', ''),
                inc.get('tiempo', ''),
                inc.get('mw_afectados', 0),
                inc.get('clientes_afectados', 0),
                inc.get('causas', ''),
                inc.get('zonas', ''),
                inc.get('explicacion', ''),
            ])
        return rows

    parts.append(subsection('🔴 Transmisión'))
    parts.append(
        table(
            incidencias_headers,
            incidencia_rows(context.get('incidencias_transmision')),
            empty_text='Sin incidencias de transmisión registradas.'
        )
    )

    parts.append(subsection('🟠 Subtransmisión'))
    parts.append(
        table(
            incidencias_headers,
            incidencia_rows(context.get('incidencias_subtransmision')),
            empty_text='Sin incidencias de subtransmisión registradas.'
        )
    )

    parts.append(subsection('🟡 Primario'))
    parts.append(
        table(
            incidencias_headers,
            incidencia_rows(context.get('incidencias_primario')),
            empty_text='Sin incidencias primarias registradas.'
        )
    )

    # =====================================================================
    # Interrupciones Realizadas por Municipio
    # =====================================================================
    parts.append(section('🏙️ Interrupciones Realizadas por Municipio'))

    interrupciones_headers = [
        'Municipio',
        'Primario',
        'Secund.',
        'Servicio',
        'Cancel.',
        'Tiempo Prom.',
        'Totales',
        'Vol. Primarias',
        'Vol. Secund.',
        'Vol. Servicio'
    ]

    interrupciones_municipio = context.get('interrupciones_municipio') or []
    if interrupciones_municipio:
        rows = []
        for m in interrupciones_municipio:
            rows.append([
                m.get('municipio', ''),
                m.get('primario', 0),
                m.get('secundarias', 0),
                m.get('servicio', 0),
                m.get('canceladas', 0),
                m.get('tiempo_promedio', 0),
                m.get('totales', 0),
                m.get('vol_primarias', 0),
                m.get('vol_secundarias', 0),
                m.get('vol_servicio', 0),
            ])

        total = context.get('total_interrupciones') or {}
        rows.append([
            'Total',
            total.get('primario', 0),
            total.get('secundarias', 0),
            total.get('servicio', 0),
            total.get('canceladas', 0),
            total.get('tiempo_promedio', 0),
            total.get('totales', 0),
            total.get('vol_primarias', 0),
            total.get('vol_secundarias', 0),
            total.get('vol_servicio', 0),
        ])

        parts.append(table(interrupciones_headers, rows))
    else:
        parts.append(
            table(
                interrupciones_headers,
                [],
                empty_text='Sin interrupciones registradas por municipio.'
            )
        )

    # =====================================================================
    # Interrupciones por Rango de Hora
    # =====================================================================
    parts.append(section('🕐 Interrupciones por Rango de Hora'))

    horas_headers = ['Municipio', '🌙 Madrugada', '☀️ Mañana', '🌅 Tarde', '🌃 Noche', 'Total']
    interrupciones_hora = context.get('interrupciones_hora') or []

    if interrupciones_hora:
        rows = []
        for h in interrupciones_hora:
            rows.append([
                h.get('municipio', ''),
                h.get('madrugada', 0),
                h.get('mania', 0),
                h.get('tarde', 0),
                h.get('noche', 0),
                h.get('total', 0),
            ])

        total_horas = context.get('total_horas') or {}
        rows.append([
            'Total',
            total_horas.get('madrugada', 0),
            total_horas.get('mania', 0),
            total_horas.get('tarde', 0),
            total_horas.get('noche', 0),
            total_horas.get('total', 0),
        ])

        parts.append(table(horas_headers, rows))
    else:
        parts.append(
            table(
                horas_headers,
                [],
                empty_text='Sin datos de interrupciones por hora.'
            )
        )

    # =====================================================================
    # TIU Mensual y Acumulado del Mes
    # =====================================================================
    parts.append(section('📊 TIU Mensual y Acumulado del Mes'))

    parts.append(subsection('🏛️ Resultado Provincial'))
    tiu_provincial = context.get('tiu_provincial') or {}
    parts.append(
        table(
            ['', 'Mes Plan', 'Mes Real', 'Mes %', 'Acum Plan', 'Acum Real', 'Diferencia', 'Acum %'],
            [
                [
                    'Provincia',
                    num(tiu_provincial.get('mes_plan')),
                    num(tiu_provincial.get('mes_real')),
                    f"{num(tiu_provincial.get('mes_porc'))}%",
                    num(tiu_provincial.get('acum_plan')),
                    num(tiu_provincial.get('acum_real')),
                    num(tiu_provincial.get('diferencia')),
                    f"{num(tiu_provincial.get('porcentaje'))}%",
                ]
            ],
            empty_text='Sin TIU provincial.'
        )
    )

    parts.append(subsection('📋 Detalle por Unidad'))
    tiu_headers = [
        'Unidad',
        'Mes Plan',
        'Mes Real',
        'Mes %',
        'Acum Plan',
        'Acum Real',
        'Diferencia',
        'Acum %',
        'Hasta'
    ]
    tiu_unidades = context.get('tiu_unidades') or []
    if tiu_unidades:
        rows = []
        for u in tiu_unidades:
            rows.append([
                u.get('unidad', ''),
                num(u.get('mes_plan')),
                num(u.get('mes_real')),
                f"{num(u.get('mes_porc'))}%",
                num(u.get('acum_plan')),
                num(u.get('acum_real')),
                num(u.get('diferencia')),
                f"{num(u.get('porcentaje'))}%",
                u.get('ultima', ''),
            ])
        parts.append(table(tiu_headers, rows))
    else:
        parts.append(table(tiu_headers, [], empty_text='Sin datos de TIU por unidad.'))

    # =====================================================================
    # Transformadores Dañados
    # =====================================================================
    parts.append(section('⚡ Transformadores Dañados'))
    transformadores_headers = [
        'Código',
        'Capacidad',
        'Voltaje',
        'Fecha',
        'Municipio',
        'Tipo Cliente',
        'Cliente Afectado'
    ]
    transformadores_rows = []
    for t in context.get('transformadores_danados') or []:
        transformadores_rows.append([
            t.get('codigo', ''),
            t.get('capacidad', ''),
            t.get('voltaje', ''),
            t.get('fecha', ''),
            t.get('municipio', ''),
            t.get('tipo_cliente', ''),
            t.get('cliente_afectado', ''),
        ])
    parts.append(
        table(
            transformadores_headers,
            transformadores_rows,
            empty_text='Sin transformadores dañados registrados.'
        )
    )

    # =====================================================================
    # Daño a la Propiedad
    # =====================================================================
    parts.append(section('🔧 Daño a la Propiedad'))
    danos_headers = [
        'Informante',
        'ID Defecto',
        'Queja',
        'Fecha',
        'Instalación',
        'Pueblo',
        'Observaciones'
    ]
    danos_rows = []
    for d in context.get('danos_propiedad') or []:
        danos_rows.append([
            d.get('informante', ''),
            d.get('id_defecto', ''),
            d.get('queja', ''),
            d.get('fecha', ''),
            d.get('instalacion', ''),
            d.get('pueblo', ''),
            d.get('observaciones', ''),
        ])
    parts.append(
        table(
            danos_headers,
            danos_rows,
            empty_text='Sin daños a la propiedad registrados.'
        )
    )

    # =====================================================================
    # Disponibilidad Parque Eólicos
    # =====================================================================
    parts.append(section('🌬️ Disponibilidad Parque Eólicos'))
    parques_headers = [
        'Parque Eólico',
        'Máquina',
        'Fecha',
        'Disponibilidad',
        'Último Evento',
        'Potencia',
        'Observaciones'
    ]
    parques_rows = []
    for p in context.get('parques_eolicos') or []:
        parques_rows.append([
            p.get('parque', ''),
            p.get('maquina', ''),
            p.get('fecha', ''),
            p.get('disponibilidad', ''),
            p.get('ultimo_evento', ''),
            p.get('potencia', ''),
            p.get('observaciones', ''),
        ])
    parts.append(
        table(
            parques_headers,
            parques_rows,
            empty_text='Sin datos de parques eólicos.'
        )
    )
    parts.append(
        f'<p><b>Porciento Disponibilidad:</b> {txt(context.get("porciento_disponibilidad", 0))}%</p>'
    )

    # =====================================================================
    # Detalles de Afectaciones
    # =====================================================================
    parts.append(section('📋 Detalles de Afectaciones'))
    detalles_headers = [
        'Instalación',
        'Voltaje kV',
        'Zonas Afectadas',
        'Fecha Inicio',
        'Causa',
        'Tiempo (HH:MM)',
        'Tiempo Afectación',
        'Total Clientes',
        'Explicación'
    ]
    detalles_rows = []
    for det in context.get('detalles_afectaciones') or []:
        detalles_rows.append([
            det.get('instalacion', ''),
            det.get('voltaje', ''),
            det.get('zonas_afectadas', ''),
            det.get('fecha_inicio', ''),
            det.get('causa', ''),
            det.get('tiempo_afectacion_hhmm', ''),
            det.get('tiempo_afectacion', ''),
            det.get('total_clientes', 0),
            det.get('explicacion', ''),
        ])
    parts.append(
        table(
            detalles_headers,
            detalles_rows,
            empty_text='Sin detalles de afectaciones registrados.'
        )
    )

    # =====================================================================
    # Observaciones
    # =====================================================================
    parts.append(section('📝 Observaciones'))
    observaciones = context.get('observaciones') or '_______________________________________________________________'
    parts.append(f'<p>{txt(observaciones)}</p>')

    # Footer
    parts.append(f'''
<div class="footer">
    Sistema SIGERE - UNE Holguín | Parte Diario |
    Generado el {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}
</div>
</body>
</html>
''')

    html_content = ''.join(parts)

    response = HttpResponse(content_type='application/msword; charset=utf-8')
    response['Content-Disposition'] = (
        f'attachment; filename="Parte_Diario_{fecha_seleccionada.strftime("%Y%m%d")}.doc"'
    )
    response.write(html_content)
    return response




@login_required
def exportar_parte_diario_excel(request):
    """
    Exporta el Parte Diario a Excel (.xlsx) con formato de tabla.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    # =========================================================================
    # 1. Fecha seleccionada
    # =========================================================================
    fecha_seleccionada = _parse_fecha(request)
    modo = _parse_modo(request)
    fecha_reporte = _calcular_fecha_reporte(fecha_seleccionada, modo)

    # =========================================================================
    # 2. Contexto completo del Parte Diario
    # =========================================================================
    context = _get_parte_diario_context(fecha_reporte, user=request.user)

    # =========================================================================
    # 3. Libro de Excel
    # =========================================================================
    wb = Workbook()
    ws = wb.active
    ws.title = 'Parte Diario'

    # =========================================================================
    # 4. Estilos
    # =========================================================================
    header_font = Font(bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='2E5395', end_color='2E5395', fill_type='solid')
    section_fill = PatternFill(start_color='1F3864', end_color='1F3864', fill_type='solid')
    subtitle_fill = PatternFill(start_color='D9E2F3', end_color='D9E2F3', fill_type='solid')
    total_fill = PatternFill(start_color='E7F1FF', end_color='E7F1FF', fill_type='solid')

    header_alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    cell_alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    left_alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)

    thin_side = Side(style='thin')
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    row_num = 1
    max_cols = 13

    # =========================================================================
    # 5. Funciones auxiliares
    # =========================================================================
    def to_float(value):
        try:
            return float(value or 0)
        except Exception:
            return 0.0

    def nested(d, *keys, default=''):
        cur = d
        for key in keys:
            if not isinstance(cur, dict):
                return default
            cur = cur.get(key)
        return default if cur is None else default

    def pct_total_potencia(value):
        total = to_float(context.get('potencia_total'))
        val = to_float(value)
        return round((val / total * 100), 2) if total > 0 else 0.0

    def style_header(cell):
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cell.border = border

    def write_title(text, cols=None, fill=None, font=None):
        nonlocal row_num
        cols = cols or max_cols
        fill = fill or section_fill
        font = font or Font(bold=True, color='FFFFFF', size=12)

        ws.merge_cells(
            start_row=row_num,
            start_column=1,
            end_row=row_num,
            end_column=cols
        )
        cell = ws.cell(row=row_num, column=1, value=text)
        cell.font = font
        cell.fill = fill
        cell.alignment = Alignment(horizontal='center', vertical='center')
        row_num += 1

    def write_blank():
        nonlocal row_num
        row_num += 1

    def write_headers(headers):
        nonlocal row_num
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=row_num, column=col, value=header)
            style_header(cell)
        row_num += 1

    def write_row(values, bold=False, fill=None, left_first=True):
        nonlocal row_num
        for col, value in enumerate(values, 1):
            cell = ws.cell(row=row_num, column=col)

            if value is None:
                cell.value = ''
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                cell.value = value
            else:
                cell.value = str(value)

            cell.border = border

            if col == 1 and left_first:
                cell.alignment = left_alignment
            else:
                cell.alignment = cell_alignment

            if bold:
                cell.font = Font(bold=True)

            if fill:
                cell.fill = fill

        row_num += 1

    def write_empty_row(cols, text):
        nonlocal row_num
        ws.merge_cells(
            start_row=row_num,
            start_column=1,
            end_row=row_num,
            end_column=cols
        )
        cell = ws.cell(row=row_num, column=1, value=text)
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = border
        row_num += 1

    def write_table(headers, rows, empty_text='Sin datos', left_first=True):
        write_headers(headers)
        if rows:
            for row in rows:
                write_row(row, left_first=left_first)
        else:
            write_empty_row(len(headers), empty_text)
        write_blank()

    # =========================================================================
    # 6. Cabecera
    # =========================================================================
    write_title(
        'PARTE DIARIO - UEB Despacho Eléctrico Holguín',
        max_cols,
        section_fill,
        Font(bold=True, size=14, color='FFFFFF')
    )
    write_title(
        f"Fecha: {fecha_reporte.strftime('%d/%m/%Y')} "
        f"({'Ayer' if modo == 'diario' else 'General'})",
        max_cols,
        subtitle_fill,
        Font(bold=True, size=11, color='1F3864')
    )
    write_title(
        f"Despachador: {context.get('despachador', '')}",
        max_cols,
        subtitle_fill,
        Font(bold=True, size=11, color='1F3864')
    )
    write_blank()

    # =========================================================================
    # 7. Datos principales
    # =========================================================================
    energia = context.get('energia') or {}
    demanda = context.get('demanda_data') or {}

    # =========================================================================
    # 8. Resumen de Disponibilidad en Generación
    # =========================================================================
    write_title('⚡ Resumen de Disponibilidad en Generación')
    write_table(
        ['Unidad', 'E/L', 'Causa'],
        [
            ['Felton 1', context.get('felton1_estado', ''), ''],
            ['Felton 2', context.get('felton2_estado', ''), ''],
        ],
        empty_text='Sin datos de disponibilidad de generación.'
    )

    # =========================================================================
    # 9. Generación Distribuida
    # =========================================================================
    write_title('🔋 Generación Distribuida')
    write_table(
        ['Generación Distribuida', 'MW', '%'],
        [
            [
                'Potencia disponible GEA',
                context.get('potencia_gea', 0),
                pct_total_potencia(context.get('potencia_gea'))
            ],
            [
                'Potencia disponible GEB',
                context.get('potencia_geb', 0),
                pct_total_potencia(context.get('potencia_geb'))
            ],
            [
                'Potencia disponible total',
                context.get('potencia_total', 0),
                100 if to_float(context.get('potencia_total')) > 0 else 0
            ],
        ],
        empty_text='Sin datos de generación distribuida.'
    )

    # =========================================================================
    # 10. Plan de Consumo DIESEL
    # =========================================================================
    write_title('⛽ Plan de Consumo DIESEL')
    write_table(
        ['Concepto', 'Valor'],
        [
            ['Plan de consumo DIESEL del día', context.get('plan_diesel', 0)],
            ['Consumo real DIESEL del día', context.get('consumo_diesel_real', 0)],
        ],
        empty_text='Sin datos de consumo DIESEL.'
    )

    # =========================================================================
    # 11. Consumo de Fuel
    # =========================================================================
    write_title('⛽ Consumo de Fuel')
    write_table(
        ['Concepto', 'Valor'],
        [
            ['Fuel Felton', energia.get('fuel_felton', 0)],
            ['Fuel Moa', energia.get('fuel_moa', 0)],
        ],
        empty_text='Sin datos de consumo de Fuel.'
    )

    # =========================================================================
    # 12. Indicadores
    # =========================================================================
    write_title('📊 Indicadores')
    write_table(
        ['Indicador', 'Valor'],
        [
            ['Confiabilidad acumulada', context.get('confiabilidad', '')],
            ['Sin Níquel', context.get('sin_niquel', 0)],
        ],
        empty_text='Sin indicadores.'
    )

    # =========================================================================
    # 13. Energía Entregada
    # =========================================================================
    write_title('🔋 Energía Entregada')

    # --- Generación de Emergencia ---
    write_title('Generación de Emergencia', max_cols, subtitle_fill, Font(bold=True, color='1F3864'))
    write_table(
        ['Fuente', 'MWh', '%'],
        [
            ['GEA', energia.get('gea_mwh', 0), energia.get('pct_gea', 0)],
            ['GEB', energia.get('geb_mwh', 0), energia.get('pct_geb', 0)],
            ['SubTotal', energia.get('subtotal_gea_geb', 0), energia.get('pct_subtotal', 0)],
        ],
        empty_text='Sin datos de GEA/GEB.'
    )

    # --- Fuentes Renovables ---
    write_title('Fuentes Renovables', max_cols, subtitle_fill, Font(bold=True, color='1F3864'))
    renovables_rows = [
        ['P. Eolico', energia.get('p_eolico', 0), energia.get('pct_p_eolico', 0)],
        ['PCHE Moa', energia.get('pche_moa', 0), energia.get('pct_pche_moa', 0)],
        ['PCHE Mayarí', energia.get('pche_mayari', 0), energia.get('pct_pche_mayari', 0)],
        ['PSFV Yuraguanal', energia.get('psfv_yuraguanal', 0), energia.get('pct_psfv_yuraguanal', 0)],
        ['PSFV Miramar', energia.get('psfv_miramar', 0), energia.get('pct_psfv_miramar', 0)],
        ['PSFV Corua', energia.get('psfv_corua', 0), energia.get('pct_psfv_corua', 0)],
        ['PSFV Providencia', energia.get('psfv_providencia', 0), energia.get('pct_psfv_providencia', 0)],
        ['PSFV Pilón', energia.get('psfv_pilon', 0), energia.get('pct_psfv_pilon', 0)],
        ['PSFV Caridad', energia.get('psfv_caridad', 0), energia.get('pct_psfv_caridad', 0)],
        ['PSFV Cueto', energia.get('psfv_cueto', 0), energia.get('pct_psfv_cueto', 0)],
        ['PSFV Cocal', energia.get('psfv_cocal', 0), energia.get('pct_psfv_cocal', 0)],
        ['PSFV Serones II', energia.get('psfv_serones_2', 0), energia.get('pct_psfv_serones_2', 0)],
        ['PSFV Los Guiros', energia.get('psfv_los_guiros', 0), energia.get('pct_psfv_los_guiros', 0)],
        ['PSFV Los Cocos', energia.get('psfv_los_cocos', 0), energia.get('pct_psfv_los_cocos', 0)],
        ['PSFV Serones I', energia.get('psfv_serones_1', 0), energia.get('pct_psfv_serones_1', 0)],
        ['PSFV Loma del Cedro', energia.get('psfv_loma_cedro', 0), energia.get('pct_psfv_loma_cedro', 0)],
        ['SubTotal Renovables', energia.get('subtotal_renovables', 0), energia.get('pct_subtotal_renovables', 0)],
    ]
    write_table(['Fuente', 'MWh', '%'], renovables_rows, empty_text='Sin fuentes renovables.')

    # --- Fuel ---
    write_title('Fuel', max_cols, subtitle_fill, Font(bold=True, color='1F3864'))
    fuel_rows = [
        ['Fuel Felton', energia.get('fuel_felton', 0), energia.get('pct_fuel_felton', 0)],
        ['Fuel Moa', energia.get('fuel_moa', 0), energia.get('pct_fuel_moa', 0)],
        ['SubTotal Fuel', energia.get('subtotal_fuel', 0), energia.get('pct_subtotal_fuel', 0)],
    ]
    write_table(['Fuente', 'MWh', '%'], fuel_rows, empty_text='Sin datos de Fuel.')

    # --- Total ---
    total_gen = energia.get('total_gen_distribuida', 0)
    write_table(
        ['Fuente', 'MWh', '%'],
        [
            [
                'Total Gen. Distribuida',
                total_gen,
                100 if to_float(total_gen) > 0 else 0
            ]
        ],
        empty_text='Sin total de generación distribuida.'
    )

    # =========================================================================
    # 14. Comportamiento de la Demanda de la Provincia
    # =========================================================================
    write_title('📈 Comportamiento de la Demanda de la Provincia')

    # Cabecera especial combinada
    cell = ws.cell(row=row_num, column=1, value='Concepto')
    ws.merge_cells(
        start_row=row_num,
        start_column=1,
        end_row=row_num + 1,
        end_column=1
    )
    style_header(cell)

    cell = ws.cell(row=row_num, column=2, value='Con Níquel')
    ws.merge_cells(
        start_row=row_num,
        start_column=2,
        end_row=row_num,
        end_column=7
    )
    style_header(cell)

    cell = ws.cell(row=row_num, column=8, value='Sin Níquel')
    ws.merge_cells(
        start_row=row_num,
        start_column=8,
        end_row=row_num,
        end_column=13
    )
    style_header(cell)

    row_num += 1

    headers2 = [
        'Madrugada MW', 'Hora',
        'Día MW', 'Hora',
        'Pico MW', 'Hora',
        'Madrugada MW', 'Hora',
        'Día MW', 'Hora',
        'Pico MW', 'Hora'
    ]
    for col, header in enumerate(headers2, 2):
        cell = ws.cell(row=row_num, column=col, value=header)
        style_header(cell)

    style_header(ws.cell(row=row_num, column=1))
    row_num += 1

    # Máxima demanda
    write_row([
        'Máxima demanda de la Provincia',
        nested(demanda, 'max_con', 'Mad', 'mw', default=0),
        nested(demanda, 'max_con', 'Mad', 'hora', default='--:--'),
        nested(demanda, 'max_con', 'Dia', 'mw', default=0),
        nested(demanda, 'max_con', 'Dia', 'hora', default='--:--'),
        nested(demanda, 'max_con', 'Pic', 'mw', default=0),
        nested(demanda, 'max_con', 'Pic', 'hora', default='--:--'),
        nested(demanda, 'max_sin', 'Mad', 'mw', default=0),
        nested(demanda, 'max_sin', 'Mad', 'hora', default='--:--'),
        nested(demanda, 'max_sin', 'Dia', 'mw', default=0),
        nested(demanda, 'max_sin', 'Dia', 'hora', default='--:--'),
        nested(demanda, 'max_sin', 'Pic', 'mw', default=0),
        nested(demanda, 'max_sin', 'Pic', 'hora', default='--:--'),
    ], left_first=True)

    # Pronóstico
    write_row([
        'Demanda Pronóstico',
        nested(demanda, 'pronostico_con', 'Mad', default=0), '',
        nested(demanda, 'pronostico_con', 'Dia', default=0), '',
        nested(demanda, 'pronostico_con', 'Pic', default=0), '',
        nested(demanda, 'pronostico_sin', 'Mad', default=0), '',
        nested(demanda, 'pronostico_sin', 'Dia', default=0), '',
        nested(demanda, 'pronostico_sin', 'Pic', default=0), '',
    ], left_first=True)

    # Máxima demanda coincidente
    write_row([
        'Máxima demanda coincidente',
        '', '',
        '', '',
        nested(demanda, 'coincidente_con', 'mw', default=0),
        nested(demanda, 'coincidente_con', 'hora', default='--:--'),
        '', '',
        '', '',
        nested(demanda, 'coincidente_sin', 'mw', default=0),
        nested(demanda, 'coincidente_sin', 'hora', default='--:--'),
    ], left_first=True)

    write_blank()

    # =========================================================================
    # 15. Cobertura / Disponibilidad / Índice consumo
    # =========================================================================
    write_title('📊 Cobertura / Disponibilidad / Índice de consumo')
    write_table(
        ['Cobertura comb.', 'Disponibilidad', 'Indice de consumo'],
        [
            [
                context.get('cobertura_comb', ''),
                context.get('disponibilidad', ''),
                context.get('indice_consumo', '')
            ]
        ],
        empty_text='Sin indicadores de cobertura.',
        left_first=False
    )

    # =========================================================================
    # 16. Incidencias en las Redes
    # =========================================================================
    write_title('⚠️ Incidencias en las Redes')

    incidencias_headers = [
        'Línea o Circuito',
        'Relevadores',
        'Abierto',
        'Cerrado',
        'Tiempo',
        'MW Afect.',
        'Clientes Afect.',
        'Causas',
        'Zonas',
        'Explicación (>5hrs)'
    ]

    def get_incidencia_rows(items):
        rows = []
        for inc in items or []:
            rows.append([
                inc.get('linea', ''),
                inc.get('relevadores', ''),
                inc.get('abierto', ''),
                inc.get('cerrado', ''),
                inc.get('tiempo', ''),
                inc.get('mw_afectados', 0),
                inc.get('clientes_afectados', 0),
                inc.get('causas', ''),
                inc.get('zonas', ''),
                inc.get('explicacion', ''),
            ])
        return rows

    write_title('🔴 Transmisión', max_cols, subtitle_fill, Font(bold=True, color='1F3864'))
    write_table(
        incidencias_headers,
        get_incidencia_rows(context.get('incidencias_transmision')),
        empty_text='Sin incidencias de transmisión registradas.'
    )

    write_title('🟠 Subtransmisión', max_cols, subtitle_fill, Font(bold=True, color='1F3864'))
    write_table(
        incidencias_headers,
        get_incidencia_rows(context.get('incidencias_subtransmision')),
        empty_text='Sin incidencias de subtransmisión registradas.'
    )

    write_title('🟡 Primario', max_cols, subtitle_fill, Font(bold=True, color='1F3864'))
    write_table(
        incidencias_headers,
        get_incidencia_rows(context.get('incidencias_primario')),
        empty_text='Sin incidencias primarias registradas.'
    )

    # =========================================================================
    # 17. Interrupciones Realizadas por Municipio
    # =========================================================================
    write_title('🏙️ Interrupciones Realizadas por Municipio')

    interrupciones_headers = [
        'Municipio',
        'Primario',
        'Secund.',
        'Servicio',
        'Cancel.',
        'Tiempo Prom.',
        'Totales',
        'Vol. Primarias',
        'Vol. Secund.',
        'Vol. Servicio'
    ]

    interrupciones_municipio = context.get('interrupciones_municipio') or []

    write_headers(interrupciones_headers)

    if interrupciones_municipio:
        for m in interrupciones_municipio:
            write_row([
                m.get('municipio', ''),
                m.get('primario', 0),
                m.get('secundarias', 0),
                m.get('servicio', 0),
                m.get('canceladas', 0),
                m.get('tiempo_promedio', 0),
                m.get('totales', 0),
                m.get('vol_primarias', 0),
                m.get('vol_secundarias', 0),
                m.get('vol_servicio', 0),
            ], left_first=True)

        total = context.get('total_interrupciones') or {}
        write_row([
            'Total',
            total.get('primario', 0),
            total.get('secundarias', 0),
            total.get('servicio', 0),
            total.get('canceladas', 0),
            total.get('tiempo_promedio', 0),
            total.get('totales', 0),
            total.get('vol_primarias', 0),
            total.get('vol_secundarias', 0),
            total.get('vol_servicio', 0),
        ], bold=True, fill=total_fill, left_first=True)
    else:
        write_empty_row(len(interrupciones_headers), 'Sin interrupciones registradas por municipio.')

    write_blank()

    # =========================================================================
    # 18. Interrupciones por Rango de Hora
    # =========================================================================
    write_title('🕐 Interrupciones por Rango de Hora')

    horas_headers = ['Municipio', '🌙 Madrugada', '☀️ Mañana', '🌅 Tarde', '🌃 Noche', 'Total']
    interrupciones_hora = context.get('interrupciones_hora') or []

    write_headers(horas_headers)

    if interrupciones_hora:
        for h in interrupciones_hora:
            write_row([
                h.get('municipio', ''),
                h.get('madrugada', 0),
                h.get('mania', 0),
                h.get('tarde', 0),
                h.get('noche', 0),
                h.get('total', 0),
            ], left_first=True)

        total_horas = context.get('total_horas') or {}
        write_row([
            'Total',
            total_horas.get('madrugada', 0),
            total_horas.get('mania', 0),
            total_horas.get('tarde', 0),
            total_horas.get('noche', 0),
            total_horas.get('total', 0),
        ], bold=True, fill=total_fill, left_first=True)
    else:
        write_empty_row(len(horas_headers), 'Sin datos de interrupciones por hora.')

    write_blank()

    # =========================================================================
    # 19. TIU Mensual y Acumulado del Mes
    # =========================================================================
    write_title('📊 TIU Mensual y Acumulado del Mes')

    write_title('🏛️ Resultado Provincial', max_cols, subtitle_fill, Font(bold=True, color='1F3864'))
    tiu_provincial = context.get('tiu_provincial') or {}
    write_table(
        ['', 'Mes Plan', 'Mes Real', 'Mes %', 'Acum Plan', 'Acum Real', 'Diferencia', 'Acum %'],
        [
            [
                'Provincia',
                tiu_provincial.get('mes_plan', 0),
                tiu_provincial.get('mes_real', 0),
                tiu_provincial.get('mes_porc', 0),
                tiu_provincial.get('acum_plan', 0),
                tiu_provincial.get('acum_real', 0),
                tiu_provincial.get('diferencia', 0),
                tiu_provincial.get('porcentaje', 0),
            ]
        ],
        empty_text='Sin TIU provincial.'
    )

    write_title('📋 Detalle por Unidad', max_cols, subtitle_fill, Font(bold=True, color='1F3864'))
    tiu_headers = [
        'Unidad',
        'Mes Plan',
        'Mes Real',
        'Mes %',
        'Acum Plan',
        'Acum Real',
        'Diferencia',
        'Acum %',
        'Hasta'
    ]
    tiu_unidades = context.get('tiu_unidades') or []
    tiu_rows = []
    for u in tiu_unidades:
        tiu_rows.append([
            u.get('unidad', ''),
            u.get('mes_plan', 0),
            u.get('mes_real', 0),
            u.get('mes_porc', 0),
            u.get('acum_plan', 0),
            u.get('acum_real', 0),
            u.get('diferencia', 0),
            u.get('porcentaje', 0),
            u.get('ultima', ''),
        ])
    write_table(tiu_headers, tiu_rows, empty_text='Sin datos de TIU por unidad.')

    # =========================================================================
    # 20. Transformadores Dañados
    # =========================================================================
    write_title('⚡ Transformadores Dañados')
    transformadores_headers = [
        'Código',
        'Capacidad',
        'Voltaje',
        'Fecha',
        'Municipio',
        'Tipo Cliente',
        'Cliente Afectado'
    ]
    transformadores_rows = []
    for t in context.get('transformadores_danados') or []:
        transformadores_rows.append([
            t.get('codigo', ''),
            t.get('capacidad', ''),
            t.get('voltaje', ''),
            t.get('fecha', ''),
            t.get('municipio', ''),
            t.get('tipo_cliente', ''),
            t.get('cliente_afectado', ''),
        ])
    write_table(
        transformadores_headers,
        transformadores_rows,
        empty_text='Sin transformadores dañados registrados.'
    )

    # =========================================================================
    # 21. Daño a la Propiedad
    # =========================================================================
    write_title('🔧 Daño a la Propiedad')
    danos_headers = [
        'Informante',
        'ID Defecto',
        'Queja',
        'Fecha',
        'Instalación',
        'Pueblo',
        'Observaciones'
    ]
    danos_rows = []
    for d in context.get('danos_propiedad') or []:
        danos_rows.append([
            d.get('informante', ''),
            d.get('id_defecto', ''),
            d.get('queja', ''),
            d.get('fecha', ''),
            d.get('instalacion', ''),
            d.get('pueblo', ''),
            d.get('observaciones', ''),
        ])
    write_table(
        danos_headers,
        danos_rows,
        empty_text='Sin daños a la propiedad registrados.'
    )

    # =========================================================================
    # 22. Disponibilidad Parque Eólicos
    # =========================================================================
    write_title('🌬️ Disponibilidad Parque Eólicos')
    parques_headers = [
        'Parque Eólico',
        'Máquina',
        'Fecha',
        'Disponibilidad',
        'Último Evento',
        'Potencia',
        'Observaciones'
    ]
    parques_rows = []
    for p in context.get('parques_eolicos') or []:
        parques_rows.append([
            p.get('parque', ''),
            p.get('maquina', ''),
            p.get('fecha', ''),
            p.get('disponibilidad', ''),
            p.get('ultimo_evento', ''),
            p.get('potencia', ''),
            p.get('observaciones', ''),
        ])

    if parques_rows:
        write_table(parques_headers, parques_rows)
        write_row(
            [
                'Porciento Disponibilidad',
                '',
                '',
                '',
                '',
                '',
                context.get('porciento_disponibilidad', 0)
            ],
            bold=True,
            fill=total_fill,
            left_first=True
        )
    else:
        write_table(parques_headers, [], empty_text='Sin datos de parques eólicos.')

    write_blank()

    # =========================================================================
    # 23. Detalles de Afectaciones
    # =========================================================================
    write_title('📋 Detalles de Afectaciones')
    detalles_headers = [
        'Instalación',
        'Voltaje kV',
        'Zonas Afectadas',
        'Fecha Inicio',
        'Causa',
        'Tiempo (HH:MM)',
        'Tiempo Afectación',
        'Total Clientes',
        'Explicación'
    ]
    detalles_rows = []
    for det in context.get('detalles_afectaciones') or []:
        detalles_rows.append([
            det.get('instalacion', ''),
            det.get('voltaje', ''),
            det.get('zonas_afectadas', ''),
            det.get('fecha_inicio', ''),
            det.get('causa', ''),
            det.get('tiempo_afectacion_hhmm', ''),
            det.get('tiempo_afectacion', ''),
            det.get('total_clientes', 0),
            det.get('explicacion', ''),
        ])
    write_table(
        detalles_headers,
        detalles_rows,
        empty_text='Sin detalles de afectaciones registrados.'
    )

    # =========================================================================
    # 24. Observaciones
    # =========================================================================
    write_title('📝 Observaciones')
    ws.merge_cells(
        start_row=row_num,
        start_column=1,
        end_row=row_num,
        end_column=max_cols
    )
    cell = ws.cell(row=row_num, column=1, value=context.get('observaciones') or '')
    cell.alignment = Alignment(horizontal='left', vertical='top', wrap_text=True)
    cell.border = border
    ws.row_dimensions[row_num].height = 60
    row_num += 1

    # =========================================================================
    # 25. Ajustes finales de columnas
    # =========================================================================
    ws.column_dimensions['A'].width = 38
    for col in range(2, max_cols + 1):
        ws.column_dimensions[get_column_letter(col)].width = 16

    # =========================================================================
    # 26. Respuesta Excel
    # =========================================================================
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = (
        f'attachment; filename="Parte_Diario_{fecha_seleccionada.strftime("%Y%m%d")}.xlsx"'
    )

    wb.save(response)
    return response



@login_required
def exportar_parte_cd_excel(request):
    """Exporta el Parte CD a Excel (.xlsx) reutilizando la lógica de negocio."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    from datetime import datetime, date

    # Fix: parsear fecha y modo primero
    fecha_seleccionada = _parse_fecha(request)
    modo_param = _parse_modo(request)
    context = _get_parte_cd_context(fecha_seleccionada, modo=modo_param)

    modo = context['modo']
    target_date = context['target_date']

    wb = Workbook()
    ws = wb.active
    ws.title = 'Parte CD'

    # Estilos
    header_font = Font(bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='2E5395', end_color='2E5395', fill_type='solid')
    section_fill = PatternFill(start_color='1F3864', end_color='1F3864', fill_type='solid')
    subtitle_fill = PatternFill(start_color='D9E2F3', end_color='D9E2F3', fill_type='solid')
    header_alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    cell_alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    left_alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
    thin_side = Side(style='thin')
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    
    row_num = 1
    max_cols = 10

    # Funciones auxiliares de formato
    def write_title(text, cols=None, fill=None, font=None):
        nonlocal row_num
        cols = cols or max_cols
        fill = fill or section_fill
        font = font or Font(bold=True, color='FFFFFF', size=12)
        ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=cols)
        cell = ws.cell(row=row_num, column=1, value=text)
        cell.font = font
        cell.fill = fill
        cell.alignment = Alignment(horizontal='center', vertical='center')
        row_num += 1

    def write_blank():
        nonlocal row_num
        row_num += 1

    def write_headers(headers):
        nonlocal row_num
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=row_num, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = border
        row_num += 1

    def write_row(values, bold=False, fill=None, left_first=True):
        nonlocal row_num
        for col, value in enumerate(values, 1):
            cell = ws.cell(row=row_num, column=col)
            if value is None: cell.value = ''
            elif isinstance(value, (int, float)) and not isinstance(value, bool): cell.value = value
            else: cell.value = str(value)
            cell.border = border
            cell.alignment = left_alignment if (col == 1 and left_first) else cell_alignment
            if bold: cell.font = Font(bold=True)
            if fill: cell.fill = fill
        row_num += 1

    def write_empty_row(cols, text):
        nonlocal row_num
        ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=cols)
        cell = ws.cell(row=row_num, column=1, value=text)
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = border
        row_num += 1

    def write_table(headers, rows, empty_text='Sin datos', left_first=True):
        write_headers(headers)
        if rows:
            for row in rows: write_row(row, left_first=left_first)
        else:
            write_empty_row(len(headers), empty_text)
        write_blank()

    # Cabecera del reporte
    write_title('PARTE CD - UEB Despacho Eléctrico Holguín', max_cols, section_fill, Font(bold=True, size=14, color='FFFFFF'))
    write_title(
        f"Fecha: {target_date.strftime('%d/%m/%Y')} | Modo: {context['etiqueta_modo']}",
        max_cols, subtitle_fill, Font(bold=True, size=11, color='1F3864')
    )
    write_blank()

    # Tabla 1: Situación General
    write_title('1. Situación general del sistema electro energético en la provincia')
    summary_headers = [
        'Cantidad de Circuitos', 'Circuitos Primarios Apagables', 'Total de Clientes',
        'Clientes Apagados', 'Circuitos Primarios Apagados', 'MW Afectados',
        'Entre 10:00 y 20:00 Horas', 'Mayor de 20:00 Horas', 'Tiempo Promedio', 'Tiempo Máximo'
    ]
    summary_row = [
        context['total_sistema_circuitos'], context['circuitos_apagables'],
        context['total_sistema_clientes'], context['clientes_apagados'],
        context['circuitos_apagados'], context['mw_afectados'],
        context['conteo_10_20'], context['conteo_mayor_20'],
        context['tiempo_promedio'], context['tiempo_maximo']
    ]
    write_headers(summary_headers)
    write_row(summary_row, left_first=False)
    write_blank()

    # Tabla 2: Resumen de Afectaciones
    write_title('2. Resumen de las afectaciones al servicio eléctrico')
    detalle_headers = [
        'Circuito', 'Interruptor', 'Municipio', 'Bloque', 'Desde',
        'Hasta', 'H/Min', 'Tiempo de corte', 'Población Afectada', 'Zona Afectadas'
    ]
    detalle_rows = []
    for fila in context['data']:
        detalle_rows.append([
            fila['circuito'], fila['interruptor'], fila['municipio'], fila['bloque'],
            fila['desde'], fila['hasta'], fila['h_min'], fila['tiempo_corte'], # tiempo_corte ya viene formateado
            fila['poblacion_afectada'], fila['zona_afectada']
        ])
    write_table(detalle_headers, detalle_rows, empty_text='No se registraron afectaciones.')

    # Ajustes de columnas
    ws.column_dimensions['A'].width = 30
    ws.column_dimensions['B'].width = 18
    ws.column_dimensions['C'].width = 22
    ws.column_dimensions['D'].width = 14
    ws.column_dimensions['E'].width = 18
    ws.column_dimensions['F'].width = 18
    ws.column_dimensions['G'].width = 12
    ws.column_dimensions['H'].width = 14
    ws.column_dimensions['I'].width = 18
    ws.column_dimensions['J'].width = 40

    # Respuesta HTTP
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = (
        f'attachment; filename="Parte_CD_{target_date.strftime("%Y%m%d")}_{modo}.xlsx"'
    )
    wb.save(response)
    return response


@login_required
def enviar_parte_cd_modal(request):
    """
    Envía el Parte CD por correo con el Excel adjunto automáticamente.
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)

    try:
        data = json.loads(request.body)
        email_user = data.get('email_user', '').strip()
        email_password = data.get('email_password', '').strip()
        destinatarios_raw = data.get('destinatarios', '')

        if not email_user or not email_password:
            return JsonResponse({'error': 'Usuario y contraseña son obligatorios'}, status=400)

        if isinstance(destinatarios_raw, str):
            destinatarios = [d.strip() for d in destinatarios_raw.split(',') if d.strip()]
        elif isinstance(destinatarios_raw, list):
            destinatarios = [str(d).strip() for d in destinatarios_raw if str(d).strip()]
        else:
            destinatarios = []

        if not destinatarios:
            if request.user.email:
                destinatarios = [request.user.email]
            else:
                return JsonResponse({'error': 'No hay destinatarios. Ingresa al menos uno.'}, status=400)

        # Fix: parsear fecha ANTES de pedir el contexto
        fecha_seleccionada = _parse_fecha(request)
        modo_param = _parse_modo(request)
        context = _get_parte_cd_context(fecha_seleccionada, modo=modo_param)

        html_content = render_to_string('informes/parte_cd_email.html', context)
        target_date = context['target_date']
        modo = context['modo']
        subject = f"📊 Parte CD - {context['etiqueta_modo']} - {target_date.strftime('%d/%m/%Y')}"
        
        # =====================================================================
        # 4. GENERAR EL EXCEL EN MEMORIA (Para adjuntar)
        # =====================================================================
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from io import BytesIO
        
        wb = Workbook()
        ws = wb.active
        ws.title = 'Parte CD'
        
        # Estilos
        header_font = Font(bold=True, color='FFFFFF')
        header_fill = PatternFill(start_color='2E5395', end_color='2E5395', fill_type='solid')
        section_fill = PatternFill(start_color='1F3864', end_color='1F3864', fill_type='solid')
        subtitle_fill = PatternFill(start_color='D9E2F3', end_color='D9E2F3', fill_type='solid')
        header_alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell_alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        left_alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
        thin_side = Side(style='thin')
        border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
        
        row_num = 1
        max_cols = 10
        
        def write_title(text, cols=None, fill=None, font=None):
            nonlocal row_num
            cols = cols or max_cols
            fill = fill or section_fill
            font = font or Font(bold=True, color='FFFFFF', size=12)
            ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=cols)
            cell = ws.cell(row=row_num, column=1, value=text)
            cell.font = font
            cell.fill = fill
            cell.alignment = Alignment(horizontal='center', vertical='center')
            row_num += 1
            
        def write_blank():
            nonlocal row_num
            row_num += 1
            
        def write_headers(headers):
            nonlocal row_num
            for col, header in enumerate(headers, 1):
                cell = ws.cell(row=row_num, column=col, value=header)
                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = header_alignment
                cell.border = border
            row_num += 1
            
        def write_row(values, bold=False, fill=None, left_first=True):
            nonlocal row_num
            for col, value in enumerate(values, 1):
                cell = ws.cell(row=row_num, column=col)
                if value is None: cell.value = ''
                elif isinstance(value, (int, float)) and not isinstance(value, bool): cell.value = value
                else: cell.value = str(value)
                cell.border = border
                cell.alignment = left_alignment if (col == 1 and left_first) else cell_alignment
                if bold: cell.font = Font(bold=True)
                if fill: cell.fill = fill
            row_num += 1
            
        def write_empty_row(cols, text):
            nonlocal row_num
            ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=cols)
            cell = ws.cell(row=row_num, column=1, value=text)
            cell.alignment = Alignment(horizontal='center', vertical='center')
            cell.border = border
            row_num += 1
            
        def write_table(headers, rows, empty_text='Sin datos', left_first=True):
            write_headers(headers)
            if rows:
                for row in rows: write_row(row, left_first=left_first)
            else:
                write_empty_row(len(headers), empty_text)
            write_blank()
        
        # --- Contenido del Excel ---
        write_title('PARTE CD - UEB Despacho Eléctrico Holguín', max_cols, section_fill, Font(bold=True, size=14, color='FFFFFF'))
        write_title(
            f"Fecha: {target_date.strftime('%d/%m/%Y')} | Modo: {context['etiqueta_modo']}",
            max_cols, subtitle_fill, Font(bold=True, size=11, color='1F3864')
        )
        write_blank()
        
        write_title('1. Situación general del sistema electro energético en la provincia')
        summary_headers = [
            'Cantidad de Circuitos', 'Circuitos Primarios Apagables', 'Total de Clientes',
            'Clientes Apagados', 'Circuitos Primarios Apagados', 'MW Afectados',
            'Entre 10:00 y 20:00 Horas', 'Mayor de 20:00 Horas', 'Tiempo Promedio', 'Tiempo Máximo'
        ]
        summary_row = [
            context['total_sistema_circuitos'], context['circuitos_apagables'],
            context['total_sistema_clientes'], context['clientes_apagados'],
            context['circuitos_apagados'], context['mw_afectados'],
            context['conteo_10_20'], context['conteo_mayor_20'],
            context['tiempo_promedio'], context['tiempo_maximo']
        ]
        write_headers(summary_headers)
        write_row(summary_row, left_first=False)
        write_blank()
        
        write_title('2. Resumen de las afectaciones al servicio eléctrico')
        detalle_headers = [
            'Circuito', 'Interruptor', 'Municipio', 'Bloque', 'Desde',
            'Hasta', 'H/Min', 'Tiempo de corte', 'Población Afectada', 'Zona Afectadas'
        ]
        detalle_rows = []
        for fila in context['data']:
            detalle_rows.append([
                fila['circuito'], fila['interruptor'], fila['municipio'], fila['bloque'],
                fila['desde'], fila['hasta'], fila['h_min'], fila['tiempo_corte'],
                fila['poblacion_afectada'], fila['zona_afectada']
            ])
        write_table(detalle_headers, detalle_rows, empty_text='No se registraron afectaciones.')
        
        # Ajustes de columnas
        ws.column_dimensions['A'].width = 30
        ws.column_dimensions['B'].width = 18
        ws.column_dimensions['C'].width = 22
        ws.column_dimensions['D'].width = 14
        ws.column_dimensions['E'].width = 18
        ws.column_dimensions['F'].width = 18
        ws.column_dimensions['G'].width = 12
        ws.column_dimensions['H'].width = 14
        ws.column_dimensions['I'].width = 18
        ws.column_dimensions['J'].width = 40
        
        # Guardar Excel en memoria
        excel_buffer = BytesIO()
        wb.save(excel_buffer)
        excel_buffer.seek(0)
        excel_data = excel_buffer.getvalue()
        excel_filename = f"Parte_CD_{target_date.strftime('%Y%m%d')}_{modo}.xlsx"
        
        # =====================================================================
        # 5. ENVÍO DEL CORREO CON ADJUNTO
        # =====================================================================
        # 1. Le pasamos el usuario y contraseña que escribió en el modal
        connection = get_connection(
            backend='django.core.mail.backends.smtp.EmailBackend',
            host=settings.EMAIL_HOST,       # Mantenemos el servidor 
            port=settings.EMAIL_PORT,       # Mantenemos el puerto
            username=email_user,            # 👈 USUARIO DEL MODAL
            password=email_password,        # 👈 CONTRASEÑA DEL MODAL
            use_tls=settings.EMAIL_USE_TLS, # Mantenemos la seguridad
            fail_silently=False,
        )
        # 2. El remitente ahora es el correo del usuario, no el genérico
        email = EmailMessage(
            subject=subject,
            body=html_content,
            from_email=email_user,  # 👈 CORREO DEL USUARIO (¡Muy importante!)
            to=destinatarios,
            connection=connection
        )
        email.content_subtype = "html"
        
        #  ADJUNTAR EL EXCEL ⭐
        email.attach(
            excel_filename, 
            excel_data, 
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        
        # Enviar
        num_sent = email.send()
        
        return JsonResponse({
            'success': True,
            'message': f'Correo con Excel adjunto enviado correctamente a {", ".join(destinatarios)}'
        })
        
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Datos JSON inválidos'}, status=400)
    except Exception as e:
        logger.exception('Error en envío manual de Parte CD')
        return JsonResponse({'error': f'Error al enviar el correo: {str(e)}'}, status=500)



@login_required
def enviar_cuadro_mando_email(request):
    """
    Envía el Cuadro de Mando por correo con Excel adjunto.
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)
    
    try:
        data = json.loads(request.body)
        email_user = data.get('email_user', '').strip()
        email_password = data.get('email_password', '').strip()
        destinatarios_raw = data.get('destinatarios', '')
        fecha = data.get('fecha')
        modo = data.get('modo', 'diario')
        
        # Validar credenciales
        if not email_user or not email_password:
            return JsonResponse({'error': 'Usuario y contraseña son obligatorios'}, status=400)
        
        # Procesar destinatarios
        if isinstance(destinatarios_raw, str):
            destinatarios = [d.strip() for d in destinatarios_raw.split(',') if d.strip()]
        elif isinstance(destinatarios_raw, list):
            destinatarios = [str(d).strip() for d in destinatarios_raw if str(d).strip()]
        else:
            destinatarios = []
            
        if not destinatarios:
            if request.user.email:
                destinatarios = [request.user.email]
            else:
                return JsonResponse({'error': 'No hay destinatarios. Ingresa al menos uno.'}, status=400)
        
        # Calcular la fecha del reporte con la regla unificada
        from apps.ctos_info import _calcular_fecha_reporte

        try:
            fecha_sel = datetime.strptime(fecha, '%Y-%m-%d').date()
        except (TypeError, ValueError):
            fecha_sel = date.today()

        fecha_reporte = _calcular_fecha_reporte(fecha_sel, modo)

        # Generar Excel en memoria
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from io import BytesIO
        from datetime import datetime
        
        wb = Workbook()
        ws = wb.active
        ws.title = 'Cuadro de Mando'
        
        # Estilos
        header_font = Font(bold=True, color='FFFFFF')
        header_fill = PatternFill(start_color='2E5395', end_color='2E5395', fill_type='solid')
        section_fill = PatternFill(start_color='1F3864', end_color='1F3864', fill_type='solid')
        border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        
        row_num = 1
        
        # Cabecera
        ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=8)
        cell = ws.cell(row=row_num, column=1, value='📊 CUADRO DE MANDO - Circuitos 13kV')
        cell.font = Font(bold=True, size=14, color='FFFFFF')
        cell.fill = section_fill
        cell.alignment = Alignment(horizontal='center')
        row_num += 1
        
        # ✅ FIX: usar fecha_reporte en la cabecera del Excel
        ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=8)
        cell = ws.cell(
            row=row_num,
            column=1,
            value=f'Fecha: {fecha_reporte.strftime("%d/%m/%Y")} | Modo: {modo}'
        )
        cell.font = Font(bold=True, size=11)
        cell.fill = PatternFill(start_color='D9E2F3', end_color='D9E2F3', fill_type='solid')
        row_num += 2
        
        # ✅ FIX: usar fecha_reporte (día anterior) al obtener los datos,
        # para que el correo coincida con la vista HTML.
        data_cuadro, total, *_ = _obtener_datos_cuadro_mando(
            fecha_reporte.strftime('%Y-%m-%d'), modo=modo
        )
        
        # KPIs
        ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=8)
        cell = ws.cell(row=row_num, column=1, value=' Indicadores Principales')
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = section_fill
        row_num += 1
        
        headers_kpi = ['Clientes Afectados', 'Circuitos Afectados', 'Promedio Tiempo', 'Municipios']
        for col, header in enumerate(headers_kpi, 1):
            cell = ws.cell(row=row_num, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.border = border
        row_num += 1
        
        ws.cell(row=row_num, column=1, value=total.get('cli_af', 0))
        ws.cell(row=row_num, column=2, value=total.get('cir_af', 0))
        ws.cell(row=row_num, column=3, value=total.get('tiempo_str', '00:00'))
        ws.cell(row=row_num, column=4, value=len(data_cuadro))
        row_num += 2
        
        # Tabla de municipios
        ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=8)
        cell = ws.cell(row=row_num, column=1, value='️ Resumen por Municipio')
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = section_fill
        row_num += 1
        
        headers = ['Municipio', 'Población', 'Clientes', 'Cli. Afectados', 'Circuitos', 'Tiempo Prom.']
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=row_num, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.border = border
        row_num += 1
        
        for row_data in data_cuadro:
            ws.cell(row=row_num, column=1, value=row_data.get('municipio', ''))
            ws.cell(row=row_num, column=2, value=row_data.get('poblacion', 0))
            ws.cell(row=row_num, column=3, value=row_data.get('clientes', 0))
            ws.cell(row=row_num, column=4, value=row_data.get('clientes_afectados', 0))
            ws.cell(row=row_num, column=5, value=row_data.get('circuitos_afectados', 0))
            ws.cell(row=row_num, column=6, value=row_data.get('tiempo', '00:00'))
            row_num += 1
        
        # Guardar Excel
        excel_buffer = BytesIO()
        wb.save(excel_buffer)
        excel_buffer.seek(0)
        excel_data = excel_buffer.getvalue()
        
        # el nombre del archivo también usa la fecha del reporte
        excel_filename = f"Cuadro_Mando_{fecha_reporte.strftime('%Y%m%d')}_{modo}.xlsx"
        
        # Enviar correo
        from django.core.mail import EmailMessage
        from django.conf import settings
        from django.template.loader import render_to_string
        
        # el contexto recibe la fecha del reporte, no la seleccionada
        context = {
            'data': data_cuadro,
            'total': total,
            'fecha_reporte': fecha_reporte.strftime('%d/%m/%Y'),
            'modo': modo,
        }

        html_content = render_to_string('informes/cuadro_mando_email.html', context)

        subject = (
            f"📊 Cuadro de Mando — {fecha_reporte.strftime('%d/%m/%Y')} "
            f"({'Ayer' if modo == 'diario' else 'General'})"
        )

        # 1. Le pasamos el usuario y contraseña que escribió en el modal
        connection = get_connection(
            backend='django.core.mail.backends.smtp.EmailBackend',
            host=settings.EMAIL_HOST,       # Mantenemos el servidor 
            port=settings.EMAIL_PORT,       # Mantenemos el puerto
            username=email_user,            # 👈 USUARIO DEL MODAL
            password=email_password,        # 👈 CONTRASEÑA DEL MODAL
            use_tls=settings.EMAIL_USE_TLS, # Mantenemos la seguridad
            fail_silently=False,
        )
        # 2. El remitente ahora es el correo del usuario, no el genérico
        email = EmailMessage(
            subject=subject,
            body=html_content,
            from_email=email_user,  # 👈 CORREO DEL USUARIO (¡Muy importante!)
            to=destinatarios,
            connection=connection
        )
        email.content_subtype = "html"
        
        # Adjuntar Excel
        email.attach(excel_filename, excel_data, 
                    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        
        num_sent = email.send()
        
        return JsonResponse({
            'success': True,
            'message': f'Correo enviado correctamente a {", ".join(destinatarios)}'
        })
        
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Datos inválidos'}, status=400)
    except Exception as e:
        logger.exception('Error en envío manual de Cuadro de Mando')
        return JsonResponse({'error': f'Error al enviar el correo: {str(e)}'}, status=500)



# =========================================================================
# VISTA: ENVIAR TIEMPO CONTINUA POR CORREO
# =========================================================================
@login_required
def enviar_tiempo_continua_email(request):
    """
    Envía el informe de Tiempo Continua por correo con el documento Word adjunto.
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)

    try:
        data = json.loads(request.body)
        email_user = data.get('email_user', '').strip()
        email_password = data.get('email_password', '').strip()
        destinatarios_raw = data.get('destinatarios', '')
        fecha_str = data.get('fecha')

        # Validar credenciales
        if not email_user or not email_password:
            return JsonResponse({'error': 'Usuario y contraseña son obligatorios'}, status=400)

        # Procesar destinatarios
        if isinstance(destinatarios_raw, str):
            destinatarios = [d.strip() for d in destinatarios_raw.split(',') if d.strip()]
        elif isinstance(destinatarios_raw, list):
            destinatarios = [str(d).strip() for d in destinatarios_raw if str(d).strip()]
        else:
            destinatarios = []

        if not destinatarios:
            if request.user.email:
                destinatarios = [request.user.email]
            else:
                return JsonResponse({'error': 'No hay destinatarios. Ingresa al menos uno.'}, status=400)

        # Fecha seleccionada
        if fecha_str:
            try:
                fecha_seleccionada = datetime.strptime(fecha_str, '%Y-%m-%d').date()
            except ValueError:
                fecha_seleccionada = date.today() - timedelta(days=1)
        else:
            fecha_seleccionada = date.today() - timedelta(days=1)

        # Obtener datos del informe
        datos, promedios = _obtener_datos_tiempo_continua(fecha_seleccionada)

        # =====================================================================
        # 1. Generar HTML para el cuerpo del correo
        # =====================================================================
        context_email = {
            'fecha_reporte': fecha_seleccionada,
            'total_registros': len(datos),
            'promedios': promedios,
            'datos': datos[:10],  # Solo los primeros 10 para no saturar el correo
        }
        html_content = render_to_string('informes/tiempo_continua_email.html', context_email)

        # =====================================================================
        # 2. Generar el documento Word adjunto (igual que descargar_tiempo_continua)
        # =====================================================================
        from io import BytesIO

        # Función auxiliar para generar el HTML del Word (copiada de descargar_tiempo_continua)
        def generar_html_word(fecha, datos, promedios):
            html = f"""
            <html xmlns:o='urn:schemas-microsoft-com:office:office'
                  xmlns:w='urn:schemas-microsoft-com:office:word'
                  xmlns='http://www.w3.org/TR/REC-html40'>
            <head>
            <meta charset="utf-8">
            <title>Tiempo Continuo Ctos 13</title>
            <style>
            body {{ font-family: 'Calibri', 'Arial', sans-serif; font-size: 11pt; color: #333; }}
            h2 {{ color: #0d6efd; font-size: 16pt; margin-bottom: 5px; }}
            p {{ font-size: 10pt; color: #666; margin-top: 0; }}
            table {{ border-collapse: collapse; width: 100%; margin-top: 20px; }}
            th {{ background-color: #f8f9fa; border: 1px solid #dee2e6; padding: 10px; text-align: center; font-weight: bold; color: #495057; }}
            td {{ border: 1px solid #dee2e6; padding: 10px; text-align: center; vertical-align: middle; }}
            .footer {{ margin-top: 30px; font-size: 9pt; color: #888; text-align: right; }}
            .cruce {{ color: #d97706; font-size: 9pt; font-weight: bold; }}
            .stats-box {{ background: #f0f0f0; padding: 15px; margin-bottom: 20px; border-radius: 5px; border-left: 4px solid #0d6efd; }}
            </style>
            </head>
            <body>
            <h2>⏱️ Tiempo Continuo Ctos 13</h2>
            <p>Fecha del reporte: {fecha.strftime('%d/%m/%Y')} | Generado por SIGERE</p>
            <div class="stats-box">
                <strong>📊 Promedio General:</strong> {promedios['general']} ({promedios['count_general']} eventos)<br>
                <strong>📊 Promedio ≥ 3 horas:</strong> {promedios['3h']} ({promedios['count_3h']} eventos)<br>
                <strong>📊 Promedio ≥ 6 horas:</strong> {promedios['6h']} ({promedios['count_6h']} eventos)
            </div>
            <table>
            <thead>
            <tr>
            <th>Desconectivo</th>
            <th>Circuito</th>
            <th>Hora Abierto</th>
            <th>Hora Cerrado</th>
            <th>Tiempo Continuo</th>
            </tr>
            </thead>
            <tbody>
            """
            if not datos:
                html += "<tr><td colspan='5' style='text-align: center; padding: 20px; color: #888;'>No se encontraron registros para esta fecha.</td></tr>"
            else:
                for reg in datos:
                    cruce_text = "<br><span class='cruce'>(Cruce de día)</span>" if reg.get('es_cruce') else ""
                    hora_cerrado = reg.get('hora_cerrado', '--:--')
                    fecha_cerrado = reg.get('fecha_cerrado', '--/--')
                    if hora_cerrado == '---':
                        hora_cerrado = 'Aún Abierto'
                        fecha_cerrado = ''
                    html += f"""
                    <tr>
                    <td><strong>{reg.get('desconectivo', '---')}</strong></td>
                    <td>{reg.get('circuito', '---')}</td>
                    <td>{reg.get('hora_abierto', '--:--')}<br><span style='font-size:9pt; color:#666;'>{reg.get('fecha_abierto', '--/--')}</span></td>
                    <td>{hora_cerrado}<br><span style='font-size:9pt; color:#666;'>{fecha_cerrado}</span>{cruce_text}</td>
                    <td><strong>{reg.get('tiempo_str', '00:00:00')}</strong></td>
                    </tr>
                    """
            html += f"""
            </tbody>
            </table>
            <div class="footer">
            Sistema SIGERE - UNE Holguín | Generado automáticamente el {datetime.now().strftime('%d/%m/%Y a las %H:%M')}
            </div>
            </body>
            </html>
            """
            return html

        doc_html = generar_html_word(fecha_seleccionada, datos, promedios)
        doc_bytes = BytesIO()
        doc_bytes.write(doc_html.encode('utf-8'))
        doc_bytes.seek(0)

        # =====================================================================
        # 3. Enviar correo con el adjunto
        # =====================================================================
        from django.core.mail import EmailMessage, get_connection
        from django.conf import settings

        subject = f"⏱️ Tiempo Continua Ctos 13 - {fecha_seleccionada.strftime('%d/%m/%Y')}"

        # 1. Le pasamos el usuario y contraseña que escribió en el modal
        connection = get_connection(
            backend='django.core.mail.backends.smtp.EmailBackend',
            host=settings.EMAIL_HOST,       # Mantenemos el servidor 
            port=settings.EMAIL_PORT,       # Mantenemos el puerto
            username=email_user,            # 👈 USUARIO DEL MODAL
            password=email_password,        # 👈 CONTRASEÑA DEL MODAL
            use_tls=settings.EMAIL_USE_TLS, # Mantenemos la seguridad
            fail_silently=False,
        )
        # 2. El remitente ahora es el correo del usuario, no el genérico
        email = EmailMessage(
            subject=subject,
            body=html_content,
            from_email=email_user,  # 👈 CORREO DEL USUARIO (¡Muy importante!)
            to=destinatarios,
            connection=connection
        )
        email.content_subtype = "html"

        # Adjuntar el documento Word
        email.attach(
            f"Tiempo_Continua_Ctos13_{fecha_seleccionada.strftime('%Y%m%d')}.doc",
            doc_bytes.getvalue(),
            'application/msword'
        )
        email.send()

        return JsonResponse({
            'success': True,
            'message': f'Correo enviado correctamente a {", ".join(destinatarios)}'
        })

    except json.JSONDecodeError:
        return JsonResponse({'error': 'Datos JSON inválidos'}, status=400)
    except Exception as e:
        logger.exception('Error en envío manual de Tiempo Continua')
        return JsonResponse({'error': f'Error al enviar el correo: {str(e)}'}, status=500)





@login_required
def enviar_tiempo_afectacion_email(request):
    """
    Envía el informe de Tiempo de Afectación y Servicio por correo,
    adjuntando el documento Word generado por exportar_tiempo_afectacion_word.
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)

    try:
        data = json.loads(request.body)

        email_user = data.get('email_user', '').strip()
        email_password = data.get('email_password', '').strip()
        destinatarios_raw = data.get('destinatarios', '')
        fecha = data.get('fecha', '').strip()
        desconectivo = data.get('desconectivo', '').strip()
        modo = data.get('modo', '').strip()

        # Validar credenciales
        if not email_user or not email_password:
            return JsonResponse({'error': 'Usuario y contraseña son obligatorios'}, status=400)

        # Procesar destinatarios
        if isinstance(destinatarios_raw, str):
            destinatarios = [d.strip() for d in destinatarios_raw.split(',') if d.strip()]
        elif isinstance(destinatarios_raw, list):
            destinatarios = [str(d).strip() for d in destinatarios_raw if str(d).strip()]
        else:
            destinatarios = []

        if not destinatarios:
            if request.user.email:
                destinatarios = [request.user.email]
            else:
                return JsonResponse({'error': 'No hay destinatarios. Ingresa al menos uno.'}, status=400)

        # Construir fake request para reutilizar exportar_tiempo_afectacion_word
        from django.test import RequestFactory

        factory = RequestFactory()

        params = {}

        if fecha:
            params['fecha'] = fecha

        if desconectivo:
            params['desconectivo'] = desconectivo

        if modo:
            params['modo'] = modo

        fake_request = factory.get('/', params)
        fake_request.user = request.user

        # Generar Word usando la vista existente
        word_response = exportar_tiempo_afectacion_word(fake_request)

        if word_response.status_code != 200:
            return JsonResponse({'error': 'No se pudo generar el documento Word.'}, status=500)

        # Obtener nombre del archivo desde Content-Disposition
        content_disposition = word_response.get('Content-Disposition', '')
        match = re.search(r'filename="?([^";]+)"?', content_disposition)

        if match:
            filename = match.group(1)
        else:
            filename = f"Tiempo_Afectacion_Servicio_{datetime.now().strftime('%Y%m%d')}.doc"

        # Fecha legible para asunto/cuerpo
        try:
            if fecha:
                fecha_reporte = datetime.strptime(fecha, '%Y-%m-%d').date()
            else:
                fecha_reporte = date.today()
        except ValueError:
            fecha_reporte = date.today()

        subject = f"⏱️ Tiempo de Afectación y Servicio - {fecha_reporte.strftime('%d/%m/%Y')}"

        if desconectivo:
            subject += f" - {desconectivo}"

        filtro_html = ""
        if desconectivo:
            filtro_html = f"<p><strong>Filtro desconectivo:</strong> {desconectivo}</p>"

        html_content = f"""
        <html>
        <body style="font-family: Arial, sans-serif; color: #111;">
            <h2 style="margin-bottom: 5px;">⏱️ Tiempo de Afectación y Servicio</h2>
            <p><strong>Fecha:</strong> {fecha_reporte.strftime('%d/%m/%Y')}</p>
            {filtro_html}
            <p>Se adjunta el informe en formato Word.</p>
            <p style="color: #666; font-size: 12px;">
                SIGERE - UNE Holguín | Generado automáticamente
            </p>
        </body>
        </html>
        """

        # Conexión SMTP explícita
        # 1. Le pasamos el usuario y contraseña que escribió en el modal
        connection = get_connection(
            backend='django.core.mail.backends.smtp.EmailBackend',
            host=settings.EMAIL_HOST,       # Mantenemos el servidor 
            port=settings.EMAIL_PORT,       # Mantenemos el puerto
            username=email_user,            # 👈 USUARIO DEL MODAL
            password=email_password,        # 👈 CONTRASEÑA DEL MODAL
            use_tls=settings.EMAIL_USE_TLS, # Mantenemos la seguridad
            fail_silently=False,
        )
        # 2. El remitente ahora es el correo del usuario, no el genérico
        email = EmailMessage(
            subject=subject,
            body=html_content,
            from_email=email_user,  # 👈 CORREO DEL USUARIO (¡Muy importante!)
            to=destinatarios,
            connection=connection
        )

        email.content_subtype = 'html'

        email.attach(
            filename,
            word_response.content,
            'application/msword'
        )

        email.send()

        return JsonResponse({
            'success': True,
            'message': f'Correo con Word adjunto enviado correctamente a {", ".join(destinatarios)}'
        })

    except json.JSONDecodeError:
        return JsonResponse({'error': 'Datos JSON inválidos'}, status=400)

    except Exception as e:
        logger.exception('Error enviando Tiempo de Afectación y Servicio por correo')
        return JsonResponse({'error': f'Error al enviar el correo: {str(e)}'}, status=500)






# =========================================================================
# VISTA: ENVIAR PARTE DIARIO POR CORREO
# =========================================================================
@login_required
def enviar_parte_diario_email(request):
    """
    Envía el Parte Diario por correo con el Excel adjunto.
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)

    try:
        data = json.loads(request.body)
        fecha_str = data.get('fecha')
        modo = data.get('modo', 'diario')

        email_user = data.get('email_user', '').strip()
        email_password = data.get('email_password', '').strip()
        destinatarios_raw = data.get('destinatarios', '')
        fecha_str = data.get('fecha')

        # Validar credenciales
        if not email_user or not email_password:
            return JsonResponse({'error': 'Usuario y contraseña son obligatorios'}, status=400)

        # Procesar destinatarios
        if isinstance(destinatarios_raw, str):
            destinatarios = [d.strip() for d in destinatarios_raw.split(',') if d.strip()]
        elif isinstance(destinatarios_raw, list):
            destinatarios = [str(d).strip() for d in destinatarios_raw if str(d).strip()]
        else:
            destinatarios = []

        if not destinatarios:
            if request.user.email:
                destinatarios = [request.user.email]
            else:
                return JsonResponse({'error': 'No hay destinatarios. Ingresa al menos uno.'}, status=400)

        # Fecha seleccionada
        if fecha_str:
            try:
                fecha_sel = datetime.strptime(fecha_str, '%Y-%m-%d').date()
            except ValueError:
                fecha_sel = date.today()
        else:
            fecha_sel = date.today()

        fecha_reporte = _calcular_fecha_reporte(fecha_sel, modo)

        # =====================================================================
        # 1. Generar el Excel en memoria (reutilizando lógica de exportar_parte_diario_excel)
        # =====================================================================
        from django.test import RequestFactory
        factory = RequestFactory()
        fake_request = factory.get('/', {'fecha': fecha_seleccionada.strftime('%Y-%m-%d')})
        fake_request.user = request.user

        # Llamamos a la vista de exportación y capturamos el contenido
        excel_response = exportar_parte_diario_excel(fake_request)
        excel_data = excel_response.content

        # Obtener nombre del archivo desde Content-Disposition
        content_disposition = excel_response.get('Content-Disposition', '')
        match = re.search(r'filename="?([^";]+)"?', content_disposition)

        if match:
            excel_filename = match.group(1)
        else:
            excel_filename = f"Parte_Diario_{fecha_seleccionada.strftime('%Y%m%d')}.xlsx"

        # =====================================================================
        # 2. Generar HTML para el cuerpo del correo
        # =====================================================================
        context = _get_parte_diario_context(fecha_seleccionada, user=request.user)
        
        html_content = f"""
        <html>
        <body style="font-family: Arial, sans-serif; color: #111;">
            <h2 style="margin-bottom: 5px;">📋 Parte Diario - UEB Despacho Eléctrico Holguín</h2>
            <p><strong>Fecha:</strong> {fecha_seleccionada.strftime('%d/%m/%Y')}</p>
            <p><strong>Despachador:</strong> {context.get('despachador', 'N/A')}</p>
            <p>Se adjunta el informe completo en formato Excel.</p>
            <p style="color: #666; font-size: 12px;">
                SIGERE - UNE Holguín | Generado automáticamente el {datetime.now().strftime('%d/%m/%Y a las %H:%M')}
            </p>
        </body>
        </html>
        """

        subject = f"📋 Parte Diario - {fecha_seleccionada.strftime('%d/%m/%Y')}"

        # =====================================================================
        # 3. Enviar correo con el Excel adjunto
        # =====================================================================
        # 1. Le pasamos el usuario y contraseña que escribió en el modal
        connection = get_connection(
            backend='django.core.mail.backends.smtp.EmailBackend',
            host=settings.EMAIL_HOST,       # Mantenemos el servidor 
            port=settings.EMAIL_PORT,       # Mantenemos el puerto
            username=email_user,            # 👈 USUARIO DEL MODAL
            password=email_password,        # 👈 CONTRASEÑA DEL MODAL
            use_tls=settings.EMAIL_USE_TLS, # Mantenemos la seguridad
            fail_silently=False,
        )
        # 2. El remitente ahora es el correo del usuario, no el genérico
        email = EmailMessage(
            subject=subject,
            body=html_content,
            from_email=email_user,  # 👈 CORREO DEL USUARIO (¡Muy importante!)
            to=destinatarios,
            connection=connection
        )

        email.content_subtype = "html"

        # Adjuntar el Excel
        email.attach(
            excel_filename,
            excel_data,
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )

        email.send()

        return JsonResponse({
            'success': True,
            'message': f'Correo con Excel adjunto enviado correctamente a {", ".join(destinatarios)}'
        })

    except json.JSONDecodeError:
        return JsonResponse({'error': 'Datos JSON inválidos'}, status=400)

    except Exception as e:
        logger.exception('Error enviando Parte Diario por correo')
        return JsonResponse({'error': f'Error al enviar el correo: {str(e)}'}, status=500)
    



# =========================================================================
# VISTA: NOTA RESUMEN DÉFICIT (HTML)
# =========================================================================
@login_required
def nota_resumen_deficit(request):
    context = _get_nota_deficit_context(request)
    return render(request, 'informes/nota_resumen_deficit.html', context)

# =========================================================================
# VISTA: NOTA RESUMEN DÉFICIT - VARIANTE TIEMPO CONTINUO (HTML)
# =========================================================================
@login_required
def nota_resumen_deficit_tc(request):
    context = _get_nota_deficit_tc_context(request)
    return render(request, 'informes/nota_resumen_deficit_tc.html', context)

#=========================================================================
# VISTA: EXPORTAR NOTA DÉFICIT TC A WORD
#=========================================================================
@login_required
def exportar_nota_resumen_deficit_tc_word(request):
    """
    Genera un documento Word (.doc) con la Nota Resumen Déficit variante TC.
    Incluye tabla de TIEMPO CONTINUO (DESC, Circuito, Hora Abierto, Hora Cerrado, Tiempo).
    """
    from django.utils.html import escape
    from datetime import datetime
    import json

    # ---------------------------------------------------------------------
    # 1. Leer fecha y charts
    # ---------------------------------------------------------------------
    fecha_str = None
    charts = []

    if request.method == 'POST':
        try:
            body = json.loads(request.body.decode('utf-8'))
            fecha_str = body.get('fecha')
            charts = body.get('charts', []) or []
        except Exception as e:
            logger.error(f"Error parseando POST en exportar TC Word: {e}")
    else:
        fecha_str = request.GET.get('fecha')
        charts_raw = request.GET.get('charts', '[]')
        try:
            charts = json.loads(charts_raw)
        except (json.JSONDecodeError, TypeError):
            charts = []

    # ---------------------------------------------------------------------
    # 2. Contexto con fake GET request
    # ---------------------------------------------------------------------
    from django.test import RequestFactory
    factory = RequestFactory()
    params = {'fecha': fecha_str} if fecha_str else {}
    fake_request = factory.get('/', params)
    fake_request.user = request.user

    context = _get_nota_deficit_tc_context(fake_request)
    datos = context['datos']
    tiempo_continuo = context.get('tiempo_continuo', {})
    fecha_reporte = context['fecha_reporte']

    # ---------------------------------------------------------------------
    # 3. Imágenes de gráficos
    # ---------------------------------------------------------------------
    charts_html = ''
    for chart in charts:
        img_data = chart.get('data', '')
        if img_data and img_data.startswith('data:image'):
            charts_html += (
                f'<div style="text-align:center; margin:20px 0;">'
                f'<img src="{img_data}" '
                f'style="max-width:100%; height:auto; border:1px solid #ccc;" />'
                f'</div>'
            )

    def txt(v):
        return escape('' if v is None else str(v))

    def fmt_decimal(v):
        try:
            return format(float(v or 0), '.2f')
        except Exception:
            return '0.00'

    # ---------------------------------------------------------------------
    # 4. Párrafos comunes
    # ---------------------------------------------------------------------
    horas_af = datos.get('horas_afectadas', 0)
    horas_sup = datos.get('horas_deficit_sup', 0)
    madrugada = datos.get('madrugada_no_restablecer', False)

    if horas_af == 24:
        horas_af_txt = '24 horas'
    elif horas_af == 1:
        horas_af_txt = '1 hora'
    else:
        horas_af_txt = f'{horas_af} horas'

    if horas_sup == 24:
        horas_sup_txt = 'las 24 horas'
    elif horas_sup == 1:
        horas_sup_txt = '1 hora'
    else:
        horas_sup_txt = f'{horas_sup} horas'

    madrugada_txt = (
        ', en la madrugada de hoy no fue posible restablecer '
        'el servicio eléctrico en su totalidad'
        if madrugada else ''
    )

    # ---------------------------------------------------------------------
    # 5. Resumen TC
    # ---------------------------------------------------------------------
    resumen_tc = tiempo_continuo.get('resumen', {}) or {}
    total_tc = tiempo_continuo.get('total', 0) or 0
    promedios_tc = tiempo_continuo.get('promedios', {}) or {}
    datos_tc = tiempo_continuo.get('datos', []) or []

    parrafo_promedio = ''
    if total_tc > 0:
        max_tiempo = resumen_tc.get('max_tiempo_str', '00:00:00')
        max_nombre = resumen_tc.get('max_circuito_nombre', '')
        promedio_str = resumen_tc.get('tiempo_promedio_str', '00:00')
        promedio_dec = fmt_decimal(resumen_tc.get('tiempo_promedio_decimal', 0))

        max_frase = (f'({max_tiempo}) {txt(max_nombre)}'
                     if max_nombre else f'({max_tiempo})')

        parrafo_promedio = f"""
        <p class="parrafo">
            El tiempo promedio de afectación (tiempo continuo, sin tope de 24 h) fue de
            <b>{txt(promedio_str)} ({promedio_dec}) horas</b>.
            El máximo tiempo continuo que se afectó un circuito ayer fue de
            <b>{max_frase}</b>.
        </p>
        """

    if total_tc == 1:
        conteo_txt = 'Fue 1 el circuito con tiempo continuo registrado:'
    else:
        conteo_txt = f'Fueron {total_tc} los circuitos con tiempo continuo registrado:'

    # ---------------------------------------------------------------------
    # 6. Tabla TC
    # ---------------------------------------------------------------------
    filas_tc = []
    for reg in datos_tc:
        desconectivo = reg.get('desconectivo', '')
        circuito = reg.get('circuito', '')
        hora_abierto = reg.get('hora_abierto', '--:--')
        fecha_abierto = reg.get('fecha_abierto', '--/--')
        hora_cerrado = reg.get('hora_cerrado', '--:--')
        fecha_cerrado = reg.get('fecha_cerrado', '--/--')
        tiempo_str = reg.get('tiempo_str', '00:00:00')
        es_cruce = reg.get('es_cruce', False)

        if hora_cerrado == '---':
            hora_cerrado_txt = 'Aún Abierto'
            fecha_cerrado_txt = ''
        else:
            hora_cerrado_txt = hora_cerrado
            fecha_cerrado_txt = fecha_cerrado

        cruce_txt = ' <b>(Cruce)</b>' if es_cruce else ''

        filas_tc.append(
            f"<tr>"
            f"<td style='text-align:center; font-weight:bold;'>{txt(desconectivo)}</td>"
            f"<td style='text-align:left;'>{txt(circuito)}</td>"
            f"<td style='text-align:center;'>{txt(hora_abierto)}<br>"
            f"<span style='font-size:8pt; color:#666;'>{txt(fecha_abierto)}</span></td>"
            f"<td style='text-align:center;'>{txt(hora_cerrado_txt)}<br>"
            f"<span style='font-size:8pt; color:#666;'>{txt(fecha_cerrado_txt)}</span>{cruce_txt}</td>"
            f"<td style='text-align:center; font-weight:bold;'>{txt(tiempo_str)}</td>"
            f"</tr>"
        )

    if filas_tc:
        tabla_tc = f"""
        <table>
            <thead>
                <tr>
                    <th style="width:100px;">DESC</th>
                    <th>Circuito</th>
                    <th style="width:130px;">Hora Abierto</th>
                    <th style="width:130px;">Hora Cerrado</th>
                    <th style="width:120px;">Tiempo Continuo</th>
                </tr>
            </thead>
            <tbody>
                {''.join(filas_tc)}
            </tbody>
        </table>
        """

        promedios_html = f"""
        <p class="parrafo" style="font-size:10pt; color:#475569;">
            <b>Promedio general:</b> {txt(promedios_tc.get('general', '0.00 horas'))}
            ({promedios_tc.get('count_general', 0)} eventos) &nbsp;|&nbsp;
            <b>≥ 3 h:</b> {txt(promedios_tc.get('3h', '0.00 horas'))}
            ({promedios_tc.get('count_3h', 0)}) &nbsp;|&nbsp;
            <b>≥ 6 h:</b> {txt(promedios_tc.get('6h', '0.00 horas'))}
            ({promedios_tc.get('count_6h', 0)})
        </p>
        """
    else:
        tabla_tc = '<p class="parrafo">No se registraron eventos de tiempo continuo en esta fecha.</p>'
        promedios_html = ''

    # ---------------------------------------------------------------------
    # 7. HTML final del Word
    # ---------------------------------------------------------------------
    html = f"""
    <html xmlns:o='urn:schemas-microsoft-com:office:office'
          xmlns:w='urn:schemas-microsoft-com:office:word'
          xmlns='http://www.w3.org/TR/REC-html40'>
    <head>
        <meta charset="utf-8">
        <title>Nota Resumen Déficit (TC)</title>
        <style>
            @page {{ size: letter; margin: 2cm; }}
            body {{
                font-family: Calibri, Arial, sans-serif;
                font-size: 12pt; color: #222; line-height: 1.6;
            }}
            .fecha {{ text-align: right; font-weight: bold; margin-bottom: 8px; }}
            .lema {{
                text-align: center; font-style: italic; font-size: 11pt;
                color: #555; margin-bottom: 20px;
                border-bottom: 1px solid #ccc; padding-bottom: 12px;
            }}
            h1 {{
                font-size: 14pt; text-align: center; text-transform: uppercase;
                color: #1f3864; margin-bottom: 25px; line-height: 1.4;
            }}
            .parrafo {{ text-align: justify; margin: 12px 0; }}
            table {{ border-collapse: collapse; width: 100%; margin: 15px 0; }}
            th {{
                background: #1f3864; color: white; padding: 8px 6px;
                font-size: 10pt; text-align: center; border: 1px solid #1f3864;
            }}
            td {{
                border: 1px solid #999; padding: 6px;
                font-size: 10pt; vertical-align: middle;
            }}
            .firma {{
                margin-top: 40px; text-align: center;
                font-style: italic; color: #444;
            }}
            .footer {{
                margin-top: 30px; font-size: 8pt; color: #888;
                text-align: right; border-top: 1px solid #ddd; padding-top: 8px;
            }}
        </style>
    </head>
    <body>
        <div class="fecha">Holguín, {txt(context['fecha_hoy_texto'])}</div>
        <div class="lema">Año del Centenario del Comandante en Jefe Fidel Castro Ruz.</div>

        <h1>
            ¡Nota Informativa sobre el comportamiento de las afectaciones
            durante el {txt(context.get('fecha_texto_corto', context['fecha_texto']))},
            causadas por el déficit de generación!
        </h1>

        <p class="parrafo">
            En el día de ayer se afectó el servicio por déficit de capacidad de generación
            durante <b>{horas_af_txt}</b> del día{madrugada_txt}.
        </p>

        <p class="parrafo">
            En el día de ayer, el déficit se mantuvo por encima del máximo apagable durante
            <b>{horas_sup_txt}</b> del día.
        </p>

        {charts_html}

        {parrafo_promedio}

        <p class="parrafo"><b>{conteo_txt}</b></p>

        {tabla_tc}

        {promedios_html}

        <div class="firma">
            Ofrecemos disculpas por las molestias ocasionadas.
        </div>

        <div class="footer">
            Sistema SIGERE - UNE Holguín | Variante TC |
            Generado el {datetime.now().strftime('%d/%m/%Y a las %H:%M')}
        </div>
    </body>
    </html>
    """

    response = HttpResponse(
        html,
        content_type='application/msword; charset=utf-8'
    )
    response['Content-Disposition'] = (
        f'attachment; filename="Nota_Resumen_Deficit_TC_'
        f'{fecha_reporte.strftime("%Y%m%d")}.doc"'
    )
    return response


#=========================================================================
# VISTA: EXPORTAR NOTA DÉFICIT TC A EXCEL
#=========================================================================
@login_required
def exportar_nota_resumen_deficit_tc_excel(request):
    """
    Exporta la Nota Resumen Déficit variante TC a Excel (.xlsx).
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.chart import LineChart, Reference

    context = _get_nota_deficit_tc_context(request)
    datos = context['datos']
    tiempo_continuo = context.get('tiempo_continuo', {}) or {}
    fecha_reporte = context['fecha_reporte']

    wb = Workbook()
    ws = wb.active
    ws.title = 'Nota Déficit TC'

    # ---------------------------------------------------------------------
    # Estilos
    # ---------------------------------------------------------------------
    header_font = Font(bold=True, color='FFFFFF', size=11)
    header_fill = PatternFill(start_color='1F3864', end_color='1F3864', fill_type='solid')
    section_fill = PatternFill(start_color='2E5395', end_color='2E5395', fill_type='solid')
    subtitle_fill = PatternFill(start_color='D9E2F3', end_color='D9E2F3', fill_type='solid')
    total_fill = PatternFill(start_color='E7F1FF', end_color='E7F1FF', fill_type='solid')
    thin_side = Side(style='thin')
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    center_align = Alignment(horizontal='center', vertical='center', wrap_text=True)
    left_align = Alignment(horizontal='left', vertical='center', wrap_text=True)

    row_num = 1
    max_cols = 5  # DESC, Circuito, Hora Abierto, Hora Cerrado, Tiempo

    def write_title(text, cols=None, fill=None, font=None):
        nonlocal row_num
        cols = cols or max_cols
        fill = fill or section_fill
        font = font or Font(bold=True, color='FFFFFF', size=12)
        ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=cols)
        cell = ws.cell(row=row_num, column=1, value=text)
        cell.font = font
        cell.fill = fill
        cell.alignment = Alignment(horizontal='center', vertical='center')
        row_num += 1

    def write_blank():
        nonlocal row_num
        row_num += 1

    def write_paragraph(text, bold=False, italic=False):
        nonlocal row_num
        ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=max_cols)
        cell = ws.cell(row=row_num, column=1, value=text)
        cell.font = Font(bold=bold, italic=italic, size=11)
        cell.alignment = left_align
        row_num += 1

    # ---------------------------------------------------------------------
    # Cabecera
    # ---------------------------------------------------------------------
    write_title(
        'NOTA RESUMEN DÉFICIT (TC) - UEB Despacho Eléctrico Holguín',
        max_cols, section_fill,
        Font(bold=True, size=14, color='FFFFFF')
    )
    write_title(
        f"Holguín, {context['fecha_hoy_texto']}",
        max_cols, subtitle_fill,
        Font(bold=True, size=11, color='1F3864')
    )
    write_title(
        'Año del Centenario del Comandante en Jefe Fidel Castro Ruz.',
        max_cols, subtitle_fill,
        Font(italic=True, size=10, color='1F3864')
    )
    write_blank()

    fecha_titulo = context.get('fecha_texto_corto', context['fecha_texto'])
    write_title(
        f"¡Nota Informativa sobre el comportamiento de las afectaciones "
        f"durante el {fecha_titulo}, causadas por el déficit de generación!",
        max_cols, subtitle_fill,
        Font(bold=True, size=12, color='1F3864')
    )
    write_blank()

    # ---------------------------------------------------------------------
    # Párrafos
    # ---------------------------------------------------------------------
    horas_af = datos.get('horas_afectadas', 0)
    horas_sup = datos.get('horas_deficit_sup', 0)
    madrugada = datos.get('madrugada_no_restablecer', False)

    horas_af_txt = '24 horas' if horas_af == 24 else ('1 hora' if horas_af == 1 else f'{horas_af} horas')
    horas_sup_txt = 'las 24 horas' if horas_sup == 24 else ('1 hora' if horas_sup == 1 else f'{horas_sup} horas')
    madrugada_txt = ', en la madrugada de hoy no fue posible restablecer el servicio eléctrico en su totalidad' if madrugada else ''

    write_paragraph(
        f"En el día de ayer se afectó el servicio por déficit de capacidad de generación "
        f"durante {horas_af_txt} del día{madrugada_txt}."
    )
    write_paragraph(
        f"En el día de ayer, el déficit se mantuvo por encima del máximo apagable "
        f"durante {horas_sup_txt} del día."
    )

    # ---------------------------------------------------------------------
    # Resumen TC
    # ---------------------------------------------------------------------
    resumen_tc = tiempo_continuo.get('resumen', {}) or {}
    total_tc = tiempo_continuo.get('total', 0) or 0
    promedios_tc = tiempo_continuo.get('promedios', {}) or {}
    datos_tc = tiempo_continuo.get('datos', []) or []

    if total_tc > 0:
        promedio_str = resumen_tc.get('tiempo_promedio_str', '00:00')
        promedio_dec = format(float(resumen_tc.get('tiempo_promedio_decimal', 0)), '.2f')
        max_tiempo = resumen_tc.get('max_tiempo_str', '00:00:00')
        max_nombre = resumen_tc.get('max_circuito_nombre', '')

        write_paragraph(
            f"El tiempo promedio de afectación (tiempo continuo, sin tope de 24 h) "
            f"fue de {promedio_str} ({promedio_dec}) horas. "
            f"El máximo tiempo continuo que se afectó un circuito ayer fue de "
            f"({max_tiempo}) {max_nombre}."
        )

        conteo_txt = 'Fue 1 el circuito con tiempo continuo registrado:' if total_tc == 1 \
            else f'Fueron {total_tc} los circuitos con tiempo continuo registrado:'
        write_paragraph(conteo_txt, bold=True)

    write_blank()

    # ---------------------------------------------------------------------
    # Tabla TC
    # ---------------------------------------------------------------------
    headers = ['DESC', 'Circuito', 'Hora Abierto', 'Hora Cerrado', 'Tiempo Continuo']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=row_num, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = center_align
        cell.border = border
    row_num += 1

    if datos_tc:
        for reg in datos_tc:
            hora_cerrado = reg.get('hora_cerrado', '--:--')
            fecha_cerrado = reg.get('fecha_cerrado', '')

            if hora_cerrado == '---':
                hora_cerrado_txt = 'Aún Abierto'
                fecha_cerrado_txt = ''
            else:
                hora_cerrado_txt = hora_cerrado
                fecha_cerrado_txt = fecha_cerrado

            hora_abierto_txt = (
                f"{reg.get('hora_abierto', '--:--')} "
                f"{reg.get('fecha_abierto', '')}"
            ).strip()

            hora_cerrado_full = f"{hora_cerrado_txt} {fecha_cerrado_txt}".strip()

            values = [
                reg.get('desconectivo', ''),
                reg.get('circuito', ''),
                hora_abierto_txt,
                hora_cerrado_full,
                reg.get('tiempo_str', '00:00:00'),
            ]

            for col, val in enumerate(values, 1):
                cell = ws.cell(row=row_num, column=col, value=val)
                cell.border = border
                cell.alignment = center_align if col != 2 else left_align
                if col == 1 or col == 5:
                    cell.font = Font(bold=True)
            row_num += 1

        # Promedios
        row_num += 1
        write_title(
            f"Promedio general: {promedios_tc.get('general', '0.00 horas')} "
            f"({promedios_tc.get('count_general', 0)} eventos) | "
            f"≥ 3 h: {promedios_tc.get('3h', '0.00 horas')} ({promedios_tc.get('count_3h', 0)}) | "
            f"≥ 6 h: {promedios_tc.get('6h', '0.00 horas')} ({promedios_tc.get('count_6h', 0)})",
            max_cols, total_fill,
            Font(bold=True, size=10, color='1F3864')
        )
    else:
        ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=max_cols)
        cell = ws.cell(row=row_num, column=1, value='No se registraron eventos de tiempo continuo.')
        cell.alignment = center_align
        cell.border = border
        row_num += 1

    write_blank()
    write_paragraph('Ofrecemos disculpas por las molestias ocasionadas.', italic=True)
    write_blank()
    write_paragraph(
        f"Sistema SIGERE - UNE Holguín | Variante TC | Generado el "
        f"{datetime.now().strftime('%d/%m/%Y a las %H:%M')}",
        italic=True
    )

    # ---------------------------------------------------------------------
    # Hoja de gráficos
    # ---------------------------------------------------------------------
    if datos.get('grafico_data'):
        ws2 = wb.create_sheet('Gráfico Déficit')
        ws2.merge_cells('A1:D1')
        ws2['A1'] = f"Déficit del {context['fecha_texto']}"
        ws2['A1'].font = Font(bold=True, size=14)
        ws2['A1'].alignment = Alignment(horizontal='center')

        headers2 = ['Hora', 'Apagón (MW)', 'Bloque Promedio', 'Máximo Apagable']
        for col, h in enumerate(headers2, 1):
            cell = ws2.cell(row=3, column=col, value=h)
            cell.font = header_font
            cell.fill = header_fill
            cell.border = border
            cell.alignment = center_align

        for i, h in enumerate(datos['grafico_data'], start=4):
            ws2.cell(row=i, column=1, value=h.get('hora', '')).border = border
            ws2.cell(row=i, column=2, value=h.get('apagon', 0)).border = border
            ws2.cell(row=i, column=3, value=h.get('bloque_promedio', 0)).border = border
            ws2.cell(row=i, column=4, value=h.get('maximo_apagable', 0)).border = border

        try:
            chart = LineChart()
            chart.title = f"Déficit del {context['fecha_texto']}"
            chart.y_axis.title = 'MW'
            chart.x_axis.title = 'Hora'
            data_ref = Reference(ws2, min_col=2, max_col=4, min_row=3,
                                 max_row=3 + len(datos['grafico_data']))
            cats_ref = Reference(ws2, min_col=1, min_row=4,
                                 max_row=3 + len(datos['grafico_data']))
            chart.add_data(data_ref, titles_from_data=True)
            chart.set_categories(cats_ref)
            ws2.add_chart(chart, "F3")
        except Exception:
            pass

    # ---------------------------------------------------------------------
    # Anchos
    # ---------------------------------------------------------------------
    ws.column_dimensions['A'].width = 14
    ws.column_dimensions['B'].width = 40
    ws.column_dimensions['C'].width = 20
    ws.column_dimensions['D'].width = 20
    ws.column_dimensions['E'].width = 16

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = (
        f'attachment; filename="Nota_Resumen_Deficit_TC_'
        f'{fecha_reporte.strftime("%Y%m%d")}.xlsx"'
    )
    wb.save(response)
    return response



#=========================================================================
# VISTA: ENVIAR NOTA DÉFICIT TC POR CORREO
#=========================================================================
@login_required
def enviar_nota_resumen_deficit_tc_email(request):
    """
    Envía la Nota Resumen Déficit variante TC por correo con Word adjunto.
    Incluye:
      - Gráficos capturados por Chart.js (payload.charts)
      - Tabla de TIEMPO CONTINUO (DESC, Circuito, Hora Abierto, Hora Cerrado, Tiempo)
      - Promedios general / ≥3h / ≥6h
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)

    try:
        # -----------------------------------------------------------------
        # 1. Parsear payload
        # -----------------------------------------------------------------
        data = json.loads(request.body)
        email_user = data.get('email_user', '').strip()
        email_password = data.get('email_password', '').strip()
        destinatarios_raw = data.get('destinatarios', '')
        fecha_str = data.get('fecha')
        charts = data.get('charts', []) or []

        if not email_user or not email_password:
            return JsonResponse(
                {'error': 'Usuario y contraseña son obligatorios'}, status=400
            )

        # Destinatarios
        if isinstance(destinatarios_raw, str):
            destinatarios = [d.strip() for d in destinatarios_raw.split(',') if d.strip()]
        elif isinstance(destinatarios_raw, list):
            destinatarios = [str(d).strip() for d in destinatarios_raw if str(d).strip()]
        else:
            destinatarios = []

        if not destinatarios:
            if request.user.email:
                destinatarios = [request.user.email]
            else:
                return JsonResponse(
                    {'error': 'No hay destinatarios válidos'}, status=400
                )

        # -----------------------------------------------------------------
        # 2. Generar el Word adjunto (vía POST JSON para no romper URLs)
        # -----------------------------------------------------------------
        from django.test import RequestFactory
        factory = RequestFactory()

        word_body = json.dumps({
            'fecha': fecha_str or '',
            'charts': charts
        }).encode('utf-8')

        fake_word_req = factory.post(
            '/',
            data=word_body,
            content_type='application/json'
        )
        fake_word_req.user = request.user

        word_response = exportar_nota_resumen_deficit_tc_word(fake_word_req)
        word_bytes = word_response.content

        content_disp = word_response.get('Content-Disposition', '')
        m = re.search(r'filename="?([^";]+)"?', content_disp)
        filename = m.group(1) if m else (
            f"Nota_Deficit_TC_{datetime.now().strftime('%Y%m%d')}.doc"
        )

        # -----------------------------------------------------------------
        # 3. Contexto TC (para datos de párrafos y tabla)
        # -----------------------------------------------------------------
        fake_ctx_req = factory.get('/', {'fecha': fecha_str or ''})
        fake_ctx_req.user = request.user

        context = _get_nota_deficit_tc_context(fake_ctx_req)
        datos = context.get('datos', {}) or {}
        tc = context.get('tiempo_continuo', {}) or {}

        # -----------------------------------------------------------------
        # 4. Inyectar gráficos Base64
        # -----------------------------------------------------------------
        charts_html = ''
        for chart in charts:
            img_data = chart.get('data', '')
            chart_id = chart.get('id', '')
            if not (img_data and img_data.startswith('data:image')):
                continue

            if chart_id == 'graficoDeficit':
                titulo = f'📈 Déficit del {context["fecha_reporte"].strftime("%d/%m/%Y")}'
            elif chart_id == 'graficoDeficitSeleccionado':
                titulo = (
                    f'📉 Comportamiento déficit del '
                    f'{context["fecha_seleccionada"].strftime("%d/%m/%Y")} hasta las 6 am'
                )
            else:
                titulo = ''

            charts_html += (
                f'<div style="text-align:center; margin:20px 0;">'
                f'<h3 style="color:#1f3864; font-size:13px; margin:10px 0;">{titulo}</h3>'
                f'<img src="{img_data}" style="max-width:100%; height:auto; '
                f'border:1px solid #ccc;" />'
                f'</div>'
            )

        # -----------------------------------------------------------------
        # 5. Párrafos con la MISMA lógica que el template
        # -----------------------------------------------------------------
        horas_af = int(datos.get('horas_afectadas', 0) or 0)
        horas_sup = int(datos.get('horas_deficit_sup', 0) or 0)
        madrugada = bool(datos.get('madrugada_no_restablecer', False))

        if horas_af == 24:
            horas_af_txt = '24 horas'
        elif horas_af == 1:
            horas_af_txt = '1 hora'
        else:
            horas_af_txt = f'{horas_af} horas'

        if horas_sup == 24:
            horas_sup_txt = 'las 24 horas'
        elif horas_sup == 1:
            horas_sup_txt = '1 hora'
        else:
            horas_sup_txt = f'{horas_sup} horas'

        madrugada_txt = (
            ', en la madrugada de hoy no fue posible restablecer '
            'el servicio eléctrico en su totalidad'
            if madrugada else ''
        )

        # -----------------------------------------------------------------
        # 6. Resumen TC y tabla
        # -----------------------------------------------------------------
        resumen_tc = tc.get('resumen', {}) or {}
        promedios_tc = tc.get('promedios', {}) or {}
        datos_tc = tc.get('datos', []) or []
        total_tc = int(tc.get('total', 0) or 0)

        def esc(v):
            return escape('' if v is None else str(v))

        # Filas de la tabla TC
        filas_html = ''
        for reg in datos_tc:
            hora_cerrado = reg.get('hora_cerrado', '--:--')
            fecha_cerrado = reg.get('fecha_cerrado', '')
            if hora_cerrado == '---':
                hora_cerrado_txt = 'Aún Abierto'
                fecha_cerrado_txt = ''
            else:
                hora_cerrado_txt = hora_cerrado
                fecha_cerrado_txt = fecha_cerrado

            cruce_txt = (
                ' <span style="color:#b45309; font-size:10px;">(Cruce)</span>'
                if reg.get('es_cruce') else ''
            )

            filas_html += (
                f"<tr>"
                f"<td style='border:1px solid #999; padding:5px; text-align:center;'>"
                f"<b>{esc(reg.get('desconectivo',''))}</b></td>"
                f"<td style='border:1px solid #999; padding:5px;'>"
                f"{esc(reg.get('circuito',''))}</td>"
                f"<td style='border:1px solid #999; padding:5px; text-align:center;'>"
                f"{esc(reg.get('hora_abierto','--:--'))}<br>"
                f"<small style='color:#666;'>{esc(reg.get('fecha_abierto',''))}</small></td>"
                f"<td style='border:1px solid #999; padding:5px; text-align:center;'>"
                f"{esc(hora_cerrado_txt)}<br>"
                f"<small style='color:#666;'>{esc(fecha_cerrado_txt)}</small>"
                f"{cruce_txt}</td>"
                f"<td style='border:1px solid #999; padding:5px; text-align:center;'>"
                f"<b>{esc(reg.get('tiempo_str','00:00:00'))}</b></td>"
                f"</tr>"
            )

        if not filas_html:
            filas_html = (
                "<tr><td colspan='5' style='border:1px solid #999; padding:12px; "
                "text-align:center; color:#888;'>"
                "No se registraron eventos de tiempo continuo.</td></tr>"
            )

        # Párrafo de promedio y máximo (TC)
        parrafo_promedio = ''
        if total_tc > 0:
            prom_str = resumen_tc.get('tiempo_promedio_str', '00:00')
            prom_dec = resumen_tc.get('tiempo_promedio_decimal', 0)
            max_str = resumen_tc.get('max_tiempo_str', '00:00:00')
            max_nombre = resumen_tc.get('max_circuito_nombre', '')

            parrafo_promedio = (
                f"<p style='text-align:justify; margin:14px 0;'>"
                f"El tiempo promedio de afectación (tiempo continuo, sin tope de 24 h) "
                f"fue de <b>{esc(prom_str)} ({prom_dec}) horas</b>. "
                f"El máximo tiempo continuo que se afectó un circuito ayer fue de "
                f"<b>({esc(max_str)}) {esc(max_nombre)}</b>."
                f"</p>"
            )

        # Texto del conteo
        if total_tc == 1:
            conteo_txt = 'Fue 1 el circuito con tiempo continuo registrado:'
        else:
            conteo_txt = f'Fueron {total_tc} los circuitos con tiempo continuo registrado:'

        # Párrafo de promedios (general / 3h / 6h)
        promedios_html = f"""
        <p style="font-size:12px; color:#475569; margin:8px 0;">
            <b>Promedio general:</b> {esc(promedios_tc.get('general','0.00 horas'))}
            ({promedios_tc.get('count_general',0)} eventos) &nbsp;|&nbsp;
            <b>≥ 3 h:</b> {esc(promedios_tc.get('3h','0.00 horas'))}
            ({promedios_tc.get('count_3h',0)}) &nbsp;|&nbsp;
            <b>≥ 6 h:</b> {esc(promedios_tc.get('6h','0.00 horas'))}
            ({promedios_tc.get('count_6h',0)})
        </p>
        """

        # -----------------------------------------------------------------
        # 7. HTML del correo
        # -----------------------------------------------------------------
        fecha_corta = context.get('fecha_texto_corto') or context.get('fecha_texto', '')

        html_content = f"""
        <html>
        <body style="font-family: Calibri, Arial, sans-serif; color:#222;
                     font-size:14px; line-height:1.7; max-width:800px; margin:auto;">

            <div style="text-align:right; font-weight:bold; margin-bottom:8px;">
                Holguín, {esc(context.get('fecha_hoy_texto',''))}
            </div>

            <div style="text-align:center; font-style:italic; color:#555;
                        border-bottom:2px solid #e0e0e0; padding-bottom:12px;
                        margin-bottom:20px;">
                Año del Centenario del Comandante en Jefe Fidel Castro Ruz.
            </div>

            <div style="text-align:center; font-size:16px; font-weight:bold;
                        color:#1f3864; text-transform:uppercase;
                        margin-bottom:25px; line-height:1.5;">
                ¡Nota Informativa sobre el comportamiento de las afectaciones
                durante el {esc(fecha_corta)}, causadas por el déficit de generación!
            </div>

            <p style="text-align:justify; margin-bottom:14px;">
                En el día de ayer se afectó el servicio por déficit de capacidad de
                generación durante <b>{horas_af_txt}</b> del día{madrugada_txt}.
            </p>

            <p style="text-align:justify; margin-bottom:14px;">
                En el día de ayer, el déficit se mantuvo por encima del máximo apagable
                durante <b>{horas_sup_txt}</b> del día.
            </p>

            {charts_html}

            {parrafo_promedio}

            <p style="text-align:justify; margin-bottom:14px;">
                <b>{esc(conteo_txt)}</b>
            </p>

            <table style="width:100%; border-collapse:collapse; margin:15px 0;">
                <thead>
                    <tr>
                        <th style="background:#1f3864; color:#fff; padding:8px;
                                   border:1px solid #1f3864; font-size:12px;">DESC</th>
                        <th style="background:#1f3864; color:#fff; padding:8px;
                                   border:1px solid #1f3864; font-size:12px;">Circuito</th>
                        <th style="background:#1f3864; color:#fff; padding:8px;
                                   border:1px solid #1f3864; font-size:12px;">Hora Abierto</th>
                        <th style="background:#1f3864; color:#fff; padding:8px;
                                   border:1px solid #1f3864; font-size:12px;">Hora Cerrado</th>
                        <th style="background:#1f3864; color:#fff; padding:8px;
                                   border:1px solid #1f3864; font-size:12px;">Tiempo Continuo</th>
                    </tr>
                </thead>
                <tbody>
                    {filas_html}
                </tbody>
            </table>

            {promedios_html}

            <p style="text-align:center; font-style:italic; margin-top:35px; color:#444;">
                Ofrecemos disculpas por las molestias ocasionadas.
            </p>

            <hr style="border:none; border-top:1px solid #ddd; margin-top:25px;">
            <div style="font-size:11px; color:#888; text-align:right;">
                Sistema SIGERE - UNE Holguín | Variante TC
            </div>
        </body>
        </html>
        """

        # -----------------------------------------------------------------
        # 8. Enviar
        # -----------------------------------------------------------------
        subject = (
            f"📊 Nota Déficit (TC) - "
            f"{context.get('fecha_texto', fecha_corta)}"
        )

        connection = get_connection(
            backend='django.core.mail.backends.smtp.EmailBackend',
            host=settings.EMAIL_HOST,
            port=settings.EMAIL_PORT,
            username=email_user,
            password=email_password,
            use_tls=settings.EMAIL_USE_TLS,
            fail_silently=False,
        )
        email = EmailMessage(
            subject=subject,
            body=html_content,
            from_email=email_user,
            to=destinatarios,
            connection=connection,
        )
        email.content_subtype = 'html'
        email.attach(filename, word_bytes, 'application/msword')
        email.send()

        return JsonResponse({
            'success': True,
            'message': f'Correo enviado correctamente a {", ".join(destinatarios)}'
        })

    except json.JSONDecodeError:
        return JsonResponse({'error': 'Datos JSON inválidos'}, status=400)
    except Exception as e:
        logger.exception('Error enviando Nota Déficit TC')
        return JsonResponse({'error': f'Error al enviar: {str(e)}'}, status=500)
    
    
#=========================================================================
# VISTA: EXPORTAR NOTA DÉFICIT A WORD
#=========================================================================
@login_required
def exportar_nota_resumen_deficit_word(request):
    """
    Genera un documento Word (.doc) con la Nota Resumen Déficit.
    Acepta GET (compatibilidad) o POST con JSON {fecha, charts}.
    """
    from django.utils.html import escape
    from datetime import datetime
    import json

    # =====================================================================
    # 1. Leer fecha y charts (POST JSON o GET query)
    # =====================================================================
    fecha_str = None
    charts = []

    if request.method == 'POST':
        try:
            body = json.loads(request.body.decode('utf-8'))
            fecha_str = body.get('fecha')
            charts = body.get('charts', []) or []
        except Exception as e:
            logger.error(f"Error parseando POST en exportar Word: {e}")
    else:
        fecha_str = request.GET.get('fecha')
        charts_raw = request.GET.get('charts', '[]')
        try:
            charts = json.loads(charts_raw)
        except (json.JSONDecodeError, TypeError):
            charts = []

    # =====================================================================
    # 2. Construir el contexto con un fake GET request
    #    (porque _get_nota_deficit_context espera request.GET)
    # =====================================================================
    from django.test import RequestFactory
    factory = RequestFactory()
    params = {'fecha': fecha_str} if fecha_str else {}
    fake_request = factory.get('/', params)
    fake_request.user = request.user

    context = _get_nota_deficit_context(fake_request)
    datos = context['datos']
    fecha_reporte = context['fecha_reporte']

    # =====================================================================
    # 3. Convertir las imágenes Base64 a <img> incrustadas
    # =====================================================================
    charts_html = ''
    for chart in charts:
        img_data = chart.get('data', '')
        if img_data and img_data.startswith('data:image'):
            charts_html += (
                f'<div style="text-align:center; margin:20px 0;">'
                f'<img src="{img_data}" '
                f'style="max-width:100%; height:auto; border:1px solid #ccc;" />'
                f'</div>'
            )

    logger.info(f"📄 Word: {len(charts)} gráficos recibidos, "
                f"{charts_html.count('<img')} imágenes incrustadas")

    def txt(v):
        return escape('' if v is None else str(v))

    def fmt_decimal(v):
        try:
            return format(float(v or 0), '.2f')
        except Exception:
            return '0.00'

    # =====================================================================
    # 4. Párrafos (igual que antes)
    # =====================================================================
    horas_af = datos.get('horas_afectadas', 0)
    horas_sup = datos.get('horas_deficit_sup', 0)
    madrugada = datos.get('madrugada_no_restablecer', False)

    if horas_af == 24:
        horas_af_txt = '24 horas'
    elif horas_af == 1:
        horas_af_txt = '1 hora'
    else:
        horas_af_txt = f'{horas_af} horas'

    if horas_sup == 24:
        horas_sup_txt = 'las 24 horas'
    elif horas_sup == 1:
        horas_sup_txt = '1 hora'
    else:
        horas_sup_txt = f'{horas_sup} horas'

    madrugada_txt = (
        ', en la madrugada de hoy no fue posible restablecer '
        'el servicio eléctrico en su totalidad'
        if madrugada else ''
    )

    total_circuitos = datos.get('total_circuitos', len(datos.get('circuitos', [])))
    promedio_str = datos.get('tiempo_promedio_str', '0:00')
    promedio_dec = fmt_decimal(datos.get('tiempo_promedio_decimal', 0))
    max_tiempo = datos.get('max_tiempo_str', '0:00')
    max_nombre = datos.get('max_circuito_nombre', '')

    parrafo_promedio = ''
    if total_circuitos > 0:
        max_frase = (f'({max_tiempo}) {txt(max_nombre)} (déficit)'
                     if max_nombre else f'({max_tiempo}) (déficit)')
        parrafo_promedio = f"""
        <p class="parrafo">
            El tiempo promedio de afectación por déficit de generación en el día fue de
            <b>{txt(promedio_str)} ({promedio_dec}) horas</b>.
            El máximo tiempo continuo que se afectó un circuito ayer fue de
            <b>{max_frase}</b>.
        </p>
        """

    if total_circuitos == 1:
        conteo_txt = 'Fue 1 el circuito afectado:'
    else:
        conteo_txt = f'Fueron {total_circuitos} los circuitos afectados:'

    # Tabla de circuitos
    filas_circ = []
    for c in datos.get('circuitos', []):
        tiempo = c.get('tiempo_total', c.get('hora', '---'))
        filas_circ.append(
            f"<tr>"
            f"<td style='text-align:center;'>{c.get('no', '')}</td>"
            f"<td style='text-align:left;'>{txt(c.get('nombre', ''))}</td>"
            f"<td style='text-align:center; font-weight:bold;'>{txt(tiempo)}</td>"
            f"</tr>"
        )

    if filas_circ:
        tabla_circuitos = f"""
        <table>
            <thead>
                <tr>
                    <th style="width:60px;">No</th>
                    <th>Circuito</th>
                    <th style="width:130px;">Tiempo Total</th>
                </tr>
            </thead>
            <tbody>
                {''.join(filas_circ)}
            </tbody>
        </table>
        """
    else:
        tabla_circuitos = (
            '<p class="parrafo">No se registraron circuitos afectados '
            'por déficit en esta fecha.</p>'
        )

    # =====================================================================
    # 5. HTML final del Word
    # =====================================================================
    html = f"""
    <html xmlns:o='urn:schemas-microsoft-com:office:office'
          xmlns:w='urn:schemas-microsoft-com:office:word'
          xmlns='http://www.w3.org/TR/REC-html40'>
    <head>
        <meta charset="utf-8">
        <title>Nota Resumen Déficit</title>
        <style>
            @page {{ size: letter; margin: 2cm; }}
            body {{
                font-family: Calibri, Arial, sans-serif;
                font-size: 12pt; color: #222; line-height: 1.6;
            }}
            .fecha {{ text-align: right; font-weight: bold; margin-bottom: 8px; }}
            .lema {{
                text-align: center; font-style: italic; font-size: 11pt;
                color: #555; margin-bottom: 20px;
                border-bottom: 1px solid #ccc; padding-bottom: 12px;
            }}
            h1 {{
                font-size: 14pt; text-align: center; text-transform: uppercase;
                color: #1f3864; margin-bottom: 25px; line-height: 1.4;
            }}
            h2 {{
                font-size: 12pt; color: #1f3864; margin-top: 20px;
                border-bottom: 1px solid #d9e2f3; padding-bottom: 5px;
            }}
            .parrafo {{ text-align: justify; margin: 12px 0; }}
            table {{ border-collapse: collapse; width: 100%; margin: 15px 0; }}
            th {{
                background: #1f3864; color: white; padding: 8px 6px;
                font-size: 10pt; text-align: center; border: 1px solid #1f3864;
            }}
            td {{
                border: 1px solid #999; padding: 6px;
                font-size: 10pt; vertical-align: middle;
            }}
            .firma {{
                margin-top: 40px; text-align: center;
                font-style: italic; color: #444;
            }}
            .footer {{
                margin-top: 30px; font-size: 8pt; color: #888;
                text-align: right; border-top: 1px solid #ddd; padding-top: 8px;
            }}
            .chart-img {{
                text-align: center; margin: 20px 0;
                page-break-inside: avoid;
            }}
            .chart-img img {{
                max-width: 100%; height: auto; border: 1px solid #ccc;
            }}
        </style>
    </head>
    <body>
        <div class="fecha">Holguín, {txt(context['fecha_hoy_texto'])}</div>
        <div class="lema">Año del Centenario del Comandante en Jefe Fidel Castro Ruz.</div>

        <h1>
            ¡Nota Informativa sobre el comportamiento de las afectaciones
            durante el {txt(context.get('fecha_texto_corto', context['fecha_texto']))},
            causadas por el déficit de generación!
        </h1>

        <p class="parrafo">
            En el día de ayer se afectó el servicio por déficit de capacidad de generación
            durante <b>{horas_af_txt}</b> del día{madrugada_txt}.
        </p>

        <p class="parrafo">
            En el día de ayer, el déficit se mantuvo por encima del máximo apagable durante
            <b>{horas_sup_txt}</b> del día.
        </p>

        {charts_html}

        {parrafo_promedio}

        <p class="parrafo"><b>{conteo_txt}</b></p>

        {tabla_circuitos}

        <div class="firma">
            Ofrecemos disculpas por las molestias ocasionadas.
        </div>

        <div class="footer">
            Sistema SIGERE - UNE Holguín |
            Generado el {datetime.now().strftime('%d/%m/%Y a las %H:%M')}
        </div>
    </body>
    </html>
    """

    response = HttpResponse(
        html,
        content_type='application/msword; charset=utf-8'
    )
    response['Content-Disposition'] = (
        f'attachment; filename="Nota_Resumen_Deficit_'
        f'{fecha_reporte.strftime("%Y%m%d")}.doc"'
    )
    return response




#=========================================================================
# VISTA: EXPORTAR NOTA DÉFICIT A EXCEL
#=========================================================================
@login_required
def exportar_nota_resumen_deficit_excel(request):
    """
    Exporta la Nota Resumen Déficit a Excel (.xlsx).
    Incluye: encabezado, párrafos, promedio, máximo y tabla con Tiempo Total.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.chart import LineChart, Reference

    context = _get_nota_deficit_context(request)
    datos = context['datos']
    fecha_reporte = context['fecha_reporte']

    wb = Workbook()
    ws = wb.active
    ws.title = 'Nota Déficit'

    #=====================================================================
    # Estilos
    #=====================================================================
    header_font = Font(bold=True, color='FFFFFF', size=11)
    header_fill = PatternFill(start_color='1F3864', end_color='1F3864', fill_type='solid')
    section_fill = PatternFill(start_color='2E5395', end_color='2E5395', fill_type='solid')
    subtitle_fill = PatternFill(start_color='D9E2F3', end_color='D9E2F3', fill_type='solid')
    total_fill = PatternFill(start_color='E7F1FF', end_color='E7F1FF', fill_type='solid')
    thin_side = Side(style='thin')
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    center_align = Alignment(horizontal='center', vertical='center', wrap_text=True)
    left_align = Alignment(horizontal='left', vertical='center', wrap_text=True)
    right_align = Alignment(horizontal='right', vertical='center')

    row_num = 1
    max_cols = 3  # No, Circuito, Tiempo Total

    #=====================================================================
    # Funciones auxiliares
    #=====================================================================
    def write_title(text, cols=None, fill=None, font=None):
        nonlocal row_num
        cols = cols or max_cols
        fill = fill or section_fill
        font = font or Font(bold=True, color='FFFFFF', size=12)
        ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=cols)
        cell = ws.cell(row=row_num, column=1, value=text)
        cell.font = font
        cell.fill = fill
        cell.alignment = Alignment(horizontal='center', vertical='center')
        row_num += 1

    def write_blank():
        nonlocal row_num
        row_num += 1

    def write_paragraph(text, bold=False, italic=False):
        nonlocal row_num
        ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=max_cols)
        cell = ws.cell(row=row_num, column=1, value=text)
        cell.font = Font(bold=bold, italic=italic, size=11)
        cell.alignment = left_align
        row_num += 1

    #=====================================================================
    # Cabecera
    #=====================================================================
    write_title(
        'NOTA RESUMEN DÉFICIT - UEB Despacho Eléctrico Holguín',
        max_cols, section_fill,
        Font(bold=True, size=14, color='FFFFFF')
    )
    write_title(
        f"Holguín, {context['fecha_hoy_texto']}",
        max_cols, subtitle_fill,
        Font(bold=True, size=11, color='1F3864')
    )
    write_title(
        'Año del Centenario del Comandante en Jefe Fidel Castro Ruz.',
        max_cols, subtitle_fill,
        Font(italic=True, size=10, color='1F3864')
    )
    write_blank()

    #=====================================================================
    # Título principal
    #=====================================================================
    fecha_titulo = context.get('fecha_texto_corto', context['fecha_texto'])
    write_title(
        f"¡Nota Informativa sobre el comportamiento de las afectaciones "
        f"durante el {fecha_titulo}, causadas por el déficit de generación!",
        max_cols, subtitle_fill,
        Font(bold=True, size=12, color='1F3864')
    )
    write_blank()

    #=====================================================================
    # Párrafos
    #=====================================================================
    horas_af = datos.get('horas_afectadas', 0)
    horas_sup = datos.get('horas_deficit_sup', 0)
    madrugada = datos.get('madrugada_no_restablecer', False)

    horas_af_txt = '24 horas' if horas_af == 24 else ('1 hora' if horas_af == 1 else f'{horas_af} horas')
    horas_sup_txt = 'las 24 horas' if horas_sup == 24 else ('1 hora' if horas_sup == 1 else f'{horas_sup} horas')
    madrugada_txt = ', en la madrugada de hoy no fue posible restablecer el servicio eléctrico en su totalidad' if madrugada else ''

    write_paragraph(
        f"En el día de ayer se afectó el servicio por déficit de capacidad de generación "
        f"durante {horas_af_txt} del día{madrugada_txt}."
    )
    write_paragraph(
        f"En el día de ayer, el déficit se mantuvo por encima del máximo apagable "
        f"durante {horas_sup_txt} del día."
    )

    total_circuitos = datos.get('total_circuitos', len(datos.get('circuitos', [])))
    if total_circuitos > 0:
        promedio_str = datos.get('tiempo_promedio_str', '0:00')
        promedio_dec = format(float(datos.get('tiempo_promedio_decimal', 0)), '.2f')
        max_tiempo = datos.get('max_tiempo_str', '0:00')
        max_nombre = datos.get('max_circuito_nombre', '')

        write_paragraph(
            f"El tiempo promedio de afectación por déficit de generación en el día fue de "
            f"{promedio_str} ({promedio_dec}) horas. "
            f"El máximo tiempo continuo que se afectó un circuito ayer fue de "
            f"({max_tiempo}) {max_nombre} (déficit)."
        )

        conteo_txt = 'Fue 1 el circuito afectado:' if total_circuitos == 1 else f'Fueron {total_circuitos} los circuitos afectados:'
        write_paragraph(conteo_txt, bold=True)

    write_blank()

    #=====================================================================
    # Tabla de circuitos
    #=====================================================================
    headers = ['No', 'Circuito', 'Tiempo Total']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=row_num, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = center_align
        cell.border = border
    row_num += 1

    circuitos = datos.get('circuitos', [])
    if circuitos:
        for c in circuitos:
            tiempo = c.get('tiempo_total', c.get('hora', '---'))

            cell_no = ws.cell(row=row_num, column=1, value=c.get('no', ''))
            cell_no.alignment = center_align
            cell_no.border = border

            cell_nom = ws.cell(row=row_num, column=2, value=c.get('nombre', ''))
            cell_nom.alignment = left_align
            cell_nom.border = border

            cell_t = ws.cell(row=row_num, column=3, value=tiempo)
            cell_t.alignment = center_align
            cell_t.border = border
            cell_t.font = Font(bold=True)

            row_num += 1

        # Fila de resumen
        row_num += 1
        write_title(
            f"Total circuitos afectados: {total_circuitos} | "
            f"Promedio: {datos.get('tiempo_promedio_str', '0:00')} | "
            f"Máximo: {datos.get('max_tiempo_str', '0:00')} ({datos.get('max_circuito_nombre', '')})",
            max_cols, total_fill,
            Font(bold=True, size=10, color='1F3864')
        )
    else:
        ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=max_cols)
        cell = ws.cell(row=row_num, column=1, value='No se registraron circuitos afectados.')
        cell.alignment = center_align
        cell.border = border
        row_num += 1

    write_blank()
    write_paragraph('Ofrecemos disculpas por las molestias ocasionadas.', italic=True)
    write_blank()
    write_paragraph(
        f"Sistema SIGERE - UNE Holguín | Generado el "
        f"{datetime.now().strftime('%d/%m/%Y a las %H:%M')}",
        italic=True
    )

    #=====================================================================
    # Hoja de gráfico (si hay datos)
    #=====================================================================
    if datos.get('grafico_data'):
        ws2 = wb.create_sheet('Gráfico Déficit')

        ws2.merge_cells('A1:D1')
        ws2['A1'] = f"Déficit del {context['fecha_texto']}"
        ws2['A1'].font = Font(bold=True, size=14)
        ws2['A1'].alignment = Alignment(horizontal='center')

        headers2 = ['Hora', 'Apagón (MW)', 'Bloque Promedio', 'Máximo Apagable']
        for col, h in enumerate(headers2, 1):
            cell = ws2.cell(row=3, column=col, value=h)
            cell.font = header_font
            cell.fill = header_fill
            cell.border = border
            cell.alignment = center_align

        for i, h in enumerate(datos['grafico_data'], start=4):
            ws2.cell(row=i, column=1, value=h.get('hora', '')).border = border
            ws2.cell(row=i, column=2, value=h.get('apagon', 0)).border = border
            ws2.cell(row=i, column=3, value=h.get('bloque_promedio', 0)).border = border
            ws2.cell(row=i, column=4, value=h.get('maximo_apagable', 0)).border = border

        try:
            chart = LineChart()
            chart.title = f"Déficit del {context['fecha_texto']}"
            chart.y_axis.title = 'MW'
            chart.x_axis.title = 'Hora'
            data_ref = Reference(ws2, min_col=2, max_col=4, min_row=3,
                                 max_row=3 + len(datos['grafico_data']))
            cats_ref = Reference(ws2, min_col=1, min_row=4,
                                 max_row=3 + len(datos['grafico_data']))
            chart.add_data(data_ref, titles_from_data=True)
            chart.set_categories(cats_ref)
            ws2.add_chart(chart, "F3")
        except Exception:
            pass

        ws2.column_dimensions['A'].width = 10
        ws2.column_dimensions['B'].width = 15
        ws2.column_dimensions['C'].width = 18
        ws2.column_dimensions['D'].width = 18

    #=====================================================================
    # Ajustes de columnas
    #=====================================================================
    ws.column_dimensions['A'].width = 8
    ws.column_dimensions['B'].width = 45
    ws.column_dimensions['C'].width = 15

    #=====================================================================
    # Respuesta
    #=====================================================================
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = (
        f'attachment; filename="Nota_Resumen_Deficit_'
        f'{fecha_reporte.strftime("%Y%m%d")}.xlsx"'
    )
    wb.save(response)
    return response



# =========================================================================
# VISTA: ENVIAR NOTA DÉFICIT POR CORREO
# =========================================================================
@login_required
def enviar_nota_resumen_deficit_email(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)

    try:
        data = json.loads(request.body)
        email_user = data.get('email_user', '').strip()
        email_password = data.get('email_password', '').strip()
        destinatarios_raw = data.get('destinatarios', '')
        fecha_str = data.get('fecha')
        charts = data.get('charts', []) or []

        if not email_user or not email_password:
            return JsonResponse({'error': 'Usuario y contraseña son obligatorios'}, status=400)

        # Procesar destinatarios
        if isinstance(destinatarios_raw, str):
            destinatarios = [d.strip() for d in destinatarios_raw.split(',') if d.strip()]
        elif isinstance(destinatarios_raw, list):
            destinatarios = [str(d).strip() for d in destinatarios_raw if str(d).strip()]
        else:
            destinatarios = []

        if not destinatarios:
            if request.user.email:
                destinatarios = [request.user.email]
            else:
                return JsonResponse({'error': 'No hay destinatarios válidos'}, status=400)

        # ═══════════════════════════════════════════════════════════════════
        # PASO 1: Generar el Word adjunto (POST JSON, evita error 414)
        # ═══════════════════════════════════════════════════════════════════
        from django.test import RequestFactory
        factory = RequestFactory()

        word_body = json.dumps({
            'fecha': fecha_str or '',
            'charts': charts
        }).encode('utf-8')

        fake_word_req = factory.post(
            '/',
            data=word_body,
            content_type='application/json'
        )
        fake_word_req.user = request.user

        word_response = exportar_nota_resumen_deficit_word(fake_word_req)
        word_bytes = word_response.content

        content_disp = word_response.get('Content-Disposition', '')
        m = re.search(r'filename="?([^";]+)"?', content_disp)
        filename = m.group(1) if m else f"Nota_Deficit_{datetime.now().strftime('%Y%m%d')}.doc"

        # ═══════════════════════════════════════════════════════════════════
        # PASO 2: Construir el contexto ANTES de armar charts_html
        #         (aquí se resuelven los 2 NameErrors: fecha_reporte y context)
        # ═══════════════════════════════════════════════════════════════════
        context_get_request = factory.get('/', {'fecha': fecha_str or ''})
        context_get_request.user = request.user
        context = _get_nota_deficit_context(context_get_request)

        fecha_rep_str = context['fecha_reporte'].strftime('%d/%m/%Y')
        fecha_sel_str = context['fecha_seleccionada'].strftime('%d/%m/%Y')

        # ═══════════════════════════════════════════════════════════════════
        # PASO 3: charts_html con títulos contextuales
        # ═══════════════════════════════════════════════════════════════════
        charts_html = ''
        for chart in charts:
            img_data = chart.get('data', '')
            chart_id = chart.get('id', '')

            if not (img_data and img_data.startswith('data:image')):
                continue

            if chart_id == 'graficoDeficit':
                titulo = f'📈 Déficit del {fecha_rep_str}'
            elif chart_id == 'graficoDeficitSeleccionado':
                titulo = f'📉 Comportamiento déficit del {fecha_sel_str} hasta las 6 am'
            else:
                titulo = ''

            charts_html += (
                f'<div class="chart-img">'
                f'<h2 style="text-align:center; color:#1f3864; '
                f'font-size:12pt; margin:16px 0 8px 0;">{titulo}</h2>'
                f'<img src="{img_data}" '
                f'style="max-width:100%; height:auto; border:1px solid #ccc;" />'
                f'</div>'
            )

        context['charts_html'] = charts_html
        html_content = render_to_string('informes/nota_resumen_deficit_email.html', context)

        subject = f"📊 Nota Déficit - {context['fecha_texto']}"

        # ═══════════════════════════════════════════════════════════════════
        # PASO 4: Enviar
        # ═══════════════════════════════════════════════════════════════════
        connection = get_connection(
            backend='django.core.mail.backends.smtp.EmailBackend',
            host=settings.EMAIL_HOST,
            port=settings.EMAIL_PORT,
            username=email_user,
            password=email_password,
            use_tls=settings.EMAIL_USE_TLS,
            fail_silently=False,
        )
        email = EmailMessage(
            subject=subject,
            body=html_content,
            from_email=email_user,
            to=destinatarios,
            connection=connection,
        )
        email.content_subtype = 'html'
        email.attach(filename, word_bytes, 'application/msword')
        email.send()

        return JsonResponse({
            'success': True,
            'message': f'Correo enviado correctamente a {", ".join(destinatarios)}'
        })

    except json.JSONDecodeError:
        return JsonResponse({'error': 'Datos JSON inválidos'}, status=400)
    except Exception as e:
        logger.exception('Error enviando Nota Déficit')
        return JsonResponse({'error': f'Error al enviar: {str(e)}'}, status=500)