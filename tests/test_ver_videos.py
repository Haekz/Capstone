"""Ver los videos compartidos (agregado de videos, fase 3b): alumno y apoderado.

Lo importante es la seguridad: un video solo se ve si el profesor se lo compartió a ESE alumno y su paquete sigue
vigente; en cualquier otro caso la respuesta es 404 (no se revela si el video existe). Con acceso, la web redirige a
un enlace firmado de R2 que vence (adelantar y retroceder lo resuelve R2). Un R2 de mentira (tests/videos_base.py).
"""

from datetime import timedelta

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from alumnos.models import PaqueteClases, Video
from alumnos.models.videos import VideoCompartido
from apoderados.models import Apoderado
from tests.test_apoderados import crear_apoderado, entrar
from tests.test_apoderados_vinculos import crear_menor_vinculado
from tests.test_paquetes import RUT_ANA, RUT_BETO, RUT_PROFE, Escenario
from tests.test_videoteca import archivo, mp4
from tests.videos_base import R2_PRUEBA, VideosTestCase
from user_profesor import almacen_videos, videoteca

# RUT propios de esta prueba: no deben repetirse con los del escenario base.
RUT_APODERADO, RUT_MENOR = '66666666-6', '77777777-7'
RUT_OTRO_APODERADO, RUT_OTRO_MENOR = '99999999-9', '88888888-8'


class Base(VideosTestCase, Escenario):

    def setUp(self):
        super().setUp()
        self.contenido = mp4(1500)
        self.video = self.subir('Factorización', self.contenido)

    def subir(self, titulo, contenido=None, profesor=None, asignatura_id=None):
        prof = profesor or self.profe
        asig = asignatura_id or self.clase.asignatura_id
        return videoteca.subir(prof.id_profesor, asig, titulo,
                               archivo(contenido=contenido if contenido is not None else mp4(1500)))

    def compartir(self, alumno, video=None, dias_restantes=60, estado=PaqueteClases.ESTADO_ACTIVA, profesor=None):
        paquete = PaqueteClases.objects.create(
            alumno=alumno, profesor=profesor or self.profe, plan='progreso', clases=4, tarifa=15000, monto=59000, videos=4,
            monto_videos=20000, dias=60, buy_order=f'PQ{PaqueteClases.objects.count():024d}', estado=estado,
            fecha_fin=timezone.now() + timedelta(days=dias_restantes))
        VideoCompartido.objects.create(paquete=paquete, video_id=video or self.video)
        return paquete

    def assertVaAR2(self, respuesta, video=None):
        """Con acceso: redirige al enlace firmado de R2 (vence) y el navegador no guarda la redireccion."""
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(respuesta['Location'], f'{R2_PRUEBA}videos/{video or self.video}.mp4'
                                                f'?vence={almacen_videos.DURACION_ENLACE_SEG}')
        self.assertEqual(respuesta['Cache-Control'], 'no-store')

    def assertNoVaAR2(self, respuesta):
        """Sin sesion: redirige al login. Ojo: tambien es un 302, por eso se revisa adonde va."""
        self.assertEqual(respuesta.status_code, 302)
        self.assertFalse(respuesta['Location'].startswith(R2_PRUEBA))


