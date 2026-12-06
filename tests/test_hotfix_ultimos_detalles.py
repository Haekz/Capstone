"""Hotfix de ultimos detalles (05-12-2026): telefonos de ayuda legibles, un solo formato de fecha en los
tres buzones, el campo "Tu mensaje" del apoderado y el texto que se guarda al enviar. Datos ficticios."""

import json
import re
import shutil
import subprocess
from datetime import datetime
from unittest import skipUnless

from django.template.loader import render_to_string
from django.test import SimpleTestCase
from django.urls import reverse
from django.utils import timezone

from apoderados.models import Apoderado
from mensajes import servicio
from mensajes.models import Conversacion, Mensaje
from mensajes.views import serializar_mensaje
from tests.css_vars import RAIZ, leer, leer_hoja
from tests.test_apoderados import RUT, crear_apoderado, entrar
from tests.test_apoderados_vinculos import crear_menor_vinculado
from tests.test_paquetes import RUT_ANA, RUT_PROFE, Escenario, dar_paquete

HOJAS_ALUMNO = 'alumnos/static/alumnos/css/alumn_1'
BUZON_APODERADO = 'mensajes/templates/mensajes/buzon_apoderado.html'
FORMATO_FECHA = 'd/m H:i'
RUT_MENOR = '77777777-7'


def contraste(a, b):
    """Razon de contraste WCAG entre dos colores #rrggbb."""
    def luz(color):
        canales = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, az = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
        return 0.2126 * r + 0.7152 * g + 0.0722 * az
    claro, oscuro = sorted((luz(a), luz(b)), reverse=True)
    return (claro + 0.05) / (oscuro + 0.05)


class TelefonosDeAyudaTests(SimpleTestCase):

    def color(self, variable):
        return re.search(rf'{variable}:\s*(#[0-9a-fA-F]{{6}});', leer_hoja(HOJAS_ALUMNO)).group(1)

    def test_cada_numero_lleva_su_clase(self):
        """Sin clase los pintaba `.main-content a:not([class])`: morado sobre el banner morado."""
        lineas = [{'numero': n, 'nombre': 'x', 'cuando': 'y', 'detalle': ''} for n in ('133', '147', '149')]
        html = render_to_string('alumnos/includes/lineas_ayuda.html', {'lineas': lineas})
        for numero in ('133', '147', '149'):
            self.assertIn(f'<a href="tel:{numero}" class="linea-ayuda-tel">', html)

    def test_la_pastilla_cumple_contraste_aa(self):
        self.assertGreaterEqual(contraste(self.color('--ayuda-tel-texto'), self.color('--ayuda-tel-fondo')), 4.5)

    def test_la_pastilla_tiene_version_de_noche(self):
        self.assertIn('body.dark-mode .linea-ayuda-menor a.linea-ayuda-tel', leer_hoja(HOJAS_ALUMNO))


class CampoTuMensajeTests(SimpleTestCase):

    def test_comparte_el_estilo_del_campo_del_alumno_sin_cambiar_id_ni_name(self):
        self.assertIn('id="texto-mensaje" name="texto" class="apod-chat-input"', leer(BUZON_APODERADO))
        css = leer_hoja(HOJAS_ALUMNO)
        for sufijo in ('', ':focus'):
            self.assertRegex(css, re.escape(f'#portal-alumno .chat-input-area :is(input[type="text"], textarea){sufijo},')
                             + r'\s*' + re.escape(f'#portal-alumno .apod-chat-input{sufijo} {{'))


class FormatoDeFechaTests(SimpleTestCase):

    def test_los_tres_buzones_usan_el_mismo_formato_en_todas_sus_fechas(self):
        for rol in ('alumno', 'profesor', 'apoderado'):
            formatos = re.findall(r'\|date:"([^"]+)"', leer(f'mensajes/templates/mensajes/buzon_{rol}.html'))
            self.assertEqual(set(formatos), {FORMATO_FECHA}, rol)
            self.assertEqual(len(formatos), 2, rol)  # la lista y el mensaje


# Carga tiempo_real.js con un DOM minimo. El servidor responde solo cuando la prueba llama a responder().
ENVIO_EN_NODE = r"""
const fs = require('fs'), vm = require('vm');
const enviados = [], pendientes = [], campo = [];
let alEnviar;
const input = { value: '', focus() {} };
const form = { dataset: {}, action: '/x', parentNode: { insertBefore() {} },
  addEventListener: (_, f) => { alEnviar = f; },
  querySelector: s => (s.startsWith('input') ? input : { disabled: false }) };
const nodo = () => ({ dataset: {}, style: {}, appendChild() {}, setAttribute() {}, remove() {} });
const log = { children: [], scrollHeight: 0, scrollTop: 0, clientHeight: 0, appendChild() {},
  querySelector: () => null, querySelectorAll: () => [] };
const contenedor = { dataset: { urlNuevos: '/n', modo: 'apoderado' },
  querySelector: s => (s === '[role="log"]' ? log : form) };
vm.runInNewContext(fs.readFileSync(process.argv[1], 'utf8'), { setInterval() {}, encodeURIComponent,
  document: { readyState: 'complete', hidden: false, addEventListener() {}, createElement: nodo,
    querySelector: () => null, querySelectorAll: () => [contenedor] },
  FormData: function () { this.texto = input.value; },
  fetch: (_, o) => { enviados.push(o.body.texto); return new Promise((si, no) => pendientes.push([si, no])); } });
const enviar = () => alEnviar({ preventDefault() {} });
const esperar = () => new Promise(r => setImmediate(r));
const responder = async (ok) => {
  const mensaje = { id: enviados.length, texto: 'x', hora: '', propio: true };
  pendientes.shift()[0]({ ok, json: async () => (ok ? { success: true, mensaje } : { error: 'no' }) });
  await esperar();
};
(async () => {
  input.value = 'hola'; enviar();
  input.value += 'a';               // primera "a", antes de que responda el servidor
  await responder(true);
  input.value += 'a'; enviar();     // segunda "a" y Enter
  await responder(true);
  campo.push(input.value);
  input.value = 'rechazado'; enviar(); await responder(false);
  campo.push(input.value);
  input.value = 'sin red'; enviar(); input.value += 'mas'; pendientes.shift()[1](new Error()); await esperar();
  campo.push(input.value);
  console.log(JSON.stringify({ enviados, campo }));
})();
"""


