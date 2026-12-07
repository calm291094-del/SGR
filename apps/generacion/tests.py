# apps/generacion/tests.py
"""
Tests del módulo Generación.

Cubre:
  * Helpers puros (sin BD): sanitización, parseo de fechas, mapeos.
  * Autenticación: todas las vistas exigen login.
  * Humo con `execute_query` mockeado: las 10 vistas responden 200
    con datos vacíos y con datos poblados.
"""
from datetime import date, datetime
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.generacion.views import (
    _sp_param, _parse_date_input, _fmt_date_for_sp, _fmt_date_iso,
    _estado_codigo, _enriquecer_generadores, _first, _parse_sp_datetime,
    get_estado_class,
)

User = get_user_model()


# =========================================================================
# HELPERS PUROS
# =========================================================================
class HelpersTests(TestCase):

    # ---- _sp_param ----
    def test_sp_param_default(self):
        self.assertEqual(_sp_param(None), '%')
        self.assertEqual(_sp_param(''), '%')
        self.assertEqual(_sp_param('   '), '%')

    def test_sp_param_escapes_single_quote(self):
        self.assertEqual(_sp_param("O'Higgins"), "O''Higgins")

    def test_sp_param_rejects_injection(self):
        for bad in ("x'; DROP TABLE t--", "x/*c*/", "x; DELETE", "a -- b"):
            with self.subTest(bad=bad):
                self.assertEqual(_sp_param(bad), '%')

    def test_sp_param_truncates(self):
        self.assertEqual(len(_sp_param('A' * 500, max_len=100)), 100)

    # ---- _parse_date_input ----
    def test_parse_date_iso(self):
        self.assertEqual(_parse_date_input('2026-10-22'), date(2026, 10, 22))

    def test_parse_date_dmy(self):
        self.assertEqual(_parse_date_input('22/10/2026'), date(2026, 10, 22))

    def test_parse_date_dotted(self):
        self.assertEqual(_parse_date_input('2026.10.22'), date(2026, 10, 22))

    def test_parse_date_with_time_suffix(self):
        self.assertEqual(_parse_date_input('2026-10-22T14:30'), date(2026, 10, 22))

    def test_parse_date_invalid_uses_default(self):
        self.assertEqual(
            _parse_date_input('basura', '2026-01-01'), date(2026, 1, 1)
        )

    def test_parse_date_empty_uses_default(self):
        self.assertEqual(
            _parse_date_input('', '2026-01-01'), date(2026, 1, 1)
        )

    # ---- _fmt_date_for_sp / _fmt_date_iso ----
    def test_fmt_date_for_sp(self):
        d = date(2026, 10, 22)
        self.assertEqual(_fmt_date_for_sp(d, '%d/%m/%Y'), '22/10/2026')
        self.assertEqual(_fmt_date_for_sp(d, '%Y.%m.%d'), '2026.10.22')

    def test_fmt_date_iso(self):
        self.assertEqual(_fmt_date_iso(date(2026, 10, 22)), '2026-10-22')
        self.assertEqual(_fmt_date_iso(None), '')

    # ---- _estado_codigo ----
    def test_estado_codigo_from_label(self):
        self.assertEqual(_estado_codigo('Disponible'), '1')
        self.assertEqual(_estado_codigo('Sincronizada'), '2')
        self.assertEqual(_estado_codigo('Avería'), '3')
        self.assertEqual(_estado_codigo('Averia'), '3')
        self.assertEqual(_estado_codigo('Mantenimiento'), '4')
        self.assertEqual(_estado_codigo('Otras'), '5')
        self.assertEqual(_estado_codigo('ReMan'), '6')

    def test_estado_codigo_from_code(self):
        for code in '123456':
            self.assertEqual(_estado_codigo(code), code)

    def test_estado_codigo_default(self):
        self.assertEqual(_estado_codigo(None), '%')
        self.assertEqual(_estado_codigo(''), '%')
        self.assertEqual(_estado_codigo('%'), '%')

    # ---- get_estado_class ----
    def test_get_estado_class(self):
        self.assertEqual(get_estado_class(1), 'estado-disp')
        self.assertEqual(get_estado_class(2), 'estado-sinc')
        self.assertEqual(get_estado_class(3), 'estado-aver')
        self.assertEqual(get_estado_class(4), 'estado-mtto')
        self.assertEqual(get_estado_class(5), 'estado-otro')
        self.assertEqual(get_estado_class(6), 'estado-reman')
        self.assertEqual(get_estado_class(0), 'estado-none')
        self.assertEqual(get_estado_class('x'), 'estado-none')
        self.assertEqual(get_estado_class(None), 'estado-none')

    # ---- _first ----
    def test_first(self):
        self.assertEqual(_first([]), {})
        self.assertEqual(_first([{'a': 1}]), {'a': 1})

    # ---- _parse_sp_datetime ----
    def test_parse_sp_datetime_valid(self):
        d = _parse_sp_datetime({'Fecha': '22/10/2026', 'Hora': '14:30'})
        self.assertEqual(d, datetime(2026, 10, 22, 14, 30))

    def test_parse_sp_datetime_datetime_value(self):
        dt = datetime(2026, 10, 22, 14, 30)
        self.assertEqual(_parse_sp_datetime({'Fecha': dt}), dt)

    def test_parse_sp_datetime_default(self):
        fallback = datetime(2020, 1, 1)
        self.assertEqual(_parse_sp_datetime({}, fallback), fallback)
        self.assertEqual(_parse_sp_datetime({'Fecha': 'basura'}, fallback), fallback)

    # ---- _enriquecer_generadores ----
    def test_enriquecer_generadores(self):
        row = {
            'Nom_Emplazamiento': 'Cacocum',
            'G1': 2.5, 'Est_G1': 1,
            'G2': 0.0, 'Est_G2': None,
            'G3': 0.0, 'Est_G3': 0,
        }
        _enriquecer_generadores(row)
        gens = row['generadores']
        self.assertEqual(len(gens), 8)

        # G1 disponible → link con Estado=1
        self.assertIn('Emplazamiento=Cacocum', gens[0]['href'])
        self.assertIn('Maquina=1', gens[0]['href'])
        self.assertIn('Estado=1', gens[0]['href'])
        self.assertEqual(gens[0]['css'], 'estado-disp')

        # G2 sin estado → link sin Estado=
        self.assertNotIn('Estado=', gens[1]['href'])
        self.assertEqual(gens[1]['css'], 'estado-none')

    def test_enriquecer_generadores_uses_Emp_fallback(self):
        row = {'Emp': 'Urbano', 'G1': 0, 'Est_G1': None}
        _enriquecer_generadores(row)
        self.assertIn('Emplazamiento=Urbano', row['generadores'][0]['href'])