class VerVideosDelAlumnoTests(Base):

    def setUp(self):
        super().setUp()
        self.compartir(self.ana)
        self.entrar(RUT_ANA)

    def ver(self, video=None, **extra):
        return self.client.get(reverse('ver_video', args=[video or self.video]), **extra)

    def test_lista_solo_lo_que_le_compartieron_con_los_datos_para_mostrar(self):
        otro_video = self.subir('Solo de Beto', profesor=self.otro, asignatura_id=self.clase_otro.asignatura_id)
        self.compartir(self.beto, otro_video, profesor=self.otro)
        vencido = self.subir('Vencido', profesor=self.otro, asignatura_id=self.clase_otro.asignatura_id)
        self.compartir(self.ana, vencido, dias_restantes=-1, profesor=self.otro)
        pendiente = self.subir('Pendiente', profesor=self.otro, asignatura_id=self.clase_otro.asignatura_id)
        self.compartir(self.ana, pendiente, estado=PaqueteClases.ESTADO_PENDIENTE, profesor=self.otro)
        publicado = self.subir('Publicado por mi profe')
        datos = self.client.get(reverse('videos_alumno')).json()
        self.assertTrue(datos['disponible'])
        self.assertEqual(datos['videos'], [
            {'id': self.video, 'titulo': 'Factorización', 'asignatura': 'Algebra',
             'duracion': '25:00', 'profesor': self.profe.nombre, 'habilitado': False},
            {'id': publicado, 'titulo': 'Publicado por mi profe', 'asignatura': 'Algebra',
             'duracion': '25:00', 'profesor': self.profe.nombre, 'habilitado': False},
        ])

    def test_un_video_retirado_por_soporte_ya_no_se_ve(self):
        """Fase 5d (decidido 09-nov): soporte lo retiro por un reclamo."""
        VideoCompartido.objects.update(retirado=timezone.now())
        self.assertEqual(self.client.get(reverse('videos_alumno')).json()['videos'], [])
        self.assertEqual(self.ver().status_code, 404)

    def test_si_la_ficha_falta_no_se_lista_ni_se_cae(self):
        # El profesor ya no puede borrar un video compartido vigente (fase 4b); esto cubre que falte igual,
        # por ejemplo si se borro a mano en la base.
        Video.objects.filter(pk=self.video).delete()
        self.assertEqual(self.client.get(reverse('videos_alumno')).json()['videos'], [])
        self.assertEqual(self.ver().status_code, 404)

    def test_redirige_a_un_enlace_de_r2_que_vence(self):
        self.assertVaAR2(self.ver())

    def test_nadie_mas_lo_ve(self):
        ajeno = self.subir('De otro profesor', profesor=self.otro, asignatura_id=self.clase_otro.asignatura_id)
        self.assertEqual(self.ver(ajeno).status_code, 404)  # existe, pero no tiene plan con ese profesor
        publicado = self.subir('Publicado del mismo profe')
        self.assertVaAR2(self.ver(publicado), publicado)  # adulta con plan vigente con self.profe
        self.assertEqual(self.ver('no-es-id').status_code, 404)
        self.assertEqual(self.ver('0' * 24).status_code, 404)
        self.entrar(RUT_BETO)  # otro alumno
        self.assertEqual(self.ver().status_code, 404)
        self.assertEqual(self.client.get(reverse('videos_alumno')).json()['videos'], [])
        self.client.logout()  # sin sesión
        self.assertNoVaAR2(self.ver())
        self.entrar(RUT_PROFE)  # un profesor tampoco es alumno
        self.assertNoVaAR2(self.ver())

    def test_con_el_paquete_vencido_o_pendiente_ya_no_se_ve(self):
        otro = self.subir('Otro', profesor=self.otro, asignatura_id=self.clase_otro.asignatura_id)
        self.compartir(self.ana, otro, dias_restantes=-1, profesor=self.otro)
        pendiente_v = self.subir('Pendiente', profesor=self.otro, asignatura_id=self.clase_otro.asignatura_id)
        pendiente = self.compartir(self.ana, pendiente_v, estado=PaqueteClases.ESTADO_PENDIENTE, profesor=self.otro)
        self.assertEqual(self.ver(otro).status_code, 404)
        self.assertEqual(self.ver(VideoCompartido.objects.get(paquete=pendiente).video_id).status_code, 404)
        PaqueteClases.objects.filter(alumno=self.ana, profesor=self.profe).update(
            fecha_fin=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.ver().status_code, 404)  # y el que sí era suyo, al vencer, desaparece

    @override_settings(R2_CONFIGURADO=False)
    def test_sin_r2_avisa_y_no_se_cae(self):
        almacen_videos.restablecer()
        self.assertFalse(self.client.get(reverse('videos_alumno')).json()['disponible'])
        self.assertEqual(self.ver().status_code, 503)

    def test_el_panel_ya_no_trae_los_videos_inventados(self):
        pagina = self.client.get(reverse('alumno_pag1')).content.decode()
        for falso in ('Leyes de la Termodin', 'Imperio Romano', 'Phrasal Verbs', 'aún no hay clases en video'):
            with self.subTest(falso=falso):
                self.assertNotIn(falso, pagina)
        self.assertIn(reverse('videos_alumno'), pagina)


class VerVideosDelApoderadoTests(Base):

    def setUp(self):
        super().setUp()
        self.apoderado = crear_apoderado(RUT_APODERADO, Apoderado.VERIFICADO)
        self.vinculo = crear_menor_vinculado(self.apoderado, rut=RUT_MENOR)
        self.compartir(self.vinculo.alumno)
        entrar(self.client, self.apoderado.user, apoderado_id=self.apoderado.id_apoderado)

    def lista(self, vinculo=None):
        return self.client.get(reverse('apoderado_videos_estudiante', args=[(vinculo or self.vinculo).pk]))

    def ver(self, video=None, vinculo=None, **extra):
        return self.client.get(reverse('apoderado_ver_video', args=[(vinculo or self.vinculo).pk, video or self.video]),
                               **extra)

    def test_ve_y_reproduce_los_videos_de_su_estudiante(self):
        self.assertEqual([v['titulo'] for v in self.lista().json()['videos']], ['Factorización'])
        self.assertVaAR2(self.ver())

    def test_la_pagina_de_clases_trae_los_videos(self):
        pagina = self.client.get(reverse('apoderado_clases_estudiante', args=[self.vinculo.pk])).content.decode()
        self.assertIn(reverse('apoderado_videos_estudiante', args=[self.vinculo.pk]), pagina)

    def test_no_ve_el_video_de_otro_estudiante_ni_estudiantes_ajenos(self):
        self.compartir(self.ana, self.subir('De Ana'))  # una alumna cualquiera
        de_ana = VideoCompartido.objects.get(paquete__alumno=self.ana).video_id
        self.assertEqual(self.ver(de_ana).status_code, 404)  # no es de su estudiante
        otro = crear_apoderado(RUT_OTRO_APODERADO, Apoderado.VERIFICADO)
        ajeno = crear_menor_vinculado(otro, rut=RUT_OTRO_MENOR)
        self.assertEqual(self.lista(ajeno).status_code, 404)  # su vínculo, no el mío
        self.assertEqual(self.ver(vinculo=ajeno).status_code, 404)

    def test_con_el_paquete_vencido_ya_no_se_ve(self):
        PaqueteClases.objects.filter(alumno=self.vinculo.alumno).update(fecha_fin=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.lista().json()['videos'], [])
        self.assertEqual(self.ver().status_code, 404)

    def test_sin_sesion_de_apoderado_no_entra(self):
        self.client.logout()
        self.assertNoVaAR2(self.ver())
        self.assertEqual(self.lista().status_code, 302)