@skipUnless(shutil.which('node'), 'sin Node para ejecutar tiempo_real.js')
class EnvioEnTiempoRealTests(SimpleTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        salida = subprocess.run(
            [shutil.which('node'), '-e', ENVIO_EN_NODE, str(RAIZ / 'mensajes/static/mensajes/tiempo_real.js')],
            capture_output=True, text=True, timeout=30, check=True).stdout
        cls.resultado = json.loads(salida)

    def test_lo_que_se_escribe_mientras_se_envia_no_se_borra(self):
        self.assertEqual(self.resultado['enviados'][:2], ['hola', 'aa'])
        self.assertEqual(self.resultado['campo'][0], '')

    def test_si_el_envio_falla_el_texto_vuelve_al_campo(self):
        self.assertEqual(self.resultado['campo'][1:], ['rechazado', 'sin red mas'])


class BuzonesTests(Escenario):
    CUANDO = timezone.make_aware(datetime(2026, 3, 7, 9, 5))

    def setUp(self):
        self.apoderado = crear_apoderado(RUT, Apoderado.VERIFICADO)
        self.menor = crear_menor_vinculado(self.apoderado, rut=RUT_MENOR)
        dar_paquete(self.menor.alumno, self.profe)
        self.conversacion = servicio.abrir_conversacion_de_apoderado(self.menor, self.profe)
        self.entrar_apoderado()

    def entrar_apoderado(self):
        entrar(self.client, self.apoderado.user, apoderado_id=self.apoderado.id_apoderado)

    def mensaje_fechado(self, conversacion, autor):
        mensaje = Mensaje.objects.create(conversacion=conversacion, autor=autor, texto='Hola')
        Mensaje.objects.filter(pk=mensaje.pk).update(creado=self.CUANDO)
        mensaje.refresh_from_db()
        return mensaje

    def enviar(self, texto, **cabeceras):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse('mensajes_apoderado_enviar', args=[self.conversacion.pk]),
                                    {'texto': texto}, **cabeceras)

    def test_el_apoderado_ve_la_fecha_igual_que_en_tiempo_real(self):
        mensaje = self.mensaje_fechado(self.conversacion, self.profe.user)
        self.assertEqual(serializar_mensaje(mensaje, self.apoderado.user_id)['hora'], '07/03 09:05')
        r = self.client.get(reverse('mensajes_apoderado'), {'c': self.conversacion.pk})
        self.assertContains(r, '<small>· 07/03 09:05</small>')
        self.assertNotContains(r, '07-03-2026')

    def test_el_profesor_y_el_alumno_ven_el_mismo_formato(self):
        dar_paquete(self.ana, self.profe)
        conversacion = servicio.abrir_conversacion(self.ana, self.profe)
        self.mensaje_fechado(conversacion, self.ana.user)
        for rut, ruta, clase in ((RUT_ANA, 'alumno_pag1', 'msg-time'),
                                 (RUT_PROFE, 'panel_profesor', 'profe-chat-msg-time')):
            self.entrar(rut)
            r = self.client.get(reverse(ruta), {'c': conversacion.pk})
            self.assertContains(r, f'<span class="{clase}">07/03 09:05</span>')

    def test_aa_se_guarda_completo_con_el_formulario_normal(self):
        self.enviar('aa')
        self.assertEqual(Mensaje.objects.get().texto, 'aa')
        r = self.client.get(reverse('mensajes_apoderado'), {'c': self.conversacion.pk})
        self.assertContains(r, '<p style="margin:6px 0 0;">aa</p>')

    def test_aa_se_guarda_completo_en_tiempo_real(self):
        r = self.enviar('aa', HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(r.json()['mensaje']['texto'], 'aa')
        self.assertEqual(Mensaje.objects.get().texto, 'aa')

    def test_a_y_luego_aa_son_dos_mensajes_distintos(self):
        """El filtro de doble envio solo descarta el texto identico: "aa" no se confunde con "a"."""
        self.enviar('a')
        self.enviar('aa')
        self.assertEqual(list(Mensaje.objects.order_by('pk').values_list('texto', flat=True)), ['a', 'aa'])
        self.assertEqual(Conversacion.objects.count(), 1)