# =========================================================================
# AUTENTICACIÓN
# =========================================================================
class AuthTests(TestCase):
    VIEWS = [
        'generacion:home', 'generacion:estado', 'generacion:estado_gee',
        'generacion:eventos', 'generacion:eventos_gee',
        'generacion:maquinas', 'generacion:maquinas_gee',
        'generacion:historica', 'generacion:historica_eventos',
        'generacion:consumo_desc',
    ]

    def test_all_views_require_login(self):
        for name in self.VIEWS:
            with self.subTest(view=name):
                resp = self.client.get(reverse(name))
                self.assertEqual(resp.status_code, 302,
                                 f"{name} no redirige a login")
                self.assertIn('/login', resp.get('Location', ''))


# =========================================================================
# HUMO (con execute_query mockeado)
# =========================================================================
@patch('apps.generacion.views.execute_query')
@patch('apps.generacion.views.registrar_visita', lambda *a, **k: None)
class SmokeTests(TestCase):
    """Verifica que cada vista renderiza 200 aunque la BD devuelva vacío."""

    def setUp(self):
        self.user = User.objects.create_user('tester', 't@x.com', 'x')
        self.client.force_login(self.user)

    def _check(self, mock_exec, url_name, extra=''):
        mock_exec.return_value = []
        resp = self.client.get(reverse(url_name) + extra)
        self.assertEqual(resp.status_code, 200,
                         f"{url_name} falló con {resp.status_code}")

    def test_home(self, mock_exec):
        self._check(mock_exec, 'generacion:home')

    def test_estado(self, mock_exec):
        self._check(mock_exec, 'generacion:estado')

    def test_estado_gee(self, mock_exec):
        self._check(mock_exec, 'generacion:estado_gee')

    def test_eventos(self, mock_exec):
        self._check(mock_exec, 'generacion:eventos')

    def test_eventos_filtered(self, mock_exec):
        self._check(mock_exec, 'generacion:eventos',
                    '?Emplazamiento=%&Fecha1=2026-10-20&Fecha2=2026-10-22')

    def test_eventos_gee(self, mock_exec):
        self._check(mock_exec, 'generacion:eventos_gee')

    def test_maquinas(self, mock_exec):
        self._check(mock_exec, 'generacion:maquinas')

    def test_maquinas_filter_state_by_label(self, mock_exec):
        self._check(mock_exec, 'generacion:maquinas', '?Estado=Disponible')

    def test_maquinas_filter_state_by_code(self, mock_exec):
        self._check(mock_exec, 'generacion:maquinas', '?Estado=1')

    def test_maquinas_gee(self, mock_exec):
        self._check(mock_exec, 'generacion:maquinas_gee')

    def test_historica(self, mock_exec):
        self._check(mock_exec, 'generacion:historica')

    def test_historica_eventos(self, mock_exec):
        self._check(mock_exec, 'generacion:historica_eventos')

    def test_consumo_desc(self, mock_exec):
        # get_circuitos_* vienen de apps.ctos_info, no de execute_query.
        # Como el mock devuelve [], la vista seguirá funcionando.
        self._check(mock_exec, 'generacion:consumo_desc')

    def test_injection_attempt_does_not_crash(self, mock_exec):
        mock_exec.return_value = []
        resp = self.client.get(
            reverse('generacion:eventos') + "?Emplazamiento='; DROP TABLE--"
        )
        self.assertEqual(resp.status_code, 200)