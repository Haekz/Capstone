"""Hotfix 05-12: "No pudimos guardar el cambio" al habilitar un video para un menor.

Desde 9b304c6 la lista mostraba al apoderado los videos publicados del profesor sin fila compartida, y habilitar()
respondia 404 con ellos. Decidido 05-12: un menor (y su apoderado) solo ve los compartidos de verdad; crear la fila
al habilitar contaria como video entregado (pago al profesor, cupo del paquete y devolucion). Un adulto sigue viendo
los publicados de sus profesores con paquete vigente.
"""

import re
from pathlib import Path

from django.conf import settings
from django.urls import reverse

from alumnos.models.videos import VideoCompartido
from apoderados.models import Apoderado
from tests.test_apoderados import crear_apoderado, entrar
from tests.test_apoderados_vinculos import crear_menor_vinculado
from tests.test_paquetes import RUT_ANA
from tests.test_ver_videos import RUT_APODERADO, RUT_MENOR, Base


class PublicadosConMenorTests(Base):

    def setUp(self):
        super().setUp()
        self.apoderado = crear_apoderado(RUT_APODERADO, Apoderado.VERIFICADO)
        self.vinculo = crear_menor_vinculado(self.apoderado, rut=RUT_MENOR)
        self.menor = self.vinculo.alumno
        self.compartir(self.menor)  # Factorizacion: compartido de verdad
        self.publicado = self.subir('Video de ejemplo')  # mismo profesor, sin fila compartida
        entrar(self.client, self.apoderado.user, apoderado_id=self.apoderado.id_apoderado)

    def lista_apoderado(self):
        return self.client.get(reverse('apoderado_videos_estudiante', args=[self.vinculo.pk])).json()['videos']

    def habilitar(self, video, habilitar='1'):
        return self.client.post(reverse('apoderado_habilitar_video', args=[self.vinculo.pk, video]),
                                {'habilitar': habilitar})

    def test_el_apoderado_solo_ve_los_compartidos_y_todos_se_pueden_habilitar(self):
        lista = self.lista_apoderado()
        self.assertEqual([v['titulo'] for v in lista], ['Factorización'])  # el publicado sin fila no aparece
        for video in lista:  # lo que se lista se puede habilitar: ya no aparece "No pudimos guardar el cambio"
            with self.subTest(video=video['titulo']):
                self.assertEqual(self.habilitar(video['id']).json(), {'success': True, 'habilitado': True})

    def test_un_publicado_sin_fila_es_404_y_no_crea_un_video_entregado(self):
        self.assertEqual(self.habilitar(self.publicado).status_code, 404)
        self.assertEqual(self.client.get(
            reverse('apoderado_ver_video', args=[self.vinculo.pk, self.publicado])).status_code, 404)
        # Sin fila nueva: no se le paga al profesor, no usa cupo del paquete ni baja la devolucion.
        self.assertEqual(list(VideoCompartido.objects.values_list('video_id', flat=True)), [self.video])

    def test_el_menor_ve_lo_habilitado_y_deja_de_verlo_al_quitarlo(self):
        self.habilitar(self.video)
        entrar(self.client, self.menor.user, alumno_id=self.menor.id_alumno)
        self.assertEqual([v['titulo'] for v in self.client.get(reverse('videos_alumno')).json()['videos']],
                         ['Factorización'])
        self.assertVaAR2(self.client.get(reverse('ver_video', args=[self.video])))
        self.assertEqual(self.client.get(reverse('ver_video', args=[self.publicado])).status_code, 404)
        entrar(self.client, self.apoderado.user, apoderado_id=self.apoderado.id_apoderado)
        self.assertEqual(self.habilitar(self.video, '0').json(), {'success': True, 'habilitado': False})
        entrar(self.client, self.menor.user, alumno_id=self.menor.id_alumno)
        self.assertEqual(self.client.get(reverse('ver_video', args=[self.video])).status_code, 404)

    def test_un_adulto_tampoco_ve_los_publicados_sin_compartir(self):
        """Decidido por Benjamin (06-12): la regla del menor vale para todos; solo se ve lo compartido."""
        self.compartir(self.ana)
        self.entrar(RUT_ANA)
        titulos = [v['titulo'] for v in self.client.get(reverse('videos_alumno')).json()['videos']]
        self.assertEqual(titulos, ['Factorización'])
        self.assertEqual(self.client.get(reverse('ver_video', args=[self.publicado])).status_code, 404)

    def test_el_interruptor_revisa_la_respuesta_antes_de_leer_json(self):
        pagina = self.client.get(reverse('apoderado_clases_estudiante', args=[self.vinculo.pk])).content.decode()
        interruptor = pagina[pagina.index('raiz.dataset.habilitar.replace'):]
        interruptor = interruptor[:interruptor.index('.finally(')]
        self.assertLess(interruptor.index('res.status === 404'), interruptor.index('res.json()'))
        self.assertLess(interruptor.index('!res.ok'), interruptor.index('res.json()'))
        self.assertIn('Este video ya no está disponible para habilitar', interruptor)


class EspaciadoComprarVideosTests(Base):
    """La nota general lleva margen negativo (13_pulido.css); en "Comprar más videos" se anula."""

    def test_las_notas_de_la_compra_no_usan_el_margen_negativo(self):
        css = (Path(settings.BASE_DIR) / 'alumnos/static/alumnos/css/alumn_1/13_pulido.css').read_text()
        for selector in (r'#portal-alumno \.va-compra \.va-nota', r'#portal-alumno \.va-compra__form \.va-nota'):
            with self.subTest(selector=selector):
                regla = re.search(selector + r'[^{]*\{([^}]*)\}', css)
                self.assertIsNotNone(regla)
                self.assertNotIn('-', regla.group(1).split('margin:')[1].split(';')[0])
                self.assertIn('body.dark-mode', css[regla.start():regla.end()])
